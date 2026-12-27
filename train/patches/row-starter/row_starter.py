#!/usr/bin/env python3
"""Start the proof row of a finished head without a person in between. DRAFT, not installed (A330; the observer reads it first).

A lane puts <name>.bundle.steps beside <name>.bundle and its .READY:
    head <the bundle's 40-character id>
    step api:<test file>                         sample_project-api, one test file
    step lib:<module::path>                      sample_project-api, unit tests of one module
    step crate:<crate>:<features|->:lib:<module|->   unit tests of another crate
    step crate:<crate>:<features|->:test:<test file>
    step fmt:<crate>
That is all a file may hold. It is DATA: every name is matched against a strict pattern AND looked up in the head itself, so no text of a
lane reaches a shell. One bad line refuses the whole file. A refused file, and a launch that failed, is said once in the log and in
<name>.bundle.steps.REFUSED beside the bundle, one line, so that the lane sees it; lane 6 then places that row by hand as before.

It only STARTS rows. It opens, signs, lands, cancels, stops and moves nothing. The launcher (ROWSTART_LAUNCH, lane 6's own program) gets
`<id> <bundle> <spec>...` as separate arguments and asks lane 6's picker for the slot. Off: the file ROW-STARTER-OFF in lane 6's folder.
--dry: judges the live folder and writes WOULD-START and WOULD-REFUSE lines, but starts nothing and puts nothing beside a bundle. It keeps
its own folder (the same name with -dry), so a dry day takes no head from the real program.
Its own store of borrowed objects (objects.git) is emptied by the program itself, once it is 7 days old.
"""
import json, os, re, shutil, sqlite3, subprocess, sys, time

E = os.environ.get
HAND = E('ROWSTART_HANDOFF', '/var/tmp/xo-handoff')
RR = E('ROWSTART_RR', '/var/tmp/example-lane/rr')
DB = E('ROWSTART_DB', os.path.expanduser('~/train-v3/state.db'))
SRC = E('ROWSTART_SRC', '/home/reviewer/src/sample_project6')          # read only: its objects are borrowed
DRY = '--dry' in sys.argv[1:]
DIR = E('ROWSTART_DIR', os.path.expanduser('~/train-v3/row-starter')) + ('-dry' if DRY else '')   # own store, seen-list, log
OFF = E('ROWSTART_OFF', RR + '/ROW-STARTER-OFF')
LAUNCH = E('ROWSTART_LAUNCH', RR + '/start-proof-row.sh')
SLOTS = int(E('ROWSTART_SLOTS', '64'))
KEEP = int(E('ROWSTART_KEEP_FREE', '8'))      # slots left for the changes' own rows
PER_PASS = int(E('ROWSTART_PER_PASS', '3'))
SETTLE = 60                                   # seconds a file must be old: it may still be written
MAX_AGE = 6 * 3600
MAX_STEPS = 12
STORE_AGE = 7 * 86400
NAME = r'[A-Za-z0-9_]{1,120}'
CRATE = r'[a-z0-9][a-z0-9-]{0,60}'
FEATS = r'(?:-|[a-z0-9_-]{1,60}(?:,[a-z0-9_-]{1,60}){0,20})'
# A test that only GitHub's runners may time (docs/STATE, the guide timing rule).
NEVER = {'pr_2026_12_04_s1325_guide_timing_tests'}


class Refuse(Exception):
    pass


def git(*a, ok=True):
    p = subprocess.run(['git', '-C', DIR + '/objects.git', *a], capture_output=True, text=True)
    if ok and p.returncode:
        raise Refuse('git ' + a[0] + ': ' + (p.stderr.strip().split('\n') or [''])[-1][:120])
    return p.stdout


def log(*a):
    line = time.strftime('%Y-%m-%dT%H:%M:%SZ ', time.gmtime()) + ' '.join(str(x) for x in a)
    print(line)
    with open(DIR + '/log', 'a') as f:
        f.write(line + '\n')


def refused(steps_file, why):
    """The lane's own sight of it. A new file only: never written over, never through a link."""
    if DRY:
        return
    line = ' '.join(''.join(c if 32 <= ord(c) < 127 else '?' for c in str(why)).split())[:300]
    try:
        with os.fdopen(os.open(f'{HAND}/{steps_file}.REFUSED', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o664), 'w') as f:
            f.write(f'The row was not started by itself: {line}. Lane 6 places it by hand.\n')
    except OSError as e:
        log('NO-REFUSED-FILE', steps_file, type(e).__name__)


def parse(text):
    head, steps = None, []
    for n, l in enumerate(text.split('\n'), 1):
        l = l.rstrip()
        if not l:
            continue
        m = re.fullmatch(r'head ([0-9a-f]{40})', l)
        if m and head is None:
            head = m[1]
            continue
        m = re.fullmatch(r'step (\S{1,300})', l)
        if not m or not head:
            raise Refuse(f'line {n} is neither "head <id>" (first) nor "step <name>"')
        if m[1] in steps:
            raise Refuse(f'line {n} names a step twice')
        steps.append(m[1])
    if not steps:
        raise Refuse('no head or no step')
    if len(steps) > MAX_STEPS:
        raise Refuse(f'{len(steps)} steps, more than {MAX_STEPS}')
    return head, steps


def has(head, path):
    return bool(git('ls-tree', '--name-only', head, '--', path).strip())


def module(head, crate, path):
    """The module is a file, or a folder, in the crate's source (a trailing `tests` is the module inside the file)."""
    parts = path.split('::')
    if parts[-1] == 'tests' and len(parts) > 1:
        parts = parts[:-1]
    if parts[-1] in ('lib', 'main', 'mod'):      # files of every crate, no module: the filter would match nothing (dry day, 28 Dec 2026)
        return False
    b = f'backend/crates/{crate}/src/' + '/'.join(parts)
    return has(head, b + '.rs') or has(head, b + '/mod.rs')


def crate_dir(head, crate):
    for d in (f'backend/crates/{crate}', f'tools/{crate}'):
        if has(head, d + '/Cargo.toml'):
            return d
    raise Refuse(f'no crate {crate} in this head')


def check(head, s):
    """Refuse unless `s` is one of the five forms and everything it names is in the head."""
    m = re.fullmatch(rf'api:({NAME})', s)
    if m:
        if m[1] in NEVER:
            raise Refuse(f'{m[1]} is timed on GitHub only')
        if not has(head, f'backend/crates/sample_project-api/tests/{m[1]}.rs'):
            raise Refuse(f'no test file {m[1]} in sample_project-api')
        return
    m = re.fullmatch(rf'lib:({NAME}(?:::{NAME}){{0,8}})', s)
    if m:
        if not module(head, 'sample_project-api', m[1]):
            raise Refuse(f'no module {m[1]} in sample_project-api')
        return
    m = re.fullmatch(rf'fmt:({CRATE})', s)
    if m:
        crate_dir(head, m[1])
        return
    m = re.fullmatch(rf'crate:({CRATE}):({FEATS}):(lib|test):(-|{NAME}(?:::{NAME}){{0,8}})', s)
    if not m:
        raise Refuse(f'not a step of the list: {s[:80]!r}')
    crate, feats, kind, x = m.groups()
    d = crate_dir(head, crate)
    if crate == 'sample_project-api':
        raise Refuse('sample_project-api goes by api: or lib:, never as a whole')
    if feats != '-':
        toml = git('show', f'{head}:{d}/Cargo.toml')
        sec = re.search(r'(?ms)^\[features\]\s*$(.*?)(?=^\[|\Z)', toml)
        known = set(re.findall(r'(?m)^"?([A-Za-z0-9_-]+)"?\s*=', sec[1] if sec else ''))
        bad = [f for f in feats.split(',') if f not in known]
        if bad:
            raise Refuse(f'{crate} has no feature {bad[0]}')
    if kind == 'test':
        if x == '-' or '::' in x or not has(head, f'{d}/tests/{x}.rs'):
            raise Refuse(f'no test file {x} in {crate}')
    elif x != '-' and not (d.startswith('backend/') and module(head, crate, x)):
        raise Refuse(f'no module {x} in {crate}')


def fetch(bundle, head):
    try:
        if time.time() - os.stat(DIR + '/objects.git/born').st_mtime > STORE_AGE:
            shutil.rmtree(DIR + '/objects.git')
            log('STORE-EMPTIED', 'over 7 days old')
    except FileNotFoundError:
        pass
    if not os.path.isdir(DIR + '/objects.git'):
        subprocess.run(['git', 'init', '-q', '--bare', DIR + '/objects.git'], check=True)
        with open(DIR + '/objects.git/objects/info/alternates', 'w') as f:
            f.write(subprocess.run(['git', '-C', SRC, 'rev-parse', '--path-format=absolute', '--git-path', 'objects'],
                                   capture_output=True, text=True, check=True).stdout)
        open(DIR + '/objects.git/born', 'w').close()
    heads = [l.split()[0] for l in git('bundle', 'list-heads', bundle).split('\n') if l.strip()]
    if head not in heads:
        raise Refuse('the id is not the head of this bundle')
    git('fetch', '-q', '--no-tags', bundle, head)


def store():
    db = sqlite3.connect(f'file:{DB}?mode=ro', uri=True, timeout=10)
    busy = db.execute("select count(*) from rows where state in ('running','queued')").fetchone()[0]
    have = {s for s, in db.execute("select distinct sha from rows where sha is not null")}
    return busy, have


def launched(head):
    """A row that was launched and is not in the store yet (the store runs 1 to 3 minutes behind)."""
    try:
        return any(f'-{head[:8]}-' in n for n in os.listdir(RR + '/launch'))
    except OSError:
        raise Refuse('launch records cannot be read')


def main():
    if os.path.exists(OFF):
        print('OFF', OFF)
        return 0
    os.makedirs(DIR, exist_ok=True)
    seen_p = DIR + '/seen.json'
    try:
        seen = json.load(open(seen_p))
    except FileNotFoundError:
        seen = None
    names, now = set(os.listdir(HAND)), time.time()
    files = sorted((n for n in names if n.endswith('.bundle.steps')), key=lambda n: os.path.getmtime(f'{HAND}/{n}'))
    if seen is None:                      # first pass ever: what lies there already stays lane 6's
        seen = {n: 'before the first pass' for n in files}
        files = []
        log('FIRST-PASS', len(seen), 'files left to lane 6')
    busy, have = store()
    n_started = 0
    for n in files:
        b = n[:-len('.steps')]
        if n in seen or b not in names or b + '.READY' not in names:
            continue
        if any(x in names for x in (b + '.SUPERSEDED', b + '.READY.SUPERSEDED', n + '.SUPERSEDED')):
            continue                      # not written down: the mark may be taken back
        age = now - max(os.path.getmtime(f'{HAND}/{x}') for x in (n, b))
        if age < SETTLE:
            continue
        try:
            if age > MAX_AGE:
                raise Refuse('over 6 hours old')
            if os.path.islink(f'{HAND}/{n}') or os.path.getsize(f'{HAND}/{n}') > 8192:
                raise Refuse('a link, or over 8 KB')
            head, steps = parse(open(f'{HAND}/{n}', encoding='ascii', errors='strict').read())
            if head in have or launched(head):
                seen[n] = 'has a row'
                log('HAS-ROW', head[:10], b)
                continue
            fetch(f'{HAND}/{b}', head)
            for s in steps:
                check(head, s)
        except (Refuse, UnicodeDecodeError) as e:
            seen[n] = 'refused'
            log('WOULD-REFUSE' if DRY else 'LEFT-TO-L6', b, '|', str(e)[:200])
            refused(n, e)
            continue
        if n_started >= PER_PASS or busy + n_started >= SLOTS - KEEP:
            print('WAITS', head[:10], b, f'busy={busy + n_started}')
            continue
        n_started += 1
        if DRY:
            seen[n] = 'would start'
            log('WOULD-START', head, b, f'wait={round(age / 60)}m', *steps)
            continue
        seen[n] = 'started'               # written before the launch: a launch that hangs is never made twice
        save(seen_p, seen)
        try:
            r = subprocess.run([LAUNCH, head, f'{HAND}/{b}', *steps], capture_output=True, text=True, timeout=240, stdin=subprocess.DEVNULL)
            out = ' '.join((r.stdout + r.stderr).split())[-160:]
            log('STARTED' if r.returncode == 0 else 'LAUNCH-FAILED', head[:10], b, f'wait={round(age / 60)}m', f'steps={len(steps)}', 'rc=%d' % r.returncode, out)
            if r.returncode:
                refused(n, f'the launcher ended with {r.returncode}')
        except (OSError, subprocess.TimeoutExpired) as e:
            log('LAUNCH-FAILED', head[:10], b, type(e).__name__)
            refused(n, f'the launcher did not answer ({type(e).__name__})')
    save(seen_p, {k: v for k, v in seen.items() if k in names})
    return 0


def save(p, d):
    with open(p + '.tmp', 'w') as f:
        json.dump(d, f, indent=0, sort_keys=True)
    os.replace(p + '.tmp', p)


if __name__ == '__main__':
    sys.exit(main())
