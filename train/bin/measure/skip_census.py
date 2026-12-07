#!/usr/bin/env python3
"""skip_census.py [since YYYY-MM-DD]: rows a lane launcher gave up on (the observer's finding of 8 Dec 2026).
A launcher script (/tmp/lane_six/postcut-rows-*.sh and the like) places its rows one after another; for each it checks the
change is OPEN at the wanted head, then asks the slot picker, and after four hours without a slot prints
"SKIP #<PR> <tag>: no pick" to its .out file and goes on. It prints "SKIP ...: head now '...', want ..." when the head had
moved before it asked (a correct skip). Nothing else records either.
Read-only: the launchers' .out and .sh files, the event store, and the change list in the store. For every "no pick" since
the date (by the script's time; default 2026-12-06): the wanted head (from the script, where it can be read), whether a
row of that tag ever ran at that head, the change's state and head now, and so whether the work is still owed.
The .out lines carry no time, so "when" is bounded by the script's time and the output's last write."""
import collections
import glob
import json
import os
import re
import sqlite3
import sys
import time
import calendar

LANE_SIX = os.environ.get('TRAIN_LANE_SIX', '/tmp/lane_six')
STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
NOPICK = re.compile(r'^SKIP #(\d+) (\S+): no pick')
MOVED = re.compile(r"^SKIP #(\d+) (\S*): head now '([0-9a-f]{40})? ?(\S*)', want ([0-9a-f]{6,40})")
HEX40 = re.compile(r'\b[0-9a-f]{40}\b')


def wanted(script_text, pr, tag):
    """Pure. The head a launcher script wanted for (pr, tag): the 40-hex on the call line that names both, or the value of
    the shell variable on that line when it is assigned a 40-hex earlier in the script. -> head or None."""
    var = {}
    for ln in script_text.split('\n'):
        m = re.match(r'^\s*([A-Za-z_][A-Za-z0-9_]*)=["\']?([0-9a-f]{40})["\']?\s*(#.*)?$', ln)
        if m:
            var[m.group(1)] = m.group(2)
            continue
        if ln.lstrip().startswith('#'):
            continue
        toks = ln.split()
        if tag in toks and pr in toks:
            m = HEX40.search(ln)
            if m:
                return m.group(0)
            for t in toks:
                v = t.strip('"').lstrip('$').strip('{}')
                if v in var:
                    return var[v]
    return None


def classify(pr_state, pr_head, want, ran_at_want, ran_any):
    """Pure. What a dropped row means now."""
    if ran_at_want:
        return 'ran later at the wanted head (put back)'
    if pr_state == 'MERGED':
        return 'the change merged without this row at that head'
    if pr_state == 'CLOSED':
        return 'the change was closed'
    if want and pr_head and pr_head.startswith(want[:8]):
        return 'STILL OWED: the change is open at the same head and the row never ran'
    if want:
        return 'the head has moved since (a newer launch owns it)'
    return 'open; wanted head not readable from the script' + ('; a row of this tag ran at some head' if ran_any else '')


def collect(since, now=None, lane_six=None, state=None, waiters_path=None):
    """Every "no pick" line in launchers whose script was written since `since` (epoch), one dict a line, each with what
    it means now. Read-only. -> (rows, number of correct moved-head skips in the same files)"""
    now = now or time.time()
    lane_six = lane_six or LANE_SIX
    state = state or STATE
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(state, 'state.db'), uri=True, timeout=5)
    ch = {str(pr): (st, head, draft, base) for pr, st, head, draft, base in c.execute('select pr, state, head, draft, base from changes')}
    busy = {str(r[0]) for r in c.execute("select pr from rows where state in ('running', 'queued') and pr is not null")}   # changes with a row in flight
    ran = collections.defaultdict(set)          # row name -> heads (8) it ran at
    fam = collections.defaultdict(set)          # (change, head8) -> row names that ran there
    for stem, sha, pr in c.execute('select stem, sha, pr from rows where started_at is not null'):
        ran[stem].add((sha or '')[:8])
        fam[(str(pr), (sha or '')[:8])].add(stem)
    c.close()
    waiting = set()
    try:
        for ln in open(waiters_path or '/var/tmp/example-lane/rr/slotpick-waiters.tsv', errors='replace'):
            hint, rest = ln.split('|', 1)
            f = rest.split('\t')
            if now - int(f[3]) <= 180 and hint.split():
                waiting.add(hint.split()[0])
                m = re.search(r'#(\d+)', hint) or re.search(r'cover(\d{4,6})', hint)
                if m:
                    busy.add(m.group(1))                     # ... or a launch waiting for a slot
    except (OSError, ValueError, IndexError):
        pass
    alive = set()
    for d in os.listdir('/proc'):
        if d.isdigit():
            try:
                cl = open('/proc/%s/cmdline' % d, 'rb').read().replace(b'\0', b' ').decode('utf-8', 'replace')
            except OSError:
                continue
            m = re.search(r'(%s/\S+\.sh)' % re.escape(lane_six), cl)
            if m:
                alive.add(m.group(1))
    out, moved = [], 0
    for outp in sorted(glob.glob(os.path.join(lane_six, '*.out'))):
        sh = outp[:-4] + '.sh'
        try:
            st = os.stat(sh).st_mtime
            if st < since:
                continue
            txt = open(outp, errors='replace').read()
        except OSError:
            continue
        if 'SKIP' not in txt:
            continue
        script = open(sh, errors='replace').read()
        for ln in txt.split('\n'):
            if MOVED.match(ln):
                moved += 1
                continue
            m = NOPICK.match(ln)
            if not m:
                continue
            pr, tag = m.group(1), m.group(2)
            want = wanted(script, pr, tag)
            state_, head, draft, base = ch.get(pr, ('?', '', None, None))
            heads = ran.get(tag, set())
            what = classify(state_, head, want, bool(want and want[:8] in heads), bool(heads))
            if what.startswith('STILL OWED'):
                what = refine(tag, fam.get((pr, (head or '')[:8]), ()), waiting)
            out.append({'launcher': os.path.basename(sh), 'script_t': int(st), 'out_t': int(os.stat(outp).st_mtime), 'alive': sh in alive, 'pr': pr, 'tag': tag,
                        'want': want, 'state': state_, 'head': head, 'draft': str(draft) == '1', 'base': base, 'in_flight': pr in busy, 'what': what})
    return out, moved


def refine(tag, ran_here, waiting):
    """Pure. A row that looks owed is not when it is waiting for a slot again, or ran under a suffixed name at that head."""
    if tag in waiting or any(w.startswith(tag) for w in waiting):
        return 'owed, and waiting in the queue again now'
    base = re.sub(r'[a-z]$', '', tag)
    sib = sorted(s for s in ran_here if s != tag and (s.startswith(tag) or s.startswith(base)))
    if sib:
        return 'a re-placed row of the same name ran at that head'
    return 'STILL OWED: the change is open at the same head and the row never ran'


def summary(rows):
    """Pure. Rows counted once per (change, row name), the newest launcher's verdict kept.
    -> {'distinct', 'changes', 'by_what': {...}, 'owed': [{'pr', 'head', 'draft', 'tags': [...], 'first_t'}], 'owed_rows', 'alive'}"""
    uniq = {}
    for r in rows:
        k = (r['pr'], r['tag'])
        if k not in uniq or r['script_t'] > uniq[k]['script_t']:
            uniq[k] = r
    first = collections.defaultdict(lambda: None)
    for r in rows:
        k = (r['pr'], r['tag'])
        first[k] = r['script_t'] if first[k] is None else min(first[k], r['script_t'])
    by = collections.defaultdict(list)
    for (pr, tag), r in uniq.items():
        if r['what'].startswith('STILL OWED'):
            by[pr].append((tag, first[(pr, tag)], r))
    owed = [{'pr': pr, 'head': (v[0][2]['head'] or '')[:8], 'draft': v[0][2]['draft'], 'base': v[0][2].get('base'), 'in_flight': bool(v[0][2].get('in_flight')),
             'tags': sorted(t for t, _, _ in v), 'first_t': min(f for _, f, _ in v)}
            for pr, v in by.items()]
    owed.sort(key=lambda o: (-len(o['tags']), o['first_t']))
    return {'distinct': len(uniq), 'changes': len({k[0] for k in uniq}), 'by_what': dict(collections.Counter(r['what'] for r in uniq.values())),
            'owed': owed, 'owed_rows': sum(len(o['tags']) for o in owed), 'alive': len({r['launcher'] for r in rows if r['alive']}),
            'launchers': len({r['launcher'] for r in rows})}


def main():
    since = calendar.timegm(time.strptime(sys.argv[1] if len(sys.argv) > 1 else '2026-12-06', '%Y-%m-%d'))
    rows, moved = collect(since)
    s = summary(rows)
    f = lambda t: time.strftime('%d %b %H:%MZ', time.gmtime(t))
    print('rows a launcher gave up on ("no pick" after four hours), launchers written since %s: %d distinct rows on %d changes, in %d launchers (%d still alive); correct skips for a moved head in the same files: %d' % (
        f(since), s['distinct'], s['changes'], s['launchers'], s['alive'], moved))
    for k, n in sorted(s['by_what'].items(), key=lambda kv: -kv[1]):
        print('  %4d  %s' % (n, k))
    now = time.time()
    ages = sorted((now - o['first_t']) / 3600.0 for o in s['owed'])
    print('STILL OWED: %d rows on %d changes; hours since the first launcher that dropped them was written: median %.0f, longest %.0f' % (
        s['owed_rows'], len(s['owed']), ages[len(ages) // 2] if ages else 0, ages[-1] if ages else 0))
    for o in s['owed']:
        print('  #%s head %s%s: %d row(s) never ran: %s  (first dropped by a launcher written %s)' % (o['pr'], o['head'], ' (draft)' if o['draft'] else '', len(o['tags']), ' '.join(o['tags'])[:110], f(o['first_t'])))
    json.dump({'rows': rows, 'summary': s}, open(os.path.join(STATE, 'skip-census.json'), 'w'), indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main())
