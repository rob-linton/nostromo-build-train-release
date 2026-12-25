#!/usr/bin/env python3
"""handoff_copy.py [--dry]: bring new files from /var/tmp/xo-handoff on the two remote lane machines into the same folder here (the XO, 25 Dec 2026:
three times that night a lane or lane 6 waited for a file that lay finished on another machine). train-handoff-copy.timer, every 3 minutes.

It only adds. A name that exists here is never touched, on either side; when the other machine holds different bytes under it, that is logged once as
CHANGED-THERE. When that is a bundle and theirs is newer, theirs comes too, as <name>.NEWER-<machine>-<hhmm>.bundle: otherwise lane 6 would open
the old one (25 Dec: three such). A file it brought once and that was then taken away or renamed here is not brought again, nor is one that is marked here
(x.SUPERSEDED, x.HELD, ...). Regular files only (no links), changed in the last 24 hours and at least 1 minute ago, so a file still being written waits a pass. Up to 200 MB each.
rsync writes under a hidden name and renames, so nobody reads half a file. One line per file in the log: time (UTC), AEDT, COPIED, machine, bytes, name.
It copies one way: what a lane on one remote machine needs from the other, or from here, it does not carry.
Off: touch ~/train-v3/HANDOFF-COPY-OFF. Log: ~/train-v3/handoff-copy.log."""
import fcntl, json, os, re, subprocess, sys, time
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
    brought = seen.pop('brought', {})
    def log(kind, host, size, name):
        t = time.time(); l = '%s\t%s\t%s\t%s\t%d\t%s' % (time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t)), time.strftime('%H:%M:%S AEDT', time.gmtime(t + 39600)), kind, host, size, name)
        print(l)
        if not dry: open(STATE + '/handoff-copy.log', 'a').write(l + '\n')
    for host, folder in SRC.items():
        cmd = FIND % (folder or DEST, AGE)
        try: r = subprocess.run((['bash', '-c'] if folder else SSH + ['-n', 'developer@' + host]) + [cmd], capture_output=True, timeout=60).stdout.decode(errors='surrogateescape')
        except subprocess.TimeoutExpired: r = ''
        parts = r.split('\0')
        if 'LIST-END' not in parts: print('HANDOFF-COPY: %s not read' % host); rc = 1; continue
        L = [(int(a), float(b), n) for a, b, n in (x.split('\t', 2) for x in parts if '\t' in x)]; new, differ = plan(L, have)
        for size, mt, name in differ:
            k = '%s|%s|%d|%d' % (host, name, size, mt)
            if k not in seen: seen[k] = int(time.time()); log('CHANGED-THERE', host, size, name)
            if name.endswith('.bundle') and have(name)[0] >= 0 and mt > have(name)[1] + 1 and not gone(name) and not dry:
                to = '%s.NEWER-%s-%s.bundle' % (name[:-7], host, time.strftime('%H%M', time.gmtime(mt + 39600)))
                if have(to) is None and bring(folder, host, [], '', name, to).returncode == 0 and have(to): log('COPIED', host, have(to)[0], to)
        key = {n: '%s|%s|%d' % (host, n, m) for _, m, n in ((a, int(b), c) for a, b, c in L)}
        new = [(z, n) for z, n in new if key[n] not in brought and not (gone(n) and not MARK.search(n))]
        if not new: continue
        if dry:
            for size, name in new: log('WOULD-COPY', host, size, name)
            continue
        try: p = bring(folder, host, ['--from0', '--files-from=-'], '\0'.join(n for _, n in new))
        except subprocess.TimeoutExpired: p = None
        if p is None or p.returncode not in (0, 24): print('HANDOFF-COPY: rsync from %s: %s' % (host, p.stderr.decode(errors='replace')[-300:] if p else 'timed out')); rc = 1
        for size, name in new:
            h = have(name)
            if h: brought[key[name]] = int(time.time()); log('COPIED', host, h[0], name)   # what is here now, not what was asked for
    if not dry:
        cut = time.time() - 3 * 86400; keep = {k: v for k, v in seen.items() if v > cut}; keep['brought'] = {k: v for k, v in brought.items() if v > cut}
        with open(STATE + '/handoff-copy-state.json.new', 'w') as o: json.dump(keep, o)
        os.replace(STATE + '/handoff-copy-state.json.new', STATE + '/handoff-copy-state.json')
    return rc


if __name__ == '__main__': sys.exit(main())
