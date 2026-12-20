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


# ---- the second watch: rr/SLOTPICK-MAX-QUEUED, the placement depth cap trial (the observer's YES, 20 Dec 2026 12:28 AEDT).
# While it exists: take it out when worker_b's starts in the trailing 30 minutes stay under MAXQ_MIN_STARTS on every pass
# for 30 minutes running (counted only once the file has been in 30 minutes), or when lane 6's launchers write a new
# NOT-LAUNCHED ... why=error line to rr/placements.log after the file went in (a picker fault). Without the file, slotpick
# binds rows to busy slots as before.
MQ = os.path.join(RR, 'SLOTPICK-MAX-QUEUED')
PLACEMENTS = os.path.join(RR, 'placements.log')
DB = os.path.join(ST, 'state.db')
# The bar is set when the file goes in: 85% of worker_b's starts in the 30 minutes before the file's mtime (the observer,
# 12:52 AEDT 20 Dec: a bar taken from an earlier half hour would pull a working cap out for a dip the cap did not cause).
# MAXQ_MIN_STARTS, when set, overrides it; with the store unread the bar falls back to 22.
MAXQ_MIN_STARTS = os.environ.get('MAXQ_MIN_STARTS')
MAXQ_SHARE, MAXQ_FALLBACK = 0.85, 22
MAXQ_WINDOW_S = 1800
_below_since = {'t': None}


def starts_30(now):
    import sqlite3
    c = sqlite3.connect('file:%s?mode=ro' % DB, uri=True, timeout=5)
    try:
        return c.execute("SELECT count(*) FROM rows WHERE host='worker_b' AND started_at >= ? AND started_at <= ?",
                         (now - MAXQ_WINDOW_S, now)).fetchone()[0]
    finally:
        c.close()


def picker_errors(since):
    out = []
    try:
        with open(PLACEMENTS, 'rb') as fh:
            fh.seek(0, 2); fh.seek(max(0, fh.tell() - 512 * 1024))
            for raw in fh.read().decode('utf-8', 'replace').splitlines():
                if ' NOT-LAUNCHED ' in raw and ' why=error ' in raw:
                    try:
                        t = calendar.timegm(time.strptime(raw[:20], '%Y-%m-%dT%H:%M:%SZ'))
                    except ValueError:
                        continue
                    if t > since:
                        out.append(raw[:200])
    except OSError:
        pass
    return out


def maxq_bar(since):
    """The starts bar for a file that went in at `since`: MAXQ_MIN_STARTS if set, else 85% of the 30 min before it."""
    if MAXQ_MIN_STARTS:
        return int(MAXQ_MIN_STARTS)
    try:
        return int(MAXQ_SHARE * starts_30(since))
    except Exception:   # noqa: BLE001
        return MAXQ_FALLBACK


MAXQ_STALL_S, MAXQ_STALL_WAITERS = 600, 5   # the fast bar: head-of-line blocking (L6's named risk, 20 Dec 2026)


def maxq_verdict(since, now, n, errs, below_since, bar=MAXQ_FALLBACK, n10=None, waiters=None, idle=None):
    """Pure: (reason or None, new below_since). n10: starts in the last MAXQ_STALL_S; waiters: launches at the picker."""
    if errs:
        return f'a launcher error after the cap went in: {errs[0]}', below_since
    # The ordered picker lets only its head pick: if the head's slots are all at the cap it WAITs and so does everyone behind
    # it. No start at all for 10 minutes with launches waiting is that stall; it is out at once, not after the 30-minute bar.
    # Only with a slot free (no running row on it): with every slot running a long row, no start is the machine being full,
    # not the cap (20 Dec 02:30:33Z: the first fast bar tripped on a 10-minute lull with 19 of 19 slots running).
    if now - since >= MAXQ_STALL_S and n10 == 0 and (waiters or 0) >= MAXQ_STALL_WAITERS and (idle or 0) >= 1:
        return f'no {HOST} start for {MAXQ_STALL_S // 60} min with {waiters} launches waiting and {idle} slot(s) free (head-of-line blocking)', below_since
    if now - since < MAXQ_WINDOW_S or n is None:
        return None, None
    if n >= bar:
        return None, None
    below_since = below_since or now
    if now - below_since >= MAXQ_WINDOW_S:
        return f'{HOST} started under {bar} rows per 30 min for 30 min running (now {n}; the bar is 85% of the 30 min before the cap)', below_since
    return None, below_since


def waiting_now():
    try:
        return sum(1 for l in open(os.path.join(RR, 'slotpick-waiters.tsv'), errors='replace') if l.strip())
    except OSError:
        return None


def starts_since(t0, t1):
    import sqlite3
    c = sqlite3.connect('file:%s?mode=ro' % DB, uri=True, timeout=5)
    try:
        return c.execute("SELECT count(*) FROM rows WHERE host='worker_b' AND started_at >= ? AND started_at <= ?", (t0, t1)).fetchone()[0]
    finally:
        c.close()


def idle_slots(now):
    """worker_b slots used in the last 6 h that have no running row now (the kept set, read from the store)."""
    import sqlite3
    c = sqlite3.connect('file:%s?mode=ro' % DB, uri=True, timeout=5)
    try:
        kept = {r[0] for r in c.execute("SELECT DISTINCT slot FROM rows WHERE host='worker_b' AND started_at > ?", (now - 6 * 3600,))}
        busy = {r[0] for r in c.execute("SELECT DISTINCT slot FROM rows WHERE host='worker_b' AND state='running'")}
        return len(kept - busy)
    finally:
        c.close()


def maxq_pass(now=None, n=None, n10=None, waiters=None, idle=None):
    now = time.time() if now is None else now
    try:
        since = os.stat(MQ).st_mtime
    except FileNotFoundError:
        _below_since['t'] = None
        return 'idle'
    if n is None:
        try:
            n = starts_30(now)
        except Exception:   # noqa: BLE001  an unread store holds nothing: the error bar still works
            n = None
    if _below_since.get('since') != since:   # a new file: its bar, from the half hour before it went in, once
        _below_since.update(since=since, bar=maxq_bar(since), t=None)
        print(stamp(now), f'SLOTPICK-MAX-QUEUED in since {stamp(since)}: starts bar {_below_since["bar"]} per 30 min', flush=True)
    if n10 is None:
        try:
            n10 = starts_since(now - MAXQ_STALL_S, now)
        except Exception:   # noqa: BLE001
            n10 = None
    if waiters is None:
        waiters = waiting_now()
    if idle is None:
        try:
            idle = idle_slots(now)
        except Exception:   # noqa: BLE001
            idle = None
    why, _below_since['t'] = maxq_verdict(since, now, n, picker_errors(since), _below_since['t'], _below_since['bar'], n10, waiters, idle)
    if not why:
        return 'watching'
    dst = f'{MQ}.reverted-{stamp(now).replace("-", "").replace(":", "")}'
    try:
        os.rename(MQ, dst)
    except OSError as e:
        print(stamp(now), f'BRAKE WANTED SLOTPICK-MAX-QUEUED OUT AND COULD NOT RENAME IT ({e}): a person takes it out', flush=True)
        return 'stuck'
    line = (f'{stamp(now)} OPTIMISER BRAKE (train-chargewin-brake): rr/SLOTPICK-MAX-QUEUED taken out -> {os.path.basename(dst)}: '
            f'{why}. slotpick binds rows to busy slots as before. Undo (only on the observer\'s word): rename it back.')
    with open(CHANGES, 'a') as fh:
        fh.write(line + '\n')
    print(line, flush=True)
    return 'reverted'


if __name__ == '__main__':
    if '--once' in sys.argv:
        print(one_pass(), maxq_pass()); sys.exit(0)
    print(stamp(), f'chargewin-brake up: file {F}, sampler {SAMP}, bars {BAR2:.0f} twice / {BAR1:.0f} once / silent {SILENT_S} s; and {MQ}: under 85% of the half hour before it went in, for 30 min, or a launcher error', flush=True)
    while True:
        st = f'chargewin={one_pass()} maxq={maxq_pass()}'
        try:
            with open(BEAT, 'w') as fh:
                fh.write(f'{stamp()} {st}\n')
        except OSError:
            pass
        time.sleep(EVERY)
