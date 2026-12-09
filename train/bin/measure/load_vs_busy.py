"""load-vs-busy.py [hours]: read-only. From the load sampler's lines: how the 1-minute load relates to CPU busy on each
host, by load band, excluding niced (offload) work. The observer's question of 9 Dec: does load overstate how full a host is?"""
import os, re, sys, time, calendar, collections
hours = float(sys.argv[1]) if len(sys.argv) > 1 else 24.0
now = time.time(); rows = []
for l in open(os.path.expanduser('~/train-v3/load-spikes.log'), errors='replace'):
    p = l.split()
    if len(p) < 9 or p[2] != 'LOAD': continue
    try: t = calendar.timegm(time.strptime(p[0], '%Y-%m-%dT%H:%M:%SZ'))
    except ValueError: continue
    if t < now - hours * 3600: continue
    m = re.search(r'CPU busy=(\d+)% nice=(\d+)% iowait=(\d+)%', l); n = re.search(r'NICE n19=(\d+) other=(\d+)', l)
    if not m or not n: continue
    rows.append((p[1], float(p[3]), float(p[4]), int(m.group(1)), int(m.group(2)), int(m.group(3)), int(n.group(1)), int(n.group(2))))
med = lambda v: sorted(v)[len(v) // 2] if v else 0
p90 = lambda v: sorted(v)[min(len(v) - 1, int(len(v) * 0.9))] if v else 0
print('%d samples in %.0f h. Samples with 10 or more niced threads (offload work) are left out of the bands.' % (len(rows), hours))
slot = [r for r in rows if r[6] < 10]
print('band of 1-minute load | samples | CPU busy %: median, 90th pct, highest | share of samples under 70% busy | iowait median')
for a, b in ((0, 30), (30, 50), (50, 70), (70, 80), (80, 90), (90, 96), (96, 110), (110, 999)):
    v = [r for r in slot if a <= r[1] < b]
    if v: print('  %3d to %3s | %5d | %3d, %3d, %3d | %3d%% | %d' % (a, b if b < 999 else 'up', len(v), med([r[3] for r in v]), p90([r[3] for r in v]), max(r[3] for r in v), 100 * sum(1 for r in v if r[3] < 70) / len(v), med([r[5] for r in v])))
print('the same by the 5-MINUTE load (the figure the picker holds at 90):')
for a, b in ((0, 30), (30, 50), (50, 70), (70, 80), (80, 90), (90, 999)):
    v = [r for r in slot if a <= r[2] < b]
    if v: print('  %3d to %3s | %5d | %3d, %3d, %3d | %3d%%' % (a, b if b < 999 else 'up', len(v), med([r[3] for r in v]), p90([r[3] for r in v]), max(r[3] for r in v), 100 * sum(1 for r in v if r[3] < 70) / len(v)))
ratio = [r[1] / (r[3] * 0.96) for r in slot if r[3] >= 20]
print('load per busy core (1-minute load divided by cores busy), where CPU is 20%% busy or more: median %.2f, 90th pct %.2f' % (med(ratio), p90(ratio)))
