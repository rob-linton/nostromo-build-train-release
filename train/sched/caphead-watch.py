#!/usr/bin/env python3
"""caphead-watch.py [--hours N] [--every S] [--once]: the watch on rr/SCHED-V3-CAPHEAD (docs/CAPHEAD-RULE.md). The rule's
bar (the observer, 8 Dec 2026): no whole-crate head waits longer than it does today. Today, over 20 hours and 135
whole-crate rows, a whole-crate row spent a median 0.6 minutes at the head of the queue before it started, 90% under 2.6
and 99% under 31 minutes. The rule lets ordinary rows start on the host such a head cannot use; if that keeps the
head from its own host (their load, their pacing gap), the head's wait grows.

It runs only while the file says `mode on`, and ends when it does not. One pull is `caphead.sh observe`, then exit 3:
  A. a whole-crate row has been at the head of the queue, asking, for over HEAD_BAR_S (31 minutes) and the rule made a
     start in the last 10 minutes;
  C. the engine's flag is gone: a tripped or fallback file at once, or rr/SCHED-V3-ON absent on two looks 20 s or more
     apart (a swap takes it away for a few seconds).
Reads the engine's decision log (the last 45 minutes). CAPHEAD_RR / CAPHEAD_STATE point it and caphead.sh elsewhere."""
import json, os, re, subprocess, sys, time

RR = os.environ.get('CAPHEAD_RR', '/var/tmp/example-lane/rr')
ST = os.environ.get('CAPHEAD_STATE', os.path.expanduser('~/train-v3'))
HERE = os.path.dirname(os.path.abspath(__file__))
TL = re.compile(r'check-tests-lane|\sl[0-9]tl[0-9]{4,6}[a-z]?\s')
HEAD_BAR_S, RECENT_S, ASKING_S, BACK_S = 1860, 600, 150, 2700
FLAG_GONE_S = 20          # the engine's flag counts as gone only when absent on looks this many seconds apart
stamp = lambda: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def mode():
    try:
        m = 'observe'
        for line in open(os.path.join(RR, 'SCHED-V3-CAPHEAD'), errors='replace'):
            f = line.split('#', 1)[0].split()
            if len(f) >= 2 and f[0] == 'mode' and f[1] in ('observe', 'on'):
                m = f[1]
        return m
    except OSError:
        return None


def flag_gone(since, present, bad, now):
    """Pure. Is the engine's flag GONE? -> (gone, since). A tripped or fallback file is gone at once; the flag file merely
    absent only when absent on every look for FLAG_GONE_S (a swap takes it away for a few seconds). See floor-watch.py."""
    if bad:
        return True, since
    if present:
        return False, None
    if since is None:
        return False, now
    return now - since >= FLAG_GONE_S, since


def judge(rows, now):
    """Pure. rows: decision records, oldest first. -> (why to pull or None, a one-line state).
    A whole-crate row is AT THE HEAD while its own decisions say no waiter is ahead of it (waiters_ahead 0) and it has not
    started; the time at the head runs from the first of an unbroken run of such decisions (a decision that shows a
    waiter ahead, or five minutes with none, breaks the run). It counts only while the row is still asking."""
    by, starts = {}, []
    for r in rows:
        t = r.get('t', 0)
        if r.get('rc') == 0 and (r.get('caphead') or {}).get('would_go_on'):
            starts.append(t)
        h = (r.get('hint') or '').strip()
        if not h or not TL.search(' ' + h + ' '):
            continue
        s = by.setdefault(h, {'since': None, 'last': 0})
        if r.get('rc') == 0 or r.get('waiters_ahead') != 0 or (s['last'] and t - s['last'] > 300):
            s['since'] = None
        if r.get('rc') != 0 and r.get('waiters_ahead') == 0 and s['since'] is None:
            s['since'] = t
        s['last'] = t
        if r.get('rc') == 0:
            s['last'] = 0
    recent = [t for t in starts if now - t <= RECENT_S]
    heads = sorted(((now - s['since'], h) for h, s in by.items() if s['since'] is not None and now - s['last'] <= ASKING_S), reverse=True)
    state = 'starts by the rule in the last 10 min: %d; whole-crate rows at the head now: %d%s' % (
        len(recent), len(heads), (' (longest %d min: %s)' % (heads[0][0] // 60, heads[0][1][-60:])) if heads else '')
    if heads and heads[0][0] > HEAD_BAR_S and recent:
        return 'A: whole-crate row %s has been at the head for %d min (bar %d) while the rule made %d start(s) in the last 10 minutes' % (
            heads[0][1][-70:], heads[0][0] // 60, HEAD_BAR_S // 60, len(recent)), state
    return None, state


def window(now):
    out = []
    try:
        with open(os.path.join(ST, 'sched-decisions.jsonl'), 'rb') as fh:
            fh.seek(0, 2); fh.seek(max(0, fh.tell() - (24 << 20))); fh.readline()
            for l in fh:
                try: r = json.loads(l)
                except ValueError: continue
                if r.get('t', 0) > now - BACK_S:
                    out.append(r)
    except OSError:
        pass
    return out


def main():
    a = sys.argv[1:]
    hours = float(a[a.index('--hours') + 1]) if '--hours' in a else 11
    every = float(a[a.index('--every') + 1]) if '--every' in a else 30
    end, last, flag_since = time.time() + hours * 3600, 0, None
    print('%s confined-head watch up: every %ds for %.1f h on %s; back to observe on A (a whole-crate head over %d min at the head while the rule starts rows) or C (flag gone)' % (stamp(), every, hours, RR, HEAD_BAR_S // 60), flush=True)
    while time.time() < end:
        m = mode()
        if m != 'on':
            print('%s the confined-head file is %s, not on: nothing to watch; the watch ends' % (stamp(), m or 'absent'), flush=True)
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
            why, state = judge(window(now), now)
        if why:
            r = subprocess.run(['bash', os.path.join(HERE, 'caphead.sh'), 'observe', 'confined-head watch pull ' + why], capture_output=True, text=True)
            print('%s PULLED THE CONFINED HEAD BACK TO OBSERVE: %s | caphead.sh: %s (exit %d) | file now: %s' % (stamp(), why, (r.stdout + r.stderr).strip()[:200], r.returncode, mode()), flush=True)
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
