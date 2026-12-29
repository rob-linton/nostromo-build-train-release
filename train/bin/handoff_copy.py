#!/usr/bin/env python3
"""handoff_copy.py [--dry]: bring new files from /var/tmp/xo-handoff on the two remote lane machines into the same folder here (the XO, 25 Dec 2026:
three times that night a lane or lane 6 waited for a file that lay finished on another machine). train-handoff-copy.timer, every 3 minutes.

It only adds. A name that exists here is never touched, on either side; when the other machine holds different bytes under it, that is logged once as
CHANGED-THERE. When that is a bundle and theirs is newer, theirs comes too, as <name>.NEWER-<machine>-<hhmm>.bundle: otherwise lane 6 would open
the old one (25 Dec: three such). A file it brought once and that was then taken away or renamed here is not brought again, nor is one that is marked here
(x.SUPERSEDED, x.HELD, ...). Regular files only (no links), changed in the last 24 hours and at least 1 minute ago, so a file still being written waits a pass. Up to 200 MB each.
rsync writes under a hidden name and renames, so nobody reads half a file. One line per file in the log: time (UTC), AEDT, COPIED or SENT, machine, bytes, name.
THE OTHER WAY (the XO, 25 Dec 23:31 AEDT: lane 11 had waited for two files that lay here and on the other machine): after that, new files here go to both
remote machines, so a file from one reaches the other through here. Also add only, and narrower: changed in the last 3 hours, up to 5 MB, no pictures, logs, archives or packages, never back to
the machine it came from, never one that is marked there, and never a file whose text looks like a key or a token (logged as KEPT-SECRET, name only). Of the lanes' job lists (LANE-LISTS*) none goes, but for the one below.
THE LANES' JOB LIST, LANE-LISTS-25DEC.md, goes out again whenever it is newer here (the operator, 26 Dec 2026 18:56 AEDT, /blockers: "Yes, copy it"): that one name, one way only, the old copy kept as below.
A LANE'S OWN NOTES ARE KEPT CURRENT (the XO, 26 Dec 2026 08:28 AEDT: 304 were newer on the lane machines and read old here): a text file (md, txt, sh, py, tsv) whose
path begins with a lane of that machine comes again when it is newer there, and one that begins with l1 to l9 goes out again when it is newer here. The newer one wins, whoever
wrote it; the old copy is kept on the machine it lay on, in /var/tmp/xo-handoff-old-copies-<AEDT date>/<name>.<hhmm of the pass>. Logged as UPDATED or SENT-UPDATE. All that is left out above stays left out.
WHAT DOES NOT ARRIVE IS LISTED (the XO, 26 Dec 2026 14:50 AEDT: a question kit lay changed on 192.0.2.138 for ten hours under its old name): /var/tmp/xo-handoff/COPY-DIFFERS.txt,
written whole every pass, names every file that is newer on a lane machine with other bytes than here and was changed there in the last 24 hours. A list only: nothing is overwritten for it.
Off: touch ~/train-v3/HANDOFF-COPY-OFF. Log: ~/train-v3/handoff-copy.log."""
import fcntl, hashlib, json, os, re, stat, subprocess, sys, time
HOME = os.path.expanduser('~')
DEST = os.environ.get('HANDOFF_DEST', '/var/tmp/xo-handoff')
STATE = os.environ.get('HANDOFF_STATE', HOME + '/train-v3')
SRC = dict(x.split('=', 1) for x in os.environ['HANDOFF_SRC'].split(',')) if 'HANDOFF_SRC' in os.environ else {'192.0.2.43': '', '192.0.2.138': ''}   # name=folder: tests only
SSH = ['ssh', '-i', HOME + '/.review-disabled/identity-unavailable', '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10']
FIND = "cd %s && find . -type f -mmin -1440 -mmin +%s -size -200M -printf '%%s\\t%%T@\\t%%P\\0' && printf 'LIST-END\\0'"
AGE = os.environ.get('HANDOFF_AGE', '1')


MARK = re.compile(r'\.(SUPERSEDED|HELD|HOLD|WITHDRAWN|DEAD|REPLACED|DO-NOT-LAND)', re.I)


def gone(name):
    """Taken out here on purpose: the name with a mark behind it."""
    d, b = os.path.split(os.path.join(DEST, name)); b = b.removesuffix('.bundle')
    try: return any(x.startswith(b) and MARK.match(x[len(b):].removeprefix('.bundle')) for x in names(d))
    except OSError: return False


_N = {}
def names(d):
    if d not in _N: _N[d] = os.listdir(d)
    return _N[d]


def plan(listing, have):
    """listing: [(size, mtime, name)]. have(name): (size, mtime) here, or None. Returns the names to bring and the ones that differ."""
    new, differ = [], []
    for size, mt, name in listing:
        if name.startswith('/') or '..' in name.split('/') or '\n' in name: continue
        h = have(name)
        if h is None: new.append((size, name))
        elif h[0] != size: differ.append((size, mt, name))
    return new, differ


def have(name):
    p = os.path.join(DEST, name)
    try: s = os.lstat(p)
    except FileNotFoundError: return None
    except NotADirectoryError: return (-1, 0)
    return (s.st_size, s.st_mtime)


ALL = "cd %s && find . -printf '%%s\\t%%T@\\t%%P\\0' && printf 'LIST-END\\0'"   # every name there, of any age
NOT_OUT = re.compile(r'\.(png|jpe?g|gif|webp|mp4|webm|log|out|zip|tgz|gz|xz|zst|tar|deb|iso|qcow2|img|pdf|pptx|docx|xlsx)$|(^|/)\.', re.I)
WAITS = re.compile(r'(^|/)LANE-LISTS', re.I)   # the lanes' job lists, any edition: a guard refused this copy on 26 Dec 2026 02:25 AEDT. The operator cleared ONE file, 18:56 AEDT:
JOBS = 'LANE-LISTS-25DEC.md'   # the list that counts; the next-job timer sends every lane to this name. A list under another name needs a line here
SECRET = re.compile(rb'BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{30}|github_pat_|(AKIA|ASIA)[0-9A-Z]{16}|sk-ant-|xox[bp]-|aws_secret_access_key\s*[=:]\s*\S{20}', re.I)


LANES = {'192.0.2.43': (10, 13, 16, 19), '192.0.2.138': (11, 12, 14, 15, 17, 18, 20, 21)}   # the lanes that work there; every other machine: none
if 'HANDOFF_LANES' in os.environ: LANES = {k: tuple(map(int, v.split('+'))) for k, v in (x.split('=') for x in os.environ['HANDOFF_LANES'].split(','))}   # tests only
NOTE = re.compile(r'^l(\d{1,2})(?!\d).*\.(md|txt|sh|py|tsv)$', re.I | re.S)


def note_of(name, lanes):
    """A lane's own text, by the first word of its path; never one that says it is held, replaced or the job list."""
    m = NOTE.match(name); return bool(m and int(m[1]) in lanes and not MARK.search(name) and not WAITS.search(name) and '.NEWER-' not in name and '\n' not in name)


def newer(listing, other, lanes):
    """listing: [(size, mtime, name)] on the side that gives; other(name): (size, mtime) on the side that takes, or None."""
    return [(z, m, n) for z, m, n in listing if note_of(n, lanes) and z <= 5_000_000 and (h := other(n)) and h[0] >= 0 and m > h[1] + 1]


def update(folder, host, names_, out):
    """rsync: only where the other side is older; the old copy goes to the dated folder of the machine it lay on."""
    t = time.gmtime(time.time() + 39600); there = (folder if folder else 'developer@%s:%s' % (host, DEST)) + '/'; here = DEST + '/'
    keep = ((folder if out and folder else DEST) + '-old-copies-' + time.strftime('%Y%m%d', t))
    a = ['rsync', '-t', '-u', '-s', '--chmod=F664,D775', '--existing', '--backup', '--backup-dir=' + keep, '--suffix=.' + time.strftime('%H%M', t), '--timeout=60', '--from0', '--files-from=-', '--out-format=%n']
    a += ([] if folder else ['-e', ' '.join(SSH)]) + ([here, there] if out else [there, here])
    return subprocess.run(a, input='\0'.join(names_).encode(errors='surrogateescape'), capture_output=True, timeout=240)


def outgoing(listing, there, came, marked_there):
    """Names to send to one machine: not there under that name, not from there, not marked there, small, no picture or package."""
    return [(z, n) for z, _, n in listing if n not in there and n not in came and n != DIFFERS and '.NEWER-' not in n and z <= 5_000_000 and not NOT_OUT.search(n) and not WAITS.search(n) and '\n' not in n
            and (MARK.search(n) or n.removesuffix('.bundle') not in marked_there)]


DIFFERS = 'COPY-DIFFERS.txt'


def kind(n): return '1 file' if not re.search(r'\.(png|jpe?g|gif|READY|CURRENT|SUPERSEDED|HELD|sha256)$|SHA256SUMS[^/]*$', n) else '3 picture' if re.search(r'\.(png|jpe?g|gif)$', n) else '2 mark'


def newer_there(st):
    """[(mtime there, size there, mtime here, size here, name)] for the names newer there, changed there in the last 24 hours; st: every name there -> (size, mtime)"""
    out = []; now = time.time()
    for n, (z, m) in st.items():
        if m < now - 86400 or m > now - 60 or '\n' in n or n == DIFFERS or WAITS.search(n) or n.startswith('.') or '/.' in n: continue
        try: s = os.lstat(os.path.join(DEST, n))
        except OSError: continue
        if stat.S_ISREG(s.st_mode) and m > s.st_mtime + 1: out.append((m, z, s.st_mtime, s.st_size, n))
    return out


def sums(folder, host, names_):
    """{name: sha1} on that machine"""
    c = "cd '%s' && xargs -0 -r sha1sum -z -- 2>/dev/null; true" % (folder or DEST)
    r = subprocess.run((['bash', '-c'] if folder else SSH + ['developer@' + host]) + [c], input='\0'.join(names_).encode(errors='surrogateescape'), capture_output=True, timeout=90)
    return {x[42:]: x[:40] for x in r.stdout.decode(errors='surrogateescape').split('\0') if len(x) > 42}


def differs(folder, host, st, same, brought):
    """The lines of one machine. A file as long as ours is read once on both sides (up to 100 MB, 400 a pass); same: {key: when it was found to hold the same bytes}"""
    L = newer_there(st); key = lambda x: '%s|%s|%d|%d' % (host, x[4], x[0], x[2])
    ask = [x for x in L if x[1] == x[3] and key(x) not in same and x[1] <= 100_000_000][:400]
    if ask:
        there = sums(folder, host, [x[4] for x in ask])
        for x in ask:
            try: mine = hashlib.sha1(open(os.path.join(DEST, x[4]), 'rb').read()).hexdigest()
            except OSError: continue
            if there.get(x[4]) == mine: same[key(x)] = int(time.time())
    came = {k.split('|')[1] for k in brought if k.startswith(host + '|') and '.NEWER-' in k}       # a newer bundle came under its own name: nothing is missing
    new = lambda x: '%s.NEWER-%s-%s.bundle' % (x[4][:-7], host, time.strftime('%H%M', time.gmtime(x[0] + 39600)))
    t = lambda v: time.strftime('%d %b %H:%M', time.gmtime(v + 39600))
    return [kind(n) + '\t%s\t%s\t%d\t%s\t%d\t%s' % (host, t(m), z, t(h), hz, n) for m, z, h, hz, n in sorted(L, reverse=True)
            if key((m, z, h, hz, n)) not in same and not (n.endswith('.bundle') and new((m, z, h, hz, n)) in came)]


def secret(name):
    try: return bool(SECRET.search(open(os.path.join(DEST, name), 'rb').read()))
    except FileNotFoundError: return None   # taken away or renamed since the listing: no reading, so no warning
    except OSError: return True


def send(folder, host, names_):
    a = ['rsync', '-t', '-s', '-8', '--chmod=F664,D775', '--ignore-existing', '--timeout=60', '--from0', '--files-from=-', '--out-format=%n'] + ([] if folder else ['-e', ' '.join(SSH)])
    a += [DEST + '/', (folder if folder else 'developer@%s:%s' % (host, DEST)) + '/']
    return subprocess.run(a, input='\0'.join(names_).encode(errors='surrogateescape'), capture_output=True, timeout=240)


def bring(folder, host, extra, listing, name='', to=''):
    a = ['rsync', '-t', '-s', '--chmod=F664,D775', '--ignore-existing', '--timeout=60', *extra] + ([] if folder else ['-e', ' '.join(SSH)])
    a += [(folder if folder else 'developer@%s:%s' % (host, DEST)) + '/' + name, os.path.join(DEST, to)]
    return subprocess.run(a, input=listing.encode(errors='surrogateescape'), capture_output=True, timeout=240)


def main():
    if os.path.exists(STATE + '/HANDOFF-COPY-OFF'): print('HANDOFF-COPY off'); return 0
    lock = open(STATE + '/handoff-copy.lock', 'w')
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: print('HANDOFF-COPY: a pass is running'); return 0
    dry = '--dry' in sys.argv; rc = 0
    try: seen = json.load(open(STATE + '/handoff-copy-state.json'))
    except (OSError, ValueError): seen = {}
    brought = seen.pop('brought', {}); sent = seen.pop('sent', {}); same = seen.pop('same', {}); unread = set(); D = []; blind = []
    def log(kind, host, size, name):
        t = time.time(); l = '%s\t%s\t%s\t%s\t%d\t%s' % (time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t)), time.strftime('%H:%M:%S AEDT', time.gmtime(t + 39600)), kind, host, size, name)
        print(l)
        if not dry: open(STATE + '/handoff-copy.log', 'a').write(l + '\n')
    for host, folder in SRC.items():
        cmd = FIND % (folder or DEST, AGE)
        try: r = subprocess.run((['bash', '-c'] if folder else SSH + ['-n', 'developer@' + host]) + [cmd], capture_output=True, timeout=60).stdout.decode(errors='surrogateescape')
        except subprocess.TimeoutExpired: r = ''
        parts = r.split('\0')
        if 'LIST-END' not in parts: print('HANDOFF-COPY: %s not read' % host); rc = 1; unread.add(host); continue
        L = [(int(a), float(b), n) for a, b, n in (x.split('\t', 2) for x in parts if '\t' in x)]; new, differ = plan(L, have)
        up = [(z, m, n) for z, m, n in newer(L, have, LANES.get(host, ())) if not gone(n)]; ups = {n for _, _, n in up}
        if up and dry:
            for z, _, n in up: log('WOULD-UPDATE', host, z, n)
        elif up:
            try: p = update(folder, host, [n for _, _, n in up], False)
            except subprocess.TimeoutExpired: p = None
            if p is None or p.returncode not in (0, 24): print('HANDOFF-COPY: update from %s: %s' % (host, p.stderr.decode(errors='replace')[-300:] if p else 'timed out')); rc = 1
            for n in p.stdout.decode(errors='surrogateescape').splitlines() if p else ():
                if n in ups: log('UPDATED', host, have(n)[0], n)
        for size, mt, name in differ:
            if name in ups: continue
            k = '%s|%s|%d|%d' % (host, name, size, mt)
            if k not in seen: seen[k] = int(time.time()); log('CHANGED-THERE', host, size, name)
            if name.endswith('.bundle') and have(name)[0] >= 0 and mt > have(name)[1] + 1 and not gone(name) and not dry:
                to = '%s.NEWER-%s-%s.bundle' % (name[:-7], host, time.strftime('%H%M', time.gmtime(mt + 39600)))
                if have(to) is None and bring(folder, host, [], '', name, to).returncode == 0 and have(to): brought['%s|%s|%d' % (host, to, mt)] = int(time.time()); log('COPIED', host, have(to)[0], to)
        key = {n: '%s|%s|%d' % (host, n, m) for _, m, n in ((a, int(b), c) for a, b, c in L)}
        new = [(z, n) for z, n in new if key[n] not in brought and '%s|%s' % (host, n) not in sent and not (gone(n) and not MARK.search(n))]
        if not new: continue
        if dry:
            for size, name in new: log('WOULD-COPY', host, size, name)
            continue
        try: p = bring(folder, host, ['--from0', '--files-from=-'], '\0'.join(n for _, n in new))
        except subprocess.TimeoutExpired: p = None
        if p and p.returncode == 4 and b'unrequested file-list name' in p.stderr:   # rsync 3.5.2 refuses a name it asked for itself, 32 passes of 1,148 in two days: ask once more, here and not in 3 min
            try: p = bring(folder, host, ['--from0', '--files-from=-'], '\0'.join(n for _, n in new if have(n) is None)); print('HANDOFF-COPY: rsync from %s refused a name of its own list, asked again: code %d' % (host, p.returncode))
            except subprocess.TimeoutExpired: p = None
        if p is None or p.returncode not in (0, 24): print('HANDOFF-COPY: rsync from %s: %s' % (host, p.stderr.decode(errors='replace')[-300:] if p else 'timed out')); rc = 1
        for size, name in new:
            h = have(name)
            if h: brought[key[name]] = int(time.time()); log('COPIED', host, h[0], name)   # what is here now, not what was asked for
    try: r = subprocess.run(['bash', '-c', FIND % (DEST, AGE)], capture_output=True, timeout=60).stdout.decode(errors='surrogateescape').split('\0')
    except subprocess.TimeoutExpired: r = []
    mine = [(int(a), int(float(b)), n) for a, b, n in (x.split('\t', 2) for x in r if '\t' in x) if float(b) > time.time() - 3 * 3600]
    here = {MARK.split(n)[0].removesuffix('.bundle') for _, _, n in mine if MARK.search(n)}
    for host, folder in SRC.items():
        if host in unread: continue
        try: t = subprocess.run((['bash', '-c'] if folder else SSH + ['-n', 'developer@' + host]) + [ALL % (folder or DEST)], capture_output=True, timeout=60).stdout.decode(errors='surrogateescape').split('\0')
        except subprocess.TimeoutExpired: t = []
        if 'LIST-END' not in t: print('HANDOFF-COPY: %s not read' % host); rc = 1; blind.append(host); continue
        st = {n: (int(a), float(b)) for a, b, n in (x.split('\t', 2) for x in t if '\t' in x)}; there = set(st); m = here | {MARK.split(n)[0].removesuffix('.bundle') for n in there if MARK.search(n)}
        try: D += differs(folder, host, st, same, brought)
        except (subprocess.TimeoutExpired, OSError) as e: print('HANDOFF-COPY: %s, files that differ not read: %s' % (host, e)); blind.append(host)
        came = {k.split('|')[1] for k in brought if k.startswith(host + '|')}
        out = [(z, n) for z, n in outgoing(mine, there, came, m) if '%s|%s' % (host, n) not in sent]
        for z, n in list(out):
            k = secret(n)
            if k is None: out.remove((z, n))
            elif k: out.remove((z, n)); sent['%s|%s' % (host, n)] = int(time.time()); log('KEPT-SECRET', host, z, n)
        up = [(z, x) for z, _, x in newer(mine, st.get, range(1, 10)) if not NOT_OUT.search(x) and x not in m and not secret(x)]
        j = have(JOBS)   # of any age, so a pass that failed is made good later; never while it is still being written
        if j and 0 <= j[0] <= 5_000_000 and j[1] < time.time() - 60 * int(AGE) and (JOBS not in st or j[1] > st[JOBS][1] + 1) and not secret(JOBS): (up if JOBS in st else out).append((j[0], JOBS))
        if dry:
            for z, n in out: log('WOULD-SEND', host, z, n)
            for z, n in up: log('WOULD-SEND-UPDATE', host, z, n)
            continue
        if up:
            try: p = update(folder, host, [n for _, n in up], True)
            except subprocess.TimeoutExpired: p = None
            if p is None or p.returncode not in (0, 24): print('HANDOFF-COPY: update to %s: %s' % (host, p.stderr.decode(errors='replace')[-300:] if p else 'timed out')); rc = 1
            size = {n: z for z, n in up}
            for n in p.stdout.decode(errors='surrogateescape').splitlines() if p else ():
                if n in size: log('SENT-UPDATE', host, size[n], n)
        if not out: continue
        try: p = send(folder, host, [n for _, n in out])
        except subprocess.TimeoutExpired: print('HANDOFF-COPY: send to %s timed out' % host); rc = 1; continue
        if p.returncode not in (0, 24): print('HANDOFF-COPY: send to %s: %s' % (host, p.stderr.decode(errors='replace')[-300:])); rc = 1
        size = {n: z for z, n in out}
        for n in p.stdout.decode(errors='surrogateescape').splitlines():
            if n in size: sent['%s|%s' % (host, n)] = int(time.time()); log('SENT', host, size[n], n)
    blind += sorted(unread); t = time.strftime('%d %b %H:%M:%S AEDT', time.gmtime(time.time() + 39600))
    text = '# %s: %d file(s) newer on a lane machine than here, with other bytes, changed there in the last 24 h. Not copied: the name was taken here. READ THE "1 file" LINES: %d; the rest are marks, sum files and pictures.%s\n# kind\tmachine\tthere (AEDT)\tbytes\there (AEDT)\tbytes\tname\n' % (
        t, len(D), sum(x.startswith('1 file') for x in D), ' NOT READ this pass: ' + ', '.join(blind) if blind else '') + ''.join(x + '\n' for x in sorted(D, key=lambda x: x[0]))
    if dry: print(text)
    else:
        with open(os.path.join(STATE, DIFFERS + '.new'), 'w', errors='surrogateescape') as o: o.write(text)
        subprocess.run(['install', '-m', '664', os.path.join(STATE, DIFFERS + '.new'), os.path.join(DEST, '.' + DIFFERS)]); os.replace(os.path.join(DEST, '.' + DIFFERS), os.path.join(DEST, DIFFERS))
        cut = time.time() - 3 * 86400; keep = {k: v for k, v in seen.items() if v > cut}; keep['brought'] = {k: v for k, v in brought.items() if v > cut}; keep['sent'] = {k: v for k, v in sent.items() if v > cut}; keep['same'] = {k: v for k, v in same.items() if v > cut}
        with open(STATE + '/handoff-copy-state.json.new', 'w') as o: json.dump(keep, o)
        os.replace(STATE + '/handoff-copy-state.json.new', STATE + '/handoff-copy-state.json')
    return rc


if __name__ == '__main__': sys.exit(main())
