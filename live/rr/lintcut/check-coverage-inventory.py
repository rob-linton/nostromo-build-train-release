#!/usr/bin/env python3
"""check-coverage-inventory.py: ONE inventory of every check in the repo and where it runs now (L4, 12 Dec 2026,
XO and observer order: "what else did you miss? end to end").

In plain English: it lists every check the repository has (CI jobs and steps, every Rust test target, the Flutter and
Playwright test directories and every lint ratchet, every local gate, every gate script and battery, every
feature-variant row, every hand pre-cut row), says where each ran per PR before 12 Dec 08:00Z, where it runs now, and
when it last really ran (a run that executed zero tests, or ended PARTIAL, does not count). A check that runs nowhere,
or runs but nobody grades it, is a finding.

Complete by construction: every source is enumerated mechanically at each ref (origin/main and the integration tip):
.github/workflows/*.yml jobs and steps; `cargo metadata --no-deps --offline` for every cargo workspace (each test
target, with required-features and the file's own #![cfg(feature)]); every *_test.dart directory and e2e/ spec;
scripts/local-gates.tsv; scripts/check-* and scripts/*battery*; L6's gated-rows.tsv; the hand pre-cut rows of
/tmp/lane_six/cutready-nonbackend.sh. Coverage of a test target by a leg is decided from the cargo commands the leg runs.

Read-only: it reads git objects, detached worktrees it creates under --worktrees, L6's rr/ files and cached logs; it
writes only --out (and the worktrees). No cargo build, test or clippy: `cargo metadata --no-deps` compiles nothing.

Usage:
  check-coverage-inventory.py --git <clone> --out <tsv> [--refs origin/main,origin/integration/ExampleOrg-agents]
      [--rr /var/tmp/example-lane/rr] [--lane_six /tmp/lane_six] [--cache <dir>] [--crall-log <gate log>] [--crapi-dir <dir>]
      [--worktrees <dir>] [--fetch] [--baseline <previous tsv>]
  --fetch      refresh <cache> from worker_b first (row and gate logs of the last 4 days; read-only ssh)
  --baseline   exit 1 when a NOWHERE row was not NOWHERE in the baseline (a new gap): L6 runs it at 00:00/12:00Z
Exit: 0 written; 1 a new NOWHERE row vs --baseline; 2 could not look (a source unreadable).
"""
import argparse, collections, glob, json, os, re, subprocess, sys, datetime
import yaml

ap = argparse.ArgumentParser()
ap.add_argument('--git', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--refs', default='origin/main,origin/integration/ExampleOrg-agents')
ap.add_argument('--rr', default='/var/tmp/example-lane/rr')
ap.add_argument('--lane_six', default='/tmp/lane_six')
ap.add_argument('--crtools', default='/var/tmp/l1-rel39/crtools-steps.sh')
ap.add_argument('--signer', default='/var/tmp/lane-nine/autosign-l9.py')
ap.add_argument('--cache', default='/var/tmp/l4-tmp/cov/cache')
ap.add_argument('--crall-log', default='/var/tmp/l4-tmp/cov/crall-7a5e22c4-gate.log')
ap.add_argument('--crapi-dir', default='/var/tmp/l6-stage/zlfloor/real')
ap.add_argument('--worktrees', default='/var/tmp/l4-tmp/cov/wt')
ap.add_argument('--fetch', action='store_true')
ap.add_argument('--baseline')
ap.add_argument('--bh', default='/var/tmp/lane-fleet/bh.sh')
A = ap.parse_args()
NOW = datetime.datetime.now(datetime.timezone.utc)


def die(msg):
    print('COULD-NOT-LOOK: ' + msg, file=sys.stderr); sys.exit(2)


def sh(cmd, cwd=None, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        die(f'{" ".join(cmd)[:200]}: {r.stderr[:300]}')
    return r.stdout


def git(*a, check=True):
    return sh(['git', '-C', A.git, *a], check=check)


# ================================================================================================ evidence (cache)
if A.fetch:
    os.makedirs(A.cache, exist_ok=True)
    rem = {
        'row-mtimes.tsv': 'cd ~/review_lane/detached && find . -maxdepth 1 -name "*.log" -mtime -4 -printf "%f\\t%TY-%Tm-%TdT%TH:%TM:%.2TSZ\\n"',
        'row-lines.txt': 'cd ~/review_lane/detached && find . -maxdepth 1 -name "*.log" -mtime -4 -print0 | xargs -0 grep -HE "^ *Running |^test result|^== rc=|^DETACHED-END|All tests passed|Some tests failed|FEIT-FILE" 2>/dev/null',
        'gate-mtimes.tsv': 'cd ~/review_lane/raw/gate-logs && find . -maxdepth 1 -name "*.log" -mtime -4 -printf "%f\\t%TY-%Tm-%TdT%TH:%TM:%.2TSZ\\n"',
        'gate-lines.txt': 'cd ~/review_lane/raw/gate-logs && find . -maxdepth 1 -name "*.log" -mtime -4 -print0 | xargs -0 grep -HE "GATEEV-VERDICT|VERDICT=|SCOPE " 2>/dev/null',
        'row-gateev.txt': 'cd ~/review_lane/detached && find . -maxdepth 1 -name "*.log" -mtime -4 -print0 | xargs -0 grep -HE "^GATEEV-VERDICT " 2>/dev/null',
    }
    for f, c in rem.items():
        with open(os.path.join(A.cache, f), 'w') as fh:
            subprocess.run([A.bh, 'worker_b', 'run', c], stdout=fh, stderr=subprocess.DEVNULL)
for f in ('row-mtimes.tsv', 'row-lines.txt', 'gate-mtimes.tsv', 'gate-lines.txt'):
    p = os.path.join(A.cache, f)
    if not os.path.isfile(p) or os.path.getsize(p) == 0: die(f'cache file {p} missing or empty (run with --fetch)')

row_mtime = dict(l.rstrip('\n').split('\t') for l in open(os.path.join(A.cache, 'row-mtimes.tsv')) if '\t' in l)
gate_mtime = dict(l.rstrip('\n').split('\t') for l in open(os.path.join(A.cache, 'gate-mtimes.tsv')) if '\t' in l)


def tag_family(tag):
    if re.match(r'^(crsched|crapisched|gatedcrsched|crlinti?t?-|crschedg)', tag): return 'scheduled'
    if re.match(r'^(gatedcr|cr[a-z0-9])', tag): return 'pre-cut'
    if re.search(r'\d{4,6}', tag): return 'per-PR'
    return 'other'


exec_rows = collections.defaultdict(list)   # stem -> [(tag, mtime, passed, failed)]
step_rc = collections.defaultdict(list)     # step label -> [(tag, mtime, rc)]
pending = {}
RUN_RE = re.compile(r'^\s*Running (?:unittests )?(\S+) \(\S*/deps/([A-Za-z0-9_]+)-[0-9a-f]{16}\)')
TR_RE = re.compile(r'^test result: (ok|FAILED)\. (\d+) passed; (\d+) failed')
with open(os.path.join(A.cache, 'row-lines.txt'), errors='replace') as fh:
    for line in fh:
        fn, _, rest = line.partition(':')
        b = os.path.basename(fn); tag = b[:-4] if b.endswith('.log') else b
        rest = rest.rstrip('\n')
        m = RUN_RE.match(rest)
        if m: pending[fn] = m.group(2); continue
        m = TR_RE.match(rest)
        if m and fn in pending:
            exec_rows[pending.pop(fn)].append((tag, row_mtime.get(b, '?'), int(m.group(2)), int(m.group(3)))); continue
        m = re.match(r'^== rc=(\S+) T:(\S+)', rest)
        if m: step_rc[m.group(2)].append((tag, row_mtime.get(b, '?'), m.group(1)))

crall, crall_feats, crall_sha = {}, set(), '?'
if not os.path.isfile(A.crall_log): die(f'crall gate log {A.crall_log} missing')
m = re.search(r'crall-([0-9a-f]{8})', A.crall_log); crall_sha = m.group(1) if m else '?'
for l in open(A.crall_log, errors='replace'):
    if l.startswith('check-tests-lane: WHOLE-backend') and 'features:' in l:
        crall_feats = set(l.split('features:')[1].split()[0].split(','))
    m = re.match(r'^RESULT (\S+) rc=(-?\d+) passed=(\d+) ignored=(\d+)', l)
    if m: crall.setdefault(m.group(1), (int(m.group(2)), int(m.group(3))))
if not crall: die('crall gate log has no RESULT lines')

crapi, crapi_sha = collections.defaultdict(lambda: [0, 0]), '?'
for f in sorted(glob.glob(os.path.join(A.crapi_dir, '*-api.out')) + glob.glob(os.path.join(A.crapi_dir, '*-sampleci.out')) +
                glob.glob(os.path.join(A.crapi_dir, '*-hinf.out'))):
    crapi_sha = os.path.basename(f)[:8]
    for l in open(f, errors='replace'):
        m = re.match(r'^\s*(PASS|FAIL|SIGSEGV|SIGABRT|TIMEOUT)\s+\[[^\]]*\]\s+(?:\(\s*\d+/\s*\d+\)\s+)?([A-Za-z0-9_-]+)::([A-Za-z0-9_]+)\s', l)
        if m: crapi[(m.group(2), m.group(3))][0 if m.group(1) == 'PASS' else 1] += 1

gate_runs = collections.defaultdict(list)   # script -> [(tag, mtime, rc, file)]
for l in open(os.path.join(A.cache, 'gate-lines.txt'), errors='replace'):
    fn, _, rest = l.partition(':')
    m = re.search(r'GATEEV-VERDICT script=(\S+) rc=(\S+)', rest)
    if not m: continue
    b = os.path.basename(fn); m2 = re.match(r'^(.*?)-([0-9a-f]{8})-', b)
    gate_runs[m.group(1)].append(((m2.group(1) if m2 else b), gate_mtime.get(b, '?'), m.group(2), b))


# a row prints each gate's GATEEV-VERDICT line in its own log (the kept gate log holds only the gate's raw output)
_rg = os.path.join(A.cache, 'row-gateev.txt')
if os.path.isfile(_rg):
    for l in open(_rg, errors='replace'):
        fn, _, rest = l.partition(':')
        m = re.search(r'GATEEV-VERDICT script=(\S+) rc=(\S+)', rest)
        if m:
            b = os.path.basename(fn); tag = b[:-4] if b.endswith('.log') else b
            gate_runs[m.group(1)].append((tag, row_mtime.get(b, '?'), m.group(2), b))


def last_gate(script):
    runs = sorted(gate_runs.get(script) or [], key=lambda x: x[1])
    if not runs: return '-', False
    real = [x for x in runs if x[2] == '0']
    b = (real or runs)[-1]
    return f'{b[0]} {b[1]} rc={b[2]} ({tag_family(b[0])})', bool(real)


# ================================================================================================ the legs now (L6 rr/)
def rr(p):
    fp = os.path.join(A.rr, p)
    if not os.path.isfile(fp): die(f'{fp} missing')
    return open(fp, errors='replace').read()


g34 = rr('lintcut/gates34-sched.sh')
G34_DB, G34_ND = set(), set()
for m in re.finditer(r'^(G34_DB|G34_ND)="([^"]*)"', g34, re.M):
    (G34_DB if m.group(1) == 'G34_DB' else G34_ND).update(t for t in m.group(2).split() if not t.startswith('$'))
G34 = G34_DB | G34_ND
precut_tags = [t for t, k in re.findall(r'"([a-z0-9$-]+) (whole|steps|g34db|g34nd|variants|anchors)"', rr('lintcut/precut-tags.sh'))]


def in_precut(k):
    # a cutready row k is graded when precut-tags.sh names k itself or a k-<mode> tag (crfe runs as tag crfe-full; gap 5, L6 12 Dec)
    return k in precut_tags or any(t.startswith(k + '-') for t in precut_tags)
moved = []
for l in rr('moved-to-cut.txt').splitlines():
    if l.strip() and not l.startswith('#'):
        p = l.split('\t'); moved.append((p[0], [x for x in p[1:] if x]))
m = re.search(r'^APIF="([^"]+)"', rr('queue-X-cut33pp.sh'), re.M)
APIF = set(m.group(1).split(',')) if m else set()
gated_rows = []
for l in rr('gated-rows.tsv').splitlines():
    if l.strip() and not l.startswith('#'):
        p = l.split('\t'); gated_rows.append({'label': p[1], 'cmd': p[2].replace('$APIF', ','.join(sorted(APIF)))})
cutready = collections.OrderedDict()
cfp = os.path.join(A.lane_six, 'cutready-nonbackend.sh')
if os.path.isfile(cfp):
    cur = None
    for l in open(cfp, errors='replace'):
        m = re.match(r'^run (cr[a-z0-9-]+) (.*)$', l)
        if m: cur = m.group(1); cutready[cur] = {'text': '', 'labels': []}
        if cur:
            cutready[cur]['text'] += l
            cutready[cur]['labels'] += re.findall(r'["\']T:([^|"\']+)\|', l)
    if os.path.isfile(A.crtools) and 'crtools' in cutready:
        t = open(A.crtools, errors='replace').read(); cutready['crtools']['text'] += t
        cutready['crtools']['labels'] += re.findall(r'["\']T:([^|"\']+)\|', t)


def moved_rule(script):
    for ere, opts in moved:
        try:
            if re.search(ere, script): return ere, opts
        except re.error:
            pass
    return None


# ================================================================================================ refs, worktrees
refs = A.refs.split(',')
shas = {r: git('rev-parse', r).strip() for r in refs}
short = {}
for i, r in enumerate(refs):
    last = r.rstrip('/').split('/')[-1]
    nm = 'main' if last == 'main' else ('int' if ('integration' in r or last == 'int') else ['main', 'int'][i] if i < 2 else f'ref{i}')
    while nm in short.values(): nm += f'{i}'
    short[r] = nm
os.makedirs(A.worktrees, exist_ok=True)
wts = {}
for r, s in shas.items():
    d = os.path.join(A.worktrees, f'{short[r]}-{s[:8]}')
    if not os.path.isdir(d):
        for old in glob.glob(os.path.join(A.worktrees, short[r] + '-*')):
            git('worktree', 'remove', '--force', old, check=False)
        git('worktree', 'add', '--detach', d, s)
    wts[r] = d

ZL_RE = re.compile(r'zero.?leak|zeroleak|secur|\bacl|_acl|authz|authori[sz]|abac|rbac|label|clearance|deny|denied|leak|mfa|'
                   r'step.?up|session|purge|legal.?hold|object.?lock|governance|redact|withh[oe]ld|fail.?closed|audit|fips|crypto|'
                   r'secret|token|tenan|sensitiv|classif|consent|privilege|forbid|refus|tamper|signature|sbom|advisor|codeql|trivy|osv|'
                   r'vuln|imds|cve|\bdeny\b|cargo.?deny|guard', re.I)


def zl(*texts):
    return 'yes' if any(ZL_RE.search(t or '') for t in texts) else 'no'


rows = {}


def add(key, ref, **kw):
    r = rows.get(key)
    if r is None:
        r = dict(kw); r['refs'] = set(); rows[key] = r
    r['refs'].add(short[ref])


# ================================================================================================ cargo command parsing
def cargo_cmds(text):
    """Every `cargo test` invocation in text -> list of {pkgs, manifest_dir, cd_dir, feats, tests, ignored}."""
    out = []
    t = text.replace('\\\n', ' ')
    # a script that cds on its own line (cd "${REPO_DIR}/tools/x" || ...) and runs cargo later: carry the last cd
    last_cd = {}
    for cm in re.finditer(r'(?m)^\s*cd\s+"?\$\{?[A-Za-z_]+\}?/([A-Za-z0-9_./-]+)"?', t):
        last_cd[cm.start()] = cm.group(1).rstrip('/')
    for m in re.finditer(r'(?:cd ([^\s;&)]+)\s*&&\s*)?(?:[^\n;|&]*?)cargo test\b([^\n;|]*)', t):
        args = m.group(2)
        mp = re.search(r'--manifest-path\s+(\S+)/Cargo\.toml', args)
        feats = set()
        for f in re.findall(r'--features[ =](\S+)', args): feats.update(x.strip('"\'') for x in f.split(','))
        out.append({'pkgs': set(re.findall(r'(?:^|\s)(?:-p|--package)\s+([A-Za-z0-9_-]+)', args)),
                    'manifest_dir': (mp.group(1).replace('../', '').lstrip('./') if mp else None),
                    'cd_dir': (m.group(1).replace('../', '').lstrip('./') if m.group(1)
                               else next((last_cd[k] for k in sorted(last_cd, reverse=True) if k < m.start()), None)),
                    'feats': feats, 'all_feats': '--all-features' in args,
                    'tests': set(re.findall(r'--test\s+([A-Za-z0-9_]+)', args)),
                    'workspace': bool(re.search(r'--workspace|--all\b', args))})
    # scripts/ci-isolated-test-runner.sh --select "-p X [--test Y]" [--features "a,b"] [--only "^(a|b)$"]: one cargo test per binary
    for m in re.finditer(r'ci-isolated-test-runner(?:\.sh)?\b([^\n;|]*)', t):
        args = m.group(1); sel = re.search(r'--select[ =]["\']([^"\']*)["\']', args)
        if not sel: continue
        sa = sel.group(1); feats = set()
        for f in re.findall(r'--features[ =]["\']?([^"\'\s]+)', args): feats.update(x for x in f.split(',') if x)
        only = re.search(r'--only[ =]["\']([^"\']+)["\']', args)
        out.append({'pkgs': set(re.findall(r'(?:^|\s)(?:-p|--package)\s+([A-Za-z0-9_-]+)', sa)), 'manifest_dir': None,
                    'cd_dir': None, 'feats': feats, 'all_feats': '--all-features' in args,
                    'tests': set(re.findall(r'--test\s+([A-Za-z0-9_]+)', sa)), 'only_re': (only.group(1) if only else None),
                    'workspace': False})
    return out


def leg_covers(cmd, root, crate, name, need):
    """Does one parsed cargo test command run test target <crate>::<name> needing features <need>?"""
    if cmd['tests'] and name not in cmd['tests']: return False
    if cmd.get('only_re'):
        try:
            if not re.search(cmd['only_re'], name): return False
        except re.error:
            return False
    hit = crate in cmd['pkgs']
    d = cmd['manifest_dir'] or cmd['cd_dir']
    if not hit and d and (root == d or root.endswith('/' + d) or d.endswith(root)):
        hit = not cmd['pkgs'] or crate in cmd['pkgs']
    if not hit: return False
    if cmd['all_feats']: return True
    return all(f in cmd['feats'] or f'{crate}/{f}' in cmd['feats'] for f in need)


# Each leg: (name, now, graded, [parsed cargo cmds], evidence)
LEGS = []
for g in gated_rows:
    LEGS.append(('variant ' + g['label'], 'scheduled+pre-cut', 'step rc only (g34_vgrade)', cargo_cmds(g['cmd']),
                 'gated-rows.tsv ' + g['label'] + ' (gatedcrschedv / gatedcrcutv)'))
LEGS.append(('crapi', 'scheduled+pre-cut', 'yes (baseline + floor)',
             cargo_cmds('cargo test -p sample_project-api --features ' + ','.join(sorted(APIF)) +
                        ' ; cargo test -p sampleci-inference --features inference-engine,test-license-injection'),
             'queue-X-cut33pp.sh T:api-full (APIF) + T:sampleci-inference-serial (crapisched / crapi)'))
for k, v in cutready.items():
    if in_precut(k):
        LEGS.append(('precut ' + k, 'pre-cut+scheduled', 'yes (precut-grade.sh)', cargo_cmds(v['text']),
                     f'{k}: cutready-nonbackend.sh row, a precut-tags.sh tag'))
    else:
        LEGS.append(('hand ' + k, 'HAND pre-cut', 'no (precut-grade.sh has no case)', cargo_cmds(v['text']),
                     f'{k}: /tmp/lane_six/cutready-nonbackend.sh (not in precut-tags.sh)'))

# ================================================================================================ per-ref enumeration
lg_rows, LG_SCRIPTS = [], collections.defaultdict(set)
for r in refs:
    for l in open(os.path.join(wts[r], 'scripts/local-gates.tsv'), errors='replace'):
        if l.startswith('#') or not l.strip(): continue
        f = l.rstrip('\n').split('\t')
        if len(f) >= 2: LG_SCRIPTS[f[0]].add(f[1]); lg_rows.append((r, f))

gate_cmds = {}   # (ref, script) -> parsed cargo cmds in the gate script
for r in refs:
    for script in sorted(set(LG_SCRIPTS) | G34):   # sorted: a set's order changes per run, and the evidence column with it
        p = os.path.join(wts[r], script)
        if os.path.isfile(p):
            gate_cmds[(r, script)] = cargo_cmds(open(p, errors='replace').read())


def consumer_roots(wt):
    roots = []
    for c in glob.glob(os.path.join(wt, 'tools/*/Cargo.toml')) + glob.glob(os.path.join(wt, 'SampleCompany/*/Cargo.toml')):
        if re.search(r'backend/crates|\.\./\.\./backend', open(c, errors='replace').read()):
            roots.append(os.path.relpath(os.path.dirname(c), wt))
    return roots


def metadata(wt):
    out, roots = [], set()
    for cargo in glob.glob(os.path.join(wt, '**/Cargo.toml'), recursive=True):
        if any(x in cargo for x in ('/target/', '/.flutter-pub-cache/', '/node_modules/', '/vendor/')): continue
        if '[workspace]' in open(cargo, errors='replace').read(): roots.add(os.path.dirname(cargo))
    done = []
    for root in sorted(roots, key=len):
        if any(root.startswith(x + '/') for x in done): continue
        r = subprocess.run(['cargo', 'metadata', '--no-deps', '--offline', '--format-version', '1'], cwd=root, capture_output=True, text=True)
        rel = os.path.relpath(root, wt)
        if r.returncode != 0:
            out.append((rel, '?', rel, '<cargo metadata failed>', '', [], r.stderr.strip().splitlines()[-1][:150] if r.stderr.strip() else 'rc!=0'))
            continue
        done.append(root)
        for p in json.loads(r.stdout)['packages']:
            for t in p['targets']:
                if 'test' in t['kind']:
                    out.append((rel, p['name'], os.path.relpath(os.path.dirname(p['manifest_path']), wt), t['name'],
                                os.path.relpath(t['src_path'], wt), t.get('required-features') or [], ''))
    return out


def file_feats(path):
    try:
        head = ''.join(open(path, errors='replace').readlines()[:60])
    except OSError:
        return [], ''
    fs = []
    # anchored: an inner attribute starts its line; a doc comment quoting `#![cfg(...)]` is not one (node-identity fp, L6 12 Dec)
    for m in re.finditer(r'(?m)^[ \t]*#!\[cfg\(([^\]]*)\)\]', head):
        fs += re.findall(r'feature\s*=\s*"([^"]+)"', m.group(1))
    doc = ' '.join(l.strip('/! \n') for l in head.splitlines()[:8] if l.startswith('//'))
    return fs, doc


def last_exec(stem, crate):
    c = []
    if stem in crall:
        rc, n = crall[stem]; c.append((f'crall-{crall_sha} rc={rc} executed={n} (pre-cut)', n if rc == 0 else 0))
    if (crate, stem) in crapi:
        p, f = crapi[(crate, stem)]; c.append((f'crapi-{crapi_sha} pass={p} fail={f} (pre-cut)', p if f == 0 else 0))
    for tag, mt, p, f in sorted(exec_rows.get(stem, []), key=lambda x: x[1]):
        c.append((f'{tag} {mt} pass={p} fail={f} ({tag_family(tag)})', p if f == 0 else 0))
    if not c: return '-', 0
    good = [x for x in c if x[1] > 0]
    x = (good or c)[-1]
    return x[0], x[1]


# ---------------------------------------------------------------- Rust test targets
for r in refs:
    cons = consumer_roots(wts[r])
    for root, crate, cdir, name, src, req, err in metadata(wts[r]):
        if err:
            add(('test', root, '<metadata>'), r, section='rust-test', name=f'{root} (workspace)', kind='cargo workspace',
                protects='-', zl='no', before='-', now='COULD-NOT-LOOK', evidence=err, graded='-', last='-', fneed='-',
                frun='-', status='COULD-NOT-LOOK', home='fix the workspace manifest so cargo metadata reads it')
            continue
        ff, doc = file_feats(os.path.join(wts[r], src))
        need = sorted(set(req) | set(ff))
        legs, ev, graded = [], [], []
        if root == 'backend' and all(f in crall_feats or f'{crate}/{f}' in crall_feats for f in need):
            legs.append('scheduled+pre-cut'); ev.append('crsched/crall check-tests-lane.sh --all'); graded.append('yes (baseline + floor)')
        if root == 'backend' and crate.startswith('sampleci-') and crate != 'sampleci-inference' and not need:
            legs.append('scheduled+pre-cut'); ev.append('crapi sampleci-* step')
        for ln, now, gr, cmds, e in LEGS:
            if any(leg_covers(c, root, crate, name, need) for c in cmds):
                legs.append(now); ev.append(e); graded.append(gr)
        for (gr_, script), cmds in gate_cmds.items():
            if gr_ != r: continue
            hit = any(leg_covers(c, root, crate, name, need) for c in cmds)
            if script.endswith('check-consumer-workspaces-test.sh') and root in cons and not need: hit = True
            if not hit: continue
            if script in G34:
                legs.append('scheduled+pre-cut'); ev.append(f'G34 gate {script}'); graded.append('yes (g34_grade)')
            if not moved_rule(script) and script in LG_SCRIPTS:
                legs.append('per-PR(triggered)'); ev.append(f'local-gates {script}'); graded.append('yes (signer arm)')
        run, executed = last_exec(name, crate)
        structured = [x for x in legs if x != 'HAND pre-cut']
        if not legs: status = 'NOWHERE'
        elif not structured: status = 'HAND-ONLY(ungraded)'
        elif executed == 0 and all(x.startswith('scheduled') or x.startswith('pre-cut') for x in structured): status = 'NOWHERE(0 executed)'
        else: status = 'COVERED'
        home = ''
        if status.startswith('NOWHERE') or status.startswith('HAND'):
            home = (f'gated-rows.tsv variant {crate}[{",".join(need)}]' if need else
                    ('precut tag for the hand row' if legs else f'a G34 or precut step running cargo test --manifest-path {root}/Cargo.toml'))
        add(('test', crate, name), r, section='rust-test', name=f'{crate}::{name}', kind=f'rust test target ({root})',
            protects=(doc[:150] or src), zl=zl(name, doc, crate),
            before='per-PR only when a PR row named it; whole-crate tl rows until 12 Dec (Captain)',
            now='; '.join(sorted(set(legs))) or 'NOWHERE', evidence='; '.join(dict.fromkeys(ev)) or '-',
            graded='; '.join(sorted(set(graded))) or 'no', last=run, fneed=','.join(need) or '-',
            frun=('crall features' if 'crsched/crall check-tests-lane.sh --all' in ev else ('-' if not legs else 'per leg')),
            status=status, home=home)

# ---------------------------------------------------------------- CI workflows (every job and step)
SETUP_USES = re.compile(r'^(actions/(checkout|cache|upload-artifact|download-artifact|setup-[a-z]+)|dtolnay/|Swatinem/|'
                        r'subosito/flutter-action|taiki-e/install-action|actions-rs/|docker/setup|dart-lang/setup-dart)', re.I)
SETUP_RUN = re.compile(r'^(sudo apt-get|apt-get|cargo install|rustup|pip3? install|npm (ci|install)|curl -sSf|flutter --version|'
                       r'dart --version|df -h|free -h|redis-cli -h localhost CONFIG|flutter pub get$|dart pub get)', re.I)
signer = open(A.signer, errors='replace').read() if os.path.isfile(A.signer) else ''
CI_DISABLED = 'CI_DISABLED_FLAG_NAME' in signer

# buildcheck (rr/lintcut/buildcheck-steps.txt, owner L4) runs security.yml / ci-nightly / codeql.yml / supply-chain checks locally.
# A CI step counts as covered by buildcheck only for a step label the file really has, and only as a graded leg when a
# scheduled or pre-cut script runs that file (else HAND: a row someone has to place by hand).
_cs = os.path.join(A.rr, 'lintcut/buildcheck-steps.txt')
BUILDCHECK_LABELS = set(re.findall(r'^T:(buildcheck-[a-z]+)\|', open(_cs, errors='replace').read(), re.M)) if os.path.isfile(_cs) else set()
BUILDCHECK_LIVE = sorted(os.path.basename(f) for f in glob.glob(os.path.join(A.rr, 'lintcut/*.sh'))
                    if 'buildcheck-steps' in open(f, errors='replace').read() or re.search(r'"buildcheck[a-z0-9-]* [a-z0-9]+"', open(f, errors='replace').read()))
BUILDCHECK_WFS = {'security.yml', 'ci-nightly.yml', 'codeql.yml', 'supply-chain-nightly.yml'}
BUILDCHECK_MAP = [  # (regex over workflow name + step name + uses + run text, buildcheck step)
    (r'cargo audit|advisory scan ACTUALLY RAN', 'buildcheck-audit'),
    (r'dart format', 'buildcheck-dartfmt'),
    (r'aws-lc-fips-sys|FIPS aws-lc-rs|openssl-sys', 'buildcheck-fips'),
    (r'codeql', 'buildcheck-codeql'),
    (r'trivy|Stage the shipped lockfiles|scan could not look', 'buildcheck-trivy'),
    (r'sbom-action|syft', 'buildcheck-spdx'),
    (r'cyclonedx', 'buildcheck-cdx'),
    (r'cosign (sign|verify)|Verify a signed SBOM', 'buildcheck-cosign'),
    (r'osv-scanner', 'buildcheck-osv'),
]


def map_buildcheck(wf, txt, uses, sname):
    hay = ' '.join((wf, sname, uses, txt)); out = []
    if os.path.basename(wf) not in BUILDCHECK_WFS: return out   # buildcheck runs these workflows' checks, no other (tools-desktop's dart format is not buildcheck's)
    for rx, lab in BUILDCHECK_MAP:
        if lab in BUILDCHECK_LABELS and re.search(rx, hay, re.I):
            if BUILDCHECK_LIVE: out.append(('pre-cut+scheduled', f'buildcheck T:{lab} (rr/lintcut/buildcheck-steps.txt; run by {",".join(BUILDCHECK_LIVE)})', 'yes (BUILDCHECK-VERDICT)'))
            else: out.append(('HAND-ONLY(buildcheck row placed by hand)', f'buildcheck T:{lab} (rr/lintcut/buildcheck-steps.txt; no scheduled or pre-cut script runs it yet)', 'no (hand row)'))
            break
    return out


def map_ci(wf, txt, uses, sname):
    t = re.sub(r'\s+', ' ', txt); out = []
    for sc in re.findall(r'((?:scripts|deploy|tools|keyservice|chat|frontend|Documentation)/[A-Za-z0-9_./-]+\.(?:sh|py))', t):
        if sc in G34: out.append(('scheduled+pre-cut', f'G34 {sc}', 'yes (g34_grade)'))
        elif sc in LG_SCRIPTS and not moved_rule(sc): out.append(('per-PR(triggered)', f'local-gates {sc}', 'yes (signer arm)'))
        elif sc in LG_SCRIPTS: out.append(('per-PR(own-files only)', f'local-gates {sc} (moved-to-cut keep-if-edits)', 'yes (signer)'))
    if 'imds-guard-test' in t and CI_DISABLED:
        out = [('per-PR REFUSED (no runner)', 'signer CI_IMDS_RE: a PR touching it waits for CI or a ruling', 'n/a (blocks the PR)')]
    if 'tools-desktop' in wf and CI_DISABLED:
        out = [('per-PR REFUSED (no runner)', 'signer CI_TOOLS_DESKTOP_RE: a PR touching it waits for CI or a ruling', 'n/a (blocks the PR)')]
    if re.search(r'cargo fmt', t): out.append(('per-PR', 'signer CI_SUB_STEPS T:rustfmt (pinned literal, Rust change)', 'yes (signer C:)'))
    if re.search(r'flutter analyze', t) and 'frontend' not in wf and 'tools-desktop' not in wf:
        out.append(('per-PR', 'signer CI_SUB_STEPS T:flutter-analyze (frontend/, pinned literal, Dart change)', 'yes (signer C:)'))
    if re.search(r'cargo clippy', t): out.append(('scheduled+pre-cut', 'sched-lint.sh crlint / crlintc (gen-lint-steps.py)', 'yes'))
    if re.search(r'cargo deny', t) and CI_DISABLED:
        out.append(('per-PR(backend lock change only)', 'signer CI_DENY_STEP T:cargo-deny (backend/Cargo.toml only)', 'yes (signer C:)'))
    if 'dependency-review' in uses and CI_DISABLED:
        out.append(('per-PR(lock change only)', 'signer: lockfile-only advisories gate / T:cargo-deny; other locks refused', 'yes (signer C:)'))
    m = re.search(r'cargo test[^;&|]*?(?:-p|--package) (\S+)', t)
    if m:
        out.append(('scheduled+pre-cut', 'crsched/crall check-tests-lane.sh --all' + (' + crapi' if m.group(1).startswith('sample_project-api') else ''), 'yes (baseline + floor)'))
    if re.search(r'assert-tests-ran\.py|ci-test-baseline-grade\.py', t):
        out.append(('scheduled+pre-cut', 'precut-grade.sh / sched-wholesuite-grade.sh (kind whole: baseline + floor)', 'yes'))
    return out


for r in refs:
    for wf in sorted(glob.glob(os.path.join(wts[r], '.github/workflows/*.y*ml'))):
        wfn = os.path.relpath(wf, wts[r])
        try:
            d = yaml.safe_load(open(wf)) or {}
        except yaml.YAMLError as e:
            die(f'{wfn}: {e}')
        for jn, j in (d.get('jobs') or {}).items():
            if not isinstance(j, dict): continue
            jt = str(j.get('name', jn))
            steps = j.get('steps') or ([{'name': 'reusable workflow', 'uses': j['uses']}] if j.get('uses') else [])
            jmaps = []
            for i, s in enumerate(steps):
                txt, uses = s.get('run') or '', s.get('uses') or ''
                sname = str(s.get('name') or (txt.strip().splitlines()[0][:80] if txt.strip() else uses))
                body = re.sub(r'^\s*set -[a-z]+\s*', '', txt.strip())
                setup = bool(uses and SETUP_USES.match(uses)) or bool(txt and SETUP_RUN.match(body)) or bool(re.match(r'^\s*set -euo pipefail\s*$', txt))
                # helper steps check nothing of their own: disk reclaim, log printers, verdict re-raisers, runner prep, tool installs
                setup = setup or bool(re.match(r'^\./\.github/actions/reclaim-runner-disk|^sigstore/cosign-installer', uses)) or bool(re.match(r'^(Print every failing test|Re-raise the cargo test verdict|Allow unprivileged user namespaces)', sname))
                key = ('ci', wfn, jn, i)
                if setup:
                    add(key, r, section='ci', name=f'{wfn} :: {jn} [{i}] {sname}', kind='ci setup step', protects='setup (no check)',
                        zl='no', before='GitHub Actions', now='n/a', evidence=(uses or body[:100]), graded='n/a', last='-',
                        fneed='-', frun='-', status='SETUP', home=''); continue
                mp = map_ci(wfn, txt, uses, sname) + map_buildcheck(wfn, txt, uses, sname); jmaps += mp
                add(key, r, section='ci', name=f'{wfn} :: {jn} [{i}] {sname}', kind='ci check step', protects=f'{jt}: {sname}'[:160],
                    zl=zl(jt, sname, txt, uses), before='GitHub Actions (every workflow disabled_manually, Captain 12 Dec 13:22 AEDT)',
                    now='; '.join(sorted({x[0] for x in mp})) or 'NOWHERE', evidence=('; '.join(dict.fromkeys(x[1] for x in mp)) or (uses or re.sub(r'\s+', ' ', txt)[:140])),
                    graded='; '.join(sorted({x[2] for x in mp})) or 'no', last='-', fneed='-', frun='-',
                    status=('NOWHERE' if not mp else ('REFUSED-PER-PR' if all('REFUSED' in x[0] for x in mp) else ('COVERED' if any('REFUSED' not in x[0] and not x[0].startswith('HAND') for x in mp) else 'HAND-ONLY(ungraded)'))),
                    home=('' if mp else 'a G34 gate or precut step running the same command, or an explicit Captain waiver'))
            add(('cij', wfn, jn), r, section='ci', name=f'{wfn} :: {jn} (job)', kind='ci job', protects=jt[:160], zl=zl(jt, jn),
                before='GitHub Actions', now='; '.join(sorted({x[0] for x in jmaps})) or 'NOWHERE (every step)',
                evidence='-', graded='-', last='-', fneed='-', frun='-',
                status=('NOWHERE' if not jmaps else ('REFUSED-PER-PR' if all('REFUSED' in x[0] for x in jmaps) else ('COVERED' if any('REFUSED' not in x[0] and not x[0].startswith('HAND') for x in jmaps) else 'HAND-ONLY(ungraded)'))), home='')

# ---------------------------------------------------------------- local-gates rows
NOT_ARM = ('scripts/check-vector-wire-conformance.sh', 'scripts/check-full-surface-classification.sh', 'scripts/test-sampleci-memory-dropin.sh', 'scripts/milvus-pymilvus-e2e.sh')
for r, f in lg_rows:
    script, mode = f[0], f[1]; reason = f[4] if len(f) > 4 else ''
    mv = moved_rule(script); legs, ev = [], []
    if script in G34: legs.append('scheduled+pre-cut'); ev.append('G34 ' + ('DB' if script in G34_DB else 'ND'))
    if mode in ('triggered', 'kernel') and not mv: legs.append('per-PR(triggered)'); ev.append('signer arm (diff-triggered)')
    elif mv:
        ev.append('moved-to-cut.txt ' + mv[0] + (' ' + ' '.join(mv[1]) if mv[1] else ''))
        if any(o.startswith('keep-if-edits') for o in mv[1]): legs.append('per-PR(own-files only)')
    hand = [k for k, v in cutready.items() if script in v['text']]
    if hand: ev.append('hand ' + ','.join(hand))
    run, ok = last_gate(script)
    if mode == 'excluded': status = 'EXCLUDED(by its row)'
    elif not legs: status = 'NOWHERE' if not hand else 'HAND-ONLY(ungraded)'
    elif legs == ['per-PR(own-files only)']: status = 'NOWHERE(except own-file PRs)'
    elif script in G34 and not ok: status = 'LAUNCHED-NOT-PROVEN'
    else: status = 'COVERED'
    before = ('per-PR gaterow (NOT-ARM: real cargo)' if script in NOT_ARM else
              ('per-PR arm (diff-triggered; cargo stubbed: a cargo gate ran as its own gaterow)' if mode in ('triggered', 'kernel') else f'not run ({mode})'))
    add(('lg', script, f[2] if len(f) > 2 else ''), r, section='local-gate', name=script, kind=f'local-gates.tsv {mode}', protects=reason[:160],
        zl=zl(script, reason), before=before, now='; '.join(legs) or 'NOWHERE', evidence='; '.join(ev) or '-',
        graded=('yes (g34_grade)' if script in G34 else ('yes (signer arm)' if legs else 'no')), last=run, fneed='-', frun='-',
        status=status, home=('add to G34 (gates34-sched.sh) or precut' if status.startswith(('NOWHERE', 'HAND')) else ''))

# ---------------------------------------------------------------- gate scripts and batteries with no local-gates row
for r in refs:
    for p in sorted(set(glob.glob(os.path.join(wts[r], 'scripts/check-*')) + glob.glob(os.path.join(wts[r], 'scripts/*battery*')))):
        script = os.path.relpath(p, wts[r])
        if script in LG_SCRIPTS or not re.search(r'\.(sh|py)$', script): continue
        callers = [c.split(':', 1)[1] for c in git('grep', '-l', '-F', os.path.basename(script), shas[r], '--', 'scripts', '.github', check=False).splitlines()]
        callers = [c for c in callers if c != script and not c.startswith('scripts/test-')][:4]
        lg_callers = [c for c in callers if c in LG_SCRIPTS or c in G34]
        legs = (['scheduled+pre-cut'] if script in G34 else []) + (['via ' + ','.join(lg_callers)] if lg_callers else [])
        run, ok = last_gate(script)
        status = 'COVERED' if legs else ('NOWHERE(callers not run: ' + ','.join(callers) + ')' if callers else 'NOWHERE')
        add(('gs', script), r, section='gate-script', name=script, kind='gate script (no local-gates row)', protects='-', zl=zl(script),
            before=('via ' + ','.join(lg_callers) if lg_callers else 'not run per PR'), now='; '.join(legs) or 'NOWHERE',
            evidence=', '.join(callers) or '-', graded='yes' if legs else 'no', last=run, fneed='-', frun='-', status=status,
            home=('add a local-gates.tsv row or a G34 entry' if not legs else ''))

# ---------------------------------------------------------------- feature variants and hand pre-cut rows
for g in gated_rows:
    runs = step_rc.get(g['label'], []); real = [x for x in runs if x[2] == '0']; last = (real or runs)[-1] if runs else None
    add(('var', g['label']), refs[0], section='variant-row', name=g['label'], kind='gated-rows.tsv feature variant', protects=g['cmd'][:160],
        zl=zl(g['label'], g['cmd']), before='per-PR when the signer said gated (gatedNNNNN rows)', now='scheduled+pre-cut',
        evidence='gates34-sched.sh g34_variants (gatedcrschedv / gatedcrcutv)', graded='step rc only (g34_vgrade: no per-binary floor)',
        last=(f'{last[0]} {last[1]} rc={last[2]}' if last else '-'), fneed='-', frun='-',
        status='COVERED' if real else 'NOWHERE(0 executed)', home='')
for k, v in cutready.items():
    inp = in_precut(k)
    runs = sorted([x for lab in v['labels'] for x in step_rc.get(lab, [])] + [x for t in [k] for lab in step_rc for x in step_rc[lab] if x[0].startswith(k + '-')], key=lambda x: x[1])
    add(('hand', k), refs[0], section='hand-precut', name=k, kind='cutready-nonbackend row', protects=('; '.join(dict.fromkeys(v['labels'])) or v['text'].split('\n')[0][:160])[:200],
        zl=zl(v['text']), before='pre-cut by hand only (never per PR)', now=('pre-cut' if inp else 'NOWHERE (not in precut-tags.sh)'),
        evidence=f'/tmp/lane_six/cutready-nonbackend.sh run {k}', graded=('yes' if inp else 'no (precut-grade.sh has no case)'),
        last=(f'{runs[-1][0]} {runs[-1][1]} rc={runs[-1][2]}' if runs else '-'), fneed='-', frun='-',
        status=('COVERED' if inp else 'NOWHERE'), home=('' if inp else 'precut-tags.sh v3.1 tag, kind steps (XO 12 Dec)'))

# ---------------------------------------------------------------- Flutter/Dart test dirs, lint ratchets, Playwright
DART_LEGS = [(re.compile(r'^(chat|packages/sampleci_core|packages/ExampleOrg_ui)/'), 'per-PR(triggered)', 'local-gates scripts/check-chat-tests.py (signer arm)', 'yes (signer arm)'),
             (re.compile(r'^frontend/integration_test/'), 'pre-cut', 'crfi queue-X-feit.sh (precut-tags.sh kind steps)', 'yes (steps)'),
             (re.compile(r'^(tools/policy_pulse|tools/demo/alice_coi_injector|packages/policy_stream_client)/'), 'per-PR REFUSED (no runner)', 'signer CI_TOOLS_DESKTOP_RE', 'n/a')]
for r in refs:
    dirs = collections.Counter(); ratchets = []
    for path in glob.glob(os.path.join(wts[r], '**/*_test.dart'), recursive=True):
        rel = os.path.relpath(path, wts[r])
        if any(x in rel for x in ('/.dart_tool/', '.flutter-pub-cache', '/build/', '/node_modules/')): continue
        m = re.match(r'^(.*?/(?:test|integration_test|test_driver))/', rel)
        dirs[m.group(1) if m else os.path.dirname(rel)] += 1
        if re.search(r'ratchet|/lint/', rel): ratchets.append(rel)
    for path in glob.glob(os.path.join(wts[r], 'e2e/**/*.spec.ts'), recursive=True):
        dirs['e2e (Playwright)'] += 1
    for dname, n in dirs.items():
        leg = next(((now, ev, gr) for rx, now, ev, gr in DART_LEGS if rx.match(dname + '/')), None)
        hand = [k for k, v in cutready.items() if dname.split('/')[0] in v['text'] and ('flutter test' in v['text'] or 'queue-X-fe' in v['text'])]
        if dname.startswith('e2e'): leg = None
        st = 'COVERED' if leg and 'REFUSED' not in leg[0] else ('REFUSED-PER-PR' if leg else ('HAND-ONLY(ungraded)' if hand else 'NOWHERE'))
        add(('dartdir', dname), r, section='flutter-test', name=dname, kind=f'test directory ({n} files)', protects=dname, zl='no',
            before=('per-PR when triggered' if leg and leg[0].startswith('per-PR(') else 'not per PR'),
            now=(leg[0] if leg else ('HAND pre-cut ' + ','.join(hand) if hand else 'NOWHERE')),
            evidence=(leg[1] if leg else ('/tmp/lane_six/cutready-nonbackend.sh ' + ','.join(hand) if hand else ('Playwright: no train row (CLAUDE.md §13)' if dname.startswith('e2e') else 'no train row runs it'))),
            graded=(leg[2] if leg else 'no'), last='-', fneed='-', frun='-', status=st,
            home=('' if st == 'COVERED' else 'precut tag (kind steps) running flutter test in this directory'))
    for rel in ratchets:
        leg = next(((now, ev, gr) for rx, now, ev, gr in DART_LEGS if rx.match(rel)), None)
        hand = [k for k, v in cutready.items() if rel.split('/')[0] in v['text'] and ('flutter test' in v['text'] or 'queue-X-fe' in v['text'])]
        st = 'COVERED' if leg else ('HAND-ONLY(ungraded)' if hand else 'NOWHERE')
        add(('ratchet', rel), r, section='flutter-test', name=rel, kind='frontend lint ratchet', protects=rel, zl=zl(rel),
            before=('per-PR when triggered' if leg else 'not per PR'), now=(leg[0] if leg else ('HAND pre-cut ' + ','.join(hand) if hand else 'NOWHERE')),
            evidence=(leg[1] if leg else '-'), graded=(leg[2] if leg else 'no'), last='-', fneed='-', frun='-', status=st,
            home=('' if leg else 'precut tag running flutter test for its package'))

# ================================================================================================ write
def group(r):
    s = r['status']; nw = s.startswith('NOWHERE'); ung = s.startswith(('HAND-ONLY', 'LAUNCHED-NOT-PROVEN', 'REFUSED'))
    if s == 'SETUP': return 9
    if r['section'] == 'ci': return 1 if nw else (4 if ung else 6)
    if nw and r['zl'] == 'yes': return 0
    if nw: return 2
    if ung or s == 'COULD-NOT-LOOK': return 3
    return 6


GN = {0: '1-NOWHERE+zero-leak', 1: '2-CI-NOWHERE', 2: '3-NOWHERE', 3: '4-UNGRADED/HAND/REFUSED', 4: '5-CI-REFUSED/HAND', 6: '6-covered', 9: '7-ci-setup'}
items = sorted(rows.items(), key=lambda kv: (group(kv[1]), kv[1]['section'], kv[1]['name']))
cols = ['group', 'status', 'zero_leak_or_security', 'section', 'name', 'kind', 'refs', 'what_it_protects', 'per_pr_before_0800Z',
        'now', 'now_evidence', 'graded', 'last_real_run', 'features_needed', 'features_run', 'proposed_home']
with open(A.out, 'w') as fh:
    fh.write(f'# check-coverage-inventory.tsv {NOW:%Y-%m-%dT%H:%MZ} by {os.path.abspath(__file__)} refs ' +
             ' '.join(f'{short[r]}={shas[r][:10]}' for r in refs) + f' crall={crall_sha} crapi={crapi_sha} CI-DISABLED={CI_DISABLED}\n')
    fh.write('\t'.join(cols) + '\n')
    for k, r in items:
        fh.write('\t'.join(str(x).replace('\t', ' ').replace('\n', ' ') for x in [
            GN[group(r)], r['status'], r['zl'], r['section'], r['name'], r['kind'], ','.join(sorted(r['refs'])), r['protects'],
            r['before'], r['now'], r['evidence'], r['graded'], r['last'], r['fneed'], r['frun'], r['home']]) + '\n')
cnt = collections.Counter(GN[group(r)] for k, r in items)
print('ROWS', len(items), ' '.join(f'{k}={v}' for k, v in sorted(cnt.items())))
if A.baseline and os.path.isfile(A.baseline):
    old = {}
    for l in open(A.baseline):
        if l.startswith(('#', 'group\t')): continue
        p = l.rstrip('\n').split('\t'); old[(p[3], p[4])] = p[1]
    new = [r['name'] for k, r in items if r['status'].startswith('NOWHERE') and not old.get((r['section'], r['name']), '').startswith('NOWHERE')]
    if new: print('NEW-NOWHERE', len(new), ' | '.join(new[:30])); sys.exit(1)
