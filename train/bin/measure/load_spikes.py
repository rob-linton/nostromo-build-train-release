#!/usr/bin/env python3
"""load_spikes.py [hours]: read the load sampler's log (~/train-v3/load-spikes.log) against the event store. Read-only.
Each sample (a host every 30 s): the load, the kernel's CPU pressure (share of time some task waited for a CPU, 10 s and
60 s averages), and the picker's own host-read processes running then (ls, vmstat, ssh sessions). A sample over the
host's 96 cores also carries the runnable or blocked threads by PROGRAM and, for processes running inside a slot's work
folder (by their cwd), by SLOT. Per hour and host: samples, samples over 96, highest loads, highest pressure, the most
host-read processes seen at once. For each sample over 96: the programs, and the busy slots named by the row that held
them, with how many were full test-suite rows. Then rows that ended red and were running in a minute over 96.
7 Dec 2026: the first sampler grouped by command line as well and counted the picker's own `ls` of every slot's build
folder as that slot's row; its log is kept as load-spikes.v1-by-command-line.log and is not read here."""
import collections
import json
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
LINE = re.compile(r'^(\S+Z) (interim\d) LOAD ([0-9.]+) ([0-9.]+) ([0-9.]+) PSI (\S+) (\S+) READS ls=(\d+) vmstat=(\d+) ssh=(\d+)(.*)')


def kv(text):
    return {a: int(b) for a, b in re.findall(r'(\S+)=(\d+)', text or '')}


def num(s):
    try:
        return float(s)
    except ValueError:
        return None


def parse(text):
    """Pure. -> [{'t', 'host', 'l1', 'l5', 'psi10', 'psi60', 'ls', 'vmstat', 'ssh', 'prog': {name: threads}, 'slot': {slot: threads}}]"""
    out = []
    for ln in text.split('\n'):
        m = LINE.match(ln.strip())
        if not m:
            continue
        rest = m.group(11)
        prog = re.search(r'PROG (.*?)(?: SLOTCWD|$)', rest)
        slot = re.search(r'SLOTCWD (.*)$', rest)
        out.append({'t': calendar.timegm(time.strptime(m.group(1), '%Y-%m-%dT%H:%M:%SZ')), 'host': m.group(2),
                    'l1': float(m.group(3)), 'l5': float(m.group(4)), 'psi10': num(m.group(6)), 'psi60': num(m.group(7)),
                    'ls': int(m.group(8)), 'vmstat': int(m.group(9)), 'ssh': int(m.group(10)),
                    'prog': kv(prog.group(1)) if prog else {}, 'slot': kv(slot.group(1)) if slot else {}})
    return out


def rows_at(c, host, t):
    return {r[1]: r[0] for r in c.execute(
        "select tag, slot from rows where host=? and started_at<=? and (ended_at is null or ended_at>=?)", (host, t, t))}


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
    print('load sampler, last %g h (one sample a host every 30 s; "over" = 1-minute load over the %d cores; pressure = %% of time some task waited for a CPU):' % (hours, CORES))
    for (h, host), xs in sorted(by.items()):
        over = [x for x in xs if x['l1'] > CORES]
        ps = [x['psi60'] for x in xs if x['psi60'] is not None]
        print('  hour from %s %s: %d samples, %d over (about %.1f min); highest 1-minute load %.1f, 5-minute %.1f; CPU pressure (60 s) median %s, highest %s; most host-read processes at one sample: ls %d, vmstat %d, ssh sessions %d; offload route threads: most %d, samples with any %d' % (
            time.strftime('%H:%MZ', time.gmtime(h)), host, len(xs), len(over), len(over) * 0.5, max(x['l1'] for x in xs), max(x['l5'] for x in xs),
            ('%.1f%%' % sorted(ps)[len(ps) // 2]) if ps else '?', ('%.1f%%' % max(ps)) if ps else '?', max(x['ls'] for x in xs), max(x['vmstat'] for x in xs), max(x['ssh'] for x in xs), max(x['slot'].get('OFFLOAD', 0) for x in xs), sum(1 for x in xs if x['slot'].get('OFFLOAD'))))
    hot = collections.defaultdict(set)
    for x in [x for x in s if x['l1'] > CORES]:
        rows = rows_at(c, x['host'], x['t'])
        running_fs = sum(1 for tag in rows.values() if FS.match(tag or ''))
        busy = [(k, n, rows.get(k)) for k, n in sorted(x['slot'].items(), key=lambda kv: -kv[1]) if n >= BUSY_N and k != 'OFFLOAD']
        nfs = sum(1 for k, n, tag in busy if tag and FS.match(tag))
        hot[x['host']].add(x['t'] // 60)
        print('  %s %s load %.1f / %.1f, pressure %s%% / %s%%, host reads ls %d vmstat %d ssh %d; threads by program: %s; full-suite rows running %d, busy %d; busy slots: %s' % (
            f(x['t']), x['host'], x['l1'], x['l5'], x['psi10'], x['psi60'], x['ls'], x['vmstat'], x['ssh'],
            ' '.join('%s %d' % kv_ for kv_ in sorted(x['prog'].items(), key=lambda kv_: -kv_[1])[:6]) or '-', running_fs, nfs,
            ('; '.join('%s %d (%s)' % (k, n, tag or 'no row in the store') for k, n, tag in busy) or 'none with %d threads' % BUSY_N) + '; offload route threads %d' % x['slot'].get('OFFLOAD', 0)))
    for host, mins in sorted(hot.items()):
        a, b = min(mins) * 60, max(mins) * 60 + 60
        # a row is red when a STEP is red, whatever the row's own exit code (7 Dec: two full-suite rows ended "rc 0"
        # with a red tests step and this line said 0); a row stopped as superseded or not run is not a red
        red = []
        for r in c.execute("select tag, pr, started_at, ended_at, rc, steps, notrun from rows where host=? and ended_at>=? and started_at<=? order by ended_at", (host, a, b + 7200)):
            try:
                bad = [s[1] for s in json.loads(r[5] or '[]') if s[0] != 0]
            except ValueError:
                bad = []
            if (bad or (r[4] not in (0, None) and not r[6])) and any(r[2] <= m * 60 + 59 and (r[3] or now) >= m * 60 for m in mins):
                red.append((r[0], r[1], r[2], r[3], '%s; red steps: %s' % (r[4], ', '.join(bad)[:120] or 'none recorded')))
        print('  rows on %s that ended red and were running in a minute over %d (read each against the load first): %d' % (host, CORES, len(red)))
        for r in red[:20]:
            print('    %s #%s started %s ended %s rc %s' % (r[0], r[1], f(r[2]), f(r[3]), r[4]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
