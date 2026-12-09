"""load-vs-pressure.py [hours]: read-only, from the load sampler's lines. The observer's question of 9 Dec 2026: is the load
figure the right thing to hold on? By band of 1-minute load: the median and 90th percentile of CPU busy, of CPU pressure
(the kernel's /proc/pressure/cpu "some" avg10: the share of the last 10 s in which at least one runnable task was waiting
for a processor) and of iowait. Readings with 10 or more niced threads (offload work) and the 9 Dec disk survey (du) are
listed apart, not mixed in."""
import calendar, os, re, sys, time
hours = float(sys.argv[1]) if len(sys.argv) > 1 else 24.0; now = time.time(); rows = []; apart = 0
for l in open(os.path.expanduser('~/train-v3/load-spikes.log'), errors='replace'):
    p = l.split()
    if len(p) < 9 or p[2] != 'LOAD' or p[6] != 'PSI': continue
    try: t = calendar.timegm(time.strptime(p[0], '%Y-%m-%dT%H:%M:%SZ')); l1 = float(p[3]); psi10 = float(p[7]); psi60 = float(p[8])
    except ValueError: continue
    if t < now - hours * 3600: continue
    m = re.search(r'CPU busy=(\d+)% nice=(\d+)% iowait=(\d+)%', l); n = re.search(r'NICE n19=(\d+) other=(\d+)', l)
    if not m or not n: continue
    if int(n.group(1)) >= 10 or ' du=' in l: apart += 1; continue
    rows.append((l1, int(m.group(1)), psi10, int(m.group(3)), int(n.group(2)), psi60, p[1], t))
def pc(v, q): v = sorted(v); return v[min(len(v) - 1, int(len(v) * q))] if v else 0
print('%d readings in %.0f h (%d more with offload work or the disk survey, left out)' % (len(rows), hours, apart))
print('1-minute load | readings | CPU busy %: median, 90th, highest | CPU pressure avg10 %: median, 90th, highest | iowait %: median, 90th | readings with CPU busy 90% or more | with pressure 10% or more')
for a, b in ((0, 50), (50, 70), (70, 90), (90, 96), (96, 110), (110, 9999)):
    v = [r for r in rows if a <= r[0] < b]
    if v: print('  %3d to %4s | %5d | %3d, %3d, %3d | %5.1f, %5.1f, %5.1f | %2d, %2d | %4d (%2.0f%%) | %4d (%2.0f%%)' % (a, b if b < 9999 else 'up', len(v), pc([r[1] for r in v], .5), pc([r[1] for r in v], .9), max(r[1] for r in v),
        pc([r[2] for r in v], .5), pc([r[2] for r in v], .9), max(r[2] for r in v), pc([r[3] for r in v], .5), pc([r[3] for r in v], .9), sum(1 for r in v if r[1] >= 90), 100.0 * sum(1 for r in v if r[1] >= 90) / len(v), sum(1 for r in v if r[2] >= 10), 100.0 * sum(1 for r in v if r[2] >= 10) / len(v)))
print('the other way round, by CPU busy: | readings | 1-minute load: median, 90th, highest | CPU pressure avg10: median, 90th')
for a, b in ((0, 50), (50, 70), (70, 80), (80, 90), (90, 101)):
    v = [r for r in rows if a <= r[1] < b]
    if v: print('  busy %3d to %3d%% | %5d | %4.0f, %4.0f, %4.0f | %5.1f, %5.1f' % (a, b - 1 if b > 100 else b, len(v), pc([r[0] for r in v], .5), pc([r[0] for r in v], .9), max(r[0] for r in v), pc([r[2] for r in v], .5), pc([r[2] for r in v], .9)))
hi = [r for r in rows if r[2] >= 10]
print('readings with CPU pressure of 10%% or more: %d; their 1-minute load: lowest %.0f, median %.0f, highest %.0f; their CPU busy: median %d%%' % (len(hi), min([r[0] for r in hi] or [0]), pc([r[0] for r in hi], .5), max([r[0] for r in hi] or [0]), pc([r[1] for r in hi], .5)))
ov = [r for r in rows if r[0] > 96]
print('readings over a load of 96: %d; of them with pressure under 5%%: %d; with CPU busy under 80%%: %d' % (len(ov), sum(1 for r in ov if r[2] < 5), sum(1 for r in ov if r[1] < 80)))
