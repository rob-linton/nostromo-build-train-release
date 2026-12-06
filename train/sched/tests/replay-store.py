#!/usr/bin/env python3
"""replay-store.py <from HH:MM> <to HH:MM> [YYYY-MM-DD] [--host worker_b] [--place 'mode on']: where would the placement
rule have sent each row that started in a past window? Read-only; nothing live is touched.

For every row the event store saw start in the window, the state at its pick is rebuilt from the store (each host's
1-minute and 5-minute load from the minute sample before the pick; every row started on either host in the 300 s before,
with the charge the live table gives its name) and handed to the REAL decision function (pick.decide), twice: with no
rule file (which should name the host the row really went to: that is the check on this method) and with the rule on.
Slot states come from the store too: a slot holds the rows that were queued on it before the pick and had not ended.

What it is NOT: a simulation of the night. Each pick is asked alone, against what really happened before it; had the
rule sent an earlier row elsewhere, later loads would have differed. Every slot is taken as warm, no slot as reserved
for heavy rows, and the count of full test-suite rows per host as 0 (none of the three is in the store). Pick time =
the row's queue time (the launcher queues the row right after the picker answers), right to a few seconds; host loads
are the store's minute samples, up to a minute older than the picker's own reading."""
import argparse
import bisect
import calendar
import json
import os
import sqlite3
import sys
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import pick  # noqa: E402
from test_decide import run, host  # noqa: E402

TABLE = os.path.join(HERE, '..', '..', 'patches', 'charge-by-kind', 'PICK-CHARGE-BY-KIND.v4')
SLOTS = {'worker_a': 'h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e'.split(),      # rr/slotpick.sh host_of()
         'worker_b': 'l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g'.split()}
GAP_6DEC = '/var/tmp/example-lane/rr/PICK-GAP.reverted-20261206T095801Z'   # live 04:37:33Z to 09:58:01Z on 6 Dec


def charge_of(table_text, tag):
    """the charge the live table gives a launch whose hint carries this tag (first matching line; else the flat 10)."""
    subject = ' %s ' % tag
    for line in table_text.split('\n'):
        f = line.split('#', 1)[0].split(None, 1)
        if len(f) == 2 and pick.is_decimal(f[0]) and pick.ere_search(f[1].strip(), subject):
            return f[0]
    return '10'


def main():
    ap = argparse.ArgumentParser(allow_abbrev=False)   # a shortened option is refused: --ref once ran as --ref-engine (7 Dec)
    ap.add_argument('t0')
    ap.add_argument('t1')
    ap.add_argument('date', nargs='?', default=time.strftime('%Y-%m-%d', time.gmtime()))
    ap.add_argument('--host', default=None, help='only rows that really started on this host')
    ap.add_argument('--place', default='mode on', help="text of rr/SCHED-V3-PLACE for the rule's side")
    ap.add_argument('--table', default=TABLE, help='the charge table in force in the window ("none" = flat 10)')
    ap.add_argument('--gap-file', default=None, help='the rr/PICK-GAP text in force in the window ("none" = absent; default: the 6 Dec file for a 6 Dec window before 09:58Z)')
    ap.add_argument('--load-weight', default='10 gs13lab\n', help='the rr/PICK-LOAD-WEIGHT text in force ("none" = absent)')
    ap.add_argument('--quiet', action='store_true', help='only the summary')
    ap.add_argument('--db', default=os.path.expanduser('~/train-v3/state.db'))
    a = ap.parse_args()
    y, m, d = (int(x) for x in a.date.split('-'))
    ep = lambda hhmm: calendar.timegm((y, m, d, int(hhmm[:2]), int(hhmm[3:5]), 0))
    t0, t1 = ep(a.t0), ep(a.t1)
    assert time.strftime('%Y-%m-%d %H:%M', time.gmtime(t0)) == '%s %s' % (a.date, a.t0), 'epoch check'
    table = None if a.table == 'none' else open(a.table).read()
    gf = a.gap_file or (GAP_6DEC if (a.date == '2026-12-06' and '04:38' <= a.t0 and a.t1 <= '09:58') else 'none')
    gap = None if gf == 'none' else open(gf).read()
    lw = None if a.load_weight == 'none' else a.load_weight
    c = sqlite3.connect('file:%s?mode=ro' % a.db, uri=True)
    samples = {}
    for t, s, data in c.execute("select t, subject, data from events where kind='host.sample' and t>=? and t<? order by t", (t0 - 900, t1 + 60)):
        j = json.loads(data)
        samples.setdefault(s, []).append((t, j.get('load1'), j.get('load5')))
    rows = c.execute("select tag, host, slot, coalesce(queued_at, launched_at, started_at) q, ended_at from rows "
                     "where q>=? and q<? and host in ('worker_a','worker_b') order by q", (t0 - 6 * 3600, t1)).fetchall()

    def load(h, t):
        arr = samples.get(h) or []
        i = bisect.bisect_right([x[0] for x in arr], t) - 1
        return arr[i] if i >= 0 else None

    print('pick (UTC)  row                          went to   worker_a l1/l5 +chg -> proj   worker_b l1/l5 +chg -> proj   no rule file   rule on')
    n = same = moved = held = kept = unk = 0
    agree = 0
    slot_same = 0
    for tag, h, slot, q, _e in rows:
        if q < t0 or (a.host and h != a.host):
            continue
        s1, s2 = load('worker_a', q), load('worker_b', q)
        if not s1 or not s2 or None in s1 or None in s2 or q - s1[0] > 180 or q - s2[0] > 180:
            unk += 1
            continue
        n += 1
        led, chg = [], {'worker_a': 0.0, 'worker_b': 0.0}
        on = {}                                          # slot -> [queue time of each row still on it at this pick]
        for tg, hh, sl, qq, ee in rows:
            if qq < q and (ee is None or ee > q) and sl in SLOTS[hh]:
                on.setdefault(sl, []).append(qq)
        for tg, hh, sl, qq, ee in rows:                  # every row started on either host in the 300 s before this pick
            if qq < q and q - qq < 300 and sl in SLOTS[hh]:
                ch = charge_of(table, tg) if table is not None else '10'
                x = sl
                if table is not None:
                    led.append('# %d CHARGE %s %s' % (qq, x, ch))
                led.append('%s %d' % (x, qq))
                chg[hh] += float(ch)
        ledger = ''.join(ln + '\n' for ln in led)
        st = lambda x: (len(on.get(x, ())), 1000, (q - min(on[x])) // 60 if x in on else -1)
        i1 = host({x: st(x) for x in SLOTS['worker_a']}, load5='%.2f' % s1[2], load1='%.2f' % s1[1])
        i2 = host({x: st(x) for x in SLOTS['worker_b']}, load5='%.2f' % s2[2], load1='%.2f' % s2[1])
        env = {'SLOTPICK_TAGHINT': tag, 'SLOTPICK_HOLD_OK': '1', 'SLOTPICK_HEAVY_SLOTS': ' ', 'SLOTPICK_HEAVY_OK': ' '}
        args = SLOTS['worker_a'] + SLOTS['worker_b']
        ans = []
        for place in (None, a.place):
            dd = run(args, i1, i2, env, ledger=ledger, now=q, lk_kw={'place': place, 'charge_by_kind': table, 'pick_gap': gap, 'load_weight': lw})
            ans.append(dd.info['host'] if dd.rc == 0 else ('HOLD' if dd.rc == 4 else 'rc %d' % dd.rc))
            if place is None:
                slot_same += dd.rc == 0 and dd.out == slot
            else:
                pinfo = (dd.info.get('place') or {}).get('hosts') or {}
        base, rule = ans
        agree += base == h
        if rule == h:
            kept += 1
        elif rule == 'HOLD':
            held += 1
        else:
            moved += 1
        chg = {hh: (pinfo.get(hh) or {}).get('charged', float('nan')) for hh in chg}      # the rule's own figures
        p1 = (pinfo.get('worker_a') or {}).get('pl', float('nan'))
        p2 = (pinfo.get('worker_b') or {}).get('pl', float('nan'))
        if not a.quiet:
          print('%s    %-28s %-9s %5.1f/%5.1f +%4.1f -> %5.1f      %5.1f/%5.1f +%4.1f -> %5.1f      %-13s  %s'
              % (time.strftime('%H:%M:%S', time.gmtime(q)), tag[:28], h, s1[1], s1[2], chg['worker_a'], p1,
                 s2[1], s2[2], chg['worker_b'], p2, base, rule))
    print()
    print('REPLAY %s %s-%sZ%s: %d picks rebuilt (%d more had no fresh host sample).' % (a.date, a.t0, a.t1, (' rows that went to ' + a.host) if a.host else '', n, unk))
    print('  check on the method: with no rule file the engine names the host the row really went to in %d of %d (and the very slot in %d).' % (agree, n, slot_same))
    print('  in force for that check: gap file %s; charge table %s; load weight %r.' % (os.path.basename(gf), os.path.basename(a.table), (lw or 'none').strip()))
    print('  with the rule (%s): same host %d, the other host %d, HOLD (wait and poll again) %d.' % (a.place.replace('\n', '; '), kept, moved, held))
    return 0


if __name__ == '__main__':
    sys.exit(main())
