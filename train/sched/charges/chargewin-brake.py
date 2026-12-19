#!/usr/bin/env python3
"""chargewin-brake.py: the brake on rr/PICK-CHARGE-WINDOW, the charge-window trial (the observer's YES, 20 Dec 2026 10:10 AEDT;
the optimiser's spec: SLOTPICK_CHARGE_S 300 -> 150).

While rr/PICK-CHARGE-WINDOW exists it reads the load sampler (~/train-v3/load-spikes.log, one line per host every 30 s) and
takes the file out (one rename to PICK-CHARGE-WINDOW.reverted-<UTC>, one rr/CHANGES line) on the first of:
  (a) worker_b's 1-minute load over 72 on two samples in a row;
  (b) worker_b's 1-minute load over 96 on one sample;
  (c) no worker_b sample for SILENT_S (180 s) while the file is in: a blind brake fails closed.
Only samples taken after the file went in (its mtime) count. Without the file the picker charges each start for 300 s, as
before the trial. It never writes anything else. It runs as a unit (train-chargewin-brake.service, Restart=always), so it
does not depend on a session being awake. Heartbeat: ~/train-v3/chargewin-brake.beat.
CHARGEWIN_RR / CHARGEWIN_STATE point it elsewhere (tests); --once does one pass and exits (tests)."""
import calendar, os, re, sys, time

RR = os.environ.get('CHARGEWIN_RR', '/var/tmp/example-lane/rr')
ST = os.environ.get('CHARGEWIN_STATE', os.path.expanduser('~/train-v3'))
F = os.path.join(RR, 'PICK-CHARGE-WINDOW')
SAMP, BEAT, CHANGES = os.path.join(ST, 'load-spikes.log'), os.path.join(ST, 'chargewin-brake.beat'), os.path.join(RR, 'CHANGES')
HOST, BAR2, BAR1, SILENT_S, EVERY = 'worker_b', 72.0, 96.0, 180, 10
LINE = re.compile(r'^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (\S+) LOAD ([\d.]+) ')
stamp = lambda t=None: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))


def samples(since):
    """worker_b's (t, load1) readings after `since`, oldest first, from the sampler's last 200 KB."""
    out = []
    try:
        with open(SAMP, 'rb') as fh:
            fh.seek(0, 2); fh.seek(max(0, fh.tell() - 200 * 1024))
            for raw in fh.read().decode('utf-8', 'replace').splitlines():
                m = LINE.match(raw)
                if m and m.group(2) == HOST:
                    t = calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%SZ"))
                    if t > since:
                        out.append((t, float(m.group(3))))
    except OSError:
        pass
    return out


def verdict(readings, since, now):
    """Pure: None, or the reason to take the file out."""
    prev = None
    for t, l1 in readings:
        if l1 > BAR1:
            return f'{HOST} 1-minute load {l1:.1f} over {BAR1:.0f} at {stamp(t)}'
        if l1 > BAR2 and prev is not None and prev > BAR2:
            return f'{HOST} 1-minute load over {BAR2:.0f} on two samples in a row ({prev:.1f}, {l1:.1f}; the second at {stamp(t)})'
        prev = l1
    last = readings[-1][0] if readings else since
    if now - last > SILENT_S:
        return f'no {HOST} sampler reading for {int(now - last)} s while the trial is in (a blind brake fails closed)'
    return None


def one_pass(now=None):
    now = time.time() if now is None else now
    try:
        since = os.stat(F).st_mtime
    except FileNotFoundError:
        return 'idle'
    why = verdict(samples(since), since, now)
    if not why:
        return 'watching'
    dst = f'{F}.reverted-{stamp(now).replace("-", "").replace(":", "")}'
    try:
        os.rename(F, dst)
    except OSError as e:
        print(stamp(now), f'BRAKE WANTED THE FILE OUT AND COULD NOT RENAME IT ({e}): a person takes it out', flush=True)
        return 'stuck'
    line = (f'{stamp(now)} OPTIMISER BRAKE (train-chargewin-brake): rr/PICK-CHARGE-WINDOW taken out -> {os.path.basename(dst)}: '
            f'{why}. The picker charges each start for 300 s again. Undo (only on the observer\'s word): rename it back.')
    with open(CHANGES, 'a') as fh:
        fh.write(line + '\n')
    print(line, flush=True)
    return 'reverted'


if __name__ == '__main__':
    if '--once' in sys.argv:
        print(one_pass()); sys.exit(0)
    print(stamp(), f'chargewin-brake up: file {F}, sampler {SAMP}, bars {BAR2:.0f} twice / {BAR1:.0f} once / silent {SILENT_S} s', flush=True)
    while True:
        st = one_pass()
        try:
            with open(BEAT, 'w') as fh:
                fh.write(f'{stamp()} {st}\n')
        except OSError:
            pass
        time.sleep(EVERY)
