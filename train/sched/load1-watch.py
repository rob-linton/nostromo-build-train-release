#!/usr/bin/env python3
"""load1-watch.py [--hours N] [--every S] [--once]: the watch on rr/SCHED-V3-LOAD1 (docs/LOAD1-RULE.md). The rule's bar
(the observer, 9 Dec 2026): back at once on a run over the cores of 60 s or more.

It runs only while the file says `mode on`, and ends when it does not. One pull is `load1.sh observe`, then exit 3:
  A. a build host's 1-MINUTE load was over 96 on consecutive readings of the load sampler spanning RUN_S (60 s) or more,
     the run ending after the rule went on (one reading over 96 is not a run; a reading at or under 96 ends one);
  B. the watch is blind: a host has no sampler reading newer than BLIND_S (180 s) (the sampler stopped; with no
     readings the bar cannot be judged, and observe is the answer the train had before the rule);
  C. the engine's flag is gone: a tripped or fallback file at once, or rr/SCHED-V3-ON absent on two looks 20 s or more
     apart (a swap takes it away for a few seconds).
Reads ~/train-v3/load-spikes.log (lines "<UTC> <host> LOAD <1m> <5m> <15m> ..."). LOAD1_RR / LOAD1_STATE point it and
load1.sh elsewhere."""
import calendar, os, subprocess, sys, time

RR = os.environ.get('LOAD1_RR', '/var/tmp/example-lane/rr')
ST = os.environ.get('LOAD1_STATE', os.path.expanduser('~/train-v3'))
HERE = os.path.dirname(os.path.abspath(__file__))
HOSTS = ('worker_a', 'worker_b')
CORES, RUN_S, BLIND_S, BACK_S = 96.0, 60, 180, 1800
FLAG_GONE_S = 20          # the engine's flag counts as gone only when absent on looks this many seconds apart
stamp = lambda: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
hm = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))


def mode():
    try:
        m = 'observe'
        for line in open(os.path.join(RR, 'SCHED-V3-LOAD1'), errors='replace'):
            f = line.split('#', 1)[0].split()
            if len(f) >= 2 and f[0] == 'mode' and f[1] in ('observe', 'on'):
                m = f[1]
        return m
    except OSError:
        return None


def on_since():
    try:
        return int(os.path.getmtime(os.path.join(RR, 'SCHED-V3-LOAD1')))
    except OSError:
        return 0


def flag_gone(since, present, bad, now):
    """Pure. Is the engine's flag GONE? -> (gone, since). See floor-watch.py."""
    if bad:
        return True, since
    if present:
        return False, None
    if since is None:
        return False, now
    return now - since >= FLAG_GONE_S, since


def runs(readings):
    """Pure. readings: [(t, 1-minute load)] of one host, oldest first -> [(first, last, peak, n)] for each stretch of
    CONSECUTIVE readings over the cores."""
    out, cur = [], None
    for t, l1 in readings:
        if l1 > CORES:
            cur = [t, t, l1, 1] if cur is None else [cur[0], t, max(cur[2], l1), cur[3] + 1]
        elif cur is not None:
            out.append(tuple(cur))
            cur = None
    if cur is not None:
        out.append(tuple(cur))
    return out


def judge(by_host, since, now):
    """Pure. by_host: {host: [(t, load1)] oldest first}; since: when the rule went on. -> (why to pull or None, state)."""
    state = []
    for h in HOSTS:
        rd = by_host.get(h) or []
        if not rd or now - rd[-1][0] > BLIND_S:
            return ('B: no load reading for %s in the last %d s (the newest is %s): the watch cannot judge the bar'
                    % (h, BLIND_S, hm(rd[-1][0]) if rd else 'none')), ''
        for first, last, peak, n in runs(rd):
            if last - first >= RUN_S and last >= since:
                return ('A: %s ran over its %d cores for %d s on %d consecutive readings (%s to %s, peak %.1f) with the rule on'
                        % (h, CORES, last - first, n, hm(first), hm(last), peak)), ''
        state.append('%s 1-minute load %.0f at %s' % (h, rd[-1][1], hm(rd[-1][0])))
    return None, '; '.join(state)


def readings(now):
    out = {}
    try:
        with open(os.path.join(ST, 'load-spikes.log'), 'rb') as fh:
            fh.seek(0, 2)
            start = max(0, fh.tell() - (1 << 20))
            fh.seek(start)
            if start:
                fh.readline()
            for raw in fh:
                p = raw.decode('utf-8', 'replace').split()
                if len(p) < 5 or p[2] != 'LOAD':
                    continue
                try:
                    t, l1 = calendar.timegm(time.strptime(p[0], '%Y-%m-%dT%H:%M:%SZ')), float(p[3])
                except ValueError:
                    continue
                if t > now - BACK_S:
                    out.setdefault(p[1], []).append((t, l1))
    except OSError:
        pass
    return out


def main():
    a = sys.argv[1:]
    hours = float(a[a.index('--hours') + 1]) if '--hours' in a else 11
    every = float(a[a.index('--every') + 1]) if '--every' in a else 15
    end, last, flag_since = time.time() + hours * 3600, 0, None
    print('%s 1-minute-start watch up: every %ds for %.1f h on %s; back to observe on A (a run over %d of %d s or more), B (no load readings) or C (flag gone)'
          % (stamp(), every, hours, RR, CORES, RUN_S), flush=True)
    while time.time() < end:
        m = mode()
        if m != 'on':
            print('%s the 1-minute-start file is %s, not on: nothing to watch; the watch ends' % (stamp(), m or 'absent'), flush=True)
            return 0
        now = int(time.time())
        bad = [x for x in os.listdir(RR) if x.startswith('SCHED-V3-ON.tripped') or x.startswith('sched-v3-fallback')]
        present = os.path.exists(os.path.join(RR, 'SCHED-V3-ON'))
        gone, flag_since = flag_gone(flag_since, present, bad, now)
        if gone:
            why, state = 'C: the engine\'s flag is gone or tripped (%s)' % (', '.join(bad) or 'rr/SCHED-V3-ON absent for %d s' % (now - flag_since)), ''
        elif not present:
            why, state = None, 'the engine\'s flag is absent: it counts as gone only if still absent at the next look'
        else:
            why, state = judge(readings(now), on_since(), now)
        if why:
            r = subprocess.run(['bash', os.path.join(HERE, 'load1.sh'), 'observe', '1-minute-start watch pull ' + why], capture_output=True, text=True)
            print('%s PULLED THE 1-MINUTE START BACK TO OBSERVE: %s | load1.sh: %s (exit %d) | file now: %s'
                  % (stamp(), why, (r.stdout + r.stderr).strip()[:200], r.returncode, mode()), flush=True)
            return 3
        if now - last >= 300 or '--once' in a:
            print('%s on; %s' % (stamp(), state), flush=True)
            last = now
        if '--once' in a:
            return 0
        time.sleep(every)
    print('%s the watch\'s hours are up with the rule still on: start it again' % stamp(), flush=True)
    return 7


if __name__ == '__main__':
    sys.exit(main())
