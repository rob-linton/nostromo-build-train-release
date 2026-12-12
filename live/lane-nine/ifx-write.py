#!/usr/bin/env python3
"""ifx-write.py: the INHERITED-FIXED one-off writer with condition (d) (XO MINUTE, MAJOR, 12 Dec, observer agreed).
STAGED ONLY until the observer's YES. L9 is the single writer of these lines; nothing else calls this.

In plain English: an INHERITED-FIXED line credits a red test as "the base's defect, already fixed by <fix sha>". Rule (d)
says that is not enough for a count or ratchet test (a lint test that scans lib/ and compares a count or a pattern list):
the PR's own lib/ changes can push such a count over even though the PR never touches the test file. So for every such
test the PR's head MERGED with the fix (the local-merge oracle row) must have run that exact test green. The counts go into
the line's receipt. A PR that fails (d) owns the count, and no line is written.

usage:
  ifx-write.py --pr N --head H40 --fix F40 --oracle ROWTAG --prefix 'R: ...' --ruling TEXT \
               --test PATH=STEP [--test PATH=STEP ...] [--write]
      PATH  the inherited red test (repo path, e.g. frontend/test/lint/no_raw_modal_test.dart)
      STEP  the oracle row's step label (T:<STEP>) that ran it
      Without --write: prints the line it would write (dry). With --write: appends it to xo-go-oneoff.txt
      (cp + mv, a .bak, a CHANGES line), only when no signer round is running.
  ifx-write.py --self-test
exit: 0 line printed/written · 1 REFUSE (d failed or not proven) · 2 NO-DATA (could not look)
Seams (self-test only): IFX_LOG_FILE (read the oracle log from this file, not worker_b), IFX_GIT_DIR (the repo that
proves the oracle sha merges head and fix; default dryG), IFX_ONEOFF (target file).
"""
import fnmatch, os, re, subprocess, sys, tempfile, time

L9 = '/var/tmp/lane-nine'
GIT_DIR = os.environ.get('IFX_GIT_DIR', L9 + '/dryG.git')
ONEOFF = os.environ.get('IFX_ONEOFF', L9 + '/xo-go-oneoff.txt')
# the count/ratchet class (L6 13 Dec, /var/tmp/l6-stage/ratchet-tests-a5f2373b.txt sha16 9ee8bd94c8922903, by glob so a
# new lint test is in the class the day it lands)
RATCHET_GLOBS = ('frontend/test/lint/*_test.dart', 'chat/test/lint/*_test.dart', 'chat/test/*lint_test.dart')


class Refuse(Exception):
    pass


class NoData(Exception):
    pass


def is_ratchet(path):
    return any(fnmatch.fnmatchcase(path, g) for g in RATCHET_GLOBS)


def git(*a):
    return subprocess.run(['git', '--git-dir', GIT_DIR, *a], capture_output=True, text=True,
                          env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'))


def read_log(tag):
    f = os.environ.get('IFX_LOG_FILE')
    if f:
        try:
            return open(f, encoding='utf-8', errors='replace').read()
        except OSError as e:
            raise NoData(f'no oracle log {f}: {e}')
    if not re.fullmatch(r'[A-Za-z0-9._-]+', tag):
        raise NoData(f'bad row tag {tag!r}')
    script = f'cat ~/review_lane/detached/{tag}.log'
    r = subprocess.run(['timeout', '90', '/var/tmp/lane-fleet/bh.sh', 'worker_b', 'run', 'bash -s'], input=script,
                       capture_output=True, text=True)
    if r.returncode != 0 or 'REMOTE-RUN START' not in r.stdout:
        raise NoData(f'could not read {tag}.log on worker_b (rc={r.returncode})')
    return r.stdout


def oracle_sha(log, head, fix):
    m = re.search(r'REMOTE-RUN START [^\n]*\bsha=([0-9a-f]{40})', log)
    if not m:
        raise NoData('the oracle log has no REMOTE-RUN START sha=')
    sha = m.group(1)
    if git('cat-file', '-e', sha + '^{commit}').returncode != 0:
        raise NoData(f'oracle sha {sha[:8]} is not in {GIT_DIR}: fetch it first')
    for what, c in (('the PR head', head), ('the fix', fix)):
        if git('merge-base', '--is-ancestor', c, sha).returncode != 0:
            raise Refuse(f'oracle sha {sha[:8]} does not contain {what} {c[:8]}: not the head+fix merge, so (d) is unproven')
    return sha


def steps(log):
    """{label: (rc, command_segment, result_block)} in log order. The command segment is the script text between the
    previous step's `case T:<x> in` and this one's (the row script runs each step's command before its case line); the
    result block is the log between the previous `== rc=` line and this step's."""
    lines = log.split('\n')
    head_txt = '\n'.join(l for l in lines if 'case T:' in l or 'flutter test' in l or 'cargo ' in l)
    cases = [(m.start(), m.group(1)) for m in re.finditer(r'case T:(\S+?) in', head_txt)]
    seg = {}
    for i, (pos, lab) in enumerate(cases):
        seg.setdefault(lab, head_txt[(cases[i - 1][0] if i else 0):pos])
    out, prev = {}, 0
    for i, l in enumerate(lines):
        m = re.match(r'== rc=(\S+) T:(\S+)\s*$', l)
        if m:
            out.setdefault(m.group(2), (m.group(1), seg.get(m.group(2), ''), '\n'.join(lines[prev:i])))
            prev = i + 1
    return out


def ran_the_test(path, segment):
    """the step's command really ran `path`: cd'd into its package, then `flutter test` with that file, a folder that
    holds it, or no path at all (the whole package)."""
    pkg, rel = path.split('/', 1)
    if not re.search(r'\bcd (\.\./)?' + re.escape(pkg) + r'/?(\s|&|;|$)', segment):
        return False
    for m in re.finditer(r'flutter test([^>;&|\n]*)', segment):
        args = [a for a in m.group(1).split() if not a.startswith('-')]
        if not args:
            return True
        for a in args:
            a = a.rstrip('/')
            if rel == a or rel.startswith(a + '/'):
                return True
    return False


def counts(block):
    """(passed, failed) from the step's own results: flutter `+N[ -M]: ...` lines or cargo `test result:` lines."""
    if re.search(r'Some tests failed|test result: FAILED|^\s*\d\d:\d\d \+\d+ -\d+:', block, re.M):
        fl = [int(x) for x in re.findall(r'^\s*\d\d:\d\d \+\d+ -(\d+):', block, re.M)] or [1]
        return (0, max(fl))
    fp = [int(x) for x in re.findall(r'^\s*\d\d:\d\d \+(\d+): All tests passed!', block, re.M)]
    if fp:
        return (max(fp), 0)
    cp = [(int(a), int(b)) for a, b in re.findall(r'test result: ok\. (\d+) passed; (\d+) failed', block)]
    if cp:
        return (max(a for a, _ in cp), max(b for _, b in cp))
    return (0, 0)


def judge(a):
    log = read_log(a.oracle)
    if not re.search(r'^DETACHED-END rc=', log, re.M):
        raise Refuse(f'oracle row {a.oracle} has not ended (no DETACHED-END)')
    sha = oracle_sha(log, a.head, a.fix)
    st = steps(log)
    rec, na = [], []
    for spec in a.test:
        if '=' not in spec:
            raise NoData(f'--test {spec!r}: want PATH=STEP')
        path, step = spec.split('=', 1)
        if not is_ratchet(path):
            na.append(path.rsplit('/', 1)[-1])
            continue
        if step not in st:
            raise Refuse(f'{path}: the oracle row has no step T:{step}')
        rc, segment, block = st[step]
        if rc != '0':
            raise Refuse(f'{path}: T:{step} rc={rc} at the head+fix merge: the PR owns the count')
        if not ran_the_test(path, segment):
            raise Refuse(f'{path}: T:{step} did not run this test (its command neither names it nor a folder holding it)')
        p, f = counts(block)
        if f:
            raise Refuse(f'{path}: T:{step} {f} failed at the head+fix merge: the PR owns the count')
        if p < 1:
            raise Refuse(f'{path}: T:{step} rc=0 but no passing result line (vacuous)')
        rec.append(f'{path.rsplit("/", 1)[-1]}=+{p}/-0@T:{step}')
    if not rec:
        raise Refuse('no count/ratchet test named: (d) does not apply, so use the ordinary INHERITED-FIXED minute line')
    tail = f' (d) n/a: {",".join(na)};' if na else ''
    return (f'{a.pr} {a.head} {a.prefix} # INHERITED-FIXED (c)+(d) fix={a.fix[:8]} oracle={a.oracle}@{sha[:8]} '
            f'(d) {" ".join(rec)};{tail} {a.ruling}')


def write(line):
    for _ in range(200):
        if subprocess.run(['pgrep', '-f', r'^python3 .*autosign-l9.py --sign'], capture_output=True).returncode != 0:
            break
        time.sleep(3)
    else:
        raise NoData('a signer round is still running: not written')
    if line in open(ONEOFF).read().split('\n'):
        print('ALREADY'); return
    ts = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    subprocess.run(['cp', '-p', ONEOFF, f'{ONEOFF}.bak-ifx-{ts}'], check=True)
    tmp = f'{ONEOFF}.new.{os.getpid()}'
    subprocess.run(['cp', '-p', ONEOFF, tmp], check=True)
    with open(tmp, 'a') as fh:
        fh.write(line + '\n')
    os.replace(tmp, ONEOFF)
    if 'IFX_ONEOFF' not in os.environ:
        with open(L9 + '/CHANGES.md', 'a') as fh:
            fh.write(f'- {ts} ifx-write: {line[:160]}\n')


def self_test():
    d = tempfile.mkdtemp(prefix='ifx-st-')
    g = d + '/r.git'
    sh = lambda *c: subprocess.run(c, check=True, capture_output=True, text=True).stdout.strip()
    sh('git', 'init', '-q', '--bare', g)
    env = dict(os.environ, GIT_DIR=g, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t',
               GIT_COMMITTER_EMAIL='t@t')
    def commit(msg, *parents):
        t = subprocess.run(['git', 'mktree'], input='', capture_output=True, text=True, env=env, check=True).stdout.strip()
        ps = sum((['-p', p] for p in parents), [])
        return subprocess.run(['git', 'commit-tree', t, '-m', msg, *ps], capture_output=True, text=True, env=env,
                              check=True).stdout.strip()
    base = commit('base'); head = commit('head', base); fix = commit('fix', base); merge = commit('merge', head, fix)
    T = 'frontend/test/lint/no_raw_modal_test.dart'
    def log(sha, rc, results, cmd='cd ../frontend/ && flutter pub get > /dev/null; flutter test test/lint/ > $fo 2>&1',
            ended=True):
        return (f'x\nREMOTE-RUN START host=h sha={sha} head={sha} worktree=/w\n{cmd}; r=$?; case T:fe-lint in T:*) x;; esac\n'
                f'{results}\n== rc={rc} T:fe-lint\n' + ('DETACHED-END rc=0 utc=2026-12-12T00:00:00Z\n' if ended else ''))
    green = '00:12 +27: All tests passed!'
    over = '00:12 +26 -1: no_raw_modal: 3 raw modals, ratchet allows 2\n00:12 +26 -1: Some tests failed.'
    cases = [  # (name, sha, rc, results, extra, tests, want-exit)
        ('GREEN at head+fix merge', merge, '0', green, {}, [f'{T}=fe-lint'], 0),
        ('(c) passes but merged count over: REFUSE', merge, '1', over, {}, [f'{T}=fe-lint'], 1),
        ('rc=0 yet a failing count line: REFUSE', merge, '0', over, {}, [f'{T}=fe-lint'], 1),
        ('oracle = head alone (no fix): REFUSE', head, '0', green, {}, [f'{T}=fe-lint'], 1),
        ('oracle = fix alone (no head): REFUSE', fix, '0', green, {}, [f'{T}=fe-lint'], 1),
        ('vacuous: rc=0, no result line: REFUSE', merge, '0', 'nothing', {}, [f'{T}=fe-lint'], 1),
        ('step ran another folder: REFUSE', merge, '0', green,
         {'cmd': 'cd ../frontend/ && x; flutter test test/features/iceberg/ > $fo'}, [f'{T}=fe-lint'], 1),
        ('step ran the other package: REFUSE', merge, '0', green,
         {'cmd': 'cd ../chat/ && x; flutter test test/lint/ > $fo'}, [f'{T}=fe-lint'], 1),
        ('named file + whole package forms: GREEN', merge, '0', green,
         {'cmd': 'cd ../frontend/ && x; flutter test test/lint/no_raw_modal_test.dart > $fo'}, [f'{T}=fe-lint'], 0),
        ('no such step: REFUSE', merge, '0', green, {}, [f'{T}=other'], 1),
        ('row not ended: REFUSE', merge, '0', green, {'ended': False}, [f'{T}=fe-lint'], 1),
        ('no ratchet test named: REFUSE (d n/a)', merge, '0', green, {}, ['backend/x.rs=fe-lint'], 1),
        ('oracle sha unknown: NO-DATA', 'f' * 40, '0', green, {}, [f'{T}=fe-lint'], 2),
    ]
    bad = 0
    for name, sha, rc, res, extra, tests, want in cases:
        lf = f'{d}/log'
        open(lf, 'w').write(log(sha, rc, res, **extra))
        argv = ['--pr', '1', '--head', head, '--fix', fix, '--oracle', 'st', '--prefix', 'R: T:fe-lint newest rc=1',
                '--ruling', 'self-test'] + sum((['--test', t] for t in tests), [])
        r = subprocess.run([sys.executable, '-I', os.path.abspath(__file__), *argv], capture_output=True, text=True,
                           env=dict(os.environ, IFX_LOG_FILE=lf, IFX_GIT_DIR=g))
        ok = r.returncode == want and (want != 0 or '(d) no_raw_modal_test.dart=+27/-0' in r.stdout)
        bad += not ok
        print(f'{"ok  " if ok else "FAIL"} rc={r.returncode} want={want} {name} :: {(r.stdout + r.stderr).strip()[:110]}')
    # a write into a scratch one-off file must append exactly one line
    of = f'{d}/oneoff'; open(of, 'w').write('# h\n'); open(f'{d}/log', 'w').write(log(merge, '0', green))
    r = subprocess.run([sys.executable, '-I', os.path.abspath(__file__), '--pr', '1', '--head', head, '--fix', fix,
                        '--oracle', 'st', '--prefix', 'R: x', '--ruling', 'st', '--test', f'{T}=fe-lint', '--write'],
                       capture_output=True, text=True, env=dict(os.environ, IFX_LOG_FILE=f'{d}/log', IFX_GIT_DIR=g,
                                                                 IFX_ONEOFF=of))
    n = len(open(of).read().strip().split('\n'))
    ok = r.returncode == 0 and n == 2
    bad += not ok
    print(f'{"ok  " if ok else "FAIL"} --write appends one line (lines={n}, rc={r.returncode})')
    subprocess.run(['rm', '-rf', d])
    print(f'IFX SELF-TEST {"PASS" if not bad else "FAIL"} ({len(cases) + 1} arms, {bad} bad)')
    return 1 if bad else 0


def main():
    import argparse
    if sys.argv[1:] == ['--self-test']:
        sys.exit(self_test())
    p = argparse.ArgumentParser()
    for k in ('--pr', '--head', '--fix', '--oracle', '--prefix', '--ruling'):
        p.add_argument(k, required=True)
    p.add_argument('--test', action='append', required=True)
    p.add_argument('--write', action='store_true')
    a = p.parse_args()
    for k in ('head', 'fix'):
        if not re.fullmatch(r'[0-9a-f]{40}', getattr(a, k)):
            print(f'NO-DATA --{k} must be 40-hex'); sys.exit(2)
    try:
        line = judge(a)
    except Refuse as e:
        print(f'IFX REFUSE: {e}'); sys.exit(1)
    except NoData as e:
        print(f'IFX NO-DATA: {e}'); sys.exit(2)
    print(line)
    if a.write:
        try:
            write(line)
        except NoData as e:
            print(f'IFX NO-DATA: {e}'); sys.exit(2)


if __name__ == '__main__':
    main()
