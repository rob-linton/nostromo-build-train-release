#!/usr/bin/env python3
"""next-watch.py [--hours N] [--every S] [--once]: the watch on rr/SCHED-V3-NEXT (docs/NEXT-RULE.md; the observer's term,
8 Dec 2026 14:12 AEDT). The rule makes up to four rows poll every few seconds, about a fifth more decisions. If that
slows the decisions the rule steps down by itself: when the median decision time over the last ten minutes passes 5 s,
or 99% of them are not inside 7 s, with the rule on and more than two rows, it is set to two rows, once, through
`next.sh rows 2` (one CHANGES line), and the watch goes on. If ten minutes later the figures are still over at two
rows (ten minutes running: a reading back inside the bars stops the clock), the watch takes the rule back itself,
`next.sh observe` (one CHANGES line), and ends with 3. A watch that starts and finds the rule already at two rows and
over (it was restarted after its own step down, whose clock is only in memory) starts the ten minutes at that sight. (Until 8 Dec it ended
with 3 and left the file "for a person"; as a unit nobody hears an exit code, so a rule that is still slowing the
decisions would have stayed on with its watch restarting every ten minutes. Observe is today's behaviour and one word
turns the rule on again.)
It runs only while the file says `mode on`, and ends when it does not. At least 300 decisions are needed for a
judgement; with fewer nothing is judged. Reads ~/train-v3/sched-decisions.jsonl. NEXT_RR / NEXT_STATE point it and
next.sh elsewhere (tests)."""
import json, os, subprocess, sys, time

RR = os.environ.get('NEXT_RR', '/var/tmp/example-lane/rr')
ST = os.environ.get('NEXT_STATE', os.path.expanduser('~/train-v3'))
HERE = os.path.dirname(os.path.abspath(__file__))
MEDIAN_MS, P99_MS, WINDOW_S, MIN_N = 5000, 7000, 600, 300
stamp = lambda: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def settings():
    """-> (mode, rows) or (None, None) when the file is absent. The engine's own reading of the file."""
    try:
        text = open(os.path.join(RR, 'SCHED-V3-NEXT'), errors='replace').read()
    except OSError:
        return None, None
    mode, rows = 'observe', 4
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) >= 2 and f[0] == 'mode' and f[1] in ('observe', 'on'):
            mode = f[1]
        elif len(f) >= 2 and f[0] == 'rows' and f[1].isdigit() and 1 <= int(f[1]) <= 8:
            rows = int(f[1])
    return mode, rows


def judge(ms):
    """Pure. ms: decision times of the window -> (over?, median, 99% point, n). Not over with fewer than MIN_N."""
    v = sorted(ms)
    if len(v) < MIN_N:
        return False, (v[len(v) // 2] if v else 0), (v[min(len(v) - 1, int(len(v) * 0.99))] if v else 0), len(v)
    med, p99 = v[len(v) // 2], v[min(len(v) - 1, int(len(v) * 0.99))]
    return med > MEDIAN_MS or p99 > P99_MS, med, p99, len(v)


def window(now):
    out = []
    try:
        with open(os.path.join(ST, 'sched-decisions.jsonl'), 'rb') as fh:
            fh.seek(0, 2); fh.seek(max(0, fh.tell() - (6 << 20))); fh.readline()
            for l in fh:
                try: r = json.loads(l)
                except ValueError: continue
                if r.get('t', 0) > now - WINDOW_S and isinstance(r.get('ms'), (int, float)):
                    out.append(r['ms'])
    except OSError:
        pass
    return out


def main():
    a = sys.argv[1:]
    hours = float(a[a.index('--hours') + 1]) if '--hours' in a else 11
    every = float(a[a.index('--every') + 1]) if '--every' in a else 60
    end, stepped, last = time.time() + hours * 3600, None, 0
    print('%s next watch up: every %ds for %.1f h; steps the rule down to 2 rows when the ten-minute median decision time passes %d ms or the 99%% point passes %d ms' % (stamp(), every, hours, MEDIAN_MS, P99_MS), flush=True)
    while time.time() < end:
        mode, rows = settings()
        if mode != 'on':
            print('%s the next-rows file is %s, not on: nothing to watch; the watch ends' % (stamp(), mode or 'absent'), flush=True)
            return 0
        now = time.time()
        over, med, p99, n = judge(window(now))
        if over and rows > 2:
            r = subprocess.run(['bash', os.path.join(HERE, 'next.sh'), 'rows', '2', 'next watch: ten-minute decision time median %d ms, 99%% point %d ms over %d decisions (bars %d and %d)' % (med, p99, n, MEDIAN_MS, P99_MS)], capture_output=True, text=True)
            print('%s STEPPED DOWN TO 2 ROWS: median %d ms, 99%% point %d ms over %d decisions | next.sh: %s (exit %d) | file now: %s' % (stamp(), med, p99, n, (r.stdout + r.stderr).strip()[:160], r.returncode, settings()), flush=True)
            stepped = now
        elif over and rows <= 2 and stepped is not None and now - stepped >= WINDOW_S:
            why = 'next watch pull: still over at %d rows ten minutes on: ten-minute decision time median %d ms, 99%% point %d ms over %d decisions (bars %d and %d)' % (rows, med, p99, n, MEDIAN_MS, P99_MS)
            r = subprocess.run(['bash', os.path.join(HERE, 'next.sh'), 'observe', why], capture_output=True, text=True, timeout=60)
            print('%s STILL OVER AT %d ROWS ten minutes after the step down: median %d ms, 99%% point %d ms over %d decisions. PULLED BACK TO OBSERVE | next.sh: %s (exit %d) | file now: %s. Turn it on again with next.sh on; tell the observer and the XO' % (
                stamp(), rows, med, p99, n, (r.stdout + r.stderr).strip()[:160], r.returncode, settings()), flush=True)
            return 3
        elif over and rows <= 2 and stepped is None:
            # at two rows or fewer and over, with no clock running: a watch started again after its own step down (the clock is
            # only in memory; the observer, 8 Dec), or a rule a person set to two rows. The ten minutes start at this first sight.
            stepped = now
            print('%s over at %d rows (median %d ms, 99%% point %d ms over %d decisions) with no step-down clock running: ten minutes from now, then the rule goes back to observe' % (stamp(), rows, med, p99, n), flush=True)
        elif not over and rows <= 2 and stepped is not None:
            stepped = None                   # back inside the bars at two rows: the clock stops; a later spell over gets its own ten minutes
        if now - last >= 300 or '--once' in a:
            print('%s on, rows %d; ten-minute decision time: median %d ms, 99%% point %d ms over %d decisions%s' % (stamp(), settings()[1] or 0, med, p99, n, '' if n >= MIN_N else ' (too few to judge)'), flush=True)
            last = now
        if '--once' in a:
            return 0
        time.sleep(every)
    print('%s the watch\'s hours are up with the rule still on: start it again' % stamp(), flush=True)
    return 7


if __name__ == '__main__':
    sys.exit(main())
