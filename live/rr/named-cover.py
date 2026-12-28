#!/usr/bin/env python3
"""named-cover.py <PR> <head40> <base-ref-or-sha> [--clone DIR]  (L6 11 Dec 14:4xZ; XO MAJOR after the Captain's no-whole-crate order)
Prints the NAMED-program steps that cover what a change touched, one rows-run step per line ("T:<label>|<cmd>"), so the
cover loop and the guest launcher can launch them instead of the dropped whole-crate tests-lane gate. Rules are L9's
signer rules (autosign-l9.py t_own/t_unit_tested, FEATURE-GATE, MUST-RUN, CLIPPY; L9 to L6 11 Dec 14:3xZ):
  Rust crate (backend/crates/<c>, tools/<c>): cargo test -p <c> --test <every top-level tests/*.rs the change adds or edits>;
    when none, up to 3 ungated tests/*.rs that name a changed src file's stem, else --lib. Features = the #![cfg(feature)]
    gates of the named programs. Plus one cargo clippy -p <c> --all-targets [--features] -- -D warnings when a .rs changed.
  frontend/, chat/: flutter test on the test files the change adds or edits plus every test file that imports a changed
    lib/ file (package:<name>/<path>); the command names "<dir>/" (the signer's @@UC) and must print "All tests passed!".
  Nothing whole-crate, never scripts/check-tests-lane.sh. Prints "NAMED-COVER-NONE <why>" on stderr when nothing applies.
In plain English: work out which test programs exercise the files this change touched, and run only those."""
import os, re, subprocess, sys
CAC = os.path.exists(os.environ.get('CLIPPY_AT_CUT_FILE') or '/var/tmp/example-lane/rr/CLIPPY-AT-CUT')   # L6 12 Dec (Captain #3/#4 via optimiser: GATES34)
a = [x for x in sys.argv[1:] if not x.startswith('--')]; C = '/home/reviewer/src/sample_project6'
if '--clone' in sys.argv: C = sys.argv[sys.argv.index('--clone') + 1]; a = [x for x in a if x != C]
pr, H, B = a[0], a[1], a[2]
g = lambda *x: subprocess.run(['git', '-C', C] + list(x), capture_output=True, text=True)
mb = g('merge-base', B, H).stdout.strip()
if not re.fullmatch(r'[0-9a-f]{40}', mb): sys.exit(f'NAMED-COVER-ERROR merge-base {B[:12]} {H[:8]} unreadable')
files = [l for l in g('diff', '--name-only', '--diff-filter=AMR', mb, H).stdout.split('\n') if l]
show = lambda p: g('show', f'{H}:{p}').stdout
ls = lambda d: [l for l in g('ls-tree', '--name-only', f'{H}:{d}').stdout.split('\n') if l]
FL = ('set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | '
      'grep 3.44.2 > /dev/null || { echo NO-FLUTTER-3.44.2; exit 7; }')
# L6 14 Dec (L9: #86546 s1323_5d is #![cfg(all(feature = "iceberg", feature = "test-license-injection"))]; the single-feature
# regex read it as ungated and needs() gave tli only, so its nextest binary compiled empty): any file-level cfg naming a feature is a gate.
def gate(path):
    t = show(path); m = re.search(r'^#!\[cfg\(feature\s*=\s*"([^"]+)"\)\]', t, re.M)
    if m: return m.group(1)
    m = re.search(r'^#!\[cfg\(([^\n]*)\)\]', t, re.M); return m.group(1) if m and re.search(r'\bfeature\s*=', m.group(1)) else None
# Optimiser 12 Dec (XO, false REDs fleet-wide: cover16191g1281 #86191 11e42582 T:sample_project-api-named rc=101, 14 of 15 "DIRECTIVE #3:
# the full-features license must apply ... Run with --features test-license-injection"; same file, same head, GREEN under L4's
# [test-hooks,tli]): a named program that uses the archiving harness or calls apply_full_license_and_assert needs the
# test-license-injection feature at RUNTIME though it has no #![cfg(feature)] line. A program that uses neither gets nothing extra.
# L6 12 Dec (XO; L4's find at #86191 11e42582): retrieval_quality_eval_tests and retrieval_quality_eval_tier_r_tests reach the licence ONLY
# through `mod retrieval_eval_common;` (its mod.rs calls apply_full_license_and_assert), so name that module here. Deliberately NOT a
# follow-every-`mod x;` rule: tests/common/mod.rs also mentions the archiving harness, and following it would put tli on nearly every program.
LICENSE_USE = re.compile(r'\bapply_full_license_and_assert\b|\barchiving_harness\b|\bseed_archiving_env\b|\barchiving_env\b|\bretrieval_eval_common\b')
# L6 12 Dec (observer YES 04:45 AEDT follow-up): ITEM-level gates too. A #[cfg(feature = "x")] (or all(...)/any(...) of features) on a
# fn/mod inside a named program compiles that item OUT unless the row enables x, so the row passes on "running 0 tests" for it.
# Every feature named in a #[cfg(...)] attribute is added, except one under not(...) (enabling it would compile the item out) and
# one the crate does not declare ([features] key or optional dependency): cargo refuses an unknown --features name, and an
# undeclared one can never be on. The file-level #![cfg(feature)] gate keeps its old unconditional reading.
def cfg_feats(t):
    t = re.sub(r'//[^\n]*', '', t); fs = set()
    for m in re.finditer(r'#!?\[cfg\(', t):   # L6 14 Dec: the file-level #![cfg(all(...))] too (see gate())
        i, st, word, depth = m.end(), [], '', 1
        while i < len(t) and depth:
            ch = t[i]
            if ch == '(': st.append(word.strip()); word = ''; depth += 1
            elif ch == ')': depth -= 1; st and st.pop(); word = ''
            elif ch == '"':
                j = t.find('"', i + 1); lit = t[i + 1:j] if j > i else ''
                if re.search(r'\bfeature\s*=\s*$', word) and 'not' not in st: fs.add(lit)
                i = j if j > i else len(t); word = ''
            elif ch == ',': word = ''
            else: word += ch
            i += 1
    return fs
def declared(cd):
    try:
        import tomllib; d = tomllib.loads(show(cd + '/Cargo.toml'))
    except Exception: return set()
    opt = {k for sec in ('dependencies', 'dev-dependencies') for k, v in d.get(sec, {}).items() if isinstance(v, dict) and v.get('optional')}
    return set(d.get('features', {})) | opt
# XO 13 Dec ~01:4xZ (L1's W1 tripwire group table: 71 of the window's 81 lines were a ROW feature gap, not code): a golden
# recorded with the whole API suite's features (dev-mock-storage, provenance-topology, ...) runs with the head's ci.yml
# sample_project-api FEATURES line, the set crall and check-tests-lane --all use, so a row-config gap never reads as a code red.
CI_SUITE_PROGS = {'pr_2026_12_08_w1_off_is_main_tripwire_tests'}
def ci_api_features():
    y = show('.github/workflows/ci.yml')
    m = re.search(r'- name: cargo test -p sample_project-api [^\n]*\n(?:(?![ \t]*- name:)[^\n]*\n)*?[ \t]*FEATURES="([^"]+)"', y)
    if m: return set(m.group(1).split(','))
    # L6 13 Dec (XO INT RED #20, recipe owner L6): at a fold head ci.yml sets FEATURES as the JOB's env key
    # (`      FEATURES: s3,azure,...`, before the `- name: cargo test -p sample_project-api` step), not as FEATURES="..." inside the
    # step, so the regex above found nothing and the W1 tripwire step built with cluster-mode,test-license-injection only
    # (l6w1016058 at c7692a97: no dev-mock-storage -> NoDaemonClient -> 503 -> 71 "<varies>" diffs). Read the nearest
    # FEATURES env key above that step inside the same job (a job header is a 2-space-indented `name:` line).
    st = re.search(r'^[ \t]*- name: cargo test -p sample_project-api\b', y, re.M)
    if not st: return set()
    hdrs = [h.end() for h in re.finditer(r'^  [A-Za-z0-9_-]+:[ \t]*$', y[:st.start()], re.M)]
    job = y[(hdrs[-1] if hdrs else 0):st.start()]
    envs = re.findall(r'^[ \t]+FEATURES:[ \t]*["\']?([A-Za-z0-9_,-]+)["\']?[ \t]*$', job, re.M)
    return set(envs[-1].split(',')) if envs else set()
def needs(path):
    t = show(path); m = re.search(r'^#!\[cfg\(feature\s*=\s*"([^"]+)"\)\]', t, re.M)
    fs = {m.group(1)} if m else set()
    cd = path.split('/tests/')[0]; fs |= cfg_feats(t) & declared(cd)
    if LICENSE_USE.search(t): fs.add('test-license-injection')
    if os.path.basename(path)[:-3] in CI_SUITE_PROGS: fs |= ci_api_features() & declared(cd)
    fs |= req_feats(cd, os.path.basename(path)[:-3])
    return fs
# L6 18 Dec (L9: #87537 l6one T:sampleci-gss-named rc=101 at a4fdc6e2 = NO DATA, not a test red): sampleci-gss declares its three
# s87 programs with a Cargo.toml [[test]] required-features = ["test-support"] and no #![cfg(feature)] line, so needs() found
# no feature and cargo refused the step ("target ... requires the features: test-support") before running a test. Read the
# [[test]] entry for this program (by name, or by path tests/<stem>.rs) at THIS sha and add its required-features.
def req_feats(cd, stem):
    try:
        import tomllib; d = tomllib.loads(show(cd + '/Cargo.toml'))
    except Exception: return set()
    out = set()
    for e in d.get('test', []) or []:
        if not isinstance(e, dict): continue
        if e.get('name') == stem or os.path.basename(str(e.get('path', '')))[:-3] == stem:
            out |= set(e.get('required-features', []) or [])
    return out
# L6 14 Dec (XO 07:44 URGENT, staged nextest-v1; install-first, observer reviews): sample_project-api's named step runs under
# nextest-lanes, as the suite does (one process and one fresh lane per test), so a green or red no longer depends on which
# other tests shared the process or ran before it. Pre-fold sha: -E 'binary(=<stem>) | ...'. Fold sha (tests/fold/groups.tsv):
# the stem is a module inside an api_NN program, so -E '(binary(=api_NN) & (test(/^<stem>::/) | ...)) | ...', mapped by
# rr/fold-translate.sh map at THIS sha (L6_FOLD_TX_SH overrides). The full log stays on the host (RAW=, the signer's collector
# reads it for nextest PASS ids); the row log gets FAIL lines, Starting and Summary. A map refusal (or any error) falls back
# to the old cargo step, which the placement-time fold translator then rewrites or refuses as before (NEXTEST-FALLBACK in
# autocover.log). The W1 F14 tripwire step and every other crate are unchanged. NAMED_NX_SLOTS overrides the slot count
# (default: one per stem, at most 4). In plain English: the API's named tests now run the way the full suite runs them.
# Optimiser 24 Dec (observer YES 12:35 AEDT, the Captain's 6 Dec "test only what has changed"; #88803): the --lib step ran with no
# feature, so when the edited src file is behind one (`#[cfg(feature = "mcp-server")] pub mod audit_tool;` in lib.rs) its unit tests
# compiled to nothing and the signer refused the head for a row nobody places. src_feats gives the features on the `mod` lines from
# the crate root down to src/<r>, plus the file's own #![cfg(...)] line. A mod line it cannot find adds nothing (as before);
# sample_project-api is left as it was. In plain English: when a change edits code behind a switch, turn the switch on to test it.
def src_feats(cd, r, root):
    parts = r[4:-3].split('/'); parts = parts[:-1] if parts[-1] == 'mod' else parts
    dc = declared(cd); parent, d, fs = root, 'src', set()
    for p in parts:
        m = re.search(r'((?:^[ \t]*#\[[^\n]*\][ \t]*(?://[^\n]*)?\n)*)^[ \t]*(?:pub(?:\([^)]*\))?[ \t]+)?mod[ \t]+' + re.escape(p) + r'[ \t]*;', show(f'{cd}/{parent}'), re.M)
        if not m: break
        fs |= cfg_feats(m.group(1)) & dc
        parent = f'{d}/{p}.rs' if p + '.rs' in ls(f'{cd}/{d}') else f'{d}/{p}/mod.rs'; d = f'{d}/{p}'
    m = re.search(r'^#!\[cfg\([^\n]*\)\]', show(f'{cd}/{r}'), re.M)
    return fs | (cfg_feats(m.group(0)) & dc if m else set())
FTX = os.environ.get('L6_FOLD_TX_SH') or '/var/tmp/example-lane/rr/fold-translate.sh'
def nx_log(msg):
    try:
        import time; open(os.environ.get('NAMED_COVER_LOG') or '/var/tmp/example-lane/rr/autocover.log', 'a').write(
            time.strftime('%H:%M:%SZ', time.gmtime()) + f' {msg} #{pr} {H[:8]}\n')
    except OSError: pass
NX_PROGS = []   # NEXTEST-TESTSEL: the test programs the last nx_filter() named, in its own -E order (every unit is binary(=<prog>)...)
def nx_filter(stems):
    """The -E filterset for these stems at H, or None (fold map refused or unreadable: fail back to the cargo form)."""
    NX_PROGS.clear()
    try:
        r = subprocess.run(['bash', FTX, 'map', H] + list(stems), capture_output=True, text=True, timeout=240,
                           env=dict(os.environ, L6_FOLD_GIT=C), stdin=subprocess.DEVNULL)
    except Exception as e: nx_log(f'NEXTEST-FALLBACK fold map raised {type(e).__name__}'); return None
    ln = [l.split() for l in r.stdout.splitlines() if l.startswith('FOLD-MAP')]
    if r.returncode == 0 and len(ln) == 1 and ln[0][:2] == ['FOLD-MAP', 'PRE-FOLD']:
        NX_PROGS.extend(dict.fromkeys(stems)); return ' | '.join(f'binary(={s})' for s in stems)
    mp_ = {l[1]: l[2] for l in ln if len(l) == 3 and l[0] == 'FOLD-MAP'}
    if r.returncode != 0 or set(mp_) != set(stems) or not all(re.fullmatch(r'[A-Za-z0-9_]+', x) for x in list(mp_) + list(mp_.values())):
        nx_log(f'NEXTEST-FALLBACK fold map rc={r.returncode}: ' + ' '.join(' '.join(l) for l in ln)[:200]); return None
    grp = {}
    for s in stems: grp.setdefault(mp_[s], []).append(s)
    parts = []
    for prog, ss in sorted(grp.items()):
        if ss == [prog]: parts.append(f'binary(={prog})'); continue   # a stem the fold left as its own program
        t = ' | '.join(f'test(/^{s}::/)' for s in ss)
        parts.append(f'binary(={prog}) & ' + (t if len(ss) == 1 else f'({t})'))
    NX_PROGS.extend(sorted(grp)); return parts[0] if len(parts) == 1 else ' | '.join(f'({p})' for p in parts)
def nx_testsel():
    """NEXTEST-TESTSEL (optimiser 13 Dec; XO/observer order: install only after signer .59 is live): cargo target selection
    for exactly the programs the -E names (every -E unit is binary(=<prog>) or binary(=<prog>) & test(...)), so cargo builds
    and links only those test programs; -E alone filters what RUNS, after building every test program in the package.
    ' --test <prog>' per program when there are 1..NAMED_NX_TESTSEL_MAX of them (default 32; observer 10:39 AEDT + L9: live .59 credits any number of --test when every one is a program the same -E names);
    more, or NAMED_NX_TESTSEL=0: '' (today's form). The -E and the step label are never changed: the signer credits by them."""
    if os.environ.get('NAMED_NX_TESTSEL', '1') != '1': return ''
    mx = os.environ.get('NAMED_NX_TESTSEL_MAX') or '32'
    if not re.fullmatch(r'[1-9][0-9]?', mx) or not NX_PROGS or len(NX_PROGS) > int(mx): return ''
    if not all(re.fullmatch(r'[A-Za-z0-9_]+', x) for x in NX_PROGS): return ''
    return ''.join(f' --test {x}' for x in NX_PROGS)
def nx_named(pkg, fa, stems):
    fs = nx_filter(stems)
    if fs is None: return None
    ts = nx_testsel()
    k = os.environ.get('NAMED_NX_SLOTS') or str(min(4, len(stems)))
    if not re.fullmatch(r'[1-9][0-9]?', k): return None
    return (f'T:{pkg}-named|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$(mktemp -p $D {H[:8]}-api-XXXXXX.out) || exit 2; '
            f'( ../scripts/nextest-lanes.sh --slots {k} --fresh test -- --locked -p {pkg}{fa}{ts} -E \'{fs}\' --no-fail-fast ) > $R 2>&1; l6r=$?; '
            "echo RAW=$R; grep -aE '^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) \\[' $R | sed -E 's/\\[[^]]*\\]//' | sort -u; "
            "grep -aE '^ *Starting [0-9]+ tests? |^ *Summary \\[|^nextest-lanes: |^error' $R | tail -n 8; (exit $l6r) )")
# The observer, 27 Dec 2026 04:31 AEDT: this file measures time to 0.05 us and is placed on the build machine for no change (4,053 s in one row on
# 28 Dec). Main's daily run on GitHub runs it; a change to the guide's own code runs it once there before landing, by lane 9's one-off line.
NEVER_FILES = {'pr_2026_12_04_s1325_guide_timing_tests'}
out = []
ORT_MP = set()  # L6 16 Dec: manifest paths of tools/ crates that link ort (see ORT_PRE below)
crates = {}
for f in files:
    m = re.match(r'^(backend/crates|tools)/([^/]+)/(.*)$', f)
    if m: crates.setdefault(m.group(1) + '/' + m.group(2), []).append(m.group(3))
for cd, rel in sorted(crates.items()):
    toml = show(cd + '/Cargo.toml'); nm = re.search(r'^name\s*=\s*"([^"]+)"', toml, re.M)
    if not nm: continue
    pkg = nm.group(1); progs = sorted({r[6:-3] for r in rel if re.fullmatch(r'tests/[^/]+\.rs', r)})
    if NEVER_FILES & set(progs): nx_log('NEVER-FILE left out: ' + ' '.join(sorted(NEVER_FILES & set(progs)))); progs = [p for p in progs if p not in NEVER_FILES]
    if cd.startswith('tools/') and re.search(r'^\s*(ort|orp|gline-rs)\s*=', toml, re.M): ORT_MP.add(f'--manifest-path ../{cd}/Cargo.toml ')
    srcs = [r for r in rel if r.startswith('src/') and r.endswith('.rs')]
    if not progs and srcs:
        stems = {re.sub(r'\.rs$', '', s.split('/')[-1]) for s in srcs} - {'mod', 'lib', 'main'}
        cand = [t[:-3] for t in ls(cd + '/tests') if t.endswith('.rs') and t[:-3] not in NEVER_FILES]
        hits = [t for t in cand if not gate(f'{cd}/tests/{t}.rs') and any(re.search(r'\b' + re.escape(s) + r'\b', show(f'{cd}/tests/{t}.rs')) for s in stems)]
        progs = sorted(hits)[:3]
    feats = sorted({x for p in progs for x in needs(f'{cd}/tests/{p}.rs')})
    fa = f' --features {",".join(feats)}' if feats else ''
    # L7 12 Dec (L9 root #84108/#84152): a tools/<x> crate is its own workspace (own Cargo.lock), not a member of backend/'s,
    # where rows run; plain -p <pkg> there fails 'package ID specification ... did not match any packages'. Name its manifest
    # (the signer credits -p and ../tools/<x>/Cargo.toml: autosign-l9.py clippy_covers; hand rows' form, queue-B-l2-c3b.sh:6).
    mp = f'--manifest-path ../{cd}/Cargo.toml ' if cd.startswith('tools/') else ''
    if progs:
        # XO 13 Dec ~05:5xZ (ruling 2, W1 golden re-recorded under the shipped set, #86424): a CI_SUITE_PROGS program whose file at
        # THIS head names cluster-mode in its //! header (the F14 golden) runs in its OWN step under ci.yml's FEATURES plus
        # cluster-mode; the other programs keep exactly the step and features they had (feats above, unchanged). A head whose file is
        # the old F13 golden keeps the old single step, so the switch follows the golden per head. In plain English: the tripwire
        # runs under the set its golden was recorded with, and nothing else moves.
        tw = [p for p in progs if p in CI_SUITE_PROGS and 'cluster-mode' in declared(cd)
              and re.search(r'^//!.*\bcluster-mode\b', show(f'{cd}/tests/{p}.rs'), re.M)]
        rest = [p for p in progs if p not in tw]
        if rest:
            nx = nx_named(pkg, fa, rest) if pkg == 'sample_project-api' and not mp else None
            out.append(nx or f'T:{pkg}-named|( @TL@ cargo test --locked --no-fail-fast {mp}-p {pkg}{fa} ' + ' '.join('--test ' + p for p in rest) + ' -- --test-threads=1 )')
        for p in tw:
            f14 = sorted(needs(f'{cd}/tests/{p}.rs') | ((ci_api_features() | {'cluster-mode'}) & declared(cd)))
            out.append(f'T:{pkg}-w1-tripwire-f14-named|( @TL@ cargo test --locked --no-fail-fast {mp}-p {pkg} --features {",".join(f14)} --test {p} -- --test-threads=1 )')
    elif srcs:
        # L7 12 Dec: a bin-only crate (tools/sampleci-ctl: src/main.rs, no lib target) fails --lib ('no library targets found');
        # its unit tests are in the binary, so --bins (the signer credits the unittests binaries that ran: t_unit_tested).
        sel = '--lib' if ('lib.rs' in ls(cd + '/src') or re.search(r'^\[lib\]', toml, re.M)) else '--bins'
        sf = [] if pkg == 'sample_project-api' else sorted({x for r in srcs for x in src_feats(cd, r, 'src/lib.rs' if sel == '--lib' else 'src/main.rs')})
        sa = f' --features {",".join(sf)}' if sf else ''
        out.append(f'T:{pkg}-lib|( @TL@ cargo test --locked --no-fail-fast {mp}-p {pkg}{sa} {sel} -- --test-threads=1 )')
    # L6 12 Dec (Captain #3/#4 via optimiser: GATES34): with rr/CLIPPY-AT-CUT (CLIPPY_AT_CUT_FILE overrides) no per-PR clippy step (the cut lints the workspace).
    # The decision goes to autocover.log (NAMED_COVER_LOG overrides), never to stdout or stderr: the caller turns every
    # output line into a row step. Absent: as before.
    if any(r.endswith('.rs') for r in rel):
        if CAC:
            try:
                import time; open(os.environ.get('NAMED_COVER_LOG') or '/var/tmp/example-lane/rr/autocover.log', 'a').write(
                    time.strftime('%H:%M:%SZ', time.gmtime()) + f' CLIPPY-AT-CUT skip T:clippy-{pkg} #{pr} {H[:8]}\n')
            except OSError: pass
        else:
            out.append(f'T:clippy-{pkg}|cargo clippy --locked {mp}-p {pkg} --all-targets{fa} -- -D warnings')
for d in ('frontend', 'chat'):
    rel = [f[len(d) + 1:] for f in files if f.startswith(d + '/')]
    if not rel: continue
    nm = re.search(r'^name:\s*(\S+)', show(d + '/pubspec.yaml'), re.M); pk = nm.group(1) if nm else d
    # L6 23 Dec (XO order; observer merge-bar question, #88692): the change's OWN added or edited test files (--diff-filter=AMR, so
    # each exists at the head) always come first and are never cut; only the importer set (tests that import a changed lib file)
    # is capped at 60 (so a pick is always the old pick or a superset of it). Before this, sorted(own | importers)[:60] cut #88692's own new
    # test/chat/pr_2026_12_22_denial_turn_stays_saved_loop_test.dart (position 62 of 217), so no row ever ran it and it merged red.
    own = sorted({r for r in rel if r.startswith('test/') and r.endswith('_test.dart')})
    imp = set()
    libs = [r[4:] for r in rel if r.startswith('lib/') and r.endswith('.dart')]
    if libs:
        pat = '|'.join(re.escape(f'package:{pk}/{l}') for l in libs)
        # Optimiser, 25 Dec 2026: the 60 are the tests that import the MOST of the changed files (then by name), not the first 60 by name.
        # 156 of 385 chat changes in 7 days had over 60. Of 9 tests that then went red on main, the order by name had picked 4, this one 8.
        near = {}
        for l in g('grep', '-o', '-E', pat, H, '--', f'{d}/test/').stdout.split('\n'):
            x = l.split(':', 2)
            if len(x) == 3 and x[1].endswith('_test.dart'): near.setdefault(x[1][len(d) + 1:], set()).add(x[2])
        imp = set(near)
    # Optimiser, 25 Dec 2026 (observer yes 13:47 AEDT): equal counts go by the test folder closest to a changed file's folder (leading folders in
    # common, "features" left out), then by name. Same 60. Of three changes whose order let a red through in three days, two are now picked, not one.
    fold = lambda x: [q for q in x.split('/')[:-1] if q != 'features']
    def close(t, dirs=[fold(l) for l in libs]):
        a = fold(t)[1:]
        return max((next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b))) for b in dirs), default=0)
    tests = own + sorted(imp - set(own), key=lambda t: (-len(near[t]), -close(t), t))[:60]
    # L6 12 Dec (XO order, PANEL MAJOR: #86243 and #86232 merged green and turned main red): the frontend named step ALSO runs every
    # whole-tree ratchet test frontend/test/lint/*_test.dart (static scans of lib/, seconds each). The glob is expanded by the row's
    # shell in the worktree at run time, so a lint test added later is picked up; a lint file already in the named list is not run
    # twice. The named list itself is unchanged. Output keeps the s-feu form (/tmp/lane_six/s-feu.txt): [E] blocks, the last 2 lines
    # (flutter's "All tests passed!" or "Some tests failed."), then the failing test names LAST, and the step exits with flutter's rc.
    # chat/ is unchanged. In plain English: every frontend test row now also runs the lint checks that guard the whole app.
    # XO 12 Dec (hardening): if git tracks lint tests here but the glob found none (cwd or glob drift), the step exits 8, never green.
    if tests and d == 'frontend':
        ex = [t for t in tests if re.fullmatch(r'test/lint/[^/]+_test\.dart', t)]
        sk = ('case $fl in ' + '|'.join(ex) + ') continue;; esac; ') if ex else ''
        out.append(f'T:frontend-named-tests|({FL}; cd ../frontend/ && flutter pub get --enforce-lockfile > /dev/null || exit 9; '
                   'fe_lint=; fe_n=0; for fl in test/lint/*_test.dart; do [ -f "$fl" ] || continue; fe_n=$((fe_n+1)); ' + sk + 'fe_lint="$fe_lint $fl"; done; '
                   'echo "FE-LINT-RATCHET $(echo $fe_lint | wc -w) whole-tree lint test(s) from test/lint/*_test.dart:$fe_lint"; '
                   'fe_ls=$(git ls-files -- "test/lint/*_test.dart" 2>/dev/null | wc -l); if [ "$fe_ls" -gt 0 ] && [ "$fe_n" = 0 ]; then '
                   'echo "FE-LINT-RATCHET-EMPTY: git ls-files lists $fe_ls lint test(s) under test/lint but the glob found 0 (cwd or glob drift); not green"; exit 8; fi; '
                   'fo=$(mktemp); flutter test --concurrency=4 ' + ' '.join(tests) + ' $fe_lint > $fo 2>&1; fr=$?; '
                   'grep -a -A12 "\\[E\\]\\$" $fo | head -n 120; echo "-- end:"; tail -n 2 $fo; '
                   'echo "-- failing tests (last, so the row tail keeps them):"; grep -a "\\[E\\]\\$" $fo | sed -E "s#^.*/frontend/##" | sort -u | head -n 30; '
                   'rm -f $fo; exit $fr)')
    elif tests:
        out.append(f'T:{d}-named-tests|({FL}; cd ../{d}/ && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter test --concurrency=4 ' + ' '.join(tests) + ' 2>&1 | tail -n 60)')
# L6 16 Dec (observer 10:20 AEDT ruling, as train manager, install-first): a tools/ crate whose Cargo.toml pulls ort (ort, orp,
# gline-rs) fails to LINK without the fetch-pinned onnxruntime, because ort's download-binaries is off on purpose (#80748):
# "unable to find library -ladd_ort_library_path_or_enable_feature_download-binaries_see_ort_docs", rc=101, 0 tests, which the
# signer reads as the newest red (#86986 f5ccc9b3). Its steps get the same ORT_LIB_LOCATION prefix the gated
# [provenance,gliner-onnx] row carries (rr/gated-rows.tsv). The archive is cached per host user (~/.cache/sampleci/onnxruntime).
ORT_PRE = 'export ORT_LIB_LOCATION=$(bash ../scripts/fetch-pinned-onnxruntime.sh $(rustc -vV | sed -n "s/^host: //p") | tail -1) && echo ORT_LIB_LOCATION=$ORT_LIB_LOCATION && '
for i, st in enumerate(out):
    if 'ORT_LIB_LOCATION' in st or not any(m in st for m in ORT_MP): continue
    hd, _, cmd = st.partition('|')
    out[i] = f'{hd}|( {ORT_PRE}{cmd[2:]}' if cmd.startswith('( ') else f'{hd}|{ORT_PRE}{cmd}'
if not out: print(f'NAMED-COVER-NONE #{pr} {H[:8]}: no crate, frontend or chat file changed', file=sys.stderr); sys.exit(3)
print('\n'.join(out))
