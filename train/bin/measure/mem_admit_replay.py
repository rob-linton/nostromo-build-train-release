#!/usr/bin/env python3
"""Memory admission on worker_b: what a "start only if the forecast free memory stays above a floor" rule would have
said, replayed on the record (read-only). The Captain, 23 Dec 2026 ~10:20 AEDT: "implement the memory picker".

The record is ~/train-v3/mem-samples.log (MEMSAMPLES overrides): an worker_b HOST line about every 30-65 s
(avail_eff_g = MemAvailable less the test PostgreSQL's shared memory, oom_kill) and one ROW line per running row per
sample (its cgroup's cg_cur_kb and cg_peak_kb). A row is "seen" from its first ROW line.

The rule replayed, at each HOST sample:
    forecast = avail_eff_g - sum over running rows younger than T min of max(0, Q - cur_g)
    HOLD new starts while forecast < F
Q is the peak a young row is assumed to reach (GB), T how long a row is assumed to keep growing, F the floor (GB).

This is an OBSERVE replay: it does not simulate what holding a start would have done to later memory. It answers:
  - per OOM kill: for how long before the kill the rule was holding, and how many rows were seen starting inside
    that hold (starts the rule would have stopped);
  - over the window: the share of samples in HOLD and the rows that started during a HOLD (starts it would delay).
Usage: mem_admit_replay.py FROM TO [--q 12,16] [--t 15,30] [--f 16,24] [--dist]   (UTC, 2026-12-20T05:05Z)
Writes nothing.
"""
import os, re, sys, time, calendar, itertools

def ep(s):
    s = s.rstrip('Z')
    for f in ('%Y-%m-%dT%H:%M:%S', '%Y-%m-%dT%H:%M'):
        try:
            return calendar.timegm(time.strptime(s, f))
        except ValueError:
            pass
    raise SystemExit(f'bad time {s}')

def arg(name, default):
    if name in sys.argv:
        return [float(x) for x in sys.argv[sys.argv.index(name) + 1].split(',')]
    return default

KV = re.compile(r'(\w+)=(\S+)')

def load(path, t0, t1):
    hosts, rows = [], {}   # hosts: [(t, eff, oom, {tag: cur_g})]; rows: tag -> [first, last, peak_g, t_peak]
    cur = None
    with open(path, errors='replace') as fh:
        for line in fh:
            if ' worker_b ' not in line[:30]:
                continue
            ts = line[:20]
            if not ts.endswith('Z'):
                continue
            t = calendar.timegm(time.strptime(ts, '%Y-%m-%dT%H:%M:%SZ'))
            if t < t0 - 7200 or t > t1:
                continue
            kv = dict(KV.findall(line))
            if ' HOST ' in line[:40]:
                if 'avail_eff_g' not in kv:
                    continue
                cur = [t, float(kv['avail_eff_g']), int(kv.get('oom_kill', 0)), {}]
                hosts.append(cur)
            elif ' ROW ' in line[:40] and 'tag' in kv and 'cg_cur_kb' in kv:
                tag, g = kv['tag'], int(kv['cg_cur_kb']) / 1048576
                pk = int(kv.get('cg_peak_kb', kv['cg_cur_kb'])) / 1048576
                r = rows.setdefault(tag, [t, t, 0.0, t])
                r[1] = t
                if pk > r[2]:
                    r[2], r[3] = pk, t
                if cur is not None and t - cur[0] < 90:
                    cur[3][tag] = g
    return hosts, rows

def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else float('nan')

def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(2)
    t0, t1 = ep(sys.argv[1]), ep(sys.argv[2])
    hosts, rows = load(os.environ.get('MEMSAMPLES', os.path.expanduser('~/train-v3/mem-samples.log')), t0, t1)
    started = {tag: r for tag, r in rows.items() if t0 <= r[0] <= t1}
    print(f'MEM-ADMIT REPLAY {sys.argv[1]} .. {sys.argv[2]}: {sum(1 for h in hosts if h[0] >= t0)} host samples, '
          f'{len(started)} rows started')
    if '--dist' in sys.argv or True:
        pk = [r[2] for r in started.values()]
        ttp = [(r[3] - r[0]) / 60 for r in started.values()]
        print(f'  row peak GB: p50 {q(pk,.5):.1f} p75 {q(pk,.75):.1f} p90 {q(pk,.9):.1f} p99 {q(pk,.99):.1f} max {max(pk or [0]):.1f}')
        print(f'  minutes from first sample to peak: p50 {q(ttp,.5):.0f} p75 {q(ttp,.75):.0f} p90 {q(ttp,.9):.0f}')
    kills = []
    for a, b in zip(hosts, hosts[1:]):
        if b[0] >= t0 and b[2] > a[2]:
            kills.append(b[0])
    print('  OOM kills (oom_kill rose):', ', '.join(time.strftime('%d %H:%M:%SZ', time.gmtime(k)) for k in kills) or 'none')
    win = [h for h in hosts if h[0] >= t0]
    for Q, T, F in itertools.product(arg('--q', [12, 16, 20]), arg('--t', [15, 30]), arg('--f', [16, 24, 32])):
        hold = []
        for t, eff, _, live in win:
            res = sum(max(0.0, Q - g) for tag, g in live.items() if tag in rows and t - rows[tag][0] < T * 60)
            hold.append((t, eff - res < F, eff - res))
        held_s = sum(1 for h in hold if h[1])
        def held_at(t):
            prev = [h for h in hold if h[0] <= t]
            return prev[-1][1] if prev else False
        delayed = sum(1 for r in started.values() if held_at(r[0]))
        per = []
        for k in kills:
            back = 0
            for h in reversed([h for h in hold if h[0] < k]):
                if not h[1]:
                    break
                back = (k - h[0]) / 60
            stopped = sum(1 for r in started.values() if k - back * 60 <= r[0] < k) if back else 0
            per.append(f'{back:.0f}m/{stopped}')
        print(f'  Q={Q:g} T={T:g} F={F:g}: HOLD {100*held_s/max(1,len(hold)):.0f}% of samples, '
              f'{delayed}/{len(started)} starts would wait ({100*delayed/max(1,len(started)):.0f}%); '
              f'per kill, held-for-minutes/starts-stopped: {" ".join(per) or "-"}')

if __name__ == '__main__':
    main()
