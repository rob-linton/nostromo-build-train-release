#!/usr/bin/env python3
"""floor-watch.py [--hours N] [--every S] [--once]: the watch that takes the class floor back to observe (docs/FLOOR-RULE.md;
the observer's three pulls, 8 Dec 2026). It runs only while rr/SCHED-V3-FLOOR says `mode on`, and ends when it does not.
A pull is `floor.sh observe '<why>'` (the observer's undo), once, then exit 3. Pulls:
  A. a class 0 or class 1 row has waited over 10 minutes, is asking, and a floor start was made in the last 10 minutes.
     A row this watch saw in a lower class and then in class 0 or 1 (promoted by hand while it waited) counts its ten
     minutes from the look that first saw it promoted: its earlier wait was as an ordinary row and floor starts made
     then broke no rule (9 Dec 2026 01:24Z: a row promoted after 20 minutes pulled the floor at once);
  B. a class 2 row's wait passes 60 minutes. Not counted: a row already over 60 minutes when this watch first saw it in
     class 2 (lifted there by hand from a lower class with its old wait, or waiting before the floor went on): its wait
     is not the floor's doing. They are listed once;
  C. the engine's flag is gone: a tripped/fallback file at once, or rr/SCHED-V3-ON absent on two looks 20 s or more apart
     (a swap takes it away for a few seconds): the floor must not come back on with it.
Reads rr/slotpick-waiters.tsv (label, class, enqueued, last seen) and the ledger rr/slotpick-recent.txt ("# <epoch> FLOOR <id>").
FLOOR_RR points both this and floor.sh at another folder (tests)."""
import os, subprocess, sys, time

RR = os.environ.get('FLOOR_RR', '/var/tmp/example-lane/rr')
HERE = os.path.dirname(os.path.abspath(__file__))
ASKING, REL_WAIT, C2_WAIT, MARK_BACK = 119, 600, 3600, 600
FLAG_GONE_S = 20          # the engine's flag counts as gone only when absent on looks this many seconds apart


def stamp():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def mode():
    try:
        m = 'observe'
        for line in open(os.path.join(RR, 'SCHED-V3-FLOOR'), errors='replace'):
            f = line.split('#', 1)[0].split()
            if len(f) >= 2 and f[0] == 'mode' and f[1] in ('observe', 'on'):
                m = f[1]
        return m
    except OSError:
        return None


def waiters():
    out = []
    for line in open(os.path.join(RR, 'slotpick-waiters.tsv'), errors='replace'):
        f = line.rstrip('\n').split('\t')
        if len(f) >= 7 and f[1].isdigit() and f[2].isdigit() and f[3].isdigit():
            out.append((f[6].strip(), int(f[1]), int(f[2]), int(f[3])))
    return out


def marks(now):
    out = []
    try:
        for line in open(os.path.join(RR, 'slotpick-recent.txt'), errors='replace'):
            f = line.split()
            if len(f) >= 4 and f[0] == '#' and f[1].isdigit() and f[2] == 'FLOOR' and now - int(f[1]) <= MARK_BACK:
                out.append(int(f[1]))
    except OSError:
        pass
    return out


def name(label):
    return ' '.join(x for x in label.split() if not x.startswith('queue-') and len(x) != 40)[:70]


def flag_gone(since, present, bad, now):
    """Pure. Is the engine's flag GONE? -> (gone, since). A tripped or fallback file (`bad`) is gone at once: a swap never
    makes one. The flag file merely absent is gone only when it has been absent on every look for FLAG_GONE_S: every
    engine swap takes the flag away for a few seconds by design (8 Dec 2026: this watch would have put the floor back
    to observe had its sample fallen inside a swap's three seconds). since: when first seen absent, or None."""
    if bad:
        return True, since
    if present:
        return False, None
    if since is None:
        return False, now
    return now - since >= FLAG_GONE_S, since


def check(now, seen):
    """-> (why to pull or None, a one-line state). `seen`: label -> True when exempt from pull B; its key '' holds when
    the engine's flag was first seen absent."""
    flagbad = [x for x in os.listdir(RR) if x.startswith('SCHED-V3-ON.tripped') or x.startswith('sched-v3-fallback')]
    present = os.path.exists(os.path.join(RR, 'SCHED-V3-ON'))
    gone, since = flag_gone(seen.get(''), present, flagbad, now)
    if since is None:
        seen.pop('', None)
    else:
        seen[''] = since
    if gone:
        return 'C: the engine\'s flag is gone or tripped (%s)' % (', '.join(flagbad) or 'rr/SCHED-V3-ON absent for %d s' % (now - since)), ''
    if not present:
        return None, 'the engine\'s flag is absent (first seen %d s ago): it counts as gone only if still absent at the next look %d s on' % (now - since, FLAG_GONE_S)
    ws = waiters()
    mk = marks(now)
    # each row's class at the last look, and when it was first seen promoted into class 0 or 1 from a lower class
    for lab, c, e, s in ws:
        was = seen.get(('class', lab))
        if was is not None and was[0] >= 2 and c < 2:
            seen[('class', lab)] = (c, now)
            print('%s %s was class %d and is now class %d: its wait for pull A counts from this look' % (stamp(), name(lab), was[0], c), flush=True)
        else:
            seen[('class', lab)] = (c, was[1] if was is not None and c < 2 else None)
    def rel_wait(lab, e):
        p = (seen.get(('class', lab)) or (0, None))[1]
        return now - max(e, p) if p is not None else now - e
    rel = [(rel_wait(lab, e), lab) for lab, c, e, s in ws if c < 2 and rel_wait(lab, e) > REL_WAIT and now - s <= ASKING]
    if rel and mk:
        w, lab = max(rel)
        return 'A: class 0/1 row %s has waited %d min while %d floor start(s) were made in the last 10 minutes' % (name(lab), w // 60, len(mk)), ''
    worst = (0, '')
    for lab, c, e, s in ws:
        if c != 2:
            continue
        if lab not in seen:
            seen[lab] = now - e > C2_WAIT
            if seen[lab]:
                print('%s not counted for pull B: %s was already %d min waiting when first seen in class 2' % (stamp(), name(lab), (now - e) // 60), flush=True)
        if seen[lab] or now - s > ASKING:
            continue
        worst = max(worst, (now - e, lab))
        if now - e > C2_WAIT:
            return 'B: class 2 row %s has waited %d min (over 60)' % (name(lab), (now - e) // 60), ''
    return None, 'floor starts in the last 10 min: %d; class 0/1 rows waiting: %d (over 10 min and asking: %d); class 2 oldest counted wait: %d min (%s); class 2 rows not counted: %d' % (
        len(mk), sum(1 for w in ws if w[1] < 2), len(rel), worst[0] // 60, name(worst[1]) or 'none', sum(1 for k, v in seen.items() if isinstance(k, str) and k and v))


def main():
    a = sys.argv[1:]
    hours = float(a[a.index('--hours') + 1]) if '--hours' in a else 12
    every = float(a[a.index('--every') + 1]) if '--every' in a else 15
    end, seen, last = time.time() + hours * 3600, {}, 0
    print('%s floor watch up: every %ds for %.1f h on %s; pulls back to observe on A (class 0/1 over 10 min with floor starts), B (class 2 over 60 min), C (flag gone)' % (stamp(), every, hours, RR), flush=True)
    while time.time() < end:
        m = mode()
        if m != 'on':
            print('%s the floor file is %s, not on: nothing to watch; the watch ends' % (stamp(), m or 'absent'), flush=True)
            return 0
        now = int(time.time())
        try:
            why, state = check(now, seen)
        except OSError as e:
            why, state = None, 'a file could not be read this round (%s)' % e
        if why:
            r = subprocess.run(['bash', os.path.join(HERE, 'floor.sh'), 'observe', 'floor watch pull ' + why], capture_output=True, text=True)
            print('%s PULLED THE FLOOR BACK TO OBSERVE: %s | floor.sh: %s (exit %d) | file now: %s' % (stamp(), why, (r.stdout + r.stderr).strip()[:200], r.returncode, mode()), flush=True)
            return 3
        if now - last >= 300 or '--once' in a:
            print('%s on; %s' % (stamp(), state), flush=True)
            last = now
        if '--once' in a:
            return 0
        time.sleep(every)
    print('%s the watch\'s hours are up with the floor still on: start it again' % stamp(), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
