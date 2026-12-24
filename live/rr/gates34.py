#!/usr/bin/env python3
"""gates34.py (NEW; installs as rr/gates34.py). L6 12 Dec (Captain #3/#4 via optimiser: GATES34). v2 = v1 + Part D (see G34 below).
The per-PR planners' filter for the gates that now run on a schedule (rr/lintcut/gates34-sched.sh: twice a day at the main
and integration tips, and at the cut sha). Callers: rr/autocover.sh, rr/guest-intake.py, /tmp/lane_six/gen-sets.sh,
/tmp/lane_six/gen-gaterows.py (and through it mkset.py / mkset-main.py), rr/named-cover.py, queue-X-l9union.sh (union steps).

Switches (a missing file = today's behaviour exactly; each env var overrides its path, for tests):
  rr/GATES34-SCHEDULED   (GATES34_SCHEDULED_FILE)  per PR, drop check-vector-security-suites.sh, check-bin-target-tests.sh,
                         governance-safety-battery.sh                     log "GATES34-SCHEDULED skip <script> #<PR>"
  rr/GATESC-SCHEDULED    (GATESC_SCHEDULED_FILE)   per PR, drop check-sampleci-package-manifest.sh, check-retrieval-eval.sh/.py,
                         and check-api-only-build.sh + the feature-variant (gated) rows ONLY where signer_says_gated() says
                         "no" (today it says "unknown" = keep, today's behaviour)     log "GATESC-SCHEDULED skip <script> #<PR>"
  rr/CLIPPY-AT-CUT       (CLIPPY_AT_CUT_FILE)      per PR, no T:clippy-<crate> steps          log "CLIPPY-AT-CUT skip ..."
A "+--self-test" token is never dropped (cheap, and not what moved). A dropped gate is KEPT when:
  (b1) the PR is listed in rr/CUT3-KEEP.txt (L9's file, "<PR> # why"; CUT3_KEEP_FILE overrides; missing = nothing listed)
                                                                  log "GATES34-KEPT <script> #<PR> (keep-list)"
  (b2) the PR's diff edits the gate's own suite: the script itself, and for check-vector-security-suites.sh its helper, manifest
       and checker plus every `run` row's test file (tests/<target>.rs or tests/<target>/) or, for a lib row, the crate's src/;
       for governance-safety-battery.sh every repo file the battery names (gate scripts, both_halves_matrix.py) plus
       sample_project-iceberg's cred_mint_proxy.rs and its loadtable_mint_failclosed test; read AT THE HEAD
                                                                  log "GATES34-KEPT <script> #<PR> (edits its own suite)"
  (b3) the changed files cannot be read: kept, fail toward running  log "GATES34-KEPT <script> #<PR> (changed files unreadable)"
Changed files = git diff merge-base(base, head)..head in the dev clone; no base given = the nearer of origin/main and
origin/integration/ExampleOrg-agents (fewest commits from the merge-base to the head). A head missing from the clone is fetched once.
CLI:  gates34.py filter <PR> <head40> <base-ref|-> <token>...   -> "LOG <line>" lines, then "TOKENS <kept tokens>"
      gates34.py variants <PR> <head40>                         -> "LOG <line>" lines, then "VARIANTS KEEP" or "VARIANTS DROP"
      gates34.py clippy                                         -> exit 0 when CLIPPY-AT-CUT is on, 1 when off
      gates34.py says <PR> <head40> <label>...                  -> "SAYS <label> yes|no|unknown" per label (signer_says_gated;
                                                                   L6 12 Dec, for rr/headgate.sh l6_strip_at_cut keep-if-gated)
In plain English: stop running the slow checks on every pull request, except where the pull request changes those checks."""
import os, re, subprocess, sys

RR = '/var/tmp/example-lane/rr'
CLONE = os.environ.get('GATES34_GIT', '/home/reviewer/src/sample_project6')
INT = 'integration/ExampleOrg-agents'
G34 = ('scripts/check-vector-security-suites.sh', 'scripts/check-bin-target-tests.sh', 'scripts/governance-safety-battery.sh')
# v2, Part D (Captain standing order via the optimiser, both branches): the share-cap guard and the four always-run arm gates
# are scheduled too. Their own files: the share-cap guard = its script + its local-gates.tsv trigger glob (the code it guards);
# the four = each script + every repo path its text names. check-vector-ux-acceptance.py runs only as --self-test, so its
# self-test token is filtered too (every other +--self-test token is still never dropped).
G34 = G34 + ('scripts/check-share-cap-guard.sh', 'scripts/config-safety-battery.sh', 'scripts/check-gate-nonvacuity-floors.sh',
             'scripts/test-secrets-off-argv-s13y.sh', 'scripts/check-vector-ux-acceptance.py')
NAMED_OWN = ('scripts/config-safety-battery.sh', 'scripts/check-gate-nonvacuity-floors.sh', 'scripts/test-secrets-off-argv-s13y.sh',
             'scripts/check-vector-ux-acceptance.py')
SELFTEST_MOVED = ('scripts/check-vector-ux-acceptance.py',)
GC = ('scripts/check-sampleci-package-manifest.sh', 'scripts/check-retrieval-eval.sh', 'scripts/check-retrieval-eval.py')
GC_HOOKED = ('scripts/check-api-only-build.sh',)
VEC_FIXED = ('scripts/vector-security-suites.py', 'scripts/vector-security-suites.tsv', 'scripts/check-vector-security-suite-manifest.py')
BAT_FIXED = ('backend/crates/sample_project-iceberg/src/cred_mint_proxy.rs',)
BAT_SKIP = {'scripts/local-gates.tsv', 'scripts/test-lane.sh'}   # shared by every gate: an edit there is not an edit of the battery


def sw(env, name):
    return os.path.exists(os.environ.get(env) or f'{RR}/{name}')


def g34_on(): return sw('GATES34_SCHEDULED_FILE', 'GATES34-SCHEDULED')
def gc_on(): return sw('GATESC_SCHEDULED_FILE', 'GATESC-SCHEDULED')
def clippy_on(): return sw('CLIPPY_AT_CUT_FILE', 'CLIPPY-AT-CUT')


def keep_list():
    """PR numbers in CUT3-KEEP.txt ("<PR> # why"; '#' lines are comments). Missing or unreadable = nothing listed."""
    try:
        txt = open(os.environ.get('CUT3_KEEP_FILE') or f'{RR}/CUT3-KEEP.txt').read()
    except OSError:
        return set()
    return {m.group(1) for l in txt.splitlines() for m in [re.match(r'^\s*(\d{3,6})\b', l)] if m}


_GD = {}


def gated_decide(pr, head):
    """L9's signer_says_gated() via its read-only CLI (signer 578f0de7, 12 Dec 08:45Z): {label: 'KEEP'|'DROP'}, or None when it
    cannot decide (rc != 0, GATED-DECIDE UNKNOWN, no OK line, bad head). Cached per PR:head for this process."""
    k = f'{pr}:{head}'
    if k in _GD:
        return _GD[k]
    d = None
    if re.fullmatch(r'[0-9a-f]{40}', head or '') and re.fullmatch(r'[0-9]{4,6}', str(pr)):
        try:
            r = subprocess.run(['python3', os.environ.get('L9_AUTOSIGN', '/var/tmp/lane-nine/autosign-l9.py'), '--gated-decide', k],
                               capture_output=True, text=True, timeout=180)
            lines = r.stdout.splitlines()
            if r.returncode == 0 and 'GATED-DECIDE OK' in lines:
                d = {}
                for ln in lines:
                    w = ln.split()
                    if len(w) >= 2 and w[0] in ('KEEP', 'DROP'):
                        d[w[1]] = w[0]
        except Exception:
            d = None
    _GD[k] = d
    return d


def signer_says_gated(pr, head, label=None):
    """Hook (Part C (b)): "yes" (keep per PR) / "no" (scheduled) / "unknown" (keep). L6 12 Dec: asks L9's signer, the same function
    the per-PR grade uses, so the planner and the signer agree. label = one gate (scripts/check-api-only-build.sh); None = the
    feature-variant rows as a set: "no" only when the signer DROPs every variant label it lists."""
    d = gated_decide(pr, head)
    if d is None:
        return 'unknown'
    if label is not None:
        v = d.get(label)
        return 'yes' if v == 'KEEP' else 'no' if v == 'DROP' else 'unknown'
    var = {k: v for k, v in d.items() if not k.startswith('scripts/')}
    if not var:
        return 'unknown'
    return 'yes' if any(v == 'KEEP' for v in var.values()) else 'no'


def git(*a, check=False):
    r = subprocess.run(['git', '-C', CLONE, *a], capture_output=True, text=True, timeout=120)
    return r.stdout if (r.returncode == 0 or not check) else None


def have(sha):
    return subprocess.run(['git', '-C', CLONE, 'cat-file', '-e', f'{sha}^{{commit}}'], capture_output=True).returncode == 0


def changed_files(head, base=None):
    """The PR's changed paths, or None when they cannot be read (fail toward running)."""
    try:
        if not have(head) and os.environ.get('GATES34_NOFETCH') != '1':
            subprocess.run(['git', '-C', CLONE, 'fetch', '-q', 'origin', head], capture_output=True, timeout=90)
        if not have(head):
            return None
        bases = [base] if base else [f'origin/main', f'origin/{INT}']
        best = None
        for b in bases:
            mb = (git('merge-base', b, head, check=True) or '').strip()
            if not re.fullmatch(r'[0-9a-f]{40}', mb):
                continue
            n = int((git('rev-list', '--count', f'{mb}..{head}', check=True) or '0').strip() or 0)
            if best is None or n < best[0]:
                best = (n, mb)
        if best is None:
            return None
        out = git('diff', '--name-only', best[1], head, check=True)
        return None if out is None else [l for l in out.splitlines() if l]
    except Exception:
        return None


def suite_paths(script, head):
    """(exact paths, path prefixes) whose edit counts as editing this gate's own suite, read at the head."""
    ex, pre = {script}, set()
    if script == 'scripts/check-vector-security-suites.sh':
        ex |= set(VEC_FIXED)
        for l in (git('show', f'{head}:scripts/vector-security-suites.tsv') or '').splitlines():
            c = l.split('\t')
            if l.startswith('#') or len(c) < 4 or c[3] != 'run':
                continue
            d = f'backend/crates/{c[0]}'
            if c[1] == 'test':
                ex.add(f'{d}/tests/{c[2]}.rs'); pre.add(f'{d}/tests/{c[2]}/')
            elif c[1] == 'lib':
                pre.add(f'{d}/src/')
    elif script == 'scripts/check-share-cap-guard.sh':
        globs = []
        for l in (git('show', f'{head}:scripts/local-gates.tsv') or '').splitlines():
            c = l.split('\t')
            if len(c) >= 3 and c[0] == script and c[2].startswith('glob:'):
                globs += [x.strip() for x in c[2][5:].split(',') if x.strip()]
        return ex, pre, globs
    elif script == 'scripts/check-sampleci-package-manifest.sh':
        # the signer keeps this gate per PR for the same files (autosign-l9.py PKG_MANIFEST_KEEP): 24 Dec 2026, #89157 and #89464
        # edited the .tsv, no row was ever placed, and the signer refused both for hours
        ex.add('deploy/sampleci/package-manifest.tsv')
        pre |= {'scripts/check-sampleci-package-manifest', 'scripts/test-check-sampleci-package-manifest'}
    elif script in NAMED_OWN:
        t = git('show', f'{head}:{script}') or ''
        ex |= set(re.findall(r'(?:scripts|Documentation|deploy|docs|\.claude|chat|frontend|backend|tools|reports)/[A-Za-z0-9_./-]+\.[A-Za-z0-9]+', t)) - BAT_SKIP
    elif script == 'scripts/governance-safety-battery.sh':
        ex |= set(BAT_FIXED)
        t = git('show', f'{head}:{script}') or ''
        ex |= {p for p in re.findall(r'(?:scripts|chat|deploy|backend|tools)/[A-Za-z0-9_./-]+\.(?:sh|py|rs|tsv|json)', t)} - BAT_SKIP
        for p in (git('ls-tree', '-r', '--name-only', head, 'backend/crates/sample_project-iceberg/tests/') or '').splitlines():
            if 'loadtable_mint_failclosed' in p:
                ex.add(p)
    return ex, pre, []


def glob_hit(f, globs):
    """local-gates.tsv glob list: a path matches when it matches a positive glob and no '!' one (fnmatch: * crosses /)."""
    import fnmatch
    pos = [x for x in globs if not x.startswith('!')]; neg = [x[1:] for x in globs if x.startswith('!')]
    return any(fnmatch.fnmatch(f, x) for x in pos) and not any(fnmatch.fnmatch(f, x) for x in neg)


def edits_suite(script, head, files):
    ex, pre, globs = suite_paths(script, head)
    return any(f in ex or any(f.startswith(p) for p in pre) or (globs and glob_hit(f, globs)) for f in files)


def filter_tokens(pr, head, base, toks):
    """(kept tokens, log lines). Both switches off = the tokens unchanged and no line."""
    on34, onc = g34_on(), gc_on()
    if not (on34 or onc):
        return list(toks), []
    pr = str(pr).lstrip('#'); keep, logs, files, kl = [], [], 'unread', None
    for t in toks:
        s = t.split('+')[0]
        if (t.endswith('+--self-test') and s not in SELFTEST_MOVED) or not ((on34 and s in G34) or (onc and (s in GC or s in GC_HOOKED))):
            keep.append(t); continue
        tag = 'GATES34' if s in G34 else 'GATESC'
        if s in GC_HOOKED:
            v = signer_says_gated(pr, head, s)
            if v != 'no':
                logs.append(f'{tag}-KEPT {s} #{pr} (signer_says_gated={v}: per PR as today)'); keep.append(t); continue
        if kl is None:
            kl = keep_list()
        if pr in kl:
            logs.append(f'{tag}-KEPT {s} #{pr} (keep-list)'); keep.append(t); continue
        if files == 'unread':
            files = changed_files(head, None if base in (None, '', '-') else base)
        if files is None:
            logs.append(f'{tag}-KEPT {s} #{pr} (changed files unreadable)'); keep.append(t); continue
        if edits_suite(s, head, files):
            logs.append(f'{tag}-KEPT {s} #{pr} (edits its own suite)'); keep.append(t); continue
        logs.append(f'{tag}-SCHEDULED skip {s} #{pr}')
    return keep, logs


def variants_keep(pr, head):
    """(keep the per-PR feature-variant rows?, log lines). GATESC off, or the hook not "no": keep (today)."""
    pr = str(pr).lstrip('#')
    if not gc_on():
        return True, []
    v = signer_says_gated(pr, head)
    if v != 'no':
        return True, [f'GATESC-KEPT feature-variants #{pr} (signer_says_gated={v}: per PR as today)']
    if pr in keep_list():
        return True, [f'GATESC-KEPT feature-variants #{pr} (keep-list)']
    return False, [f'GATESC-SCHEDULED skip feature-variants #{pr}']


def main(a):
    if len(a) >= 1 and a[0] == 'clippy':
        return 0 if clippy_on() else 1
    if len(a) >= 4 and a[0] == 'filter':
        k, logs = filter_tokens(a[1], a[2], a[3], a[4:])
        for l in logs: print('LOG', l)
        print('TOKENS', ' '.join(k)); return 0
    if len(a) >= 4 and a[0] == 'says':   # L6 12 Dec (strip-at-cut keep-if-gated, rr/headgate.sh): ONE signer read, one line per label
        for lb in a[3:]: print('SAYS', lb, signer_says_gated(a[1], a[2], lb))
        return 0
    if len(a) == 3 and a[0] == 'variants':
        k, logs = variants_keep(a[1], a[2])
        for l in logs: print('LOG', l)
        print('VARIANTS', 'KEEP' if k else 'DROP'); return 0
    print(__doc__.split('CLI:')[1].split('In plain')[0], file=sys.stderr); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
