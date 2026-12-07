#!/usr/bin/env python3
"""charge-tripwire.py [hours]: the observer's and XO's withdraw figures for rr/PICK-CHARGE-BY-KIND (7 Dec 2026, about 10:57Z).
Waits (armed) until the file exists, then watches while it exists. It removes the file (one rename to
PICK-CHARGE-BY-KIND.withdrawn-<UTC>, one line in rr/CHANGES.md) and exits on any one of:
 (a) a 5-minute load at or over 90 on either host, in the engine's own decision lines or in my load sampler's lines;
 (b) CPU pressure (some, 60 s average) over 10% on a host in EVERY reading of the last five minutes (readings must span them);
 (d) (the observer, 8 Dec 09:41 AEDT) a 1-minute load over the host's 96 cores on two samples in a row, samples 30 s apart
     (the freshest reading in each 30 s, from the engine's decision lines or my load sampler);
 (c) a row of a watched change ended red after the file went in (watched: #85958, #85973, #85982 and any extra regex in
     ~/train-v3/charge-tripwire.watch, one a line, matched against the row's tag): withdrawn first, judged by a person after.
It also exits, changing nothing, when the file has gone without it (the picker's own revert) or the engine's flag has gone.
Writes a heartbeat to ~/train-v3/charge-tripwire.beat every loop. Reads only, except for the one rename and the one log line."""
import collections, json, os, re, sqlite3, sys, time

RR = '/var/tmp/example-lane/rr'
F = os.path.join(RR, 'PICK-CHARGE-BY-KIND')
ST = os.path.expanduser('~/train-v3')
LOG, SAMP, BEAT, WATCH = (os.path.join(ST, x) for x in ('sched-decisions.jsonl', 'load-spikes.log', 'charge-tripwire.beat', 'charge-tripwire.watch'))
PRS = ('15958', '15973', '15982', '16001', '16003', '16005', '16006')   # release 38's members as the XO has named them
LOAD_BAR, PSI_BAR, PSI_SECS = float(os.environ.get('CHARGE_TRIPWIRE_LOAD', '90')), 10.0, 300   # the load bar is settable: 80 for the 8 Dec interim step
stamp = lambda t=None: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
say = lambda *a: print(stamp(), *a, flush=True)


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


def judge_load(vals):
    """Pure. vals: [(source, host, load5)] -> the first at or over the bar, or None."""
    for v in vals:
        if v[2] is not None and v[2] >= LOAD_BAR:
            return v
    return None


L1_BAR, L1_EVERY = float(os.environ.get('CHARGE_TRIPWIRE_LOAD1', '96')), 30
L1_HIGH = float(os.environ.get('CHARGE_TRIPWIRE_LOAD1_HIGH', '110'))   # the observer, 8 Dec 10:13 AEDT: any ONE reading at or over this removes the file


def judge_high(readings):
    """Pure. readings: [(source, host, load1)] -> the first at or over the high bar, or None. Every reading counts
    (the engine's are denser than the sampler's 30-second lines, which missed 47 s at 96 to 97 on 8 Dec)."""
    for r in readings:
        if r[2] is not None and r[2] >= L1_HIGH:
            return r
    return None


def take_l1(samples, last_t, readings, now):
    """Pure. samples: {host: [l1, ...]} (kept to the last two); last_t: {host: when the last sample was taken};
    readings: {host: the freshest 1-minute load read this round}. One sample a host every L1_EVERY seconds."""
    for h, v in readings.items():
        if v is None or now - last_t.get(h, 0) < L1_EVERY:
            continue
        samples[h] = (samples.get(h) or [])[-1:] + [v]
        last_t[h] = now
    return samples, last_t


def judge_l1(samples):
    """Pure. -> (host, [two samples]) when a host's last two samples are both over the bar, else None."""
    for h, a in sorted(samples.items()):
        if len(a) >= 2 and a[-1] > L1_BAR and a[-2] > L1_BAR:
            return h, a[-2:]
    return None


def judge_psi(hist, now):
    """Pure. hist: {host: [(t, cpu60)]} -> (host, lowest, n) when every reading of the last PSI_SECS is over the bar and they span it."""
    for h, a in hist.items():
        w = [(t, v) for t, v in a if t > now - PSI_SECS]
        old = [t for t, v in a if now - PSI_SECS - 30 <= t <= now - PSI_SECS + 15]
        if len(w) >= 20 and old and min(v for t, v in w) > PSI_BAR:
            return h, min(v for t, v in w), len(w)
    return None


def class_one():
    """The release class as the picker reads it (rr/class-release.txt): change numbers and tag prefixes. The observer's
    term for the 8 Dec step: a red on ANY class 1 row while the file is in takes the file out."""
    nums, tags = set(), []
    try:
        for ln in open(os.path.join(RR, 'class-release.txt'), errors='replace'):
            for tok in ln.split('#', 1)[0].split():
                if tok.isdigit():
                    nums.add(tok)
                elif tok.startswith('tag:'):
                    tags.append(tok[4:])
    except OSError:
        pass
    return nums, tags


HELD_TAGS = [x for x in os.environ.get('CHARGE_TRIPWIRE_HOLD_RED_FOR', '').split(',') if x]   # tag prefixes whose red is read by a person first
_held_said = set()


def held(tag):
    """Pure. The XO's term (8 Dec 09:47 AEDT): the class 1 red bar is held for the tag cut38-clippy-prod ONLY; its red is
    read by a person (a lint or set-up failure leaves the file in; a build that could not complete under load pulls it)."""
    return any((tag or '').startswith(p) for p in HELD_TAGS)


def red_rows(t_in):
    pats = [re.compile(r'(^|[^0-9])(%s)([^0-9]|$)' % '|'.join(PRS))]
    try:
        for ln in open(WATCH):
            ln = ln.strip()
            if ln and not ln.startswith('#'):
                pats.append(re.compile(ln))
    except (OSError, re.error):
        pass
    out = []
    try:
        c = sqlite3.connect('file:%s?mode=ro' % os.path.join(ST, 'state.db'), uri=True, timeout=5)
        for tag, pr, host, ended, rc, secs, steps in c.execute(
                "select tag, pr, host, ended_at, rc, secs, steps from rows where ended_at is not null and cast(ended_at as integer) >= ?", (int(t_in),)):
            try:
                bad = any(x[0] != 0 for x in json.loads(steps or '[]'))   # a red STEP counts: a row can end "rc 0" with one
            except ValueError:
                bad = False
            if not bad and rc in (0, '0', None):
                continue
            if held(tag):
                if tag not in _held_said:
                    _held_said.add(tag)
                    say('HELD RED (not acted on; a person reads the failing step): %s on %s ended %s rc %s steps %s' % (tag, host, stamp(int(ended)), rc, (steps or '')[:200]))
                continue
            nums, tags = class_one()
            if str(pr) in PRS or str(pr) in nums or any((tag or '').startswith(t) for t in tags) or any(p.search(tag or '') for p in pats[1:]) or pats[0].search(tag or ''):
                out.append((tag, pr, host, int(ended), rc, secs, (steps or '')[:120]))
        c.close()
    except sqlite3.Error as ex:
        say('state store not read this round: %s' % ex)
    return out


def withdraw(why):
    dst = F + '.withdrawn-' + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    try:
        os.rename(F, dst)
    except OSError as ex:
        say('WITHDRAW wanted (%s) but the file could not be renamed: %s' % (why, ex)); return False
    line = "%s v3 (session -54) PICK-CHARGE-BY-KIND WITHDRAWN by this session's tripwire on the observer's figures of 8 Dec: %s. File is now %s (kept); the flat charge 10 applies again. Put back only on a new minute from the XO." % (stamp(), why, os.path.basename(dst))
    try:
        with open(os.path.join(RR, 'CHANGES.md'), 'a') as fh:
            fh.write(line + '\n')
    except OSError as ex:
        say('CHANGES line not written: %s' % ex)
    say('WITHDRAWN: ' + why); say('file now: ' + dst + '; exists at the live name: %s' % os.path.exists(F))
    return True


def main():
    end = time.time() + float(sys.argv[1] if len(sys.argv) > 1 else 12) * 3600
    fl = open(LOG, errors='replace'); fl.seek(0, 2)
    fs = open(SAMP, errors='replace'); fs.seek(0, 2)
    hist = collections.defaultdict(list); t_in = None; last_red = 0; last_note = 0; seen_red = set()
    l1s, l1t = {}, {}
    say('red bar held for tag prefixes: %s' % (HELD_TAGS or 'none'))
    say('armed: waiting for %s (bars: 5-minute load >= %.0f; 1-minute load > %.0f on two samples in a row, or any one reading >= %.0f; CPU pressure 60 s > %.0f%% for %d s; a red class 1 row, or one of %s)' % (F, LOAD_BAR, L1_BAR, L1_HIGH, PSI_BAR, PSI_SECS, ', '.join('#' + p for p in PRS)))
    while time.time() < end:
        now = time.time()
        try:
            open(BEAT, 'w').write('%d %s\n' % (now, 'watching' if t_in else 'armed'))
        except OSError:
            pass
        vals = []
        fresh1 = {}
        all1 = []
        for l in tail_lines(fl):
            try:
                r = json.loads(l)
            except ValueError:
                continue
            for h, v in (((r.get('place') or {}).get('hosts')) or {}).items():
                if isinstance(v.get('load1'), (int, float)):
                    fresh1[h] = float(v['load1'])
                    all1.append(('engine reading at %s' % stamp(r.get('t')), h, float(v['load1'])))
            for h, v in (r.get('loads') or {}).items():
                vals.append(('engine decision at %s' % stamp(r.get('t')), h, v))
            for h, x in (r.get('psi') or {}).items():
                if x and len(x) > 1 and x[1] is not None:
                    hist[h].append((r.get('t', now), float(x[1])))
        for l in tail_lines(fs):
            m = re.match(r'(\S+) (interim\d) LOAD (\S+) (\S+) ', l)
            if m:
                try:
                    vals.append(('sampler at %s' % m.group(1), m.group(2), float(m.group(4))))
                    fresh1[m.group(2)] = float(m.group(3))
                    all1.append(('sampler at %s' % m.group(1), m.group(2), float(m.group(3))))
                except ValueError:
                    pass
        for h in list(hist):
            hist[h] = [(t, v) for t, v in hist[h] if t > now - PSI_SECS - 60]
        if t_in is None:
            if os.path.exists(F):
                t_in = os.stat(F).st_mtime
                say('WATCHING: the file is in (mtime %s)' % stamp(t_in))
            else:
                time.sleep(1); continue
        if not os.path.exists(F):
            say('EXIT: the file has gone without this tripwire: rr now holds %s' % ' '.join(sorted(x for x in os.listdir(RR) if x.startswith('PICK-CHARGE-BY-KIND') or x.startswith('SCHED-V3-ON') or 'fallback' in x)))
            return 4
        if not os.path.exists(os.path.join(RR, 'SCHED-V3-ON')):
            say('EXIT: the engine flag has gone while the file is in: rr now holds %s' % ' '.join(sorted(x for x in os.listdir(RR) if x.startswith('SCHED-V3-ON') or 'fallback' in x)))
            return 5
        high = judge_high(all1)
        if high:
            return 0 if withdraw('(e) a single 1-minute load reading of %.1f on %s (%s), at or over %.0f' % (high[2], high[1], high[0], L1_HIGH)) else 6
        l1s, l1t = take_l1(l1s, l1t, fresh1, now)
        one = judge_l1(l1s)
        if one:
            return 0 if withdraw('(d) 1-minute load over %.0f on %s on two samples in a row, 30 s apart (%.1f then %.1f)' % (L1_BAR, one[0], one[1][0], one[1][1])) else 6
        hit = judge_load(vals)
        if hit:
            return 0 if withdraw('(a) 5-minute load %.2f on %s (%s), at or over %.0f' % (hit[2], hit[1], hit[0], LOAD_BAR)) else 6
        p = judge_psi(hist, now)
        if p:
            return 0 if withdraw('(b) CPU pressure (60 s) over %.0f%% on %s for five minutes running (lowest %.1f%% in %d readings)' % (PSI_BAR, p[0], p[1], p[2])) else 6
        if now - last_red >= 30:
            last_red = now
            for row in red_rows(t_in):
                if row[0] in seen_red:
                    continue
                seen_red.add(row[0])
                return 0 if withdraw('(c) a watched row ended red while the file was in: %s (#%s, %s, ended %s, rc %s, %s s, steps %s): withdrawn first, to be judged timed or not' % (row[0], row[1], row[2], stamp(row[3]), row[4], row[5], row[6])) else 6
        if now - last_note >= 600:
            last_note = now
            l5 = {}
            for src, h, v in vals:
                l5[h] = v
            say('watching: latest 5-minute loads %s; last 1-minute samples %s; CPU pressure 60 s latest %s' % (l5 or 'no new reading this round', l1s, {h: a[-1][1] for h, a in hist.items() if a}))
        time.sleep(2)
    say('ended after its hours; the file is %s' % ('still in' if os.path.exists(F) else 'not in'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
