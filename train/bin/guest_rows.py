#!/usr/bin/env python3
"""guest_rows.py: plans a guest change's OWN test rows from the files it changes. DRY mode only: it launches nothing.

A guest is an outside author (guests.author_kind in train/lib: not one of the fleet's own logins, not a robot). Today the
guest arm runs a guest change's STANDARD checks and then nothing starts the change's own tests; lane 6 placed them by hand on 9 Dec 2026.
This program is the missing step's planner (docs/GUEST-ROWS.md; the owner's order of 9 Dec 2026: "guest access to the
train needs to work correctly and smoothly without hand holding").

  plan(files, pr, head, base, ...)  PURE. The table: files changed -> planned rows and notes. No input or output.
  eligible(change, ...)             PURE. May this step act on the change at its present commit, and why not.
  launcher_line(row)                PURE. The line a hand-written launcher of lane 6 would hold for the row, for a
                                    person to compare. It is never run by this program.

Everything else here READS: the train's store (opened read-only), guest intake's admission files, the guest arm's
result files (through train/lib/guests.py, the one reader and the one classifier of them, shared with the status page
and the watchdog), lane 6's one shared definition of a documentation file (rr/docs_no_rows.py, used as it is), lane 6's own
calculator for the feature-gated rows (rr/gated-rows.py, git reads only, no cargo), lane 6's published tests-lane step
(rr/nltl-step.txt), the guest cap (rr/GUEST-CAPS), lane 6's launch records of the rows already green at the commit
(rr/launch), lane 6's clone of the product (git reads only, never a fetch; the product's own feature lists come from
its check-tests-lane.sh --print-features, run in a throwaway folder) and GitHub's file list of a change (one read for
each change and commit, kept in --cache).

It never launches, never writes to GitHub, never writes a file except the one --json names. A file name from a change is
other people's text: it goes into a row only after it passes a strict pattern, because lane 6's commands put those words
into a shell line on the build host. A name that does not pass is LEFT OUT and named in a note.

usage: guest_rows.py [--dry] [--pr N] [--cache DIR] [--json FILE] [--ask-docs] [--base SHA] [--ignore-green]
       guest_rows.py --launch        refused: launching is not built
"""
import argparse
import importlib.util
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))


sys.path.insert(0, os.path.join(HERE, '..', 'lib'))
import guests as GU   # noqa: E402   who is a guest; the guest arm's standard checks: ONE definition, shared with the page and the watchdog

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
ARM_WORKER = GU.ARM_WORKER        # the guest arm's result files ($TRAIN_ARM_WORKER)
CLONE = os.environ.get('TRAIN_PRODUCT_CLONE', '/home/reviewer/src/sample_project6')       # lane 6's clone: read, never fetched into
GH_CWD = os.environ.get('TRAIN_GH_CWD', '/home/reviewer/src/sample_project-bt-skill')      # a clone with the gh login context
GH_REPO = os.environ.get('TRAIN_PRODUCT_REPO', 'ExampleOrg/sample_project')
GH = os.environ.get('TRAIN_GH', 'gh')                # the GitHub command; a test points it at nothing

TRAIN_LABELS = GU.TRAIN_LABELS
MAX_ROWS = 6             # planned rows for ONE change; a row past it is left out and named (the guest cap is another, global limit)
MAX_FE = 40              # test files and folders in one Flutter file row
MAX_FE_CHARS = 8000      # and the joined list stays under this: it travels in the remote command line (lane 6: "about 8 KB")
MAX_TESTS = 40           # test programs in one Rust row
STEP_EACH_MAX = 6        # lane 6: one step for each test program up to six in a crate; above that ONE step for the crate
PATH_MAX = 300           # a path from a change that goes into a row is at most this long; a longer one is left out and named
MAX_GATES = 9            # gate scripts in one gate row (lane 6's launcher header: the remote argument limit)
STEP_MAX = 8192          # at most this much of lane 6's published tests-lane step is read

# Lane 6's launch interface, as its launchers 1475, 1483 and 1490 of 9 Dec 2026 use it and its answers of that day say.
L6_RR = '/var/tmp/example-lane/rr'          # every queue-X command runs from here
T_FE, T_ROWS, T_GATED, T_GATE = 14400, 200, 300, 200     # the `timeout N` in front of each launch command, in seconds
I18N_TESTS = 'test/core/i18n'
# Lane 9, 9 Dec 2026 (the signer at sha 3a54f186eaac): a step label holds no space (it is the third space-separated
# field of the log's "== rc=N <label>" line) and is at most 120 characters (the guest writer cuts labels there).
LABEL_MAX = 120
# Lane 6, 9 Dec 2026: its launchers wrap each step in '...', so a step never holds a single quote; lane 9: nor a double
# quote in its command (the signer finds a step's command up to the first double quote). Lane 6 knows of no length
# limit (its longest steps are about 1.5 KB); a step over this many bytes is refused all the same.
STEP_BYTES_MAX = 4000
# The lock file of a Rust workspace other than the backend's own. Two sources, which agree:
#   - the product's own .github/workflows/security.yml (read 9 Dec 2026 at 1557a6819e, lines 305-358) checks EVERY
#     directory that holds a Cargo.lock (not under target/ or node_modules/) with
#         cargo deny --manifest-path "<dir>/Cargo.toml" check advisories     (backend itself: check advisories licenses bans)
#   - lane 6's hand row for #86108 of 9 Dec 2026 (its launch record rr/launch/yk16108g-1a39d35d-q.json; the row ended
#     green on a build host) ran, from the repo root, with no database, for each of the ten changed workspaces
#         cargo deny --manifest-path $d/Cargo.toml check advisories
#     and for the eight that do not ship
#         cargo metadata --locked --format-version 1 --manifest-path $d/Cargo.toml > /dev/null
# Lane 6's answer of 9 Dec 2026, not verified here: "no database" for these; and that the two tools below are the ones
# that ship.
LOCK_DIR = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}(?:/[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}){0,5}$')
LOCK_ANY = re.compile(r'^(.+)/Cargo\.lock$')
LOCK_NOT = ('target', 'node_modules')     # the workflow leaves these out: build output and fetched packages, not source
MAX_LOCKS = 20           # workspaces in one lock row
# Lane 6's answer of 9 Dec 2026, NOT verified here and with no exact command on record, so nothing is planned for it:
# for the shipping tools it also builds, runs clippy --all-targets and the tests (no database for --lib --bins).
SHIPPING_TOOLS = ('tools/sampleci-ctl', 'tools/sampleci-console')
# The observer's ruling (relayed 9 Dec 2026): these standard checks run only on the merged result (the union check), so
# NOT-RUN in the guest arm is expected for them and is not a gap.
UNION_ONLY = ('scripts/check-consumer-workspaces-compile.sh', 'scripts/check-consumer-workspaces-test.sh', 'scripts/check-integration-targets-compile.sh')
# Lane 6, 9 Dec 2026: "Gate rows: pick <tag> <PR> 1 and SLOTPICK_DB=1 whenever the list holds a script that runs cargo
# tests against PostgreSQL: governance-safety-battery.sh, check-vector-security-suites.sh, check-bin-target-tests.sh.
# DB 0 only for static or no-database scripts (route parity, anchors, fips wording, config-key registry)."
GATE_DB_SCRIPTS = ('governance-safety-battery.sh', 'check-vector-security-suites.sh', 'check-bin-target-tests.sh')
# The Captain's orders of 12 Dec 2026 (the fewest train hours per change, the same rules for guests as for the fleet):
# these checks no longer run per change for anyone. They run before a release cut and twice a day. A change that edits a
# check's own files still runs that check per change. Lint (clippy) moves only while the flag file rr/CLIPPY-AT-CUT exists
# (the signer reads the same flag): deleting the flag brings per-change clippy back.
AT_CUT_NOTE = 'lint and the moved checks run at the release cut (Captain 12 Dec)'
CLIPPY_AT_CUT_FLAG = 'CLIPPY-AT-CUT'       # in RR
# A moved gate script -> the files that are its own (a change to one keeps the gate per change). The first five are the
# signer's CUT3 list with its own-file patterns, word for word (lane 9's autosign-l9.py CUT3_OWN, GRADE_VERSION
# 2026-12-12.15), so a guest is kept per change exactly where the fleet is; the rest are the script, its test and the
# lane script it runs.
AT_CUT_GATES = {
    'scripts/check-vector-security-suites.sh': re.compile(r'scripts/(check-vector-security-suites\.sh|vector-security-suites\.(py|tsv)|check-vector-security-suite-manifest\.py|test-check-vector-security-suites-[A-Za-z0-9_.-]+)'),
    'scripts/check-bin-target-tests.sh': re.compile(r'scripts/(test-)?check-bin-target-tests[A-Za-z0-9_.-]*|backend/(crates/[^/]+/)?src/(bin/.+|main\.rs)'),
    'scripts/governance-safety-battery.sh': re.compile(r'scripts/(governance-safety-battery[A-Za-z0-9_.-]*|e2e/both_halves_matrix\.py|local-gates\.tsv|test-lane\.sh|verify-column-seal-runtime\.sh|verify-cross-rack-durability\.py|verify-sampleci-artifacts\.sh)'),
    'scripts/check-sampleci-package-manifest.sh': re.compile(r'scripts/((test-)?check-sampleci-package-manifest[A-Za-z0-9_.-]*|(test-)?build-sampleci-package[A-Za-z0-9_.-]*|test-sampleci-packages-disc\.sh)|deploy/sampleci/.+|docs/manual/.+'),
    'scripts/check-retrieval-eval.sh': re.compile(r'(?i)scripts/(check-retrieval-eval\.(sh|py)|retrieval_eval_lib\.py|assert-tests-ran\.py)|.*retrieval.*'),
    'scripts/check-api-only-build.sh': re.compile(r'scripts/(test-)?check-api-only-build\.sh'),
    'scripts/check-share-cap-guard.sh': re.compile(r'scripts/(test-)?check-share-cap-guard[A-Za-z0-9_.-]*'),
    'scripts/check-full-surface-classification.sh': re.compile(r'scripts/((test-)?check-full-surface-classification|full-surface-classification-lane)[A-Za-z0-9_.-]*'),
    'scripts/check-vector-wire-conformance.sh': re.compile(r'scripts/(test-)?check-vector-wire-conformance[A-Za-z0-9_.-]*'),
    'scripts/milvus-pymilvus-e2e.sh': re.compile(r'scripts/((test-)?milvus-pymilvus-e2e|check-milvus-pymilvus-e2e-lane)[A-Za-z0-9_.-]*'),
    'scripts/test-sampleci-memory-dropin.sh': re.compile(r'scripts/test-sampleci-memory-dropin[A-Za-z0-9_.-]*'),
}
CUT3_GATES = tuple(list(AT_CUT_GATES)[:5])    # the signer's CUT3 five: rr/CUT3-KEEP.txt ("<PR> # why") keeps them per change
API_ONLY = 'scripts/check-api-only-build.sh'  # also kept when the change touches feature-gated code (the signer's FGATE-AT-CUT)
VECTOR_SUITES = 'scripts/check-vector-security-suites.sh'
# A cfg(feature ...) or cfg_attr(feature ...) at any depth: the signer's FG_CFG_RE, word for word.
FG_CFG_RE = re.compile(r'cfg(?:_attr)?!?\s*\([^\]\n;{]*?\bfeature\b')
# Lane 9's signer, 9 Dec 2026 (its E2E_BROWSER_RE): browser specs and helpers get no build-host row, by ruling.
E2E_BROWSER = re.compile(r'^e2e/(?:standalone|tests|tests-remote)/[^/]+\.spec\.ts$|^e2e/helpers/[^/]+\.ts$')
# Names the signer has rules of its own for (lane 9): a label this planner derives never begins or ends with them.
RESERVED_STARTS, RESERVED_END = ('sampleci-inference', 'sync-mo'), '+self-test'

SHA40 = re.compile(r'^[0-9a-f]{40}$')
SAFE_FE = re.compile(r'^(test|integration_test)(/[A-Za-z0-9_][A-Za-z0-9_.-]*)+$')    # a Flutter test path, relative to frontend/
SAFE_CRATE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,63}$')
SAFE_TEST = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_-]{0,127}$')
SAFE_LABEL = re.compile(r'^[A-Za-z0-9_-]+\[[A-Za-z0-9_,-]+\]$')             # a gated row's label: crate[features]
# A gate script as lane 6's gate command accepts it (queue-X-gaterow.sh refuses anything else itself), and the
# arguments the arm may have recorded after it.
GATE_SCRIPT = re.compile(r'^(scripts|Documentation|deploy|docs|\.claude|keyservice)/[A-Za-z0-9._/-]+\.(sh|py)$')
GATE_ARG = re.compile(r'^[A-Za-z0-9._/-]+$')
PLAIN = re.compile(r'^[A-Za-z0-9_@%+=:,./\[\]#-]+$')
BARE = re.compile(r'^[A-Za-z0-9_@%+=:,./-]+$')
QUOTED_ALWAYS = ('SLOTPICK_TAGHINT', 'L6_FETEST', 'L6_GATED_ONLY')          # lane 6 writes these in quotes every time

# Paths nothing on the train runs. Each is NAMED in a note; none gets a row. (e2e/ has rules of its own: E2E_BROWSER.)
NO_RUN_DIRS = (('.claude/', '.claude'), ('MCP-chrome-testing/', 'MCP-chrome-testing'), ('bench/', 'bench'), ('tests/embed/', 'tests/embed'),
               ('.flutter-pub-cache/', 'lock and manifest files'))
LOCK_NAMES = ('package.json', 'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml', 'uv.lock', 'pyproject.toml', 'poetry.lock',
              'requirements.txt', 'requirements.in', 'Pipfile', 'Pipfile.lock', 'pubspec.yaml', 'pubspec.lock', 'Cargo.toml',
              'Cargo.lock', 'go.mod', 'go.sum', 'Gemfile', 'Gemfile.lock')
WHOLE_BACKEND = ('backend/Cargo.toml', 'backend/Cargo.lock')    # the tests-lane script runs the WHOLE backend on these


# ---------------------------------------------------------------------------------------------------------------------
# Small pure helpers.

def show(name):
    """Pure. Other people's text in a form that is safe to print: as it is when plain, else as a JSON string."""
    s = str(name)
    return s if PLAIN.match(s) else json.dumps(s)


def names(items, most=8):
    """Pure. A list of names for one printed line: the first few, then how many more (the note keeps them all)."""
    items = list(items)
    out = ', '.join(show(x) for x in items[:most])
    return out + (' and %d more' % (len(items) - most) if len(items) > most else '')


def note(kind, text, files=()):
    return {'kind': kind, 'text': text, 'files': list(files)}


def short(crate):
    return crate[len('sample_project-'):] if crate.startswith('sample_project-') and len(crate) > len('sample_project-') else crate


def safe_label(label):
    """Pure. A label this planner derives must never be one of the names the signer has rules of its own for (lane 9,
    9 Dec 2026): none beginning sampleci-inference or sync-mo, none ending +self-test. One that would is changed so it
    cannot. (Every label made here begins a- or b-, so this is a second lock on the same door.)"""
    if label.startswith(RESERVED_STARTS):
        label = 'g-' + label
    if label.endswith(RESERVED_END):
        label = label + '-x'
    return label


def step_label(crate, name=None):
    """Pure. The label of a Rust test step, UNIQUE PER TEST (lane 9: the signer keeps only the newest result for each
    label, so two tests with one label would let a later green hide an earlier red). One test program:
    a-<crate>.<program>; a crate's programs in one step: a-<crate>-tests. A '.' is in no crate name and no program name
    this planner accepts, so two different tests can never give the same text."""
    return safe_label('a-%s.%s' % (crate, name) if name else 'a-%s-tests' % crate)


def gate_stem(token):
    """Pure. The label lane 6's gate command writes for a gate script, without its T: (lane 9: the base name of the
    script, .sh removed, .py kept). The planner never makes a gate label of its own; it uses this only to keep two
    scripts with one label out of one row, and to know a script that is already green."""
    base = token.split('+', 1)[0].rsplit('/', 1)[-1]
    return base[:-3] if base.endswith('.sh') else base


def ere_escape(s):
    """Pure. A label made literal inside the pattern lane 6's gated command matches with."""
    return re.sub(r'([\\\[\](){}.*+?|^$])', r'\\\1', s)


def gate_token(key):
    """Pure. One of the arm's keys -> the word lane 6's gate command takes for it, or None when the key is not a plain
    script path with plain arguments. The arm writes a space between a script and its arguments; the gate command
    wants '+' there, because a space parts one script from the next."""
    if not isinstance(key, str) or '..' in key or not key or key != key.strip():
        return None
    parts = re.split(r'[ +]', key)
    if not GATE_SCRIPT.match(parts[0]) or any(not GATE_ARG.match(a) for a in parts[1:]):
        return None
    return '+'.join(parts)


def crate_dirs(files):
    """Pure. The crate folders (backend/crates/<x>, tools/<x>) that a file list touches, in order, each once."""
    out = []
    for f in files or []:
        m = re.match(r'^((?:backend/crates|tools)/[A-Za-z0-9_.-]+)/.', f)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


def vector_manifest_tests(tsv):
    """Pure. The test-file patterns of the vector suite manifest's 'test' rows (scripts/vector-security-suites.tsv at the
    commit), or None when the text is missing or holds none. The signer's cut3_manifest_tests, word for word."""
    if not tsv:
        return None
    pats = []
    for ln in tsv.splitlines():
        if not ln.strip() or ln.startswith('#'):
            continue
        c = ln.split('\t')
        if len(c) >= 3 and c[1] == 'test' and re.fullmatch(r'[A-Za-z0-9_-]+', c[0]) and re.fullmatch(r'[A-Za-z0-9_]+', c[2]):
            pats.append(re.compile(r'backend/crates/' + re.escape(c[0]) + r'/tests/' + re.escape(c[2]) + r'(\.rs|/.+)'))
    return pats or None


def api_only_kept(files, fgate):
    """Pure. Why scripts/check-api-only-build.sh stays per change for its feature-gated code, or None when it moves to the
    cut. fgate: fgate_read()'s answer, or None when it was not read (then it stays: fail closed, as the signer)."""
    if fgate is None:
        return 'feature-gated code was not read here (fail closed)'
    dirs = crate_dirs(files)
    for d in dirs:
        r = fgate.get('dir:' + d, 'not read (fail closed)')
        if r:
            return '%s: %s' % (d, r)
    if not dirs and any(f.endswith('.rs') or f.endswith('Cargo.toml') for f in files):
        return 'changed Rust outside a known crate (fail closed)'
    return None


def gated_unknown_kept(paths, fgate):
    """Pure. With no gated read (lane 6's command would decide at launch): why the gated row stays per change, or None
    when every path that asks for it is a crate's own file and no such crate touches feature-gated code."""
    if fgate is None:
        return 'feature-gated code was not read here (fail closed)'
    for f in paths:
        m = re.match(r'^((?:backend/crates|tools)/[A-Za-z0-9_.-]+)/.', f)
        if not m:
            return '%s is not a crate\'s own file (lock or workspace): kept' % show(f)
        r = fgate.get('dir:' + m.group(1), 'not read (fail closed)')
        if r:
            return '%s: %s' % (m.group(1), r)
    return None


def at_cut_kept(script, files, cut_keep=None, vector_manifest=None, fgate=None):
    """Pure. A moved gate script (a key of AT_CUT_GATES) -> why it stays per change, or None when it runs at the cut.
    files: every changed path. cut_keep: the change's line in rr/CUT3-KEEP.txt (a zero-leak fix kept per change; the
    signer's five only). vector_manifest: scripts/vector-security-suites.tsv at the commit, or None (unread: the vector
    suite then stays, fail closed). fgate: fgate_read()'s answer, for the api-only build."""
    if script not in AT_CUT_GATES:
        return 'not a moved check'
    if files is None:
        return 'changed files unreadable (fail closed)'
    if cut_keep and script in CUT3_GATES:
        return 'a zero-leak fix kept per change (rr/CUT3-KEEP.txt: %s)' % show(cut_keep[:80])
    own = [f for f in files if AT_CUT_GATES[script].fullmatch(f)]
    if own:
        return 'the change edits its own file %s' % show(own[0])
    if script == VECTOR_SUITES:
        pats = vector_manifest_tests(vector_manifest)
        if pats is None:
            return 'the manifest scripts/vector-security-suites.tsv at this commit was not read (fail closed)'
        hit = [f for f in files if any(p.fullmatch(f) for p in pats)]
        if hit:
            return 'the change edits %s, a test program the suite runs' % show(hit[0])
    if script == API_ONLY:
        return api_only_kept(files, fgate)
    return None


def fgate_touch(crate_dir, feat, files, text_at, cargo_toml):
    """Pure given text_at. None when the crate's changed files touch no feature-gated code; else why its feature variant
    stays per change. The signer's fgate_touch (lane 9, FGATE-AT-CUT, 12 Dec 2026), the same rules:
    text_at(path) -> (base text or '', head text or '') or None when unreadable; cargo_toml: the crate's Cargo.toml at the
    commit, or None. A need that does not come from the crate's own files (a lock file, the workspace) is kept."""
    if files is None:
        return 'changed files unreadable (fail closed)'
    if 'backend/Cargo.toml' in set(files):
        return 'backend/Cargo.toml changed'
    if not crate_dir:
        return 'the crate folder is unknown (fail closed)'
    own = [f for f in files if f.startswith(crate_dir + '/')]
    if not own:
        return 'the need does not come from this crate\'s own files (lock or workspace): kept'
    fv = {feat, feat.replace('-', '_'), feat.replace('_', '-')} if feat else set()
    for f in own:
        rel = f[len(crate_dir) + 1:]
        if rel in ('Cargo.toml', 'build.rs'):
            return 'the change edits %s' % show(f)
        if fv and any(x in fv or x.rsplit('.', 1)[0] in fv for x in rel.split('/')):
            return '%s is the feature\'s own module' % show(f)
        if not f.endswith('.rs'):
            continue
        t = text_at(f)
        if t is None:
            return '%s unreadable (fail closed)' % show(f)
        if any(FG_CFG_RE.search(x or '') for x in t):
            return '%s carries a cfg(feature) gate' % show(f)
        ps = rel.split('/')
        if ps[0] == 'tests' and len(ps) >= 2:
            if cargo_toml is None:
                return 'Cargo.toml unreadable (fail closed)'
            nm = ps[1][:-3] if ps[1].endswith('.rs') else ps[1]
            try:
                tt = tomllib.loads(cargo_toml)
            except Exception:
                return 'Cargo.toml unparsable (fail closed)'
            if any(isinstance(x, dict) and x.get('name') == nm and x.get('required-features') for x in tt.get('test') or []):
                return '%s is a test target with required-features' % show(f)
        if ps[0] == 'src' and len(ps) >= 2:      # the module chain: a parent that declares this module under a cfg(feature)
            mods = [x[:-3] if x.endswith('.rs') else x for x in ps[1:]]
            if mods[-1] in ('mod', 'lib', 'main'):
                mods = mods[:-1]
            for i in range(len(mods)):
                parent = ps[0] + ('/' + '/'.join(mods[:i]) if i else '')
                cands = [crate_dir + '/' + parent + '/' + n for n in (('lib.rs', 'main.rs') if i == 0 else ('mod.rs',))] + ([crate_dir + '/' + parent + '.rs'] if i else [])
                pr_ = re.compile(r'#\[cfg(?:_attr)?\s*\([^\]]*?\bfeature\b[^\]]*\]\s*(?:#\[[^\]]*\]\s*)*(?:pub(?:\([^)]*\))?\s+)?mod\s+' + re.escape(mods[i]) + r'\b')
                for c in cands:
                    t2 = text_at(c)
                    if t2 is None:
                        continue
                    if any(pr_.search(x or '') for x in t2):
                        return '%s sits in module %s, declared under a cfg(feature) in %s' % (show(f), mods[i], show(c))
    return None


def tl_hint_expected(files):
    """Pure. The pick hint the scoped tests-lane row should get, AS FAR AS A FILE LIST SHOWS: 'tlscope=none' when no
    backend crate, migration, SQL file or workspace manifest is in it, else 'capped'. It is an expectation for a person
    to read. The decision is lane 6's nltl, from the product script's own plan output at launch (it also knows the
    files outside backend/ that a backend test reads, which a file list cannot show)."""
    for f in files:
        if f in WHOLE_BACKEND or re.match(r'^backend/crates/[^/]+/.', f) or f.startswith('backend/migrations/') or f.endswith('.sql'):
            return 'capped'
    return 'tlscope=none'


# Why a plan has no row, in a word for each kind of file (why_nothing()).
NOTHING_WORDS = {'.claude': 'instruction', 'end-to-end browser specs and helpers: no build-host row, by ruling': 'end-to-end', 'notes under e2e/': 'end-to-end',
                 'MCP-chrome-testing': 'MCP-chrome-testing', 'bench': 'bench', 'tests/embed': 'tests/embed', 'lock and manifest files': 'lock and manifest'}
NOTHING_KINDS = {'docs': 'documentation', 'docs-not-asked': 'documentation', 'docs-only': 'documentation', 'e2e-other': 'other e2e'}


def why_nothing(notes):
    """Pure. Why a plan has NO row, in a few words, from the plan's own notes: 'end-to-end and instruction files only';
    '3 files the planner has no row for'; 'documentation files; 2 files the planner has no row for'. For a reader of
    the watchdog's line, not for a program."""
    words, extra = [], []
    for n in notes or []:
        w = NOTHING_WORDS.get(n.get('word')) if n.get('kind') == 'not-run-on-train' else NOTHING_KINDS.get(n.get('kind'))
        if w and w not in words:
            words.append(w)
        k = len(n.get('files') or [])
        if n.get('kind') == 'no-row':
            extra.append('%d file%s the planner has no row for' % (k, '' if k == 1 else 's'))
        elif n.get('kind') == 'unsafe-name':
            extra.append('%d name%s left out as not safe to pass on' % (k, '' if k == 1 else 's'))
        elif n.get('kind') == 'removed':
            extra.append('%d deleted test%s' % (k, '' if k == 1 else 's'))
    said = ((', '.join(words[:-1]) + ' and ' + words[-1]) if len(words) > 1 else words[0]) + ' files' if words else ''
    if said and not extra:
        said += ' only'
    return '; '.join([x for x in [said] + extra if x]) or 'nothing the planner has a row for'


# The note kinds whose files are in a class the planner NAMES as not run on the train: documentation by lane 6's rule,
# and "nothing on the train runs these" (end-to-end, instruction files, lock and manifest files outside the build
# trees, bench, tests/embed, MCP-chrome-testing).
NAMED_NOT_RUN = ('not-run-on-train', 'docs', 'docs-not-asked', 'docs-only')
# The note kinds that say outright that a file got no row.
SAID_NO_ROW = ('no-row', 'e2e-other', 'unsafe-name', 'too-long')


def no_row_files(files, rows, notes):
    """Pure. The files of a change that NOBODY has said how to test: they have no row, and they are not in a class the
    planner names as not run on the train. "The planner has no row for it" is not "nothing to run".
    With a plan that has rows: the files its notes say got no row (files this step has no row for; under e2e/ with no
    rule of the signer; a name left out as not safe to pass on). With a plan that has NO row: every file that is not in
    a named class, whatever its note says (so also a test that was only deleted). In the order of `files`."""
    named = {f for n in notes or [] if n.get('kind') in NAMED_NOT_RUN for f in n.get('files') or []}
    said = {f for n in notes or [] if n.get('kind') in SAID_NO_ROW for f in n.get('files') or []}
    return [f for f in dict.fromkeys(files or []) if (f in said if rows else f not in named)]


def tl_step_ok(text):
    """Pure. Is this lane 6's published tests-lane step: one line, with the base written once as @B@."""
    return isinstance(text, str) and bool(text) and text.count('@B@') == 1 and '\n' not in text and '\r' not in text and len(text) <= STEP_MAX


def cap_words(caps, k):
    """Pure. What the guest cap means for a plan of k rows, in one sentence. caps: {'inflight', 'rows'} from
    rr/GUEST-CAPS, or None when it could not be read. The cap is across ALL guests; lane 6's gate refuses a launch over
    it (DETACHED-LAUNCH rc=3 guest-cap) and nothing of lane 6's retries it."""
    has = 'this plan has %s' % ('no row' if k == 0 else '1 row' if k == 1 else '%d rows' % k)
    then = '' if k == 0 else ': ' + ('' if k == 1 else 'they would be launched a few at a time, and ') + 'a refusal for the cap is "not yet", to be tried again'
    if caps is None:
        return 'the guest cap (rr/GUEST-CAPS) could not be read here; lane 6\'s gate reads a missing cap as 0, no guest work; ' + has + then
    return ('the guest cap allows %d row%s running at once across all guests and %d change%s in flight; %s%s'
            % (caps['rows'], '' if caps['rows'] == 1 else 's', caps['inflight'], '' if caps['inflight'] == 1 else 's', has, then))


# ---------------------------------------------------------------------------------------------------------------------
# The planner.

def plan(files, pr, head, base, removed=(), arm=None, known=None, is_doc=None, docs_verdict=None, gated=None, test_tree=None,
         features=None, tl_step=None, green=None, max_rows=MAX_ROWS, max_fe=MAX_FE, max_tests=MAX_TESTS, max_gates=MAX_GATES,
         clippy_at_cut=False, fgate=None, vector_manifest=None, cut_keep=None):
    """PURE: no input or output. The own rows of one guest change, from the files it changes -> (rows, notes).

    files         every changed path, as GitHub lists them (a renamed file under its new name)
    pr, head      the change's number and its commit (40 hex)
    base          the commit the change is measured from (40 hex), or None when it is not known: then the two rows that
                  need it (gated, scoped tests-lane) are left out and a note says so
    removed       the paths in `files` that the change deletes: a deleted test is never asked to run
    arm           the guest arm's result list ([{key, rc, cargo_blocked, tail, ...}]), or guests.classify()'s answer for
                  it, or None. What became of each check is guests.classify()'s word, never this function's own.
    known         the standard checks shown to fail on main too (guests.read_known()), when `arm` is the raw list
    is_doc        lane 6's one definition of a documentation file, as a function of one path (None: not on hand)
    docs_verdict  lane 6's verdict on the whole change when it was asked: (True, why) = documentation only, no rows;
                  (False, why) = its rows stay; None = not asked
    gated         the labels lane 6's own gated calculator gave for this change (a list, maybe empty), or None when the
                  read could not be done here: then a gated row that lets lane 6's command decide is planned
    test_tree     every path under frontend/test/ at the commit, or None when the tree could not be read: then no
                  mirrored test folder is planned and a note names them
    features      {crate: 'a,b'}: the product's OWN feature list for each changed crate at the commit (its
                  scripts/check-tests-lane.sh --print-features, whole). '' is default features. None, or a crate that
                  is not in it: the list could not be read; no --features word is used and a note says so. The planner
                  holds no feature table of its own.
    tl_step       lane 6's published text of the scoped tests-lane step (rr/nltl-step.txt, the base written as @B@), or
                  None when it is not published: the row is then planned without a step and marked as not launchable
    green         what is already green at this commit, from the store (green_at()), or None: a planned row, step, test
                  file or script that a green row at the same commit already covers is not planned again, and a note
                  names the row that covers it. Only exact matches skip anything.

    The Captain's orders of 12 Dec 2026 (AT_CUT_NOTE): checks that run at the release cut and twice a day, not per change.
    clippy_at_cut  True while rr/CLIPPY-AT-CUT exists: no clippy step in the Rust row (fmt stays)
    fgate          fgate_read()'s answer: {'dir:<crate folder>': why the crate's changed files touch feature-gated code, or
                   None; '<crate>[<features>]': the same for that variant}, or None when it was not read: then every
                   feature variant and the api-only build stay per change (fail closed). A variant whose answer is None
                   is not planned per change.
    vector_manifest  scripts/vector-security-suites.tsv at the commit (text), or None: see at_cut_kept()
    cut_keep       the change's reason in rr/CUT3-KEEP.txt, or None
    The gates of AT_CUT_GATES are never planned per change unless at_cut_kept() names a reason.

    A row:{'name', 'kind', 'pick', 'env', 'argv', 'cwd', 'stdin', 'needs_db', 'timeout', 'reason', 'files'}.
      kind      fe-file | fe-analyze | l1-rows | gated | scoped-tl | gate-cargo-blocked | lock-deny
      pick      None (the command picks its own slot) or {'tag', 'pr', 'db'}: the launcher's `pick` call that comes first
      env       environment words, in lane 6's order. A value of None is the slot the pick gave (L6_SLOT).
      argv      the command as a list. No word of it is ever put through a shell by this program.
      timeout   the `timeout N` in front of the launch command, in seconds (not how long the row may run)
      cannot_launch   only on a row that cannot be launched yet: why
    A note: {'kind', 'text', 'files'}. The kind 'no-row' is the one the watchdog will warn on.

    Labels. A Rust step's label is step_label(): unique for each test. A gate row's labels are made by lane 6's gate
    command (T:<script's base name, .sh removed, .py kept>) and a gated row's by lane 6's gated command
    (T:<crate>[<features>], the only form the signer credits): the planner passes scripts and label filters, never a
    label of its own for those two kinds.
    """
    if not (isinstance(pr, int) and not isinstance(pr, bool) and 0 < pr < 10 ** 7):
        raise ValueError('pr is not a change number')
    if not SHA40.match(str(head or '')):
        raise ValueError('head is not a full commit')
    if base is not None and not SHA40.match(str(base)):
        raise ValueError('base is not a full commit')
    files = [f for f in dict.fromkeys(files or []) if isinstance(f, str) and f]
    removed = set(removed or ())
    feats = features if isinstance(features, dict) else {}
    green = green or {}
    g_gate, g_gated, g_fe, g_cargo, g_cmds = (green.get(k) or {} for k in ('gate', 'gated', 'fe', 'cargo', 'cmds'))
    rows, notes, skipped = [], [], []
    at_cut, per_pr = [], []          # what moved to the release cut, and what stays per change by an exception (with why)
    blocked_by_arm = GU.arm_keys(arm, known)

    if docs_verdict is not None and docs_verdict[0]:
        notes.append(note('docs-only', 'documentation checks only: lane 6\'s shared rule says this change is documentation only '
                          '(%s); no row is planned' % show(docs_verdict[1]), files))
        if blocked_by_arm['blocked']:
            notes.append(note('arm-blocked-docs', 'not run for want of a build host, and not planned, because lane 6\'s commands '
                              'launch nothing for a documentation-only change: ' + names(blocked_by_arm['blocked']), blocked_by_arm['blocked']))
        return rows, notes

    fe_tests, fe_bad, lib_files, i18n_hit = [], [], [], []
    tests_by_crate, crates, crate_bad, helpers = {}, {}, [], []
    docs, norun, unknown, gone_tests, whole, e2e_other, lock_dirs, too_long = [], {}, [], [], [], [], [], []
    for f in files:
        m = re.match(r'^backend/crates/([^/]+)/(.+)$', f)
        if (f.startswith('frontend/test/') or f.startswith('frontend/integration_test/')) and f.endswith('_test.dart'):
            rel = f[len('frontend/'):]
            if f in removed:
                gone_tests.append(f)
            elif SAFE_FE.match(rel) and '..' not in rel and len(rel) <= PATH_MAX:
                fe_tests.append(rel)
            else:
                fe_bad.append(f)
        elif re.match(r'^frontend/assets/i18n/[^/]+\.json$', f):
            i18n_hit.append(f)
        elif f.startswith('frontend/lib/'):
            lib_files.append(f)
            if 'i18n' in f.split('/')[2:-1]:
                i18n_hit.append(f)
        elif m:
            c, rest = m.group(1), m.group(2)
            if not SAFE_CRATE.match(c):
                crate_bad.append(f)
                continue
            crates.setdefault(c, []).append(f)
            t = re.match(r'^tests/([^/]+)\.rs$', rest)
            if t and f in removed:
                gone_tests.append(f)
            elif t and SAFE_TEST.match(t.group(1)):
                tests_by_crate.setdefault(c, []).append((t.group(1), f))
            elif t:
                crate_bad.append(f)
            elif rest.startswith('tests/'):
                helpers.append(f)
        elif f in WHOLE_BACKEND:
            whole.append(f)
        elif LOCK_ANY.match(f) and not any(x in LOCK_NOT for x in f.split('/')) and not f.startswith(tuple(p_ for p_, _ in NO_RUN_DIRS if p_ != 'bench/')):
            d = f[:-len('/Cargo.lock')]
            if f in removed:
                gone_tests.append(f)
            elif LOCK_DIR.match(d) and '..' not in d and len(d) <= PATH_MAX:
                lock_dirs.append(d)
            else:
                crate_bad.append(f)
        elif is_doc is not None and is_doc(f):
            docs.append(f)
        elif E2E_BROWSER.match(f):
            norun.setdefault('end-to-end browser specs and helpers: no build-host row, by ruling', []).append(f)
        elif f.startswith('e2e/') and f.endswith('.md'):
            norun.setdefault('notes under e2e/', []).append(f)
        elif f.startswith('e2e/'):
            e2e_other.append(f)
        else:
            word = next((w for p, w in NO_RUN_DIRS if f.startswith(p)), None)
            if word is None and f.rsplit('/', 1)[-1] in LOCK_NAMES and not f.startswith(('backend/', 'tools/', 'frontend/')):
                word = 'lock and manifest files'
            if word:
                norun.setdefault(word, []).append(f)
            else:
                unknown.append(f)

    # --- Flutter: the changed test files, the folder that mirrors each changed lib folder (one level), the i18n tests.
    fe_list, fe_why = list(fe_tests), []
    if fe_tests:
        fe_why.append('changed test files ' + names(fe_tests, 4))
    if i18n_hit:
        if test_tree is not None and not any(p.startswith('frontend/' + I18N_TESTS + '/') and p.endswith('_test.dart') for p in test_tree):
            notes.append(note('fe-left-out', 'the i18n tests are left out: %s holds no test at this commit' % I18N_TESTS, i18n_hit))
        else:
            fe_list.append(I18N_TESTS)
            fe_why.append('i18n files changed (%s), so the i18n tests %s' % (names(i18n_hit, 4), I18N_TESTS))
    mirror = {}
    for f in lib_files:
        d = os.path.dirname(f[len('frontend/lib/'):])
        mirror.setdefault(d, []).append(f)
    for d in sorted(mirror):
        src = mirror[d]
        if not d:
            notes.append(note('fe-left-out', 'no test folder is added for files directly under frontend/lib (its mirror is the '
                              'whole suite, which is never run): ' + names(src), src))
            continue
        folder = 'test/' + d
        if not (SAFE_FE.match(folder) and '..' not in folder and len(folder) <= PATH_MAX):
            fe_bad.extend(src)
            continue
        if test_tree is None:
            notes.append(note('fe-left-out', 'the test folder that mirrors lib/%s is left out: the file tree of this commit could '
                              'not be read here, so it is not known that %s exists' % (d, folder), src))
            continue
        under = [p[len('frontend/'):] for p in test_tree if p.startswith('frontend/' + folder + '/') and p.endswith('_test.dart')]
        direct = sorted(p for p in under if '/' not in p[len(folder) + 1:])
        if not under:
            notes.append(note('fe-left-out', 'no test folder mirrors lib/%s at this commit (%s holds no test): nothing added for %s'
                              % (d, folder, names(src, 4)), src))
        elif len(direct) == len(under):
            fe_list.append(folder)
            fe_why.append('lib/%s changed, so the folder that mirrors it, %s' % (d, folder))
        elif direct:
            ok = [p for p in direct if SAFE_FE.match(p) and len(p) <= PATH_MAX]
            fe_bad.extend('frontend/' + p for p in direct if p not in ok)
            fe_list.extend(ok)
            fe_why.append('lib/%s changed, so the %d test files directly in %s' % (d, len(ok), folder))
            notes.append(note('fe-left-out', 'one level only: the tests in the sub-folders of %s are left out' % folder, src))
        else:
            notes.append(note('fe-left-out', 'one level only: %s holds tests only in its sub-folders, so nothing is added for %s'
                              % (folder, names(src, 4)), src))
    folders = [x for x in fe_list if not x.endswith('_test.dart')]
    fe_list = [x for x in dict.fromkeys(fe_list) if not any(x != d and x.startswith(d + '/') for d in folders)]
    if fe_bad:
        notes.append(note('unsafe-name', 'left out, never passed on: a name that is not safe in lane 6\'s space-separated list '
                          '(L6_FETEST): ' + names(fe_bad), fe_bad))
    done = {}
    for x in fe_list:                                   # a test file or folder a green Flutter file row at this commit already ran
        tag = g_fe.get(x) or next((g_fe[d] for d in g_fe if x.startswith(d + '/')), None)
        if tag:
            done.setdefault(tag, []).append(x)
    for tag in sorted(done):
        skipped.append(note('already-green', 'already green at this commit, so not run again: the Flutter tests %s (row %s)' % (names(done[tag], 6), tag), done[tag]))
    fe_list = [x for x in fe_list if not any(x in v for v in done.values())]
    if len(fe_list) > max_fe:
        cut = fe_list[max_fe:]
        fe_list = fe_list[:max_fe]
        notes.append(note('cap', 'the Flutter file row takes at most %d entries: %d left out: %s' % (max_fe, len(cut), names(cut)), cut))
    fit = []
    for x in fe_list:                                   # the list travels in the remote command line: lane 6 says stay under 8 KB
        if len(' '.join(fit + [x])) < MAX_FE_CHARS:
            fit.append(x)
    if len(fit) < len(fe_list):
        cut = [x for x in fe_list if x not in fit]
        notes.append(note('cap', 'the Flutter list must stay under %d characters: %d left out: %s' % (MAX_FE_CHARS, len(cut), names(cut)), cut))
        fe_list = fit
    if fe_list:
        tag = 'gfe%d' % pr
        rows.append({'name': tag, 'kind': 'fe-file', 'pick': None,
                     'env': {'SLOTPICK_TAGHINT': '%s #%d' % (tag, pr), 'L6_FETAG': tag, 'L6_FETEST': ' '.join(fe_list), 'L6_ENV_U': '1'},
                     'argv': ['timeout', str(T_FE), 'bash', 'queue-X-fe.sh', 'file', head], 'cwd': L6_RR, 'stdin': '/dev/null',
                     'needs_db': False, 'timeout': T_FE, 'reason': 'Flutter tests: ' + '; '.join(fe_why),
                     'files': sorted(set(['frontend/' + x for x in fe_tests] + i18n_hit + lib_files))})
    if lib_files and green.get('analyze'):
        skipped.append(note('already-green', 'already green at this commit, so not run again: Flutter analyze (row %s)' % green['analyze'], lib_files))
    elif lib_files:
        tag = 'gfa%d' % pr
        rows.append({'name': tag, 'kind': 'fe-analyze', 'pick': None,
                     'env': {'SLOTPICK_TAGHINT': '%s #%d' % (tag, pr), 'L6_FETAG': tag, 'L6_ENV_U': '1'},
                     'argv': ['timeout', str(T_FE), 'bash', 'queue-X-fe.sh', 'analyze', head], 'cwd': L6_RR, 'stdin': '/dev/null',
                     'needs_db': False, 'timeout': T_FE, 'reason': 'Flutter analyze: files under frontend/lib changed: ' + names(lib_files, 4),
                     'files': list(lib_files)})

    # --- Rust: the changed test programs alone; clippy and fmt for the changed crates together.
    cl = sorted(crates)
    if not all(re.match(r'^[A-Za-z0-9_,/-]*$', str(feats.get(c) or '')) for c in cl):
        raise ValueError('a feature list holds a character that is not safe in a step')
    if cl:
        steps, why = [], []
        progs = [(c, n, f) for c in cl for n, f in sorted(tests_by_crate.get(c, []))]
        if len(progs) > max_tests:
            cut = [f for _, _, f in progs[max_tests:]]
            progs = progs[:max_tests]
            notes.append(note('cap', 'the Rust row takes at most %d test programs: %d left out: %s' % (max_tests, len(cut), names(cut)), cut))
        kept = []
        for c, n, f in progs:
            if len(step_label(c, n)) > LABEL_MAX:
                too_long.append(f)
                continue
            fe = feats.get(c) or ''
            tag = g_cargo.get('%s|%s|%s' % (c, fe, n))
            if tag:
                skipped.append(note('already-green', 'already green at this commit, so not run again: the test program %s of %s (row %s)' % (n, c, tag), [f]))
                continue
            other = sorted(k for k in g_cargo if k.startswith(c + '|') and k.endswith('|' + n))
            if other:
                notes.append(note('not-mapped', 'not skipped: row %s ran the test program %s of %s green, but with another feature list (%s), so it '
                                  'is not certain it ran the same tests' % (g_cargo[other[0]], n, c, other[0].split('|')[1] or 'default features'), [f]))
            kept.append((c, n, f))
        for c in cl:
            mine = [(n, f) for cc, n, f in kept if cc == c]
            fe = feats.get(c) or ''
            head_cmd = '../scripts/test-lane.sh cargo test --locked -p %s%s --no-fail-fast' % (c, ' --features ' + fe if fe else '')
            if len(mine) > STEP_EACH_MAX:               # lane 6: above six programs in a crate, ONE step for the crate
                steps.append('T:%s|%s %s -- --test-threads=1' % (step_label(c), head_cmd, ' '.join('--test ' + n for n, _ in mine)))
            else:
                steps.extend('T:%s|%s --test %s -- --test-threads=1' % (step_label(c, n), head_cmd, n) for n, _ in mine)
        if kept:
            why.append('the changed test programs alone (%s)' % names([f for _, _, f in kept], 4))
        union = ','.join(dict.fromkeys(x for c in cl for x in (feats.get(c) or '').split(',') if x))
        sh = '-'.join(short(c) for c in cl)
        sh = sh if len(sh) <= 60 else '%dcrates' % len(cl)
        ps = ' '.join('-p ' + c for c in cl)
        lint = ['T:%s|cargo clippy --locked %s%s --all-targets -- -D warnings' % (safe_label('b-clippy-' + sh), ps, ' --features ' + union if union else ''),
                'T:%s|cargo fmt --check %s && echo FMT-OK' % (safe_label('b-fmt-' + sh), ps)]
        if clippy_at_cut:                           # Captain 12 Dec, while rr/CLIPPY-AT-CUT exists: lint runs at the release cut
            lint = [s for s in lint if 'cargo clippy' not in s]
            at_cut.append('clippy for %s' % ', '.join(cl))
        for s in lint:
            tag = g_cmds.get(s.split('|', 1)[1].strip())
            if tag:
                skipped.append(note('already-green', 'already green at this commit, so not run again: %s for %s (row %s)'
                                    % ('clippy' if 'cargo clippy' in s else 'fmt', ', '.join(cl), tag), []))
            else:
                steps.append(s)
        if any('cargo clippy' in s or 'cargo fmt' in s for s in steps):
            why.append('%s for the changed crates (%s)' % ('clippy and fmt' if any('cargo clippy' in s for s in steps) else 'fmt', ', '.join(cl)))
        if clippy_at_cut:
            why.append(AT_CUT_NOTE)
        labels = [s.split('|', 1)[0] for s in steps]
        for i, lab in enumerate(labels):                # no two steps of one row may share a label, whatever happens above
            k = 2
            while labels.index(lab) != i:
                lab = '%s-%d' % (labels[i], k)
                k += 1
            if lab != labels[i]:
                labels[i] = lab
                steps[i] = lab + '|' + steps[i].split('|', 1)[1]
        if steps:
            tag = 'a%dr' % pr
            rows.append({'name': tag, 'kind': 'l1-rows', 'pick': {'tag': tag, 'pr': pr, 'db': 1},
                         'env': {'L6_SLOT': None, 'SLOTPICK_DB': '1', 'L6_ENV_U': '1'},
                         'argv': ['timeout', str(T_ROWS), 'bash', 'queue-X-l1-rows.sh', tag, head] + steps, 'cwd': L6_RR, 'stdin': None,
                         'needs_db': True, 'timeout': T_ROWS, 'reason': 'Rust: ' + '; '.join(why),
                         'files': sorted(f for c in cl for f in crates[c])})
        bare = [c for c in cl if c not in feats]
        if bare:
            notes.append(note('features', 'the product\'s own feature list could not be read for %s: its steps carry no --features word, so a '
                              'test behind a feature does not run in the Rust row (the scoped tests-lane row runs the crate with the product\'s '
                              'own list)' % ', '.join(bare), []))
    if crate_bad:
        notes.append(note('unsafe-name', 'left out, never passed on: a crate or test name that is not safe in a step of lane 6\'s row '
                          'command: ' + names(crate_bad), crate_bad))
    if helpers:
        notes.append(note('helper', 'a test helper, not a test program, so it gets no step of its own (the scoped tests-lane row runs the '
                          'tests that use it): ' + names(helpers), helpers))
    if gone_tests:
        notes.append(note('removed', 'a deleted test or lock file is not asked to run: ' + names(gone_tests), gone_tests))

    # --- The feature-gated row. Lane 6's command writes its labels, T:<crate>[<features>]; the planner only filters.
    gated_paths = [f for f in files if re.match(r'^(backend/crates|tools)/[^/]+/.', f) or f == 'backend/Cargo.lock' or f.startswith('backend/migrations/')]
    if 'backend/Cargo.toml' in files:
        notes.append(note('gated', 'the gated row is left out: backend/Cargo.toml changed, and lane 6\'s gated command would then run '
                          'EVERY feature-gated row; that needs a person', ['backend/Cargo.toml']))
    elif gated is None and gated_paths and base is None:
        notes.append(note('gated', 'the gated row is left out: it needs the base commit, which is not known here', gated_paths))
    elif gated is None and gated_paths and gated_unknown_kept(gated_paths, fgate) is None:
        at_cut.append('the feature variants of %s' % ', '.join(crate_dirs(gated_paths)))
    elif gated is None and gated_paths:
        if fgate is not None:
            per_pr.append('the feature variants (gated row): ' + gated_unknown_kept(gated_paths, fgate))
        sfx = str(pr)
        rows.append({'name': 'gated' + sfx, 'kind': 'gated', 'pick': {'tag': 'gated' + sfx, 'pr': pr, 'db': 1},
                     'env': {'L6_TAGSFX': sfx, 'L6_SLOT': None, 'L6_ENV_U': '1'},
                     'argv': ['timeout', str(T_GATED), 'bash', 'queue-X-gated.sh', head, base], 'cwd': L6_RR, 'stdin': None,
                     'needs_db': True, 'timeout': T_GATED,
                     'reason': 'feature-gated tests: lane 6\'s command works out which apply (it prints GATED-NONE when none does)',
                     'files': gated_paths})
        notes.append(note('gated', 'gated rows: not known without the gated read; lane 6\'s command computes them at launch', gated_paths))
    elif gated:
        good = [g for g in dict.fromkeys(gated) if isinstance(g, str) and SAFE_LABEL.match(g)]
        bad = [g for g in gated if g not in good]
        if bad:
            notes.append(note('unsafe-name', 'left out, never passed on: a gated label that is not plain: ' + names(bad), []))
        for g in [g for g in good if g_gated.get(g)]:
            skipped.append(note('already-green', 'already green at this commit, so not run again: the gated tests %s (row %s)' % (g, g_gated[g]), []))
        good = [g for g in good if not g_gated.get(g)]
        if fgate is not None:                       # a variant whose crate's changed files touch no feature-gated code: at the cut
            moved = [g for g in good if fgate.get(g, 'not read (fail closed)') is None]
            per_pr.extend('%s: %s' % (g, fgate.get(g, 'not read (fail closed)')) for g in good if g not in moved)
            if moved:
                at_cut.append('the feature variants ' + ', '.join(moved))
            good = [g for g in good if g not in moved]
        if good and base is None:
            notes.append(note('gated', 'the gated row is left out: it needs the base commit, which is not known here', gated_paths))
        elif good:
            sfx = str(pr)        # always the change number: the guest verdict writer finds a row only by a name that holds it
            only = '^T:%s$' % ere_escape(good[0]) if len(good) == 1 else '^T:(%s)$' % '|'.join(ere_escape(g) for g in good)
            rows.append({'name': 'gated' + sfx, 'kind': 'gated', 'pick': {'tag': 'gated' + sfx, 'pr': pr, 'db': 1},
                         'env': {'L6_GATED_ONLY': only, 'L6_TAGSFX': sfx, 'L6_SLOT': None, 'L6_ENV_U': '1'},
                         'argv': ['timeout', str(T_GATED), 'bash', 'queue-X-gated.sh', head, base], 'cwd': L6_RR, 'stdin': None,
                         'needs_db': True, 'timeout': T_GATED,
                         'reason': 'feature-gated tests: lane 6\'s gated read gave %d row%s for the changed crates: %s'
                                   % (len(good), '' if len(good) == 1 else 's', ', '.join(good)),
                         'files': gated_paths})
    elif gated is not None and gated_paths:
        notes.append(note('gated', 'gated rows: lane 6\'s gated read gave none for this change', []))

    # --- The scoped tests-lane row. Its step text is lane 6's, published in rr/nltl-step.txt; the planner keeps no copy.
    if cl and whole:
        notes.append(note('tests-lane', 'the scoped tests-lane row is left out: %s changed, and the tests-lane script would then run the '
                          'WHOLE backend; that needs a person' % names(whole), whole))
    elif cl and base is None:
        notes.append(note('tests-lane', 'the scoped tests-lane row is left out: it needs the base commit, which is not known here', []))
    elif cl and tl_step_ok(tl_step) and g_cmds.get(tl_step.replace('@B@', base).split('|', 1)[-1].strip()):
        skipped.append(note('already-green', 'already green at this commit, so not run again: the scoped tests-lane step, word for word (row %s)'
                            % g_cmds[tl_step.replace('@B@', base).split('|', 1)[-1].strip()], []))
    elif cl:
        if g_gate.get('scripts/check-tests-lane.sh'):
            notes.append(note('not-mapped', 'not skipped: row %s ran scripts/check-tests-lane.sh green at this commit through the gate command; '
                              'lane 6 cannot confirm that it stands for the scoped tests-lane row (the gate form runs a wider scope)'
                              % g_gate['scripts/check-tests-lane.sh'], []))
        tag = 'a%dtls' % pr
        row = {'name': tag, 'kind': 'scoped-tl', 'pick': {'fn': 'nltl', 'pr': pr, 'db': 1}, 'env': {},
               'argv': ['nltl', str(pr), head, tag, base], 'cwd': L6_RR, 'stdin': None,
               'needs_db': True, 'timeout': T_ROWS, 'via': 'the shell function nltl of /tmp/lane_six/nltl.inc: it picks the slot itself',
               'hint_expected': tl_hint_expected(files),
               'reason': 'scoped tests-lane: files of backend crates changed (%s); the hint is expected to be the capped one, and '
                         'nltl decides it from the product script\'s own plan at launch' % ', '.join(cl),
               'files': sorted(f for c in cl for f in crates[c])}
        if tl_step_ok(tl_step):
            row['argv'].append(tl_step.replace('@B@', base))
        else:
            row['cannot_launch'] = 'lane 6\'s step file rr/nltl-step.txt is not published'
            notes.append(note('tests-lane', 'the scoped tests-lane row %s is planned without its step text and cannot be launched yet: lane 6\'s '
                              'step file rr/nltl-step.txt is not published (or is not one line with the base written once as @B@)' % tag, []))
        rows.append(row)

    # --- The standard checks that could not run where the arm runs: gate rows on a build host. Lane 6's gate command
    # makes each label from the script's base name, so two scripts with one base name never share a row.
    a = blocked_by_arm
    toks, bad_keys = [], []
    for k in a['blocked']:
        t = gate_token(k)
        if t is None or len(t) > PATH_MAX:
            bad_keys.append(k)
        elif t not in toks:
            toks.append(t)
    for t in [t for t in toks if g_gate.get(t)]:
        skipped.append(note('already-green', 'already green at this commit on a build host, so not run again: %s (row %s)' % (t, g_gate[t]), [t]))
    toks = [t for t in toks if not g_gate.get(t)]
    for t in list(toks):                            # the moved checks: at the release cut, unless the change edits their own files
        s = t.split('+', 1)[0]
        if s in AT_CUT_GATES:
            kept = at_cut_kept(s, files, cut_keep, vector_manifest, fgate)
            if kept is None:
                at_cut.append(t)
                toks.remove(t)
            else:
                per_pr.append('%s: %s' % (t, kept))
    per, parts = max(1, max_gates), []
    for t in toks:
        home = next((p for p in parts if len(p) < per and gate_stem(t) not in [gate_stem(x) for x in p]), None)
        if home is None:
            parts.append([t])
        else:
            home.append(t)
    twins = [t for i, p in enumerate(parts) for t in p if any(gate_stem(t) == gate_stem(x) for q in parts[:i] for x in q)]
    if twins:
        notes.append(note('gate-label', 'two scripts with the same base name would get the same label from lane 6\'s gate command, so the '
                          'second is put in another row: ' + names(twins), twins))
    for n, part in enumerate(parts):
        if n > 24:
            left = [t for p in parts[n:] for t in p]
            notes.append(note('cap', 'gate scripts left out, too many for this step to name rows for: ' + names(left), left))
            break
        tag = 'gcb%d%s' % (pr, '' if n == 0 else chr(ord('a') + n))
        db = 1 if any(t.split('+', 1)[0].rsplit('/', 1)[-1] in GATE_DB_SCRIPTS for t in part) else 0
        rows.append({'name': tag, 'kind': 'gate-cargo-blocked', 'pick': {'tag': tag, 'pr': pr, 'db': db},
                     'env': {'L6_SLOT': None, 'SLOTPICK_DB': str(db), 'L6_ENV_U': '1'},
                     'argv': ['timeout', str(T_GATE), 'bash', 'queue-X-gaterow.sh', head, tag, ' '.join(part)], 'cwd': L6_RR, 'stdin': None,
                     'needs_db': bool(db), 'timeout': T_GATE,
                     'reason': 'standard checks that were not run where the arm runs, because cargo is blocked there: they need a build '
                               'host: ' + names(part, 9),
                     'files': []})
    # --- Lock files of Rust workspaces: one row; an advisories check for each workspace, and a locked-resolve check for
    # each that does not ship.
    lock_dirs = list(dict.fromkeys(lock_dirs))
    if len(lock_dirs) > MAX_LOCKS:
        cut = [d + '/Cargo.lock' for d in lock_dirs[MAX_LOCKS:]]
        lock_dirs = lock_dirs[:MAX_LOCKS]
        notes.append(note('cap', 'the lock row takes at most %d workspaces: %d left out: %s' % (MAX_LOCKS, len(cut), names(cut)), cut))
    lsteps = []
    for what, lab, form, dirs in (('the advisories check', 'l-deny-', 'cargo deny --manifest-path ../%s/Cargo.toml check advisories', lock_dirs),
                                  ('the locked-resolve check', 'l-meta-', 'cargo metadata --locked --format-version 1 --manifest-path ../%s/Cargo.toml > /dev/null && echo LOCKED-OK',
                                   [d for d in lock_dirs if d not in SHIPPING_TOOLS])):
        for d in dirs:
            cmd = form % d
            if g_cmds.get(cmd):
                skipped.append(note('already-green', 'already green at this commit, so not run again: %s of %s (row %s)' % (what, d, g_cmds[cmd]), [d + '/Cargo.lock']))
            elif len(lab + d.replace('/', '-')) > LABEL_MAX:
                too_long.append(d + '/Cargo.lock')
            else:
                lsteps.append('T:%s|%s' % (safe_label(lab + d.replace('/', '-')), cmd))
    if lsteps:
        tag = 'glk%d' % pr
        rows.append({'name': tag, 'kind': 'lock-deny', 'pick': {'tag': tag, 'pr': pr, 'db': 0},
                     'env': {'L6_SLOT': None, 'SLOTPICK_DB': '0', 'L6_ENV_U': '1'},
                     'argv': ['timeout', str(T_ROWS), 'bash', 'queue-X-l1-rows.sh', tag, head] + lsteps, 'cwd': L6_RR, 'stdin': None,
                     'needs_db': False, 'timeout': T_ROWS,
                     'reason': "lock files of Rust workspaces changed: the advisories check the product's own security workflow runs for each (cargo deny), and "
                               "the locked-resolve check lane 6 runs for those that do not ship (cargo metadata --locked): " + names(lock_dirs, 10),
                     'files': [d + '/Cargo.lock' for d in lock_dirs]})
    ship = [d for d in lock_dirs if d in SHIPPING_TOOLS]
    if ship:
        notes.append(note('lock-not-planned', "for the shipping tools lane 6 also runs by hand a build, clippy --all-targets and the tests (--lib --bins, no "
                          "database), by its answer of 9 Dec 2026: not verified here, and no exact command is on record, so NOT planned: " + ', '.join(ship),
                          [d + '/Cargo.lock' for d in ship]))
    if too_long:
        notes.append(note('too-long', "left out: its step label (a test program's crate and name, or a workspace's folder) would be over %d characters, the "
                          "longest the signer's readers keep: %s" % (LABEL_MAX, names(too_long)), too_long))
    if bad_keys:
        notes.append(note('unsafe-name', 'left out, never passed on: a standard check that needs a build host but whose key is not a plain '
                          'script path that lane 6\'s gate command takes: ' + names(bad_keys), bad_keys))
    union_only = [k for k in a['not_run'] if k in UNION_ONLY]
    not_run = [k for k in a['not_run'] if k not in UNION_ONLY]
    if not_run:
        notes.append(note('arm-not-run', 'the arm left these standard checks for the ordinary rows (NOT-RUN); this rule does not plan '
                          'them: ' + names(not_run, 12), not_run))
    if union_only:
        notes.append(note('arm-union-only', 'NOT-RUN in the arm as expected, not a gap: these checks run only on the merged result (the union check), by '
                          'the observer\'s ruling: ' + names(union_only, 12), union_only))
    if a['failed']:
        notes.append(note('arm-failed', 'failed in the standard checks; for its author: ' + names(a['failed'], 12), a['failed']))
    if a['main_red']:
        notes.append(note('arm-main-red', 'fails on main too (the list kept by hand), so it is not charged to this change and not run '
                          'again: ' + names(a['main_red'], 12), a['main_red']))
    if a['passed_blocked']:
        notes.append(note('arm-passed-blocked', 'passed in the standard checks although cargo was blocked there; not run again by this '
                          'step: ' + names(a['passed_blocked'], 12), a['passed_blocked']))
    if a['unread']:
        notes.append(note('arm-unread', '%d item%s of the arm\'s result could not be read' % (a['unread'], '' if a['unread'] == 1 else 's'), []))

    if at_cut:
        notes.append(note('at-cut', '%s: not planned per change: %s' % (AT_CUT_NOTE, '; '.join(at_cut)), []))
    if per_pr:
        notes.append(note('per-pr', 'kept per change although its check moved to the release cut: ' + '; '.join(per_pr), []))

    # --- What gets no row, said out loud.
    notes.extend(skipped)
    if green.get('unmapped'):
        notes.append(note('not-mapped', 'green at this commit, but not matched exactly to a planned row, so nothing was skipped for it: '
                          + names(green['unmapped'], 6), green['unmapped']))
    if docs and len(docs) == len(files):
        if docs_verdict is None:
            notes.append(note('docs-not-asked', 'documentation only by its file list; lane 6\'s shared rule (with its link checks) was not '
                              'asked in this run, and lane 6\'s commands ask it at every launch', docs))
        else:
            unknown = docs + unknown
            docs = []
            notes.append(note('docs-keeps-rows', 'documentation files only, but lane 6\'s shared rule says its rows stay (%s)'
                              % show(docs_verdict[1]), unknown))
    if docs:
        notes.append(note('docs', 'documentation files, no row (lane 6\'s shared definition of a documentation file): ' + names(docs, 4), docs))
    for word in sorted(norun):
        notes.append(dict(note('not-run-on-train', 'nothing on the train runs these (%s): %s' % (word, names(norun[word])), norun[word]), word=word))
    if e2e_other:
        notes.append(note('e2e-other', 'under e2e/ but not a browser spec or helper: the signer has no rule for it, and this step has no row '
                          'for it: ' + names(e2e_other), e2e_other))
    nr = whole + unknown
    if nr:
        notes.append(note('no-row', 'files this step has no row for: ' + names(nr, 12), nr))

    if len(rows) > max_rows:
        cut = rows[max_rows:]
        rows = rows[:max_rows]
        notes.append(note('cap', 'at most %d rows for one change: left out: %s' % (max_rows, ', '.join('%s (%s)' % (r['name'], r['kind']) for r in cut)),
                          []))
    if not rows:
        notes.append(note('nothing', 'nothing more runnable: no row is planned for this change' if not skipped else
                          'nothing more to run: every row this step would plan is already green at this commit', []))
    return rows, notes


# ---------------------------------------------------------------------------------------------------------------------
# Eligibility.

def eligible(change, arm, intake_admitted, launched_before, fleet=None):
    """PURE. May this step act on the change at its present commit -> (yes or no, why).
    change: {'pr', 'head', 'state', 'draft', 'labels' (a list, or the store's JSON text), 'author', 'head_since'}.
    arm: guests.read_arm()'s answer for the change (None: it has no result file), or only the time its newest result
    file was written. Whether that result counts for the present commit is guests.arm_state()'s word (the page's rule:
    the file is later than the commit, and the arm's own log decides when it names a commit).
    intake_admitted: guest intake has an admission file for this change AT THIS COMMIT (it decides who is let in; this
    step never does). launched_before: this step's own ledger already holds this change at this commit.
    Every condition that fails is named."""
    why = []
    labels = change.get('labels')
    if isinstance(labels, str):
        try:
            labels = json.loads(labels)
        except ValueError:
            labels = []
    labels = [str(x) for x in (labels if isinstance(labels, (list, tuple)) else [])]
    kind = GU.author_kind(change.get('author'), fleet)
    if change.get('state') != 'OPEN':
        why.append('it is not open')
    if kind != 'guest':
        why.append({'fleet': 'its author is one of the fleet\'s own', 'bot': 'its author is a robot'}.get(kind, 'its author is not known'))
    if not any(x in TRAIN_LABELS for x in labels):
        why.append('it has no train label')
    if change.get('draft'):
        why.append('it is a draft')
    if any(GU.HOLD_LABEL.search(x) for x in labels):
        why.append('it carries a hold label')
    if not SHA40.match(str(change.get('head') or '')):
        why.append('its commit is not known')
    if not intake_admitted:
        why.append('guest intake has not admitted it at this commit')
    since = change.get('head_since')
    since = since if isinstance(since, (int, float)) and not isinstance(since, bool) else None
    res = arm if arm is None or isinstance(arm, dict) else {'ok': True, 'when': arm, 'head': ''}
    state = GU.arm_state(res, since, str(change.get('head') or ''))
    if state == 'none':
        why.append('its standard checks have no result yet')
    elif state == 'unknown':
        why.append('the record of its standard checks could not be read')
    elif state != 'here':
        why.append('its standard checks have no result newer than this commit')
    if launched_before:
        why.append('its own rows were already planned and launched at this commit')
    if why:
        return False, '; '.join(why)
    return True, 'open, a guest\'s, labelled for the train, ready, not held, admitted by guest intake, standard checks done for this commit, not launched before'


# ---------------------------------------------------------------------------------------------------------------------
# The line a hand-written launcher would hold. For a person to compare; never run from here.

def _q(v, always=False):
    v = str(v)
    if BARE.match(v) and not always:
        return v
    return "'" + v.replace("'", "'\\''") + "'"


def launcher_line(row):
    """Pure. One planned row -> the line lane 6 writes for such a row in a /tmp/lane_six/postcut-rows-N.sh launcher, with $H the
    commit and $B the base. A Flutter line carries its own H inside its parentheses (lane 6, 9 Dec 2026: an outer $H
    works only while nothing else in the file sets H again)."""
    kind, argv, name = row['kind'], row['argv'], row['name']
    if row.get('cannot_launch'):
        return '# %s cannot be launched yet: %s' % (name, row['cannot_launch'])
    if kind == 'scoped-tl':
        return 'nltl %s $H %s $B %s &' % (argv[1], argv[3], _q(argv[5], True))
    env = ' '.join('%s=%s' % (k, '$s' if v is None else _q(v, k in QUOTED_ALWAYS)) for k, v in row['env'].items())
    cmd = 'timeout %s bash %s' % (argv[1], argv[3])
    if kind in ('fe-file', 'fe-analyze'):
        return '( H=%s; TP=%s; echo "%s %s :: $(res "$(%s %s %s $H 2>&1 </dev/null)")" ) &' % (argv[5], name, name, argv[4], env, cmd, argv[4])
    if kind == 'gated':
        cmd += ' $H $B'
    elif kind in ('l1-rows', 'lock-deny'):
        cmd += ' %s $H %s' % (argv[4], ' '.join(_q(x, True) for x in argv[6:]))
    else:
        cmd += ' $H %s %s' % (argv[5], _q(argv[6]))
    p = row['pick']
    return 'TP=%s; s=$(pick %s %d %d); [ -n "$s" ] && echo "%s :: $(res "$(%s %s 2>&1)")" &' % (name, p['tag'], p['pr'], p['db'], name, env, cmd)


# ---------------------------------------------------------------------------------------------------------------------
# Reads. Nothing below writes, except main() to the one file --json names.

def open_store(path=None):
    return sqlite3.connect('file:%s?mode=ro' % (path or os.path.join(STATE, 'state.db')), uri=True, timeout=10)


def store_changes(conn, pr=None):
    cur = conn.execute('select pr, head, base, draft, state, labels, author, head_since from changes'
                       + (' where pr = ?' if pr else " where state = 'OPEN'") + ' order by pr', (pr,) if pr else ())
    return [dict(zip(('pr', 'head', 'base', 'draft', 'state', 'labels', 'author', 'head_since'), r)) for r in cur]


def admitted(pr, head, rr=None):
    """Guest intake's own decision: its file guest-state/armed-<PR>-<first 8 of the commit>."""
    return bool(SHA40.match(str(head or ''))) and os.path.isfile(os.path.join(rr or RR, 'guest-state', 'armed-%d-%s' % (int(pr), head[:8])))


def file_list(pr, head, cache=None, gh=None):
    """A change's file list -> ([paths], {deleted paths}, where it came from), or (None, None, why not). One GitHub read
    for a change and commit; with a cache folder a second run reads the file kept there instead."""
    keep = os.path.join(cache, '%d-%s.files' % (int(pr), head[:8])) if cache else None
    text, src = None, 'GitHub'
    if keep and os.path.isfile(keep):
        text, src = open(keep).read(), 'the cache'
    else:
        # `gh api repos/<owner>/<repo>/...` names the repository itself and gh keeps its login in its own config, so the
        # folder is only a working directory: a missing one (the clone was reclaimed on 15 Dec 2026 and every new head
        # failed with FileNotFoundError, reported as "GitHub could not be read") falls back to the current one.
        cwd = GH_CWD if os.path.isdir(GH_CWD) else None
        try:
            r = (gh or subprocess.run)([GH, 'api', 'repos/%s/pulls/%d/files' % (GH_REPO, int(pr)), '--paginate', '--jq', '.[] | {s: .status, f: .filename}'],
                                       capture_output=True, text=True, timeout=120, cwd=cwd)
        except FileNotFoundError as e:
            return None, None, 'the GitHub command could not be started: %s is missing' % GU.safe_line(getattr(e, 'filename', None) or GH, 120)
        except (OSError, subprocess.SubprocessError) as e:
            return None, None, 'GitHub could not be read (%s)' % type(e).__name__
        if r.returncode != 0:
            return None, None, 'GitHub could not be read (gh ended %d)' % r.returncode
        text = r.stdout
        if keep:
            os.makedirs(cache, exist_ok=True)
            with open(keep + '.tmp', 'w') as f:
                f.write(text)
            os.replace(keep + '.tmp', keep)
    files, gone = [], set()
    try:
        for line in text.splitlines():
            if line.strip():
                d = json.loads(line)
                files.append(d['f'])
                if d.get('s') == 'removed':
                    gone.add(d['f'])
    except (ValueError, KeyError, TypeError):
        return None, None, 'the file list from %s could not be parsed' % src
    return files, gone, src


def _git(clone, *a):
    return subprocess.run(['git', '-C', clone, *a], capture_output=True, text=True, timeout=120)


def base_commit(head, base_ref, clone=None):
    """The commit a change is measured from: the merge base of its commit and its target branch, read from lane 6's
    clone. Read only: nothing is fetched, so a commit the clone does not hold gives None."""
    clone = clone or CLONE
    if not SHA40.match(str(head or '')) or not re.match(r'^[A-Za-z0-9._/-]+$', str(base_ref or '')) or '..' in base_ref:
        return None
    try:
        if _git(clone, 'cat-file', '-e', head + '^{commit}').returncode != 0:
            return None
        r = _git(clone, 'merge-base', head, 'refs/remotes/origin/' + base_ref)
    except (OSError, subprocess.SubprocessError):
        return None
    out = r.stdout.strip()
    return out if r.returncode == 0 and SHA40.match(out) else None


def test_tree(head, clone=None):
    """Every path under frontend/test/ at a commit, from lane 6's clone (read only), or None."""
    try:
        r = _git(clone or CLONE, 'ls-tree', '-r', '--name-only', '-z', head, '--', 'frontend/test')
    except (OSError, subprocess.SubprocessError):
        return None
    return [p for p in r.stdout.split('\0') if p] if r.returncode == 0 else None


def gated_read(base, head, rr=None, clone=None):
    """The feature-gated rows of a change, by lane 6's OWN calculator rr/gated-rows.py with --labels (git reads of the
    clone and a table; no cargo, no fetch, nothing on a build host) -> (labels or None, a word on how it went)."""
    rr, clone = rr or RR, clone or CLONE
    calc = os.path.join(rr, 'gated-rows.py')
    if not (SHA40.match(str(base or '')) and SHA40.match(str(head or '')) and os.path.isfile(calc)):
        return None, 'the base commit or lane 6\'s calculator is not on hand'
    try:
        for x in (base, head):
            if _git(clone, 'cat-file', '-e', x + '^{commit}').returncode != 0:
                return None, 'commit %s is not in the clone (nothing is fetched in a read)' % x[:8]
        r = subprocess.run([sys.executable, '-I', calc, clone, base, head, '--labels'], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        return None, 'the gated read failed (%s)' % type(e).__name__
    lines = r.stdout.splitlines()
    if r.returncode != 0 or not lines or not lines[0].startswith('GATED '):
        return None, 'the gated read failed (ended %d)' % r.returncode
    labels = [x.strip() for x in lines[1:] if x.startswith('   ')]
    m = re.search(r' rows=(\d+)$', lines[0])
    if not m or int(m.group(1)) != len(labels):
        return None, 'the gated read could not be parsed'
    return labels, 'lane 6\'s gated read gave rows=%d' % len(labels)


def clippy_at_cut_now(rr=None):
    """Read only. Does lane 6's flag rr/CLIPPY-AT-CUT exist (the Captain's order of 12 Dec 2026: lint at the release cut)?"""
    return os.path.exists(os.path.join(rr or RR, CLIPPY_AT_CUT_FLAG))


def cut_keep_read(pr, rr=None):
    """Read only. The change's reason in rr/CUT3-KEEP.txt ("<PR> # why": a zero-leak fix whose moved gates stay per
    change), as the signer reads the file, or None (no line, or no file)."""
    try:
        with open(os.path.join(rr or RR, 'CUT3-KEEP.txt'), errors='replace') as fh:
            text = fh.read(65536)
    except OSError:
        return None
    for ln in text.splitlines():
        m = re.match(r'\s*([0-9]+)\b(.*)$', ln)
        if m and int(m.group(1)) == int(pr):
            return m.group(2).strip().lstrip('#').strip() or 'listed'
    return None


def vector_manifest_read(head, clone=None):
    """Read only. scripts/vector-security-suites.tsv at the commit, from lane 6's clone (git show, never a fetch), or None."""
    if not SHA40.match(str(head or '')):
        return None
    try:
        r = _git(clone or CLONE, 'show', '%s:scripts/vector-security-suites.tsv' % head)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


def fgate_read(base, head, files, labels, clone=None, cache=None, pr=0):
    """Read only: does each changed crate (and each gated variant) touch feature-gated code? -> {'dir:<crate folder>':
    why or None, '<crate>[<features>]': why or None}, or None when it could not be read (then the planner keeps every
    variant per change). The texts come by `git show` of the base and the commit from lane 6's clone; the rules are
    fgate_touch(), the signer's. Kept in --cache for a commit and base."""
    if not (SHA40.match(str(base or '')) and SHA40.match(str(head or ''))) or files is None:
        return None
    dirs = crate_dirs(files)
    labels = [g for g in (labels or []) if SAFE_LABEL.match(str(g))]
    if not dirs and not labels:
        return {}
    keep = os.path.join(cache, '%d-%s-%s.fgate' % (int(pr), head[:8], base[:8])) if cache else None
    if keep and os.path.isfile(keep):
        try:
            got = json.load(open(keep))
            if isinstance(got, dict) and all(('dir:' + d) in got for d in dirs) and all(g in got for g in labels):
                return got
        except (OSError, ValueError):
            pass
    clone = clone or CLONE
    seen = {}

    def show_at(rev, path):
        k = (rev, path)
        if k not in seen:
            r = _git(clone, 'show', '%s:%s' % (rev, path))
            seen[k] = r.stdout if r.returncode == 0 else None
        return seen[k]

    def text_at(path):
        b, h = show_at(base, path), show_at(head, path)
        return (b or '', h or '')

    try:
        for x in (base, head):
            if _git(clone, 'cat-file', '-e', x + '^{commit}').returncode != 0:
                return None
        out, by_name = {}, {}
        for d in dirs:
            ct = show_at(head, d + '/Cargo.toml')
            try:
                nm = tomllib.loads(ct).get('package', {}).get('name') if ct else None
            except Exception:
                nm = None
            if isinstance(nm, str):
                by_name[nm] = d
            out['dir:' + d] = fgate_touch(d, '', files, text_at, ct)
        for g in labels:
            crate, feats = re.fullmatch(r'([A-Za-z0-9_-]+)\[([A-Za-z0-9_,-]+)\]', g).groups()
            d = by_name.get(crate)
            out[g] = fgate_touch(d, feats.split(',')[0], files, text_at, show_at(head, d + '/Cargo.toml') if d else None)
    except (OSError, subprocess.SubprocessError):
        return None
    if keep:
        os.makedirs(cache, exist_ok=True)
        with open(keep + '.tmp', 'w') as fh:
            json.dump(out, fh)
        os.replace(keep + '.tmp', keep)
    return out


def load_is_doc(rr=None):
    """Lane 6's ONE shared definition of a documentation file, used as it is: its function no_rows_files(), asked about
    one path at a time. Nothing is copied from it. None when the script is not there or cannot be loaded."""
    path = os.path.join(rr or RR, 'docs_no_rows.py')
    if not os.path.isfile(path):
        return None
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True               # the import must leave no __pycache__ in lane 6's folder
    try:
        spec = importlib.util.spec_from_file_location('l6_docs_no_rows', path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        fn = m.no_rows_files
        fn(['x'])
    except Exception:
        return None
    finally:
        sys.dont_write_bytecode = old
    return lambda p: bool(fn([p]))


def docs_ask(head, pr, rr=None):
    """Lane 6's verdict on a whole change, by calling its script as its own commands do: exit 0 and a DOCS-ONLY line =
    documentation only; anything else = its rows stay. The script reads GitHub and may fetch into lane 6's clone, so a
    dry run calls this only with --ask-docs."""
    try:
        r = subprocess.run([sys.executable, '-I', os.path.join(rr or RR, 'docs_no_rows.py'), head, '--pr', str(int(pr))],
                           capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as e:
        return False, 'lane 6\'s script could not be run (%s)' % type(e).__name__
    line = (r.stdout.strip().splitlines() or [''])[0][:300]
    return (r.returncode == 0 and line.startswith('DOCS-ONLY')), line or 'no answer'


def nltl_step(rr=None):
    """Lane 6's published text of the scoped tests-lane step, rr/nltl-step.txt (read only, at most 8 KB): one line with
    the base written once as @B@. Anything else (no file, larger, a line break inside, no @B@ or two) is "not
    published": None. The planner keeps no copy of this text."""
    try:
        with open(os.path.join(rr or RR, 'nltl-step.txt'), 'rb') as fh:
            raw = fh.read(STEP_MAX + 2)
        text = raw.decode('utf-8')
    except (OSError, ValueError):
        return None
    text = text[:-1] if text.endswith('\n') else text
    return text if tl_step_ok(text) else None


def guest_caps(rr=None):
    """rr/GUEST-CAPS, read only -> {'inflight': N, 'rows': M} (a number that is not written counts 0, as lane 6's gate
    reads it), or None when the file cannot be read. The cap is across ALL guests, not for one change."""
    out = {'inflight': 0, 'rows': 0}
    try:
        with open(os.path.join(rr or RR, 'GUEST-CAPS'), errors='replace') as fh:
            for ln in fh.read(65536).splitlines():
                f = ln.split('#', 1)[0].split()
                if len(f) == 2 and f[0] in out and f[1].isdigit():
                    out[f[0]] = int(f[1])
    except OSError:
        return None
    return out


def crate_features(base, head, crates, clone=None, cache=None, pr=0):
    """The product's OWN feature list for each crate at the commit: its scripts/check-tests-lane.sh --print-features,
    whole -> {crate: 'a,b'} ('' = default features); a crate whose list could not be read is left out; None when
    nothing could be read at all.
    How, read-only: the script is taken from the BASE commit (code that is already on the target branch: a guest's own
    copy of the script is never run here) and each crate's Cargo.toml from the change's commit (data the script only
    reads); both by `git show` from lane 6's clone into a throwaway folder that is removed again; then the script runs
    there with --print-features. That path of the script calls no cargo and writes nothing. Kept in --cache for a commit."""
    crates = [c for c in crates if SAFE_CRATE.match(c)]
    keep = os.path.join(cache, '%d-%s.features' % (int(pr), head[:8])) if cache else None
    if keep and os.path.isfile(keep):
        try:
            got = json.load(open(keep))
            if isinstance(got, dict) and all(c in got for c in crates):
                return {c: str(got[c]) for c in crates}
        except (OSError, ValueError):
            pass
    if not (SHA40.match(str(base or '')) and SHA40.match(str(head or ''))) or not crates:
        return None if crates else {}
    clone = clone or CLONE
    tmp = tempfile.mkdtemp(prefix='guest-rows-features-')
    out = {}
    try:
        r = _git(clone, 'show', '%s:scripts/check-tests-lane.sh' % base)
        if r.returncode != 0 or not r.stdout:
            return None
        os.makedirs(os.path.join(tmp, 'scripts'))
        with open(os.path.join(tmp, 'scripts', 'check-tests-lane.sh'), 'w') as fh:
            fh.write(r.stdout)
        for c in crates:
            m = _git(clone, 'show', '%s:backend/crates/%s/Cargo.toml' % (head, c))
            if m.returncode != 0:
                continue
            os.makedirs(os.path.join(tmp, 'backend', 'crates', c))
            with open(os.path.join(tmp, 'backend', 'crates', c, 'Cargo.toml'), 'w') as fh:
                fh.write(m.stdout)
            p = subprocess.run(['bash', os.path.join(tmp, 'scripts', 'check-tests-lane.sh'), '--print-features', c], capture_output=True, text=True,
                               timeout=60, cwd=tmp, env={'PATH': '/usr/bin:/bin', 'HOME': tmp, 'LC_ALL': 'C'})
            line = p.stdout.strip()
            if p.returncode == 0 and '\n' not in line and re.match(r'^[A-Za-z0-9_,/-]*$', line):
                out[c] = line
    except (OSError, subprocess.SubprocessError):
        return out or None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if keep and all(c in out for c in crates):
        os.makedirs(cache, exist_ok=True)
        with open(keep + '.tmp', 'w') as fh:
            json.dump(out, fh)
        os.replace(keep + '.tmp', keep)
    return out or None


OPS = ('|', '||', '&&', ';', ')', '(', '2>&1', '>', '>>', '2>', '&')


def _words_after(words, i):
    """The words of one command, from word i up to the next shell operator (a word that ends in ';' or ')' ends it too)."""
    out = []
    for w in words[i:]:
        if w in OPS or w.startswith(('>', '2>', '|', '&')):
            break
        end = w.endswith((';', ')'))
        w = w.rstrip(';)')
        if w:
            out.append(w)
        if end:
            break
    return out


def step_facts(cmd):
    """Pure. What ONE recorded step command of a green row proves, when it can be read with certainty -> a list of
    ('fe', path) / ('analyze',) / ('cargo', crate, features, program) / ('cmd', the command), and a list of words on
    what looked like one of the planner's kinds but could not be read exactly (nothing is ever skipped for those)."""
    facts, unsure = [('cmd', cmd.strip())], []
    try:
        w = shlex.split(cmd)
    except ValueError:
        return facts, ['a step whose command could not be parsed']
    for i in range(len(w) - 1):
        if w[i] == 'flutter' and w[i + 1] == 'test':
            paths = [x.rstrip('/') for x in _words_after(w, i + 2) if re.match(r'^(test|integration_test)/', x)]
            if paths and all(SAFE_FE.match(p) for p in paths):
                facts += [('fe', p) for p in paths]
            else:
                unsure.append('a flutter test step with no plain list of test paths')
        elif w[i] == 'flutter' and w[i + 1] == 'analyze':
            if all(x.startswith('--') for x in _words_after(w, i + 2)):
                facts.append(('analyze',))
            else:
                unsure.append('a flutter analyze step over part of the tree')
        elif w[i] == 'cargo' and w[i + 1] == 'test':
            rest, crate, feat, tests, ok, j = _words_after(w, i + 2), [], '', [], True, 0
            while j < len(rest):
                x = rest[j]
                if x in ('-p', '--features', '--test') and j + 1 < len(rest):
                    if x == '-p':
                        crate.append(rest[j + 1])
                    elif x == '--test':
                        tests.append(rest[j + 1])
                    else:
                        feat = rest[j + 1]
                    j += 2
                    continue
                if x not in ('--locked', '--no-fail-fast', '--') and not re.match(r'^--test-threads=\d+$', x):
                    ok = False
                j += 1
            if ok and len(crate) == 1 and tests and SAFE_CRATE.match(crate[0]) and all(SAFE_TEST.match(t) for t in tests):
                facts += [('cargo', crate[0], feat, t) for t in tests]
            else:
                unsure.append('a cargo test step that is not whole test programs of one crate')
    return facts, unsure


GATE_CMD, GATED_CMDS, FE_CMD = 'queue-X-gaterow.sh', ('queue-X-gated.sh', 'queue-X-gated-nx.sh'), 'queue-X-fe.sh'


def green_at(rows, launch_dir=None):
    """What is already GREEN at one commit, from the store's rows at it -> {'gate': {gate script: row}, 'gated': {gated
    label: row}, 'fe': {test path: row}, 'analyze': row or None, 'cargo': {'crate|features|program': row}, 'cmds':
    {command: row}, 'unmapped': [words]}. rows: [(tag, state, rc, steps as the store's JSON text, ended_at, script)].
    A row counts only when it ENDED with result 0 and every step 0. A later ended row at the commit that ran the same
    thing with a step that is not 0 takes the green away again (the signer goes by the newest result).
    Only exact proof counts:
      a gate script     a row of lane 6's gate command whose launch record names the script (no arguments) and whose
                        step carries the label that command writes for it
      a gated build     a row of lane 6's gated command with the label T:<crate>[<features>]
      Flutter files     a row of lane 6's Flutter command in file mode, by the L6_FETEST of its launch record; or a step
                        whose RECORDED command is a plain `flutter test <paths>`
      Flutter analyze   a row of the Flutter command in analyze mode; or a recorded plain `flutter analyze`
      a test program    a recorded `cargo test -p <crate> [--features F] --test <program>` (crate, F and program all kept)
      anything else     the recorded command of a step, word for word (clippy, fmt, the tests-lane step)
    The launch record is lane 6's rr/launch/<row>.json (read only). A label alone never proves a Flutter row, a test
    program, clippy or fmt. What looks like one of these and cannot be read exactly goes to 'unmapped' and skips
    nothing; a row that did not end green and has no launch record takes away everything proved by a command."""
    launch_dir = launch_dir or os.path.join(RR, 'launch')
    out = {'gate': {}, 'gated': {}, 'fe': {}, 'analyze': None, 'cargo': {}, 'cmds': {}, 'unmapped': []}

    def put(fact, tag):                                  # tag None = take the green away
        if fact[0] == 'analyze':
            out['analyze'] = tag
            return
        where = out[{'cmd': 'cmds'}.get(fact[0], fact[0])]
        key = '|'.join(fact[1:])
        if tag is None:
            where.pop(key, None)
        else:
            where[key] = tag

    for tag, state, rc, steps, ended, script in sorted(rows, key=lambda r: (r[4] or 0, str(r[0]))):
        if state != 'ended' or not re.match(r'^[A-Za-z0-9_.-]+$', str(tag)):
            continue
        try:
            st = [(int(x[0]), str(x[1])) for x in json.loads(steps or '[]')]
        except (ValueError, TypeError, IndexError):
            st = []
        green = rc == 0 and bool(st) and all(x == 0 for x, _ in st)
        rec, args, env, cmds = None, [], {}, {}
        try:
            rec = json.load(open(os.path.join(launch_dir, '%s.json' % tag)))
            args = shlex.split(str(rec.get('args') or ''))
            env = dict(x.split('=', 1) for x in shlex.split(str(rec.get('env') or '')) if '=' in x)
            cmds = dict(x.split('|', 1) for x in args if x.startswith('T:') and '|' in x)
        except (OSError, ValueError, TypeError, AttributeError):
            rec = None
        base = os.path.basename(str(script or (rec or {}).get('script') or ''))
        unsure = []
        if rec is None and not green:
            out.update(fe={}, analyze=None, cargo={}, cmds={})
            out['unmapped'].append('%s: it did not end green and has no launch record, so nothing proved by a command is skipped' % tag)
        whole = []                                       # what the row as a whole proves, by its launch record
        if base == FE_CMD and rec is not None and args[:1] == ['file']:
            paths = [x.rstrip('/') for x in (env.get('L6_FETEST') or '').split()]
            whole = [('fe', x) for x in paths] if paths and all(SAFE_FE.match(x) for x in paths) else []
        elif base == FE_CMD and rec is not None and args[:1] == ['analyze']:
            whole = [('analyze',)]
        elif base == FE_CMD and green:
            unsure.append('a Flutter row with no launch record')
        for fact in whole:
            if green or any(x != 0 for x, _ in st) or rc not in (0, None):
                put(fact, tag if green else None)
        by_label = dict((lab, x) for x, lab in st)
        if base == GATE_CMD:
            toks = args[2].split() if rec is not None and len(args) >= 3 else None
            if toks is None and green:
                unsure.append('a gate row with no launch record')
            for t in toks or []:
                x = by_label.get('T:' + gate_stem(t))
                if x is not None and '+' not in t and GATE_SCRIPT.match(t) and (green or x != 0):
                    put(('gate', t), tag if green else None)
            if toks is None and not green:               # a red gate row that cannot be read: no script with one of its labels stays green
                for t in [t for t in out['gate'] if by_label.get('T:' + gate_stem(t)) not in (None, 0)]:
                    put(('gate', t), None)
        elif base in GATED_CMDS:
            for x, lab in st:
                if lab.startswith('T:') and SAFE_LABEL.match(lab[2:]) and (green or x != 0):
                    put(('gated', lab[2:]), tag if green else None)
        for x, lab in st:                                # what each step's RECORDED command proves
            if lab not in cmds:
                continue
            facts, un = step_facts(cmds[lab])
            for fact in facts:
                if green or x != 0:
                    put(fact, tag if green else None)
            if green:
                unsure += un
        out['unmapped'] += ['%s: %s' % (tag, u) for u in dict.fromkeys(unsure)]
    return out


def store_rows_at(conn, head):
    """The store's rows whose name carries the commit's first 8 hex -> green_at()'s input."""
    return [tuple(r) for r in conn.execute('select tag, state, rc, steps, ended_at, script from rows where sha8 = ?', (head[:8],))]


def look(change, cache=None, ask_docs=False, base=None, is_doc=None, rows_at=None, now=None):
    """Everything this step reads for ONE change, then the plan -> one dict for printing and for --json.
    rows_at: the store's rows at the change's commit (store_rows_at()), read by the caller while the store is open."""
    pr, head = int(change['pr']), str(change.get('head') or '')
    out = {'pr': pr, 'head': head, 'author': change.get('author'), 'base_ref': change.get('base'), 'rows': [], 'notes': [], 'reads': []}
    res = GU.read_arm_full(pr, ARM_WORKER, known=GU.read_known())       # the one reader of the arm's results, with the list of checks that fail on main too
    ok, why = eligible(change, res, admitted(pr, head), False)        # no ledger yet: nothing was ever launched by this step
    out.update(eligible=ok, reason=why, arm_result_at=(res or {}).get('when'), arm_state=GU.arm_state(res, change.get('head_since'), head))
    arm = {'checks': res['checks'], 'unread': res['unread']} if res and res.get('ok') else None
    if not SHA40.match(head):
        out['error'] = 'no commit on record for this change'
        return out
    files, gone, src = file_list(pr, head, cache)
    if files is None:
        out['error'] = src
        return out
    out.update(files=len(files), files_from=src)
    b = base if base else base_commit(head, change.get('base'))
    out['base'] = b
    out['reads'].append('base commit: ' + (b[:8] + (' (given)' if base else ' (merge base in lane 6\'s clone)') if b else 'not known here'))
    labels, word = gated_read(b, head) if b else (None, 'no base commit')
    out['reads'].append('gated rows: ' + word)
    lint_at_cut = clippy_at_cut_now()
    out['reads'].append('lint: ' + ('at the release cut while rr/%s exists (Captain 12 Dec): no clippy step per change' % CLIPPY_AT_CUT_FLAG
                                    if lint_at_cut else 'per change (rr/%s is absent)' % CLIPPY_AT_CUT_FLAG))
    fg = fgate_read(b, head, files, labels, cache=cache, pr=pr) if b else None
    out['reads'].append('feature-gated code: ' + ('read from the commit and its base in lane 6\'s clone' if fg is not None
                                                  else 'not read here, so the feature variants and the api-only build stay per change'))
    vman, ckeep = vector_manifest_read(head), cut_keep_read(pr)
    tree = test_tree(head)
    out['reads'].append('test folders: ' + ('read from the commit in lane 6\'s clone' if tree is not None else 'not readable here'))
    crates = sorted({m.group(1) for m in (re.match(r'^backend/crates/([^/]+)/.', f) for f in files) if m and SAFE_CRATE.match(m.group(1))})
    feats = crate_features(b, head, crates, cache=cache, pr=pr) if crates else {}
    if crates:
        out['reads'].append('feature lists: ' + ('the product\'s own (check-tests-lane.sh --print-features): ' + '; '.join('%s = %s' % (c, feats[c] or 'default features') for c in crates if c in feats)
                                                 + (('; NOT read for ' + ', '.join(c for c in crates if c not in feats)) if any(c not in feats for c in crates) else '')
                                                 if feats else 'could not be read here'))
    step = nltl_step()
    if crates:
        out['reads'].append('tests-lane step: ' + ('lane 6\'s rr/nltl-step.txt' if step else 'lane 6\'s rr/nltl-step.txt is not published'))
    green = green_at(rows_at) if rows_at is not None else None
    out['reads'].append('rows already green at this commit: ' + ('not read' if green is None else '%d row%s in the store at this commit' % (len(rows_at), '' if len(rows_at) == 1 else 's')))
    verdict = None
    if is_doc is not None and files and all(is_doc(f) for f in files) and ask_docs:
        verdict = docs_ask(head, pr)
    out['reads'].append('documentation rule: ' + ('lane 6\'s docs_no_rows.py' if is_doc is not None else 'lane 6\'s docs_no_rows.py is not on hand'))
    if res is not None and not res.get('ok'):
        out['reads'].append('the arm\'s result file could not be read (over 200 KB, or not a list)')
    rows, notes = plan(files, pr, head, b, removed=gone, arm=arm, is_doc=is_doc, docs_verdict=verdict, gated=labels, test_tree=tree,
                       features=feats, tl_step=step, green=green, clippy_at_cut=lint_at_cut, fgate=fg, vector_manifest=vman, cut_keep=ckeep)
    out.update(rows=rows, notes=notes, caps=guest_caps())
    out['cap_words'] = cap_words(out['caps'], len(rows))
    return out


def render(res):
    """Pure. One change's result as the lines the dry mode prints."""
    o = ['#%d %s by %s: %s: %s' % (res['pr'], (res.get('head') or '?')[:8], show(res.get('author') or 'not known'),
                                   'ELIGIBLE' if res.get('eligible') else 'NOT ELIGIBLE', res.get('reason'))]
    if res.get('error'):
        return o + ['  no plan: ' + res['error']]
    o.append('  files changed: %d (from %s)' % (res['files'], res['files_from']))
    o += ['  read: ' + x for x in res['reads']]
    o.append('  planned rows: %d' % len(res['rows']))
    if res['rows']:
        o.append('    H=%s%s' % (res['head'], '; B=%s' % res['base'] if res.get('base') else ''))
    for r in res['rows']:
        o.append('    %s (%s; database %s): %s' % (r['name'], r['kind'], 'yes' if r['needs_db'] else 'no', r['reason']))
        o.append('      ' + launcher_line(r))
    o.append('  ' + res['cap_words'])
    o.append('  notes: %d' % len(res['notes']))
    o += ['    - ' + n['text'] for n in res['notes']]
    return o


def main(argv=None):
    ap = argparse.ArgumentParser(description='Plan the own test rows of guest changes. Dry mode only: nothing is launched.')
    ap.add_argument('--dry', action='store_true', help='print the plan and launch nothing (the default, and the only mode there is)')
    ap.add_argument('--launch', action='store_true', help='refused: launching is not built')
    ap.add_argument('--pr', type=int, help='one change, whoever wrote it, instead of every open guest change')
    ap.add_argument('--cache', help='a folder that keeps each file list and feature list, so a second run does not read them again')
    ap.add_argument('--json', help='also write the plan to this file as JSON')
    ap.add_argument('--ask-docs', action='store_true', help='for a change that is documentation only by its file list, ask lane 6\'s '
                    'script for its verdict now (the script reads GitHub and may fetch into lane 6\'s clone)')
    ap.add_argument('--base', help='with --pr: the base commit (40 hex), instead of the merge base read from the clone')
    ap.add_argument('--ignore-green', action='store_true', help='plan as if no row were green at the commit yet (to compare a plan with a hand-written launcher)')
    a = ap.parse_args(argv)
    if a.launch:
        print('guest_rows: launching is not enabled in this build; the observer says when. Nothing was launched. '
              'Run it with --dry to see the plan.', file=sys.stderr)
        return 3
    if a.base and not (a.pr and SHA40.match(a.base)):
        print('guest_rows: --base needs --pr and a full commit (40 hex)', file=sys.stderr)
        return 2
    try:
        conn = open_store()
        changes = store_changes(conn, a.pr)
        if not a.pr:
            changes = [c for c in changes if GU.author_kind(c.get('author')) == 'guest']
        at = {c['pr']: store_rows_at(conn, c['head']) for c in changes if SHA40.match(str(c.get('head') or ''))} if not a.ignore_green else {}
        conn.close()
    except sqlite3.Error as e:
        print('guest_rows: the train\'s store could not be read (%s)' % e, file=sys.stderr)
        return 2
    is_doc = load_is_doc()
    print('guest_rows DRY: nothing is launched, nothing is written%s. %d %s.' % (
        ' except ' + a.json if a.json else '', len(changes), 'change' if a.pr else 'open guest changes'))
    results = []
    for c in changes:
        res = look(c, cache=a.cache, ask_docs=a.ask_docs, base=a.base, is_doc=is_doc, rows_at=at.get(c['pr']))
        results.append(res)
        print('\n'.join(render(res)))
    if a.pr and not changes:
        print('#%d is not in the train\'s store' % a.pr)
    if a.json:
        for res in results:
            for r in res.get('rows', []):
                r['launcher_line'] = launcher_line(r)
        with open(a.json + '.tmp', 'w') as f:
            json.dump({'mode': 'dry', 'written_at': int(time.time()), 'changes': results}, f, indent=1)
        os.replace(a.json + '.tmp', a.json)
    return 0


if __name__ == '__main__':
    sys.exit(main())
