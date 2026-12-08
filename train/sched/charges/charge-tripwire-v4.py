#!/usr/bin/env python3
"""charge-tripwire-v4.py [hours]: the watch on rr/PICK-CHARGE-BY-KIND with the bar on RUNS of readings (the observer,
8 Dec 2026 13:31 AEDT; its single-reading bar of 110 is withdrawn: one sample was the wrong instrument).
Waits (armed) until the file exists, then watches while it exists. It takes the file out (one rename to
PICK-CHARGE-BY-KIND.withdrawn-<UTC>, one line in rr/CHANGES.md) and exits on any one of:
 (a) the 1-minute load over 96 on one host for 5 minutes running (the longest run of the 11-hour night with the flat
     charge was 4 minutes; with the file in on 7 Dec it was 118 seconds);
 (b) a host over 96 in more than 12 of the last 240 host-minutes (5%; the flat-charge night had 2.1%), counting only
     minutes since the file went in; a host-minute is over when its highest reading is;
 (c) the 5-minute load at or over 85 on one host for 3 minutes running (the hold is 90);
 (d) CPU pressure (some, 60 s average) over 10% on a host in every reading of the last five minutes.
Short of removal, once: after two runs over 96 of 30 seconds or more inside an hour, the file's light lines go from 4
points to 6 (one rewrite by rename, one CHANGES line) and the watch goes on.
A run ends at a reading at or under its bar. A host with no reading for 90 seconds has its open runs dropped and said so:
silence proves nothing either way. Readings: the engine's decision lines (5-minute load and pressure on every line; the
1-minute load when rr/SCHED-V3-PLACE is present) and the load sampler's lines every 30 s (1- and 5-minute loads).
Every ended run over 96 goes to ~/train-v3/charge-runs.jsonl with its length, peak and the sampler's last line for the host.
Red rows are reported, not acted on. It exits, changing nothing, when the file has gone without it, or when the engine's
flag has gone: a tripped or fallback file at once, the flag file absent only after FLAG_GONE_S (20 s) of looks, since
every engine swap takes the flag away for a few seconds. Heartbeat: ~/train-v3/charge-tripwire.beat. CHARGE_TRIPWIRE_RR / CHARGE_TRIPWIRE_STATE point it elsewhere (tests)."""
import collections, json, os, re, sys, time

RR = os.environ.get('CHARGE_TRIPWIRE_RR', '/var/tmp/example-lane/rr')
ST = os.environ.get('CHARGE_TRIPWIRE_STATE', os.path.expanduser('~/train-v3'))
F = os.path.join(RR, 'PICK-CHARGE-BY-KIND')
LOG, SAMP, BEAT, RUNS = (os.path.join(ST, x) for x in ('sched-decisions.jsonl', 'load-spikes.log', 'charge-tripwire.beat', 'charge-runs.jsonl'))
L1_BAR, L1_RUN_S = 96.0, 300          # (a)
MIN_OVER, MIN_WINDOW = 12, 120        # (b): more than 12 host-minutes over, in the last 120 minutes of both hosts
L5_BAR, L5_RUN_S = 85.0, 180          # (c)
PSI_BAR, PSI_SECS = 10.0, 300         # (d)
SOFT_RUN_S, SOFT_RUNS, SOFT_WINDOW = 30, 2, 3600
SILENT_S = 90
FLAG_GONE_S = 20          # the engine's flag counts as gone only when absent on looks this many seconds apart
stamp = lambda t=None: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
say = lambda *a: print(stamp(), *a, flush=True)


class Run:
    """One host's run of readings over a bar. feed(t, v) -> an ended run (start, end, peak) or None."""

    def __init__(self, bar, at_or_over=False):
        self.bar, self.incl, self.start, self.last, self.peak = bar, at_or_over, None, None, None

    def over(self, v):
        return v >= self.bar if self.incl else v > self.bar

    def feed(self, t, v):
        if self.over(v):
            if self.start is None:
                self.start, self.peak = t, v
            self.last, self.peak = t, max(self.peak, v)
            return None
        return self.close()

    def close(self):
        if self.start is None:
            return None
        done = (self.start, self.last, self.peak)
        self.start = self.last = self.peak = None
        return done

    def length(self):
        return 0 if self.start is None else self.last - self.start


def minutes_over(over_minutes, now, t_in):
    """Pure. over_minutes: {(host, minute)} whose highest 1-minute reading was over the bar -> how many fall in the last
    MIN_WINDOW minutes and after the file went in."""
    lo = max(int(now // 60) - MIN_WINDOW, int(t_in // 60))
    return sum(1 for h, m in over_minutes if m >= lo)


def soft_due(ended, now):
    """Pure. ended: [(host, start, end, peak)] runs over 96 -> True when SOFT_RUNS of them lasted SOFT_RUN_S or more and
    ended inside the last SOFT_WINDOW seconds."""
    return sum(1 for h, a, b, p in ended if b - a >= SOFT_RUN_S and b > now - SOFT_WINDOW) >= SOFT_RUNS


def judge_psi(hist, now):
    """Pure. hist: {host: [(t, cpu60)]} -> (host, lowest, n) when every reading of the last PSI_SECS is over the bar and they span it."""
    for h, a in sorted(hist.items()):
        w = [(t, v) for t, v in a if t > now - PSI_SECS]
        old = [t for t, v in a if now - PSI_SECS - 30 <= t <= now - PSI_SECS + 15]
        if len(w) >= 20 and old and min(v for t, v in w) > PSI_BAR:
            return h, min(v for t, v in w), len(w)
    return None


def lighten(text):
    """Pure. The charge file's text with every charge line of 4 points made 6 -> (new text, lines changed)."""
    out, n = [], 0
    for line in text.split('\n'):
        m = re.match(r'^4(\s+\S.*)$', line)
        if m:
            out.append('6' + m.group(1)); n += 1
        else:
            out.append(line)
    return '\n'.join(out), n


def flag_gone(since, present, bad, now):
    """Pure. Is the engine's flag GONE? -> (gone, since). A tripped or fallback file (`bad`) is gone at once: a swap never
    makes one. The flag file merely absent is gone only when it has been absent on every look for FLAG_GONE_S: every
    engine swap takes the flag away for a few seconds by design (8 Dec 2026: a three-second flag-off ended this watch
    and left the charge file in with nothing watching it for 23 s). since: when it was first seen absent, or None."""
    if bad:
        return True, since
    if present:
        return False, None
    if since is None:
        return False, now
    return now - since >= FLAG_GONE_S, since


def tail_lines(fh):
    out = []
    while True:
        pos = fh.tell(); l = fh.readline()
        if not l:
            break
        if not l.endswith('\n'):
            fh.seek(pos); break
        out.append(l)
    return out


def changes(line):
    try:
        with open(os.path.join(RR, 'CHANGES.md'), 'a') as fh:
            fh.write('%s v3 (session -54) %s\n' % (stamp(), line))
    except OSError as ex:
        say('CHANGES line not written: %s' % ex)


def withdraw(why):
    dst = F + '.withdrawn-' + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    try:
        os.rename(F, dst)
    except OSError as ex:
        say('WITHDRAW wanted (%s) but the file could not be renamed: %s' % (why, ex)); return False
    changes("PICK-CHARGE-BY-KIND WITHDRAWN by this session's watch on the observer's run-based bar of 8 Dec: %s. File is now %s (kept); the flat charge 10 applies again. Put back only on a new minute from the XO." % (why, os.path.basename(dst)))
    say('WITHDRAWN: ' + why); say('file now: %s; exists at the live name: %s' % (dst, os.path.exists(F)))
    return True


def soften(why):
    try:
        new, n = lighten(open(F, errors='replace').read())
        if not n:
            say('LIGHT LINE: wanted 4 to 6 (%s) but the file has no line at 4' % why); return False
        tmp = F + '.new.%d' % os.getpid()
        with open(tmp, 'w') as fh:
            fh.write(new)
        os.chmod(tmp, 0o664); os.rename(tmp, F)
    except OSError as ex:
        say('LIGHT LINE: wanted 4 to 6 (%s) but the file could not be rewritten: %s' % (why, ex)); return False
    changes("PICK-CHARGE-BY-KIND light lines 4 -> 6 (%d line(s)) by this session's watch, the observer's pre-agreed step short of removal: %s" % (n, why))
    say('LIGHT LINE 4 -> 6 on %d line(s): %s' % (n, why))
    return True


def main():
    end = time.time() + float(sys.argv[1] if len(sys.argv) > 1 else 12) * 3600
    fl = open(LOG, errors='replace'); fl.seek(0, 2)
    fs = open(SAMP, errors='replace'); fs.seek(0, 2)
    r1 = collections.defaultdict(lambda: Run(L1_BAR)); r5 = collections.defaultdict(lambda: Run(L5_BAR, True))
    psi = collections.defaultdict(list); seen = {}; lastsamp = {}; over_min = set(); ended = []; softened = False
    t_in = None; last_note = 0; flag_since = None
    say('armed: waiting for %s. Bars: 1-minute load over %.0f for %d s running; over %.0f in more than %d of the last %d host-minutes; 5-minute load at or over %.0f for %d s running; CPU pressure over %.0f%% for %d s. Short of removal: %d runs over %.0f of %d s or more inside an hour moves the light line 4 to 6.'
        % (F, L1_BAR, L1_RUN_S, L1_BAR, MIN_OVER, 2 * MIN_WINDOW, L5_BAR, L5_RUN_S, PSI_BAR, PSI_SECS, SOFT_RUNS, L1_BAR, SOFT_RUN_S))
    while time.time() < end:
        now = time.time()
        try:
            open(BEAT, 'w').write('%d %s\n' % (now, 'watching' if t_in else 'armed'))
        except OSError:
            pass
        one, five = [], []                       # (t, host, value), in the order read
        for l in tail_lines(fl):
            try:
                r = json.loads(l)
            except ValueError:
                continue
            t = r.get('t') or now
            for h, v in (((r.get('place') or {}).get('hosts')) or {}).items():
                if isinstance(v, dict) and isinstance(v.get('load1'), (int, float)):
                    one.append((t, h, float(v['load1'])))
            for h, v in (r.get('loads') or {}).items():
                if isinstance(v, (int, float)):
                    five.append((t, h, float(v)))
            for h, x in (r.get('psi') or {}).items():
                if x and len(x) > 1 and x[1] is not None:
                    psi[h].append((t, float(x[1])))
        for l in tail_lines(fs):
            m = re.match(r'(\S+) (interim\d) LOAD (\S+) (\S+) ', l)
            if m:
                try:
                    one.append((now, m.group(2), float(m.group(3)))); five.append((now, m.group(2), float(m.group(4))))
                    lastsamp[m.group(2)] = l.strip()[:300]
                except ValueError:
                    pass
        for h in list(psi):
            psi[h] = [(t, v) for t, v in psi[h] if t > now - PSI_SECS - 60]
        if t_in is None:
            if os.path.exists(F):
                t_in = os.stat(F).st_mtime
                say('WATCHING: the file is in (mtime %s)' % stamp(t_in))
            else:
                time.sleep(1); continue
        if not os.path.exists(F):
            say('EXIT: the file has gone without this watch: rr now holds %s' % ' '.join(sorted(x for x in os.listdir(RR) if x.startswith('PICK-CHARGE-BY-KIND') or x.startswith('SCHED-V3-ON') or 'fallback' in x)))
            return 4
        bad = [x for x in os.listdir(RR) if x.startswith('SCHED-V3-ON.tripped') or x.startswith('sched-v3-fallback')]
        was = flag_since
        gone, flag_since = flag_gone(flag_since, os.path.exists(os.path.join(RR, 'SCHED-V3-ON')), bad, now)
        if gone:
            say('EXIT: the engine flag has gone while the file is in (%s)' % (', '.join(bad) if bad else 'rr/SCHED-V3-ON absent for %d s' % (now - flag_since)))
            return 5
        if flag_since is not None and was is None:
            say('the engine flag is absent: watching on; it counts as gone only if still absent in %d s (a swap takes it away for a few seconds)' % FLAG_GONE_S)
        if flag_since is None and was is not None:
            say('the engine flag is back after %d s: nothing done' % (now - was))
        for t, h, v in one:
            seen[h] = now
            if v > L1_BAR:
                over_min.add((h, int(t // 60)))
            done = r1[h].feed(t, v)
            if done:
                ended.append((h,) + done)
                rec = {'host': h, 'start': stamp(done[0]), 'end': stamp(done[1]), 'seconds': int(done[1] - done[0]), 'peak': done[2], 'sampler': lastsamp.get(h)}
                say('RUN over %.0f ended on %s: %d s, peak %.1f (%s to %s)' % (L1_BAR, h, rec['seconds'], done[2], rec['start'], rec['end']))
                try:
                    with open(RUNS, 'a') as fh:
                        fh.write(json.dumps(rec) + '\n')
                except OSError:
                    pass
            if r1[h].length() >= L1_RUN_S:
                return 0 if withdraw('(a) the 1-minute load on %s over %.0f for %d s running (from %s, peak %.1f)' % (h, L1_BAR, r1[h].length(), stamp(r1[h].start), r1[h].peak)) else 6
        for t, h, v in five:
            seen[h] = now
            r5[h].feed(t, v)
            if r5[h].length() >= L5_RUN_S:
                return 0 if withdraw('(c) the 5-minute load on %s at or over %.0f for %d s running (from %s, peak %.1f)' % (h, L5_BAR, r5[h].length(), stamp(r5[h].start), r5[h].peak)) else 6
        for h, t in list(seen.items()):
            if now - t > SILENT_S and (r1[h].start is not None or r5[h].start is not None):
                say('NO READING from %s for %d s: its open run(s) are dropped unjudged (1-minute run %d s, 5-minute run %d s)' % (h, now - t, r1[h].length(), r5[h].length()))
                r1[h].close(); r5[h].close()
        over_min = {(h, m) for h, m in over_min if m >= int(now // 60) - MIN_WINDOW - 1}
        n = minutes_over(over_min, now, t_in)
        if n > MIN_OVER:
            return 0 if withdraw('(b) a host over %.0f in %d of the last %d host-minutes (bar: more than %d)' % (L1_BAR, n, 2 * MIN_WINDOW, MIN_OVER)) else 6
        p = judge_psi(psi, now)
        if p:
            return 0 if withdraw('(d) CPU pressure (60 s) over %.0f%% on %s for five minutes running (lowest %.1f%% in %d readings)' % (PSI_BAR, p[0], p[1], p[2])) else 6
        if not softened and soft_due(ended, now):
            softened = soften('%d runs over %.0f of %d s or more inside an hour: %s' % (SOFT_RUNS, L1_BAR, SOFT_RUN_S, '; '.join('%s %d s peak %.1f' % (h, b - a, pk) for h, a, b, pk in ended if b - a >= SOFT_RUN_S and b > now - SOFT_WINDOW))) or softened
        ended = [e for e in ended if e[2] > now - SOFT_WINDOW - 60]
        if now - last_note >= 600:
            last_note = now
            say('watching: host-minutes over %.0f since the file went in (last %d min): %d; open runs: %s; CPU pressure 60 s latest %s'
                % (L1_BAR, MIN_WINDOW, n, {h: '%d s' % r1[h].length() for h in r1 if r1[h].start is not None} or 'none', {h: a[-1][1] for h, a in psi.items() if a}))
        time.sleep(2)
    say('ended after its hours; the file is %s' % ('still in: START THE WATCH AGAIN' if os.path.exists(F) else 'not in'))
    return 7 if os.path.exists(F) else 0


if __name__ == '__main__':
    sys.exit(main())
