#!/usr/bin/env python3
"""live.py: a live view of the two build hosts: load, pressure and what is in every build slot.

  python3 live.py --once                     one text snapshot to the terminal
  python3 live.py --html ~/train-v3/live.html [--every 5] [--hours 12]
                                              keep rewriting a self-refreshing page (open it with file://)

It adds NO read of the build hosts: everything comes from what the train already records on this box. Loads, rows
running and disk from the event store's `hosts` and `rows` tables (the event recorder refreshes them every few seconds);
CPU and I/O pressure and the newest 5-minute load from the scheduler engine's last decision line; the launches waiting
for a slot from the picker's waiter file. Each figure's age is shown, and a figure over 60 s old is marked stale.
Read-only, except for the one page it writes."""
import collections
import html
import json
import os
import re
import sqlite3
import sys
import time

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
CORES = 96
SLOTS = {'worker_a': 'h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e'.split(),
         'worker_b': 'l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g'.split()}   # train/sched/pick.py I1, I2


def last_decision(path, back=400000):
    """The newest complete decision line that carries loads (the file is appended about three times a second)."""
    try:
        with open(path, 'rb') as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - back))
            lines = fh.read().decode('utf-8', 'replace').split('\n')
    except OSError:
        return None, []
    last, starts = None, []
    for ln in lines[1:]:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if r.get('loads'):
            last = r
        if r.get('rc') == 0:
            starts.append(r)
    return last, starts


def gather(now=None):
    now = now or time.time()
    d = {'now': now, 'hosts': {}, 'hold': 90.0}
    try:
        d['hold'] = float(open(os.path.join(RR, 'LOAD-HOLD')).read().split()[0])
    except (OSError, ValueError, IndexError):
        pass
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True, timeout=5)
    for host, reach, l1, l5, l15, running, queued, disk, upd in c.execute('select host, reachable, load1, load5, load15, running, queued, disk_free_gb, updated_at from hosts'):
        d['hosts'][host] = {'reachable': str(reach) == '1', 'load1': float(l1 or 0), 'load5': float(l5 or 0), 'load15': float(l15 or 0), 'disk_free_gb': float(disk or 0),
                            'age': now - int(upd or 0), 'slots': {}, 'placed_waiting': int(queued or 0)}
    for host, slot, tag, pr, kind, s in c.execute("select host, slot, tag, pr, kind, started_at from rows where state='running'"):
        if host in d['hosts']:
            d['hosts'][host]['slots'][slot] = {'tag': tag or '', 'pr': pr, 'kind': kind or '', 'mins': (now - int(s)) / 60.0 if s else None}
    st = c.execute("select host, cast(started_at as integer) from rows where started_at is not null and cast(started_at as integer) > ?", (int(now) - 900,)).fetchall()
    c.close()
    last, _ = last_decision(os.path.join(STATE, 'sched-decisions.jsonl'))
    d['engine_age'] = (now - last['t']) if last else None
    for h, v in d['hosts'].items():
        p = ((last or {}).get('psi') or {}).get(h) or []
        v['cpu10'], v['cpu60'], v['io10'] = (list(p) + [None, None, None])[:3]
    d['starts_15m'] = collections.Counter(h for h, t in st)          # from the event store: rows that began in the last 15 minutes
    d['last_start_age'] = (now - max(t for h, t in st)) if st else None
    w = collections.defaultdict(list)
    try:
        for ln in open(os.path.join(RR, 'slotpick-waiters.tsv'), errors='replace'):
            hint, rest = ln.split('|', 1)
            f = rest.rstrip('\n').split('\t')
            if now - int(f[3]) <= 180:
                w[int(f[1])].append((now - int(f[2])) / 60.0)
    except (OSError, ValueError, IndexError):
        pass
    d['waiting'] = {k: (len(v), max(v)) for k, v in sorted(w.items())}
    d['engine'] = (open(os.path.join(RR, 'SCHED-V3-ON')).read()[:12] if os.path.exists(os.path.join(RR, 'SCHED-V3-ON')) else None)
    return d


def state_of(load1, load5, hold):
    """Pure. -> (word, css class) for a host's load."""
    if load1 > CORES:
        return 'over its cores', 'crit'
    if load5 >= hold:
        return 'at the load hold', 'warn'
    return 'ok', 'ok'


def short(tag):
    """Pure. A row tag without its commit and slot suffix: 'l3tl15958-db7ec55c-y' -> 'l3tl15958'; the slot part may be missing."""
    return re.sub(r'-[0-9a-f]{8}(-[0-9a-z]{1,2})?$', '', tag or '')


def text(d):
    f = lambda v, s='%.1f': (s % v) if v is not None else '-'
    out = ['build hosts at %s UTC   engine %s   last start %s ago' % (time.strftime('%H:%M:%S', time.gmtime(d['now'])), d['engine'] or 'OFF (bash picker)', ('%.0f s' % d['last_start_age']) if d['last_start_age'] is not None else '-')]
    for h in sorted(d['hosts']):
        v = d['hosts'][h]
        word, _ = state_of(v['load1'], v['load5'], d['hold'])
        out.append('%s  load 1-min %5.1f  5-min %5.1f  15-min %5.1f  of %d cores (hold %.0f): %s   CPU pressure 10 s %s%%  60 s %s%%   I/O 10 s %s%%   slots busy %d of %d   disk free %.0f GB   read %.0f s ago%s' % (
            h, v['load1'], v['load5'], v['load15'], CORES, d['hold'], word.upper() if word != 'ok' else word, f(v['cpu10']), f(v['cpu60']), f(v['io10']), len(v['slots']), len(SLOTS.get(h, [])), v['disk_free_gb'], v['age'], '  STALE' if v['age'] > 60 else ''))
        for s in SLOTS.get(h, []) + sorted(set(v['slots']) - set(SLOTS.get(h, []))):
            r = v['slots'].get(s)
            if r:
                out.append('    %-3s %-22s #%-6s %-6s %s' % (s, short(r['tag'])[:22], r['pr'] or '-', r['kind'], ('%.0f min' % r['mins']) if r['mins'] is not None else '-'))
        idle = [s for s in SLOTS.get(h, []) if s not in v['slots']]
        out.append('    idle: %s' % (' '.join(idle) or 'none'))
    out.append('waiting for a slot: %s' % (', '.join('class %d: %d (longest %.0f min)' % (k, n, m) for k, (n, m) in d['waiting'].items()) or 'none'))
    out.append('rows started in the last 15 min: %s' % (', '.join('%s %d' % kv for kv in sorted(d['starts_15m'].items())) or 'none'))
    return '\n'.join(out)


CSS = """
:root{color-scheme:light dark;--bg:#f6f7f8;--card:#fff;--ink:#86191d;--mute:#5d6672;--line:#d9dde2;--track:#e6e9ed;--fill:#3b6ea5;--ok:#1f7a4a;--warn:#9a6700;--crit:#b3261e;--busy:#eef3f9}
@media (prefers-color-scheme:dark){:root{--bg:#111417;--card:#1a1e23;--ink:#e8ebee;--mute:#9aa4af;--line:#2c333b;--track:#262c33;--fill:#7aa7d9;--ok:#5fc28b;--warn:#e0b252;--crit:#f28b82;--busy:#1f2831}}
*{box-sizing:border-box}body{margin:0;padding:20px;background:var(--bg);color:var(--ink);font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}
h1{font-size:18px;margin:0 0 2px}.sub{color:var(--mute);margin:0 0 16px}.wrap{display:grid;grid-template-columns:repeat(auto-fit,minmax(520px,1fr));gap:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px}.card h2{font-size:16px;margin:0 0 10px;display:flex;justify-content:space-between;align-items:baseline}
.badge{font-size:12px;font-weight:600;padding:2px 8px;border-radius:999px;border:1px solid currentColor}.ok{color:var(--ok)}.warn{color:var(--warn)}.crit{color:var(--crit)}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:10px}.tile .k{color:var(--mute);font-size:12px}.tile .v{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums}.tile .u{color:var(--mute);font-size:12px}
.meter{position:relative;height:10px;background:var(--track);border-radius:5px;margin:4px 0 14px}.meter i{position:absolute;left:0;top:0;bottom:0;background:var(--fill);border-radius:5px}
.meter b{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--ink)}.meter span{position:absolute;top:12px;font-size:11px;color:var(--mute);transform:translateX(-50%)}
.slots{display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:6px;margin-top:22px}.slot{border:1px solid var(--line);border-radius:6px;padding:5px 7px;min-height:54px}
.slot.busy{background:var(--busy)}.slot .s{font-weight:600}.slot .t{font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.slot .m{font-size:12px;color:var(--mute)}.slot.idle{color:var(--mute)}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:4px 10px 4px 0;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}th{color:var(--mute);font-weight:500;font-size:12px}
.stale{color:var(--crit);font-weight:600}
"""


def page(d, every):
    e = html.escape
    f = lambda v, s='%.1f': (s % v) if v is not None else '-'
    scale = 130.0
    pct = lambda x: max(0.0, min(100.0, 100.0 * x / scale))
    out = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="refresh" content="%d"><title>Build hosts, live</title><style>%s</style></head><body>' % (every, CSS)]
    out.append('<h1>Build hosts, live</h1><p class="sub">Written %s UTC, refreshes every %d s. Scheduler: %s. Last row started %s ago. No extra read of the hosts: figures come from the train\'s own records.</p>' % (
        time.strftime('%H:%M:%S', time.gmtime(d['now'])), every, ('v3 engine ' + e(d['engine'])) if d['engine'] else 'bash picker (engine off)', ('%.0f s' % d['last_start_age']) if d['last_start_age'] is not None else '-'))
    out.append('<div class="wrap">')
    for h in sorted(d['hosts']):
        v = d['hosts'][h]
        word, cls = state_of(v['load1'], v['load5'], d['hold'])
        mark = {'ok': '&#80003; ', 'warn': '&#9650; ', 'crit': '&#9632; '}[cls]
        out.append('<div class="card"><h2><span>%s</span><span class="badge %s">%s%s</span></h2>' % (e(h), cls, mark, e(word)))
        out.append('<div class="tiles">' + ''.join('<div class="tile"><div class="k">%s</div><div class="v">%s</div><div class="u">%s</div></div>' % t for t in (
            ('Load, 1 minute', '%.1f' % v['load1'], 'of %d cores' % CORES), ('Load, 5 minutes', '%.1f' % v['load5'], 'hold at %.0f' % d['hold']),
            ('CPU pressure', f(v['cpu60']) + '%', '60 s; 10 s: %s%%' % f(v['cpu10'])), ('Slots busy', '%d' % len(v['slots']), 'of %d; I/O pressure %s%%' % (len(SLOTS.get(h, [])), f(v['io10']))))) + '</div>')
        out.append('<div class="meter" title="1-minute load on a scale of 0 to %d"><i style="width:%.1f%%"></i><b style="left:%.1f%%"></b><span style="left:%.1f%%">hold %.0f</span><b style="left:%.1f%%"></b><span style="left:%.1f%%">%d cores</span></div>' % (
            scale, pct(v['load1']), pct(d['hold']), pct(d['hold']) - 6, d['hold'], pct(CORES), pct(CORES) + 6, CORES))
        out.append('<div class="slots">')
        for s in SLOTS.get(h, []) + sorted(set(v['slots']) - set(SLOTS.get(h, []))):
            r = v['slots'].get(s)
            if r:
                out.append('<div class="slot busy" title="%s"><div class="s">%s <span class="m">%s</span></div><div class="t">%s</div><div class="m">#%s &middot; %s</div></div>' % (
                    e(r['tag']), e(s), e(r['kind']), e(short(r['tag'])), e(str(r['pr'] or '-')), ('%.0f min' % r['mins']) if r['mins'] is not None else '-'))
            else:
                out.append('<div class="slot idle"><div class="s">%s</div><div class="m">idle</div></div>' % e(s))
        out.append('</div><p class="sub" style="margin:12px 0 0">15-minute load %.1f &middot; disk free %.0f GB &middot; rows placed and waiting on the host %d &middot; host figures read <span class="%s">%.0f s ago%s</span></p></div>' % (
            v['load15'], v['disk_free_gb'], v['placed_waiting'], 'stale' if v['age'] > 60 else '', v['age'], ' (STALE)' if v['age'] > 60 else ''))
    out.append('<div class="card"><h2><span>Waiting for a slot</span><span class="sub" style="margin:0">%d launches</span></h2><table><tr><th>Priority class</th><th>Launches waiting</th><th>Longest wait</th></tr>' % sum(n for n, m in d['waiting'].values()))
    for k, (n, m) in d['waiting'].items():
        out.append('<tr><td>class %d</td><td>%d</td><td>%s</td></tr>' % (k, n, ('%d h %02d min' % (m // 60, m % 60)) if m >= 60 else '%.0f min' % m))
    if not d['waiting']:
        out.append('<tr><td colspan="3">none</td></tr>')
    out.append('</table><p class="sub" style="margin:12px 0 0">Rows started in the last 15 minutes: %s. Lower class number = higher priority (1 is a release).</p></div>' % (', '.join('%s %d' % (e(str(a)), b) for a, b in sorted(d['starts_15m'].items())) or 'none'))
    out.append('</div></body></html>')
    return '\n'.join(out)


def main():
    a = sys.argv[1:]
    if '--once' in a or not a:
        print(text(gather()))
        return 0
    path = os.path.expanduser(a[a.index('--html') + 1])
    every = int(a[a.index('--every') + 1]) if '--every' in a else 5
    end = time.time() + float(a[a.index('--hours') + 1] if '--hours' in a else 12) * 3600
    while time.time() < end:
        try:
            doc = page(gather(), every)
            with open(path + '.tmp', 'w') as fh:
                fh.write(doc)
            os.replace(path + '.tmp', path)
        except (sqlite3.Error, OSError, ValueError) as ex:
            print('%s not written this round: %s' % (time.strftime('%H:%M:%SZ', time.gmtime()), ex), flush=True)
        time.sleep(every)
    return 0


if __name__ == '__main__':
    sys.exit(main())
