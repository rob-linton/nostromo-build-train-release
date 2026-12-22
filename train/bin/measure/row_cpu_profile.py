#!/usr/bin/env python3
"""CPU use by row on worker_b, from the per-row cgroup CPU counters in ~/train-v3/mem-samples.log (read-only).
The Captain, 23 Dec 2026 ~10:30 AEDT: "have some way of throttling [the cpu hogs] (not all the way), just say by 50%.
Or maybe even limiting the maximum number of cpu's allowed for a full rust compile"; the observer asked for the
measurement first: which rows are the hogs, cores used per row, and what a cap would have cost them and freed.

Each ROW line carries the row cgroup's cumulative cg_cpu_usec. Between two samples of one row:
cores = delta cpu-seconds / delta wall-seconds. A row's kind is read from its steps in ~/train-v3/state.db
(TRAIN_V3_STATE moves it): "compile-heavy" when its steps are clippy, api-lib, check-*-build or a whole crate,
otherwise by the first step's family.

For a per-row cap of C cores it reports, over every row-interval above C: the core-hours above the cap (what the cap
frees for other rows) and the extra wall time the capped row would have taken at C cores (work conserved: the same
cpu-seconds at C cores). A 50% weight under contention is the cap at half the row's own use while the host is
over its cores; this tool reports the host-busy share of each row's time to size it.
Usage: row_cpu_profile.py FROM TO [--caps 4,8,12,16]   (UTC). Writes nothing.
"""
import calendar, collections, json, os, re, sqlite3, sys, time

KV = re.compile(r'(\w+)=(\S+)')

def ep(s):
    return calendar.timegm(time.strptime(s.rstrip('Z'), '%Y-%m-%dT%H:%M' if len(s.rstrip('Z')) == 16 else '%Y-%m-%dT%H:%M:%S'))

def family(steps):
    labels = [s[1] for s in steps if isinstance(s, list) and len(s) > 1]
    j = ' '.join(labels)
    if re.search(r'clippy', j):
        return 'clippy'
    if re.search(r'api-lib|check-api-only-build|T:sample_project-api(\[|$| )|T:whole|full-surface', j):
        return 'api-build'
    if not labels:
        return 'unknown'
    f = labels[0]
    f = re.sub(r'^T:', '', f)
    for k in ('api-', 'chat-', 'sampleci', 'frontend', 'flutter', 'rustfmt', 'i18n', 'check-', 'sample_project-'):
        if f.startswith(k):
            return k.rstrip('-')
    return f.split('-')[0][:16]

def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(2)
    t0, t1 = ep(sys.argv[1]), ep(sys.argv[2])
    caps = [float(x) for x in sys.argv[sys.argv.index('--caps') + 1].split(',')] if '--caps' in sys.argv else [4, 8, 12, 16]
    db = sqlite3.connect('file:%s?mode=ro' % os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3/state.db')), uri=True)
    fam = {}
    for tag, steps in db.execute("select tag, steps from rows where host='worker_b' and started_at between ? and ?", (t0 - 86400, t1)):
        try:
            fam[tag] = family(json.loads(steps or '[]'))
        except ValueError:
            fam[tag] = 'unknown'
    last = {}          # tag -> (t, cpu_s)
    hostload = []      # (t, sum of cores)
    iv = []            # (tag, dt, cores)
    cur_t, cur_sum = None, 0.0
    with open(os.environ.get('MEMSAMPLES', os.path.expanduser('~/train-v3/mem-samples.log')), errors='replace') as fh:
        for line in fh:
            if ' worker_b ROW ' not in line[:40]:
                continue
            ts = line[:20]
            try:
                t = calendar.timegm(time.strptime(ts, '%Y-%m-%dT%H:%M:%SZ'))
            except ValueError:
                continue
            if t < t0 - 600 or t > t1:
                continue
            kv = dict(KV.findall(line))
            if 'cg_cpu_usec' not in kv or 'tag' not in kv:
                continue
            tag, cpu = kv['tag'], int(kv['cg_cpu_usec']) / 1e6
            p = last.get(tag)
            last[tag] = (t, cpu)
            if p and t >= t0 and 0 < t - p[0] <= 180 and cpu >= p[1]:
                c = (cpu - p[1]) / (t - p[0])
                iv.append((tag, t - p[0], c, t))
    by_t = collections.defaultdict(float)
    for tag, dt, c, t in iv:
        by_t[t // 60] += c
    tot_core_s = sum(dt * c for _, dt, c, _ in iv)
    tot_row_s = sum(dt for _, dt, _, _ in iv)
    print(f'ROW CPU {sys.argv[1]} .. {sys.argv[2]}: {len({i[0] for i in iv})} rows, {tot_row_s/3600:.0f} row-h, '
          f'{tot_core_s/3600:.0f} core-h in rows (a mean {tot_core_s/max(1,tot_row_s):.1f} cores a running row)')
    mins = sorted(by_t.values())
    if mins:
        print(f'  cores busy in rows, per minute: p50 {mins[len(mins)//2]:.0f} p90 {mins[int(len(mins)*.9)]:.0f} max {mins[-1]:.0f}')
    agg = collections.defaultdict(lambda: [0.0, 0.0, 0.0, set()])
    for tag, dt, c, _ in iv:
        a = agg[fam.get(tag, 'unknown')]
        a[0] += dt; a[1] += dt * c; a[2] = max(a[2], c); a[3].add(tag)
    print('  by row family (row-h, core-h, share of core-h, mean cores, peak cores, rows):')
    for f, (rs, cs, pk, tags) in sorted(agg.items(), key=lambda kv: -kv[1][1])[:12]:
        print(f'    {f:<14} {rs/3600:6.1f} {cs/3600:6.1f} {100*cs/max(1,tot_core_s):4.0f}% {cs/max(1,rs):5.1f} {pk:5.1f} {len(tags):5d}')
    for C in caps:
        freed = sum(dt * (c - C) for _, dt, c, _ in iv if c > C)
        extra = sum(dt * (c - C) / C for _, dt, c, _ in iv if c > C)
        rows_hit = len({tag for tag, dt, c, _ in iv if c > C})
        print(f'  cap {C:g} cores a row: {100*sum(dt for _,dt,c,_ in iv if c>C)/max(1,tot_row_s):.0f}% of row time is over it; '
              f'{freed/3600:.1f} core-h above the cap ({100*freed/max(1,tot_core_s):.0f}% of row CPU) moves later; '
              f'those {rows_hit} rows run {extra/3600:.1f} row-h longer in all')

if __name__ == '__main__':
    main()
