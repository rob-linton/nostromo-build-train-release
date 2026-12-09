#!/usr/bin/env python3
"""guest_rows.py: plans a guest change's OWN test rows from the files it changes. DRY mode only: it launches nothing.

A guest is an outside author (live.author_kind: not one of the fleet's own logins, not a robot). Today the guest arm runs a
guest change's STANDARD checks and then nothing starts the change's own tests; lane 6 placed them by hand on 9 Dec 2026.
This program is the missing step's planner (docs/GUEST-ROWS.md; the owner's order of 9 Dec 2026: "guest access to the
train needs to work correctly and smoothly without hand holding").

  plan(files, pr, head, base, ...)  PURE. The table: files changed -> planned rows and notes. No input or output.
  eligible(change, ...)             PURE. May this step act on the change at its present commit, and why not.
  launcher_line(row)                PURE. The line a hand-written launcher of lane 6 would hold for the row, for a
                                    person to compare. It is never run by this program.

Everything else here READS: the train's store (opened read-only), guest intake's admission files, the guest arm's
result files, lane 6's one shared definition of a documentation file (rr/docs_no_rows.py, used as it is), lane 6's own
calculator for the feature-gated rows (rr/gated-rows.py, git reads only, no cargo), lane 6's clone of the product (git
reads only, never a fetch) and GitHub's file list of a change (one read for each change and commit, kept in --cache).

It never launches, never writes to GitHub, never writes a file except the one --json names. A file name from a change is
other people's text: it goes into a row only after it passes a strict pattern, because lane 6's commands put those words
into a shell line on the build host. A name that does not pass is LEFT OUT and named in a note.

usage: guest_rows.py [--dry] [--pr N] [--cache DIR] [--json FILE] [--ask-docs] [--base SHA]
       guest_rows.py --launch        refused: launching is not built
"""
import argparse
import glob
import importlib.util
import json
import os
import re
import sqlite3
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def _live():
    """The status page's module, for the ONE rule on who is a guest and the ONE hold-label pattern."""
    spec = importlib.util.spec_from_file_location('live', os.path.join(HERE, 'live.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


L = _live()

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
ARM_WORKER = os.environ.get('TRAIN_ARM_WORKER', os.path.join(os.path.dirname(RR.rstrip('/')), 'arm_worker'))
CLONE = os.environ.get('TRAIN_PRODUCT_CLONE', '/home/reviewer/src/sample_project6')       # lane 6's clone: read, never fetched into
GH_CWD = os.environ.get('TRAIN_GH_CWD', '/home/reviewer/src/sample_project-bt-skill')      # a clone with the gh login context
GH_REPO = os.environ.get('TRAIN_PRODUCT_REPO', 'ExampleOrg/sample_project')
GH = os.environ.get('TRAIN_GH', 'gh')                # the GitHub command; a test points it at nothing

TRAIN_LABELS = ('train', 'train2')
MAX_ROWS = 6             # planned rows for one change; a row past it is left out and named
MAX_FE = 40              # test files and folders in one Flutter file row
MAX_TESTS = 40           # test programs in one Rust row
MAX_GATES = 9            # gate scripts in one gate row (lane 6's launcher header: the remote argument limit)

# Lane 6's launch interface, as its launchers 1475, 1483 and 1490 of 9 Dec 2026 use it (the oracle file).
L6_RR = '/var/tmp/example-lane/rr'          # every queue-X command runs from here
T_FE, T_ROWS, T_GATED, T_GATE = 14400, 200, 300, 200     # the `timeout N` in front of each launch command, in seconds
EF_LABEL = 'sample_project-api[embedded-frontend]'
# The feature list of a crate's steps. Only what lane 6's own lines show is here: sample_project-api from launcher 1483,
# sample_project-arrow-flight from its earlier rows. A crate not listed gets its default features and a note.
CRATE_FEATURES = {'sample_project-api': 's3,azure,test-license-injection,dev-mock-storage',
                  'sample_project-arrow-flight': 'engine'}
I18N_TESTS = 'test/core/i18n'
# The scoped tests-lane step, byte for byte from launcher 1483, with the base commit put in at @BASE@.
TL_STEP = ('T:check-tests-lane|( cd .. && B=@BASE@; P=$(mktemp -d); trap "rm -rf \\"$P\\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )')
MARKER = 'L6-CARGO-BLOCKED'

SHA40 = re.compile(r'^[0-9a-f]{40}$')
SAFE_FE = re.compile(r'^test(/[A-Za-z0-9_][A-Za-z0-9_.-]*)+$')              # a Flutter test path, relative to frontend/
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

# Paths nothing on the train runs. Each is NAMED in a note; none gets a row.
NO_RUN_DIRS = (('.claude/', '.claude'), ('e2e/', 'end-to-end'), ('frontend/integration_test/', 'end-to-end'),
               ('MCP-chrome-testing/', 'MCP-chrome-testing'), ('bench/', 'bench'), ('tests/embed/', 'tests/embed'),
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


def test_label(name):
    """Pure. A step label from a test program's name, as lane 6 shortened one by hand:
    pr_2026_12_09_transfer_personal_library_tests -> transfer-personal-library."""
    s = re.sub(r'^pr_\d{4}_\d{2}_\d{2}_', '', name)
    s = re.sub(r'_tests?$', '', s) or name
    return re.sub(r'[^A-Za-z0-9]+', '-', s).strip('-') or 'test'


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


def arm_split(arm):
    """Pure. The guest arm's result list -> what became of each standard check, by its key:
      blocked   a real result code that is not 0, with cargo blocked (the count, or the marker in its tail): the check
                could not run where the arm runs. Not failed: not run, it needs a build host.
      not_run   the arm wrote NOT-RUN: left for the ordinary rows.
      failed    a real result code that is not 0 and cargo was not blocked: a failure, for the author.
      passed_blocked  result 0 although cargo was blocked at least once.
      unread    an item this cannot read.
    The tail is looked at for the marker only; no tail text is ever copied anywhere."""
    out = {'blocked': [], 'not_run': [], 'failed': [], 'passed_blocked': [], 'unread': 0}
    for it in arm or []:
        if not isinstance(it, dict) or not isinstance(it.get('key'), str):
            out['unread'] += 1
            continue
        key, rc, cb = it['key'], it.get('rc'), it.get('cargo_blocked')
        hit = (isinstance(cb, int) and not isinstance(cb, bool) and cb >= 1) or MARKER in str(it.get('tail') or '')
        if rc == 'NOT-RUN':
            out['not_run'].append(key)
        elif isinstance(rc, bool) or not isinstance(rc, int):
            out['unread'] += 1
        elif rc != 0:
            out['blocked' if hit else 'failed'].append(key)
        elif hit:
            out['passed_blocked'].append(key)
    return out


def tl_hint_expected(files):
    """Pure. The pick hint the scoped tests-lane row should get, AS FAR AS A FILE LIST SHOWS: 'tlscope=none' when no
    backend crate, migration, SQL file or workspace manifest is in it, else 'capped'. It is an expectation for a person
    to read. The decision is lane 6's nltl, from the product script's own plan output at launch (it also knows the
    files outside backend/ that a backend test reads, which a file list cannot show)."""
    for f in files:
        if f in WHOLE_BACKEND or re.match(r'^backend/crates/[^/]+/.', f) or f.startswith('backend/migrations/') or f.endswith('.sql'):
            return 'capped'
    return 'tlscope=none'


# ---------------------------------------------------------------------------------------------------------------------
# The planner.

def plan(files, pr, head, base, removed=(), arm=None, is_doc=None, docs_verdict=None, gated=None, test_tree=None,
         features=None, max_rows=MAX_ROWS, max_fe=MAX_FE, max_tests=MAX_TESTS, max_gates=MAX_GATES):
    """PURE: no input or output. The own rows of one guest change, from the files it changes -> (rows, notes).

    files         every changed path, as GitHub lists them (a renamed file under its new name)
    pr, head      the change's number and its commit (40 hex)
    base          the commit the change is measured from (40 hex), or None when it is not known: then the two rows that
                  need it (gated, scoped tests-lane) are left out and a note says so
    removed       the paths in `files` that the change deletes: a deleted test is never asked to run
    arm           the guest arm's result list ([{key, rc, cargo_blocked, tail, ...}]) or None
    is_doc        lane 6's one definition of a documentation file, as a function of one path (None: not on hand)
    docs_verdict  lane 6's verdict on the whole change when it was asked: (True, why) = documentation only, no rows;
                  (False, why) = its rows stay; None = not asked
    gated         the labels lane 6's own gated calculator gave for this change (a list, maybe empty), or None when the
                  read could not be done here: then a gated row that lets lane 6's command decide is planned
    test_tree     every path under frontend/test/ at the commit, or None when the tree could not be read: then no
                  mirrored test folder is planned and a note names them
    features      {crate: 'a,b'} to add to or replace CRATE_FEATURES

    A row: {'name', 'kind', 'pick', 'env', 'argv', 'cwd', 'stdin', 'needs_db', 'timeout', 'reason', 'files'}.
      kind      fe-file | fe-analyze | l1-rows | gated | scoped-tl | gate-cargo-blocked
      pick      None (the command picks its own slot) or {'tag', 'pr', 'db'}: the launcher's `pick` call that comes first
      env       environment words, in lane 6's order. A value of None is the slot the pick gave (L6_SLOT).
      argv      the command as a list. No word of it is ever put through a shell by this program.
      timeout   the `timeout N` in front of the launch command, in seconds (not how long the row may run)
    A note: {'kind', 'text', 'files'}. The kind 'no-row' is the one the watchdog will warn on.
    """
    if not (isinstance(pr, int) and not isinstance(pr, bool) and 0 < pr < 10 ** 7):
        raise ValueError('pr is not a change number')
    if not SHA40.match(str(head or '')):
        raise ValueError('head is not a full commit')
    if base is not None and not SHA40.match(str(base)):
        raise ValueError('base is not a full commit')
    files = [f for f in dict.fromkeys(files or []) if isinstance(f, str) and f]
    removed = set(removed or ())
    feats = dict(CRATE_FEATURES)
    feats.update(features or {})
    rows, notes = [], []
    blocked_by_arm = arm_split(arm)

    if docs_verdict is not None and docs_verdict[0]:
        notes.append(note('docs-only', 'documentation checks only: lane 6\'s shared rule says this change is documentation only '
                          '(%s); no row is planned' % show(docs_verdict[1]), files))
        if blocked_by_arm['blocked']:
            notes.append(note('arm-blocked-docs', 'not run for want of a build host, and not planned, because lane 6\'s commands '
                              'launch nothing for a documentation-only change: ' + names(blocked_by_arm['blocked']), blocked_by_arm['blocked']))
        return rows, notes

    fe_tests, fe_bad, lib_files, i18n_hit = [], [], [], []
    tests_by_crate, crates, crate_bad, helpers = {}, {}, [], []
    docs, norun, unknown, gone_tests, whole = [], {}, [], [], []
    for f in files:
        m = re.match(r'^backend/crates/([^/]+)/(.+)$', f)
        if f.startswith('frontend/test/') and f.endswith('_test.dart'):
            rel = f[len('frontend/'):]
            if f in removed:
                gone_tests.append(f)
            elif SAFE_FE.match(rel) and '..' not in rel:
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
        elif is_doc is not None and is_doc(f):
            docs.append(f)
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
        if not (SAFE_FE.match(folder) and '..' not in folder):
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
            ok = [p for p in direct if SAFE_FE.match(p)]
            fe_bad.extend('frontend/' + p for p in direct if not SAFE_FE.match(p))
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
    if len(fe_list) > max_fe:
        cut = fe_list[max_fe:]
        fe_list = fe_list[:max_fe]
        notes.append(note('cap', 'the Flutter file row takes at most %d entries: %d left out: %s' % (max_fe, len(cut), names(cut)), cut))
    if fe_list:
        tag = 'gfe%d' % pr
        rows.append({'name': tag, 'kind': 'fe-file', 'pick': None,
                     'env': {'SLOTPICK_TAGHINT': '%s #%d' % (tag, pr), 'L6_FETAG': tag, 'L6_FETEST': ' '.join(fe_list), 'L6_ENV_U': '1'},
                     'argv': ['timeout', str(T_FE), 'bash', 'queue-X-fe.sh', 'file', head], 'cwd': L6_RR, 'stdin': '/dev/null',
                     'needs_db': False, 'timeout': T_FE, 'reason': 'Flutter tests: ' + '; '.join(fe_why),
                     'files': sorted(set(['frontend/' + x for x in fe_tests] + i18n_hit + lib_files))})
    if lib_files:
        tag = 'gfa%d' % pr
        rows.append({'name': tag, 'kind': 'fe-analyze', 'pick': None,
                     'env': {'SLOTPICK_TAGHINT': '%s #%d' % (tag, pr), 'L6_FETAG': tag, 'L6_ENV_U': '1'},
                     'argv': ['timeout', str(T_FE), 'bash', 'queue-X-fe.sh', 'analyze', head], 'cwd': L6_RR, 'stdin': '/dev/null',
                     'needs_db': False, 'timeout': T_FE, 'reason': 'Flutter analyze: files under frontend/lib changed: ' + names(lib_files, 4),
                     'files': list(lib_files)})

    # --- Rust: one step for each changed test program; clippy and fmt for the changed crates together.
    cl = sorted(crates)
    if not all(re.match(r'^[A-Za-z0-9_,/-]*$', str(feats.get(c) or '')) for c in cl):
        raise ValueError('a feature list holds a character that is not safe in a step')
    if cl:
        steps, used, why = [], set(), []
        progs = [(c, n, f) for c in cl for n, f in sorted(tests_by_crate.get(c, []))]
        if len(progs) > max_tests:
            cut = [f for _, _, f in progs[max_tests:]]
            progs = progs[:max_tests]
            notes.append(note('cap', 'the Rust row takes at most %d test programs: %d left out: %s' % (max_tests, len(cut), names(cut)), cut))
        for c, n, f in progs:
            first = 'a-' + test_label(n)
            lab = first if first not in used else '%s-%s' % (first, short(c))
            k = 2
            while lab in used:
                lab = '%s-%s-%d' % (first, short(c), k)
                k += 1
            used.add(lab)
            fe = feats.get(c) or ''
            steps.append('T:%s|../scripts/test-lane.sh cargo test --locked -p %s%s --no-fail-fast --test %s -- --test-threads=1'
                         % (lab, c, ' --features ' + fe if fe else '', n))
        if progs:
            why.append('the changed test programs alone (%s)' % names([f for _, _, f in progs], 4))
        union = ','.join(dict.fromkeys(x for c in cl for x in (feats.get(c) or '').split(',') if x))
        sh = '-'.join(short(c) for c in cl)
        sh = sh if len(sh) <= 60 else '%dcrates' % len(cl)
        ps = ' '.join('-p ' + c for c in cl)
        steps.append('T:b-clippy-%s|cargo clippy --locked %s%s --all-targets -- -D warnings' % (sh, ps, ' --features ' + union if union else ''))
        steps.append('T:b-fmt-%s|cargo fmt --check %s && echo FMT-OK' % (sh, ps))
        why.append('clippy and fmt for the changed crates (%s)' % ', '.join(cl))
        tag = 'a%dr' % pr
        rows.append({'name': tag, 'kind': 'l1-rows', 'pick': {'tag': tag, 'pr': pr, 'db': 1},
                     'env': {'L6_SLOT': None, 'SLOTPICK_DB': '1', 'L6_ENV_U': '1'},
                     'argv': ['timeout', str(T_ROWS), 'bash', 'queue-X-l1-rows.sh', tag, head] + steps, 'cwd': L6_RR, 'stdin': None,
                     'needs_db': True, 'timeout': T_ROWS, 'reason': 'Rust: ' + '; '.join(why),
                     'files': sorted(f for c in cl for f in crates[c])})
        bare = [c for c in cl if c not in feats]
        if bare:
            notes.append(note('features', 'no feature list is on record for %s: its steps use the crate\'s default features, so a test '
                              'behind a feature does not run in the Rust row (the scoped tests-lane row runs the crate with the product\'s '
                              'own feature list)' % ', '.join(bare), []))
    if crate_bad:
        notes.append(note('unsafe-name', 'left out, never passed on: a crate or test name that is not safe in a step of lane 6\'s row '
                          'command: ' + names(crate_bad), crate_bad))
    if helpers:
        notes.append(note('helper', 'a test helper, not a test program, so it gets no step of its own (the scoped tests-lane row runs the '
                          'tests that use it): ' + names(helpers), helpers))
    if gone_tests:
        notes.append(note('removed', 'a deleted test is not asked to run: ' + names(gone_tests), gone_tests))

    # --- The feature-gated row.
    gated_paths = [f for f in files if re.match(r'^(backend/crates|tools)/[^/]+/.', f) or f == 'backend/Cargo.lock' or f.startswith('backend/migrations/')]
    if 'backend/Cargo.toml' in files:
        notes.append(note('gated', 'the gated row is left out: backend/Cargo.toml changed, and lane 6\'s gated command would then run '
                          'EVERY feature-gated row; that needs a person', ['backend/Cargo.toml']))
    elif gated is None and gated_paths and base is None:
        notes.append(note('gated', 'the gated row is left out: it needs the base commit, which is not known here', gated_paths))
    elif gated is None and gated_paths:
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
        if good and base is None:
            notes.append(note('gated', 'the gated row is left out: it needs the base commit, which is not known here', gated_paths))
        elif good:
            sfx = 'ef' if good == [EF_LABEL] else str(pr)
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

    # --- The scoped tests-lane row.
    if cl and whole:
        notes.append(note('tests-lane', 'the scoped tests-lane row is left out: %s changed, and the tests-lane script would then run the '
                          'WHOLE backend; that needs a person' % names(whole), whole))
    elif cl and base is None:
        notes.append(note('tests-lane', 'the scoped tests-lane row is left out: it needs the base commit, which is not known here', []))
    elif cl:
        tag = 'a%dtls' % pr
        rows.append({'name': tag, 'kind': 'scoped-tl', 'pick': {'fn': 'nltl', 'pr': pr, 'db': 1}, 'env': {},
                     'argv': ['nltl', str(pr), head, tag, base, TL_STEP.replace('@BASE@', base)], 'cwd': L6_RR, 'stdin': None,
                     'needs_db': True, 'timeout': T_ROWS, 'via': 'the shell function nltl of /tmp/lane_six/nltl.inc: it picks the slot itself',
                     'hint_expected': tl_hint_expected(files),
                     'reason': 'scoped tests-lane: files of backend crates changed (%s); the hint is expected to be the capped one, and '
                               'nltl decides it from the product script\'s own plan at launch' % ', '.join(cl),
                     'files': sorted(f for c in cl for f in crates[c])})

    # --- The standard checks that could not run where the arm runs: one gate row on a build host (nine scripts a row).
    a = blocked_by_arm
    toks, bad_keys = [], []
    for k in a['blocked']:
        t = gate_token(k)
        if t is None:
            bad_keys.append(k)
        elif t not in toks:
            toks.append(t)
    for i in range(0, len(toks), max(1, max_gates)):
        part = toks[i:i + max(1, max_gates)]
        n = i // max(1, max_gates)
        if n > 24:
            notes.append(note('cap', 'gate scripts left out, too many for this step to name rows for: ' + names(toks[i:]), toks[i:]))
            break
        tag = 'gcb%d%s' % (pr, '' if n == 0 else chr(ord('a') + n))
        rows.append({'name': tag, 'kind': 'gate-cargo-blocked', 'pick': {'tag': tag, 'pr': pr, 'db': 0},
                     'env': {'L6_SLOT': None, 'SLOTPICK_DB': '0', 'L6_ENV_U': '1'},
                     'argv': ['timeout', str(T_GATE), 'bash', 'queue-X-gaterow.sh', head, tag, ' '.join(part)], 'cwd': L6_RR, 'stdin': None,
                     'needs_db': False, 'timeout': T_GATE,
                     'reason': 'standard checks that were not run where the arm runs, because cargo is blocked there: they need a build '
                               'host: ' + names(part, 9),
                     'files': []})
    if bad_keys:
        notes.append(note('unsafe-name', 'left out, never passed on: a standard check that needs a build host but whose key is not a plain '
                          'script path that lane 6\'s gate command takes: ' + names(bad_keys), bad_keys))
    if a['not_run']:
        notes.append(note('arm-not-run', 'the arm left these standard checks for the ordinary rows (NOT-RUN); this rule does not plan '
                          'them: ' + names(a['not_run'], 12), a['not_run']))
    if a['failed']:
        notes.append(note('arm-failed', 'failed in the standard checks; for its author: ' + names(a['failed'], 12), a['failed']))
    if a['passed_blocked']:
        notes.append(note('arm-passed-blocked', 'passed in the standard checks although cargo was blocked there; not run again by this '
                          'step: ' + names(a['passed_blocked'], 12), a['passed_blocked']))
    if a['unread']:
        notes.append(note('arm-unread', '%d item%s of the arm\'s result could not be read' % (a['unread'], '' if a['unread'] == 1 else 's'), []))

    # --- What gets no row, said out loud.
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
        notes.append(note('not-run-on-train', 'nothing on the train runs these (%s): %s' % (word, names(norun[word])), norun[word]))
    nr = whole + unknown
    if nr:
        notes.append(note('no-row', 'files this step has no row for: ' + names(nr, 12), nr))

    if len(rows) > max_rows:
        cut = rows[max_rows:]
        rows = rows[:max_rows]
        notes.append(note('cap', 'at most %d rows for one change: left out: %s' % (max_rows, ', '.join('%s (%s)' % (r['name'], r['kind']) for r in cut)),
                          []))
    if not rows:
        notes.append(note('nothing', 'nothing more runnable: no row is planned for this change', []))
    return rows, notes


# ---------------------------------------------------------------------------------------------------------------------
# Eligibility.

def eligible(change, arm_result_mtime, intake_admitted, launched_before, fleet=None):
    """PURE. May this step act on the change at its present commit -> (yes or no, why).
    change: {'pr', 'head', 'state', 'draft', 'labels' (a list, or the store's JSON text), 'author', 'head_since'}.
    arm_result_mtime: when the newest result file of the guest arm for this change was written (None: there is none).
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
    kind = L.author_kind(change.get('author'), fleet)
    if change.get('state') != 'OPEN':
        why.append('it is not open')
    if kind != 'guest':
        why.append({'fleet': 'its author is one of the fleet\'s own', 'bot': 'its author is a robot'}.get(kind, 'its author is not known'))
    if not any(x in TRAIN_LABELS for x in labels):
        why.append('it has no train label')
    if change.get('draft'):
        why.append('it is a draft')
    if any(L.HOLD_LABEL.search(x) for x in labels):
        why.append('it carries a hold label')
    if not SHA40.match(str(change.get('head') or '')):
        why.append('its commit is not known')
    if not intake_admitted:
        why.append('guest intake has not admitted it at this commit')
    since = change.get('head_since')
    if arm_result_mtime is None:
        why.append('its standard checks have no result yet')
    elif not isinstance(since, (int, float)) or isinstance(since, bool) or arm_result_mtime <= since:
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
    """Pure. One planned row -> the line lane 6 writes for such a row in a /tmp/lane_six/postcut-rows-N.sh launcher (the forms
    of launchers 1483 and 1490), with $H the commit and $B the base."""
    kind, argv, name = row['kind'], row['argv'], row['name']
    if kind == 'scoped-tl':
        return 'nltl %s $H %s $B %s &' % (argv[1], argv[3], _q(argv[5], True))
    env = ' '.join('%s=%s' % (k, '$s' if v is None else _q(v, k in QUOTED_ALWAYS)) for k, v in row['env'].items())
    cmd = 'timeout %s bash %s' % (argv[1], argv[3])
    if kind in ('fe-file', 'fe-analyze'):
        return '( TP=%s; echo "%s %s :: $(res "$(%s %s %s $H 2>&1 </dev/null)")" ) &' % (name, name, argv[4], env, cmd, argv[4])
    if kind == 'gated':
        cmd += ' $H $B'
    elif kind == 'l1-rows':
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


def arm_result(pr, arm_worker=None):
    """The newest result file of the guest arm for a change -> (when it was written, its list), or (None, None)."""
    best = None
    for f in glob.glob(os.path.join(arm_worker or ARM_WORKER, 'l6-%d-res-*-par.json' % int(pr))):
        try:
            t = os.path.getmtime(f)
        except OSError:
            continue
        if best is None or t > best[0]:
            best = (t, f)
    if best is None:
        return None, None
    try:
        data = json.load(open(best[1]))
    except (OSError, ValueError):
        return best[0], None
    return best[0], data if isinstance(data, list) else None


def file_list(pr, head, cache=None, gh=None):
    """A change's file list -> ([paths], {deleted paths}, where it came from), or (None, None, why not). One GitHub read
    for a change and commit; with a cache folder a second run reads the file kept there instead."""
    keep = os.path.join(cache, '%d-%s.files' % (int(pr), head[:8])) if cache else None
    text, src = None, 'GitHub'
    if keep and os.path.isfile(keep):
        text, src = open(keep).read(), 'the cache'
    else:
        try:
            r = (gh or subprocess.run)([GH, 'api', 'repos/%s/pulls/%d/files' % (GH_REPO, int(pr)), '--paginate', '--jq', '.[] | {s: .status, f: .filename}'],
                                       capture_output=True, text=True, timeout=120, cwd=GH_CWD)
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


def look(change, cache=None, ask_docs=False, base=None, is_doc=None, now=None):
    """Everything this step reads for ONE change, then the plan -> one dict for printing and for --json."""
    pr, head = int(change['pr']), str(change.get('head') or '')
    out = {'pr': pr, 'head': head, 'author': change.get('author'), 'base_ref': change.get('base'), 'rows': [], 'notes': [], 'reads': []}
    arm_t, arm = arm_result(pr)
    ok, why = eligible(change, arm_t, admitted(pr, head), False)       # no ledger yet: nothing was ever launched by this step
    out.update(eligible=ok, reason=why, arm_result_at=arm_t)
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
    tree = test_tree(head)
    out['reads'].append('test folders: ' + ('read from the commit in lane 6\'s clone' if tree is not None else 'not readable here'))
    verdict = None
    if is_doc is not None and files and all(is_doc(f) for f in files) and ask_docs:
        verdict = docs_ask(head, pr)
    out['reads'].append('documentation rule: ' + ('lane 6\'s docs_no_rows.py' if is_doc is not None else 'lane 6\'s docs_no_rows.py is not on hand'))
    if arm_t is not None and arm is None:
        out['reads'].append('the arm\'s result file could not be parsed')
    rows, notes = plan(files, pr, head, b, removed=gone, arm=arm, is_doc=is_doc, docs_verdict=verdict, gated=labels, test_tree=tree)
    out.update(rows=rows, notes=notes)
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
    o.append('  notes: %d' % len(res['notes']))
    o += ['    - ' + n['text'] for n in res['notes']]
    return o


def main(argv=None):
    ap = argparse.ArgumentParser(description='Plan the own test rows of guest changes. Dry mode only: nothing is launched.')
    ap.add_argument('--dry', action='store_true', help='print the plan and launch nothing (the default, and the only mode there is)')
    ap.add_argument('--launch', action='store_true', help='refused: launching is not built')
    ap.add_argument('--pr', type=int, help='one change, whoever wrote it, instead of every open guest change')
    ap.add_argument('--cache', help='a folder that keeps each file list, so a second run does not read GitHub again')
    ap.add_argument('--json', help='also write the plan to this file as JSON')
    ap.add_argument('--ask-docs', action='store_true', help='for a change that is documentation only by its file list, ask lane 6\'s '
                    'script for its verdict now (the script reads GitHub and may fetch into lane 6\'s clone)')
    ap.add_argument('--base', help='with --pr: the base commit (40 hex), instead of the merge base read from the clone')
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
        conn.close()
    except sqlite3.Error as e:
        print('guest_rows: the train\'s store could not be read (%s)' % e, file=sys.stderr)
        return 2
    if not a.pr:
        changes = [c for c in changes if L.author_kind(c.get('author')) == 'guest']
    is_doc = load_is_doc()
    print('guest_rows DRY: nothing is launched, nothing is written%s. %d %s.' % (
        ' except ' + a.json if a.json else '', len(changes), 'change' if a.pr else 'open guest changes'))
    results = []
    for c in changes:
        res = look(c, cache=a.cache, ask_docs=a.ask_docs, base=a.base, is_doc=is_doc)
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
