#!/usr/bin/env python3
"""train2_tests.py: the ONE reading of a PR's TRAIN2-TESTS line (observer ruling 18 Dec 2026 00:04 AEDT). The launcher (rr/auto-one.sh) and
the signer (autosign-l9.py) both use it, so they never disagree about what an entry means.

In plain English: a PR can list the tests its author thinks it affects. This file reads that list, says which entries it
understands, builds the exact test step for each, and says whether a step that ran already covers an entry.

THE LINE IS TEXT FROM A PR, outside authors included. Nothing here runs it, and no raw word of it reaches a shell: every word must
fullmatch a strict pattern, the crate, features and test file must exist at the head, and the step is built from those checked parts.

Import-safe. For the signer:
  read(body) -> Line(state, entries, why)    state: 'none' no line | 'empty' [] | 'ok' | 'unreadable' (a line we cannot read; never 'none')
  entry: Entry(raw, refused, atoms)          refused = why it is not understood ('' = understood); raw = the author's text
  resolve(entries, head, git) -> entries     the same list checked against the head (crate, features, file, fold program); needs git
  covers(atom, cmd) -> bool                  a step's COMMAND runs this atom whole: same crate, at least its features, the test itself,
                                             and for sample_project-api under nextest (NXONLY). It says nothing about the result: the
                                             caller decides green, and that at least one test ran.
An entry is satisfied when every one of its atoms is covered by a green step. CAP is the LAUNCHER's limit only: above it auto-one places
nothing and a person runs the list by hand; the signer reads the same entries either way.
For the launcher:  train2_tests.py plan <PR> <head40> --git DIR --launch DIR [--steps FILE] [--body FILE]
  prints "STEP T:<label>|<cmd>" per test to launch and "NOTE <text>" per thing to log. AUTOONE_RSJ = auto-one's rowstate JSON.
"""
import collections, glob, hashlib, json, os, re, shlex, subprocess, sys

CAP = 40      # tests auto-one places for one head. The largest list in the 200 PRs merged 16-17 Dec 2026 had 20; #87321 has 39, and 38 took 22.4 min
LONGEST = 400 # entries in a line anyone reads at all (a guard, not a policy)
REPO = 'ExampleOrg/sample_project'
API = 'sample_project-api'
API_FEATS = ('test-license-injection', 'dev-mock-storage')   # L6's named-row set: without the licence the archiving harness refuses to start
Line = collections.namedtuple('Line', 'state entries why')
Entry = collections.namedtuple('Entry', 'raw refused atoms')
# kind: 'test' (name = the file or program the author named) | 'lib' | 'bins' | 'bin' (name) | 'tests' (--tests) | 'crate' (no test named: the
# whole crate). The last two are read and matched, but auto-one never places them (WHOLE). filt: cargo name filters (OR), substring.
# program, stem, feats: filled by resolve(); feats_need = what a run must have (asked for + the file's own gates), feats = what our step has.
# ignored: the entry ends in "-- --ignored" (the file's #[ignore]d tests, which need a set-up): also a person's row, never placed.
Atom = collections.namedtuple('Atom', 'crate manifest feats_need kind name filt program stem feats ignored', defaults=(False,))

WHOLE = ('tests', 'crate')   # only a person runs a whole crate for one change; a green whole-crate step of theirs satisfies the entry (L6, L9, 18 Dec)

_LINE = re.compile(r'^TRAIN2-TESTS:(.*)$', re.M)
_CRATE = re.compile(r'[a-z0-9][a-z0-9_-]{0,63}')
_FEAT = re.compile(r'[a-z0-9][A-Za-z0-9_-]{0,63}(?:/[a-z0-9][A-Za-z0-9_-]{0,63})?')
_NAME = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,119}')
_FILT = re.compile(r'[A-Za-z0-9_]+(?:::[A-Za-z0-9_]+)*(?:::)?')
_MAN = re.compile(r'\.\./((?:tools/[a-z0-9][a-z0-9_-]{0,63})|keyservice)/Cargo\.toml')


def _entry(raw):
    """One entry's text -> Entry, by shape alone (no git)."""
    def no(why): return Entry(raw, why, ())
    if not isinstance(raw, str): return Entry(str(raw)[:200], 'not a text entry', ())
    if len(raw) > 2000 or not re.fullmatch(r'[A-Za-z0-9_:,./= -]+', raw): return no('characters no test name or option has')
    w = raw.split(); crate = man = None; feats = []; sel = []; filt = []; k = 0; tail = ign = False
    while k < len(w):
        t = w[k]; k += 1
        if t == '--':
            if tail: return no('two "--"')
            tail = True; continue
        if t in ('--locked', '--no-fail-fast', '--nocapture') or re.fullmatch(r'--test-threads=[0-9]{1,2}', t): continue
        if t == '--ignored' and tail: ign = True; continue
        if t.startswith('-'):
            if tail: return no(f'{t} after "--" narrows the run in a way this reader does not know')
            o, eq, v = t.partition('=')
            if o in ('--lib', '--bins', '--tests') and not eq: sel.append((o[2:], '')); continue
            if o not in ('-p', '--package', '--features', '--manifest-path', '--test', '--bin'): return no(f'{o} is not a known option')
            if not eq:
                if k >= len(w) or w[k].startswith('-'): return no(f'{o} has no value')
                v = w[k]; k += 1
            if o in ('-p', '--package'):
                if crate or not _CRATE.fullmatch(v): return no('the crate (-p) is given twice or is not a crate name')
                crate = v
            elif o == '--features':
                fs = v.split(',')
                if not all(_FEAT.fullmatch(f) for f in fs): return no('a feature name is not valid')
                feats += fs
            elif o == '--manifest-path':
                if man or not _MAN.fullmatch(v): return no('the manifest path is not ../tools/<x>/Cargo.toml or ../keyservice/Cargo.toml')
                man = v
            else:
                if not _NAME.fullmatch(v): return no(f'{o} names no valid test')
                sel.append((o[2:], v))
        else:
            if not _FILT.fullmatch(t): return no('a test filter is not a module path or test name')
            filt.append(t)
    if not crate and not man:
        if not (sel and all(a == 'test' and re.fullmatch(r'api_\w+', n) for a, n in sel)): return no('it names no crate')
        crate = API
    if not sel: sel = [('bins' if man and filt else 'crate', '')]      # "--manifest-path ../tools/x/Cargo.toml -- filter": the tool's own unit tests
    seen, at = set(), []
    for a, n in sel:
        if (a, n) in seen: continue
        seen.add((a, n)); at.append(Atom(crate, man, tuple(sorted(set(feats))), a, n, tuple(dict.fromkeys(filt)), None, None, None, ign))
    return Entry(raw, '', tuple(at))


def read(body):
    """PR body text -> Line. The word in prose is no line; a line that starts with it and cannot be read is 'unreadable', never 'none'."""
    ls = [x.strip() for x in _LINE.findall((body or '').replace('\r', ''))]
    if not ls: return Line('none', [], '')
    if len(ls) > 1: return Line('unreadable', [], f'{len(ls)} TRAIN2-TESTS lines')
    try: v = json.loads(ls[0])
    except ValueError: return Line('unreadable', [], 'the line is not a JSON list')
    if not isinstance(v, list): return Line('unreadable', [], 'the line is not a JSON list')
    if not v: return Line('empty', [], '')
    if len(v) > LONGEST: return Line('unreadable', [], f'{len(v)} entries')
    return Line('ok', [_entry(x) for x in v], '')


def _git(G, *a):
    r = subprocess.run(['git', '-C', G, *a], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    return r.stdout if r.returncode == 0 else None


def _fold_map(H, G, stems):
    """stem -> program at H ({stem: None} = the stem keeps its own program), or None when the map refuses."""
    tx = os.environ.get('L6_FOLD_TX_SH') or '/var/tmp/example-lane/rr/fold-translate.sh'
    r = subprocess.run(['bash', tx, 'map', H, *stems], capture_output=True, text=True, timeout=240, stdin=subprocess.DEVNULL,
                       env=dict(os.environ, L6_FOLD_GIT=G))
    ln = [l.split() for l in r.stdout.splitlines() if l.startswith('FOLD-MAP')]
    if r.returncode == 0 and len(ln) == 1 and ln[0][:2] == ['FOLD-MAP', 'PRE-FOLD']: return {s: None for s in stems}
    mp = {l[1]: l[2] for l in ln if len(l) == 3 and l[0] == 'FOLD-MAP'}
    return mp if r.returncode == 0 and set(mp) == set(stems) and all(_NAME.fullmatch(x) for x in mp.values()) else None


def resolve(entries, head, git):
    """Check every understood entry against the head. Returns a new list; an entry with a part the head lacks is refused, with the part."""
    if not re.fullmatch(r'[0-9a-f]{40}', head or ''): raise ValueError('no 40-hex head')
    import tomllib
    tomls = {}
    names = _git(git, 'grep', '-hE', r'^name *= *"', head, '--', '*Cargo.toml')
    if names is None: raise RuntimeError('the head is not readable in the clone')
    def crate_dir(c, man):
        base = 'backend/crates/' if not man else os.path.dirname(man[3:]) + '/'
        for d in ([f'backend/crates/{c}'] if not man else [base.rstrip('/'), f'{base}crates/{c}']):
            if d not in tomls:
                t = _git(git, 'show', f'{head}:{d}/Cargo.toml')
                try: tomls[d] = tomllib.loads(t) if t is not None else None
                except ValueError: tomls[d] = None
            p = (tomls[d] or {}).get('package', {}).get('name')
            # the name is the PR's own text too, and it goes into the command: it must be a crate name (observer, 18 Dec 2026)
            if isinstance(p, str) and _CRATE.fullmatch(p) and (c is None or p == c): return d, tomls[d], p
        return None, None, None
    def one(e):
        if e.refused: return e
        out = []
        for a in e.atoms:
            d, t, pkg = crate_dir(a.crate, a.manifest)
            if not d: return e._replace(refused=f'no crate {a.crate or a.manifest} with a valid name at this head', atoms=())
            deps = {k: v for s in ('dependencies', 'dev-dependencies', 'build-dependencies') for k, v in t.get(s, {}).items()}
            if a.kind in WHOLE and pkg == API: return e._replace(refused=f'the whole of {API} is never run for one change: name the tests', atoms=())
            if a.kind not in WHOLE and a.manifest and any(x in deps for x in ('ort', 'orp', 'gline-rs')): return e._replace(refused=f'{pkg} links onnxruntime and needs its own set-up', atoms=())
            own = set(t.get('features', {})) | {k for k, v in deps.items() if isinstance(v, dict) and v.get('optional')}
            for f in a.feats_need:
                x, sl, _ = f.partition('/')
                if (x not in deps) if sl else (f not in own): return e._replace(refused=f'{pkg} has no feature {f} at this head', atoms=())
            if a.kind == 'bin' and a.name != pkg and a.name not in [b.get('name') for b in t.get('bin', [])] and _git(git, 'cat-file', '-e', f'{head}:{d}/src/bin/{a.name}.rs') is None:
                return e._replace(refused=f'{pkg} has no program {a.name} at this head', atoms=())
            if a.kind == 'lib' and not t.get('lib') and _git(git, 'cat-file', '-e', f'{head}:{d}/src/lib.rs') is None:
                return e._replace(refused=f'{pkg} has no library at this head', atoms=())
            prog, stem, filt = a.name, None, a.filt
            src = f'{d}/tests/{a.name}.rs'
            declared = [x.get('name') for x in t.get('test', [])]
            if a.kind == 'test' and pkg == API and not a.manifest:
                if re.fullmatch(r'api_\w+', a.name) and a.name in declared:
                    # "--test api_19 -- <file>::[more]": the author means the file inside the combined program
                    st = {x.split('::', 1)[0] for x in filt if '::' in x}
                    if filt and len(st) == 1 and all('::' in x for x in filt):
                        s = st.pop(); mp = _fold_map(head, git, [s])
                        if mp and mp.get(s) == a.name:
                            stem = s; src = f'{d}/tests/{s}.rs'
                            if s + '::' in filt: filt = ()
                    if not stem: src = None
                else:
                    if _git(git, 'cat-file', '-e', f'{head}:{src}') is None: return e._replace(refused=f'{pkg} has no test file {a.name} at this head', atoms=())
                    mp = _fold_map(head, git, [a.name])
                    if mp is None: return e._replace(refused=f'the test map could not place {a.name}', atoms=())
                    if mp[a.name] and mp[a.name] != a.name: prog, stem = mp[a.name], a.name
            elif a.kind == 'test':
                if _git(git, 'cat-file', '-e', f'{head}:{src}') is None:
                    src = next((f'{d}/{x["path"]}' for x in t.get('test', []) if x.get('name') == a.name and x.get('path')), f'{d}/tests/{a.name}/main.rs')
                    if _git(git, 'cat-file', '-e', f'{head}:{src}') is None: return e._replace(refused=f'{pkg} has no test file {a.name} at this head', atoms=())
            fs = set(a.feats_need)
            if a.kind == 'test' and src:     # the file's own #![cfg(feature = "x")] line: without x it compiles to nothing
                fs |= {f for l in re.findall(r'^#!\[cfg\(.*', _git(git, 'show', f'{head}:{src}') or '', re.M) if 'not(' not in l
                       for f in re.findall(r'feature *= *"([^"]+)"', l) if f in own and _FEAT.fullmatch(f)}
            for x in (next((r for r in t.get('test', []) if r.get('name') == prog), {}).get('required-features') or []) if a.kind == 'test' else []:
                if _FEAT.fullmatch(x): fs.add(x)
            need = tuple(sorted(fs))         # asked for, or the file compiles to nothing without it: a run lacking one is not a run of this test
            if pkg == API: fs |= {f for f in API_FEATS if f in own}
            out.append(a._replace(crate=pkg, feats_need=need, program=prog if a.kind == 'test' else None, stem=stem, filt=filt, feats=tuple(sorted(fs))))
        return e._replace(atoms=tuple(out))
    return [one(e) for e in entries]


def by_hand(a):
    """Why auto-one never places this atom ('' = it does)."""
    return 'a whole crate' if a.kind in WHOLE else 'tests marked #[ignore], which need a set-up' if a.ignored else ''


def label(a):
    """The step's label: readable, and different for every (crate, features, test, filter)."""
    what = a.stem or a.name or a.kind
    if a.filt: what += '-' + a.filt[0].strip(':').replace('::', '-')
    i = hashlib.sha256(json.dumps([a.crate, a.manifest, a.feats_need, a.kind, a.stem or a.name, a.program, a.filt] + ['ignored'] * a.ignored).encode()).hexdigest()[:8]
    return 'T:t2-' + re.sub(r'[^A-Za-z0-9_-]', '-', f'{a.crate}-{what}')[:90] + '-' + i


def step(a, head):
    """The row step for a resolved atom. Every word in it comes from a checked pattern. An API step in which no test passed is red."""
    if by_hand(a): raise ValueError('only a person runs this')
    fe = f' --features {",".join(a.feats)}' if a.feats else ''
    if a.crate == API and not a.manifest:
        ft = ' | '.join(f'test(~{f})' for f in a.filt)
        if a.kind == 'test':
            e = f'binary(={a.program})' + (f' & test(/^{a.stem}::/)' if a.stem else '')
            if ft: e += f' & ({ft})' if len(a.filt) > 1 else f' & {ft}'
            sel = f"--test {a.program} -E '({e})'" if '&' in e else f"--test {a.program} -E '{e}'"
        else: sel = ('--lib' if a.kind == 'lib' else '--bins' if a.kind == 'bins' else f'--bin {a.name}') + (f" -E '{ft}'" if ft else '')
        return (f'{label(a)}|( export SAMPLECI_TEST_REQUIRE_PREREQS=1; D=$HOME/review_lane/raw/named; mkdir -p $D; R=$(mktemp -p $D {head[:8]}-t2-XXXXXX.out) || exit 2; '
                f'( ../scripts/nextest-lanes.sh --slots 2 --fresh test -- --locked -p {a.crate}{fe} {sel} --no-fail-fast ) > $R 2>&1; l6r=$?; '
                "echo RAW=$R; grep -aE '^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) \\[' $R | sed -E 's/\\[[^]]*\\]//' | sort -u; grep -aE -A12 'panicked at' $R | cut -c1-300 | head -n 60; "
                "n=$(grep -acE '^ *PASS \\[' $R); echo \"T2-PASS n=$n\"; [ \"$n\" -ge 1 ] || { echo T2-EMPTY no test passed; [ $l6r != 0 ] || l6r=1; }; "
                "grep -aE '^ *Starting [0-9]+ tests? |^ *Summary \\[|^nextest-lanes: |^error' $R | tail -n 8; (exit $l6r) )")
    mp = f'--manifest-path {a.manifest} ' if a.manifest else ''
    sel = {'lib': '--lib', 'bins': '--bins', 'bin': f'--bin {a.name}', 'test': f'--test {a.name}'}[a.kind]
    # the plain form every other cargo row step has: the signer's two carry rules read exactly this shape. A run of 0 tests is not a green
    # for the signer (it needs one test that ran), so nothing is added here.
    return f'{label(a)}|( @TL@ cargo test --locked --no-fail-fast {mp}-p {a.crate}{fe} {sel} -- --test-threads=1{"".join(" " + f for f in a.filt)} )'


def _invocations(cmd):
    """The cargo test / nextest calls of a step's command, as word lists (the part after "test" or after nextest-lanes' "--")."""
    try:
        lx = shlex.shlex(cmd or '', posix=True, punctuation_chars=True); lx.whitespace_split = True; toks = list(lx)
    except ValueError: return
    cur, inv = [], []
    for t in toks + [';']:
        if t in ('&&', '||', ';', '|', '(', ')', '&', ';;'): inv.append(cur); cur = []
        else: cur.append(t)
    for tk in inv:
        if any(t.endswith('nextest-lanes.sh') for t in tk) and '--' in tk: yield True, tk[tk.index('--') + 1:]
        elif 'cargo' in tk and 'test' in tk[tk.index('cargo'):]: yield False, tk[tk.index('cargo') + tk[tk.index('cargo'):].index('test') + 1:]


def covers(a, cmd):
    """The step's command runs resolved atom a whole. Unknown words in the command = no (the test then runs again, or a person reads it)."""
    for nx, w in _invocations(cmd):
        crate, man, fe, tests, kinds, ex, filt, k, ok, ign = None, None, set(), [], set(), [], [], 0, True, ''
        while k < len(w):
            t = w[k]; k += 1
            if re.fullmatch(r'[0-9]*[<>&]+.*', t): break
            if t == '--': continue
            if t in ('--ignored', '--include-ignored') and not nx: ign += t[2:]; continue
            if t in ('--locked', '--no-fail-fast', '--nocapture') or re.fullmatch(r'--test-threads=\d+', t): continue
            o, eq, v = t.partition('=')
            if o in ('--success-output', '--failure-output') and nx: k += 0 if eq else 1; continue
            if o == '--run-ignored' and nx:
                if not eq: v = w[k] if k < len(w) else ''; k += 1
                ign += {'only': 'ignored', 'ignored-only': 'ignored', 'all': 'include-ignored'}.get(v, '?'); continue
            if o in ('--lib', '--bins', '--tests') and not eq: kinds.add(o[2:]); continue
            if o in ('-p', '--package', '--features', '--manifest-path', '--test', '--bin', '-E'):
                if not eq:
                    if k >= len(w): ok = False; break
                    v = w[k]; k += 1
                if o in ('-p', '--package'): ok = ok and crate is None; crate = v
                elif o == '--features': fe |= set(v.split(','))
                elif o == '--manifest-path': man = v
                elif o == '--test': tests.append(v)
                elif o == '--bin': kinds.add('bin:' + v)
                else: ex.append(v)
            elif t.startswith('-') or nx: ok = False; break
            else: filt.append(t)
        if ign not in (('ignored',) if a.ignored else ('', 'include-ignored')): continue   # --ignored runs only the #[ignore]d tests
        if not ok or crate != a.crate or (man or None) != (a.manifest or None) or not set(a.feats_need) <= fe: continue
        if a.crate == API and not a.manifest and not nx: continue          # NXONLY
        if nx and len(ex) > 1: continue
        e = ex[0].strip() if ex else ''
        # the whole crate ran, or --tests: cargo's word for its library, its programs and every test file (L9, 18 Dec 2026)
        if not nx and (not kinds or (kinds == {'tests'} and a.kind != 'crate')) and not tests and (not filt or (a.filt and set(a.filt) <= set(filt))): return True
        if a.kind in WHOLE: continue
        if a.kind != 'test':
            if not kinds & ({'bin:' + a.name, 'bins'} if a.kind == 'bin' else {a.kind}): continue      # --bins runs every program
            if nx: want = ' | '.join(f'test(~{f})' for f in a.filt)
            if (e == '' or e == want) if nx else (not filt or (a.filt and set(a.filt) <= set(filt))): return True
            continue
        if not ({a.program, a.stem} & set(tests)) : continue
        if not nx:
            if not filt or (a.filt and set(a.filt) <= set(filt)): return True
            continue
        if e == '' or a.program is None: return e == ''
        if e == (re.search(r" -E '([^']*)'", step(a._replace(ignored=False), '0' * 40)) or [0, None])[1]: return True    # the very step this file builds
        for u in _units(e):      # or a filter that runs the whole program, or the whole file inside it: any other shape does not count
            p = re.fullmatch(r'binary\(=(\w+)\)(?:\s*&\s*(.+))?', u, re.S)
            if not p or p.group(1) != a.program: continue
            if not p.group(2): return True
            ss = [re.fullmatch(r'test\(/\^(\w+)::/\)', x) for x in _units(p.group(2))]
            if a.stem and all(ss) and a.stem in [m.group(1) for m in ss]: return True
    return False


def _units(e):
    """Split a filterset on its outer "|" and drop the outer parentheses of each part."""
    out, d, cur = [], 0, ''
    for ch in e:
        d += ch == '('; d -= ch == ')'
        if ch == '|' and d == 0: out.append(cur); cur = ''
        else: cur += ch
    r = []
    for u in out + [cur]:
        u = u.strip()
        while u.startswith('(') and u.endswith(')') and _wraps(u): u = u[1:-1].strip()
        r += _units(u) if '|' in u and _split_top(u) else [u]
    return r


def _wraps(u):
    d = 0
    for i, ch in enumerate(u):
        d += ch == '('; d -= ch == ')'
        if d == 0: return i == len(u) - 1
    return False


def _split_top(u):
    d = 0
    for ch in u:
        d += ch == '('; d -= ch == ')'
        if ch == '|' and d == 0: return True
    return False


def quote(raw):
    """An entry's text for a log or a refusal: anything unusual becomes "?", so it cannot imitate another log line."""
    return '"' + re.sub(r'[^A-Za-z0-9_:,./= -]', '?', raw)[:200] + '"'


def plan(a):
    pr, H = a[0], a[1]; opt = dict(zip(a[2::2], a[3::2])); G, L = opt['--git'], opt['--launch']
    if not re.fullmatch(r'\d{1,6}', pr) or not re.fullmatch(r'[0-9a-f]{40}', H): print('NOTE T2: bad arguments'); return
    if '--body' in opt: body = open(opt['--body']).read()
    else:
        r = subprocess.run(['gh', 'pr', 'view', pr, '-R', REPO, '--json', 'body,headRefOid'], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        try: v = json.loads(r.stdout) if r.returncode == 0 else None
        except ValueError: v = None
        if not v: print('NOTE T2: the PR body could not be read: no listed test placed at this look'); return
        if v.get('headRefOid') != H: print('NOTE T2: the head has moved: no listed test placed'); return
        body = v.get('body')
    ln = read(body)
    if ln.state in ('none', 'empty'): return
    if ln.state == 'unreadable': print(f'NOTE T2-HAND-ROW the TRAIN2-TESTS line: {ln.why}: nothing placed from it, a person reads it'); return
    RS = json.loads(os.environ.get('AUTOONE_RSJ') or 'null') or {}
    have = []                              # (state, command) of every test step a launch record at this head holds
    for f in sorted(glob.glob(os.path.join(L, f'*-{H[:8]}-*.json'))):
        try: r = json.load(open(f)); tk = shlex.split(r.get('args') or '') if r.get('sha') == H else []
        except Exception: print(f'NOTE T2: launch record {os.path.basename(f)} unreadable: no listed test placed at this look'); return
        e = RS.get(os.path.basename(f)[:-5]); live = e is None or e[0] in ('queued', 'running')
        for t in tk:
            if not (t.startswith('T:') and '|' in t): continue
            lb, cmd = t[2:].split('|', 1)
            st = 'live' if live else 'green' if lb in e[1] else 'red' if e[0] == 'ended' and len(e) > 2 and lb in e[2] else ''
            if st: have.append((st, cmd))
    if opt.get('--steps'): have += [('row', s.split('|', 1)[1]) for s in open(opt['--steps']).read().split('\n') if s.startswith('T:') and '|' in s]
    done, n = set(), collections.Counter()
    total = sum(not by_hand(a) for e in ln.entries for a in e.atoms)
    if total > CAP: print(f'NOTE T2-HAND-ROW the TRAIN2-TESTS line: {total} tests listed, auto-one places at most {CAP}: none placed, a person runs the list'); return
    for e in resolve(ln.entries, H, G):
        if e.refused: n['hand'] += 1; print(f'NOTE T2-HAND-ROW {quote(e.raw)}: {e.refused}'); continue
        for x in e.atoms:
            lb = label(x)
            if lb in done: continue
            done.add(lb); st = {s for s, cmd in have if covers(x, cmd)}
            if st & {'green', 'live', 'row'}: n['carried'] += 1; continue
            if 'red' in st: n['red'] += 1; print(f'NOTE T2-RED-AT-HEAD {lb}: it already ran red at this head; not placed again (the owner fixes it or pushes)'); continue
            if by_hand(x): n['hand'] += 1; print(f'NOTE T2-HAND-ROW {quote(e.raw)}: {by_hand(x)}: auto-one does not place it, a person runs it'); continue
            n['place'] += 1; print('STEP ' + step(x, H))
    print(f'NOTE T2 {len(ln.entries)} listed: {n["place"]} to place, {n["carried"]} already run, running or in this row, {n["red"]} red at this head, {n["hand"]} for a hand row')


if __name__ == '__main__':
    if len(sys.argv) < 8 or sys.argv[1] != 'plan': sys.exit(__doc__)
    try: plan(sys.argv[2:])
    except Exception as e: print(f'NOTE T2: the listed tests could not be planned ({type(e).__name__}: {str(e)[:120]}): nothing placed from the line')
