#!/usr/bin/env python3
"""load_spikes.py [hours]: read the load sampler's log (~/train-v3/load-spikes.log: each build host's load every 30 s, and,
when the 1-minute load was over the host's 96 cores, the runnable or blocked threads by build slot) against the event
store. Per hour and host: samples, samples over 96, the highest 1-minute load; for each sample over 96, the busy slots
named by the row that held them then, and how many of those busy rows were full test-suite rows. Then the rows on that
host that ended red and were running in a minute over 96 (to be read against the load first). Read-only.
A slot counts as busy with 8 or more runnable or blocked threads at the sample (LOAD_BUSY_THREADS)."""
import collections
import os
import re
import sqlite3
import sys
import time
import calendar

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
BUSY_N = int(os.environ.get('LOAD_BUSY_THREADS', '8'))
CORES = 96.0
FS = re.compile(r'^(l\d[a-z]*tl\d|l\dst\d|cover\d+gf384|crall|cr[a-z]*tl)')
LINE = re.compile(r'^(\S+Z) (interim\d) LOAD ([0-9.]+) ([0-9.]+) ([0-9.]+)(?: BUSY (.*))?')


def parse(text):
    """Pure. -> [{'t', 'host', 'l1', 'l5', 'busy': {slot or other:name: threads}}]"""
    out = []
    for ln in text.split('\n'):
        m = LINE.match(ln.strip())
        if not m:
            continue
        busy = {}
        for part in (m.group(6) or '').split(';'):
            p = part.split()
            if len(p) == 2 and p[0].isdigit():
                k = p[1].replace('review_lane-', 'slot ') if p[1].startswith('review_lane-') else p[1]
                busy[k] = busy.get(k, 0) + int(p[0])
        out.append({'t': calendar.timegm(time.strptime(m.group(1), '%Y-%m-%dT%H:%M:%SZ')), 'host': m.group(2),
                    'l1': float(m.group(3)), 'l5': float(m.group(4)), 'busy': busy})
    return out


def rows_at(c, host, t):
    return {r[1]: (r[0], r[2]) for r in c.execute(
        "select tag, slot, pr from rows where host=? and started_at<=? and (ended_at is null or ended_at>=?)", (host, t, t))}


def main():
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
    now = time.time()
    try:
        s = [x for x in parse(open(os.path.join(STATE, 'load-spikes.log'), errors='replace').read()) if x['t'] >= now - hours * 3600]
    except OSError:
        print('no sampler log')
        return 0
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True)
    f = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))
    by = collections.defaultdict(list)
    for x in s:
        by[(x['t'] // 3600 * 3600, x['host'])].append(x)
    print('load sampler, last %g h (one sample a host every 30 s; "over" = 1-minute load over the %d cores):' % (hours, CORES))
    for (h, host), xs in sorted(by.items()):
        over = [x for x in xs if x['l1'] > CORES]
        print('  hour from %s %s: %d samples, %d over (about %.1f min), highest 1-minute %.1f, highest 5-minute %.1f' % (
            time.strftime('%H:%MZ', time.gmtime(h)), host, len(xs), len(over), len(over) * 0.5, max(x['l1'] for x in xs), max(x['l5'] for x in xs)))
    spikes = [x for x in s if x['l1'] > CORES]
    hot = collections.defaultdict(set)
    for x in spikes:
        rows = rows_at(c, x['host'], x['t'])
        names, nfs, running_fs = [], 0, sum(1 for tag, _ in rows.values() if FS.match(tag or ''))
        for k, n in sorted(x['busy'].items(), key=lambda kv: -kv[1]):
            if n < BUSY_N:
                continue
            slot = k[5:] if k.startswith('slot ') else None
            tag = rows.get(slot, (None, None))[0] if slot else None
            if tag and FS.match(tag):
                nfs += 1
            names.append('%s %d (%s)' % (k, n, tag or ('no row in the store' if slot else 'not a slot')))
        hot[x['host']].add(x['t'] // 60)
        print('  %s %s 1-minute %.1f, 5-minute %.1f: full-suite rows running %d, of them busy %d; busy: %s' % (f(x['t']), x['host'], x['l1'], x['l5'], running_fs, nfs, '; '.join(names) or 'none over %d threads' % BUSY_N))
    for host, mins in sorted(hot.items()):
        if not mins:
            continue
        a, b = min(mins) * 60, max(mins) * 60 + 60
        red = [r for r in c.execute("select tag, pr, started_at, ended_at, rc from rows where host=? and ended_at>=? and started_at<=? and coalesce(rc, 0) != 0 order by ended_at", (host, a, b + 7200))
               if any(r[2] <= m * 60 + 59 and (r[3] or now) >= m * 60 for m in mins)]
        print('  rows on %s that ended red and were running in a minute over %d (read each against the load first): %d' % (host, CORES, len(red)))
        for r in red[:20]:
            print('    %s #%s started %s ended %s rc %s' % (r[0], r[1], f(r[2]), f(r[3]), r[4]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
