#!/usr/bin/env python3
"""check-tests-lane-api-select.py: which integration test programs of a crate a change needs.

The Captain's order, 9 Dec 2026: "narrow the API crate runs to the tests that changed". sample_project-api has over a
thousand integration test programs (backend/crates/sample_project-api/tests/<name>.rs), and a change to the crate ran all
of them. This prints the ones the change itself touches, for sample_project-api or for any crate named with --crate.
Python 3, standard library only; it reads files under --root and writes nothing.

  usage: git diff --name-only <base> <head> | check-tests-lane-api-select.py [--root <repo>] [--crate <name>]...
         check-tests-lane-api-select.py --selftest

  input   changed paths on standard input, one a line, relative to the repo root
  --crate the crate whose backend/crates/<name>/tests/ is read (default sample_project-api); may be given several times
  stdout  with one crate (or none named), exactly ONE line:
              SELECT <name> <name> ...   (unique, sorted; each [A-Za-z0-9_][A-Za-z0-9_-]{0,127})
              NONE                       no program of the crate is needed
              WHOLE                      run the crate whole (rule 5)
          with several --crate, one line for each crate, in the order given, with the crate as the second word:
              SELECT <crate> <name> ...  /  NONE <crate>  /  WHOLE <crate>
  stderr  why <name>: <reason>           one line for each selected program   (several crates: why <crate> <name>: ...)
          whole: <path>: <reason>        why the answer is WHOLE              (several crates: whole <crate>: ...)
          ignored <path>: <reason>       a path under the crate's tests folder that it cannot place
  exit    0 answered; 2 could not look (the root or a crate's tests folder cannot be read, a crate name that is not
          plain, a read error): never 0 on a failed read

The rules, for a crate C at backend/crates/C
  1. tests/<name>.rs changed, and the file EXISTS under --root  ->  <name>
     (a path that is no longer there was deleted: not selected).
  2. a file under tests/<dir>/ changed  ->  every program tests/*.rs that includes that helper folder, by a line of one
     of the two forms the tree uses (sample_project-api at product commit 1557a6819e, 9 Dec 2026: `mod common;` in 774
     programs, `mod vector_support;` 65, `mod mcp_harness;` 42, `mod retrieval_eval_common;` 2;
     `#[path = "support/share_email.rs"]` 30, `#[path = "support/fake_ocr.rs"]` 4, `#[path = "common/mod.rs"]` 2,
     `#[path = "common/license_signing.rs"]` 1, `#[path = "common/license.rs"]` 1):
         mod <dir>;                     at the start of a line (spaces and `pub`, `pub(crate)` before it allowed)
         #[path = "<dir>/...            anywhere in a line (spaces around `=` and inside `#[` allowed)
     When tests/<dir>/main.rs exists, <dir> is a test program of its own (Cargo's rule) and is selected as changed.
  3. READERS (the observer's ruling, 9 Dec 2026: "a changed test data file is a changed test"; lane 6's spec): a
     changed file under src/ (any file), a changed file under tests/<dir>/ that no program includes by rule 2, or a
     changed file directly in tests/ that is not a .rs program  ->  every program whose source NAMES it inside a
     string literal ("...", r"...", r#"..."#, b"..."; not in a comment):
         its file name          "sample.pdf", alone or at the end of a path ("src/ocr/sample.pdf",
                                "../src/routes/users.rs"); not as part of a longer name ("xsample.pdf")
         for tests/<dir>/ only  the folder, as "<dir>/" ("fixtures/", "/tests/fixtures/x.json": a test that builds
                                the path from the folder); not as part of a longer name ("myfixtures/")
     This covers include_str!("../src/..."), the source-pin guards and test data read by a path.
  4. a changed file under src/ (code or data) that no program names  ->  nothing beyond the programs of SRC_WALKERS
     (the crate's lib tests are another step: the Captain's rule; the observer's ruling of 9 Dec: templates and
     catalogues are compiled into the lib its tests load). Any src/ change also selects the crate's SRC_WALKERS, the
     programs that walk src/ and name no file (census and fingerprint guards).
     A changed .rs file in a tests folder that no program includes or names: nothing, and it is said.
  5. a changed DATA file (not .rs) under tests/ that NO program names  ->  WHOLE: run the crate whole, so that a test
     data edit cannot go unseen. Except .md files under tests/: notes, they select nothing (the observer, 9 Dec).
  6. anything else  ->  nothing: the crate's own Cargo.toml and build.rs, a path outside backend/crates/C, another
     crate's files. Migrations are the tests-lane's own exception, not this script's."""
import os
import re
import sys

DEFAULT_CRATE = 'sample_project-api'
CRATE = re.compile(r'[a-z0-9][a-z0-9_-]{0,63}')
NAME = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,127}')
READ_MAX = 4 * 1024 * 1024       # at most this much of one program file is read; a larger file is a read error
# Rust source, as far as string literals go: a comment, a raw string, a string, a char literal. Only the string
# literals are kept (groups 2 and 3); the others are matched so that a quote inside them starts nothing.
TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|b?r(#*)"(.*?)"\1|b?"((?:[^"\\]|\\.)*)"|' + r"'(?:[^'\\\n]|\\[^'\n]{1,8})'", re.S)


class CouldNotLook(Exception):
    pass


def safe(text):
    """Other people's text for one printed line: every character that is not printable is written as its code."""
    return ''.join(ch if ch.isprintable() else ch.encode('unicode_escape').decode('ascii') for ch in str(text))[:300]


# Programs that read src/ by WALKING it (census and fingerprint guards: they list the source files and check every one),
# so they name no file a change could match. The observer's ruling, 9 Dec 2026: they run on ANY src/ change of their
# crate. Found by reading sample_project-api's tests at product commit 1557a6819e.
SRC_WALKERS = {
    'sample_project-api': (
        'classification_label_write_invalidation_audit',
        'pr_1703_followup_parked_library_query_audit',
        'pr_2026_07_12_cold_ratchet_tests',
        'pr_2026_07_27_node_fingerprint_single_implementation_tests',
        'pr_2026_10_09_label_source_write_site_census_tests',
    ),
}


def crate_dir(crate):
    return 'backend/crates/' + crate


def programs(tests):
    """The test programs in the tests folder -> {name: path of its file}: tests/<name>.rs, and tests/<dir>/main.rs."""
    out = {}
    try:
        entries = sorted(os.listdir(tests))
    except OSError as e:
        raise CouldNotLook('the tests folder cannot be listed (%s)' % type(e).__name__)
    for n in entries:
        p = os.path.join(tests, n)
        if n.endswith('.rs') and os.path.isfile(p) and NAME.fullmatch(n[:-3]):
            out[n[:-3]] = p
        elif NAME.fullmatch(n) and os.path.isfile(os.path.join(p, 'main.rs')):
            out[n] = os.path.join(p, 'main.rs')
    return out


def read_program(path, cache):
    """THE one read of a program file -> (its text, the list of its string literals). Kept in `cache`, so a file is
    read once however many rules ask. A file that cannot be read, or is over READ_MAX, is an error, never skipped."""
    if path not in cache:
        try:
            with open(path, 'rb') as fh:
                raw = fh.read(READ_MAX + 1)
        except OSError as e:
            raise CouldNotLook('%s cannot be read (%s)' % (safe(path), type(e).__name__))
        if len(raw) > READ_MAX:
            raise CouldNotLook('%s is over %d bytes' % (safe(path), READ_MAX))
        text = raw.decode('utf-8', 'replace')
        cache[path] = (text, [m.group(2) if m.group(2) is not None else m.group(3) for m in TOKEN.finditer(text) if m.group(2) is not None or m.group(3) is not None])
    return cache[path]


def includes(path, folder, cache):
    """Does this program file include the helper folder, by one of the two forms of rule 2?"""
    text = read_program(path, cache)[0]
    d = re.escape(folder)
    return re.search(r'(?m)^[ \t]*(?:pub(?:\([a-z:_ ]+\))?[ \t]+)?mod[ \t]+%s[ \t]*;' % d, text) is not None \
        or re.search(r'#[ \t]*\[[ \t]*path[ \t]*=[ \t]*"%s/' % d, text) is not None


NAME_BEFORE = re.compile(r'[A-Za-z0-9_.-]')
NAME_AFTER = re.compile(r'[A-Za-z0-9_]')


def names(lit, rel, folder=None):
    """Pure. Does ONE string literal name the changed file (rule 3)?
    rel: the file's path from the crate ('src/ocr/sample.pdf', 'tests/fixtures/x.json'): the string names it when it holds
    the file's name, alone or at the end of a path, and not as part of a longer name. folder: for test data in
    tests/<dir>/, the <dir>: the string names it when it holds "<dir>/" (a test that builds the path from the folder)."""
    for word in (rel.rsplit('/', 1)[-1],) + ((folder + '/',) if folder else ()):
        i = lit.find(word)
        while i != -1:
            if not (i and NAME_BEFORE.match(lit[i - 1])) and not (word[-1] != '/' and NAME_AFTER.match(lit[i + len(word):i + len(word) + 1])):
                return True
            i = lit.find(word, i + 1)
    return False


def answer(paths, root, crate=DEFAULT_CRATE, cache=None):
    """The changed paths, the repo root and ONE crate -> {'whole': [(path, reason)] (not empty = run the crate whole),
    'names': sorted program names, 'why': {name: why}, 'ignored': [(path, reason)]}.
    Raises CouldNotLook when the root or the crate's tests folder cannot be read."""
    if not CRATE.fullmatch(crate or ''):
        raise CouldNotLook('the crate name %s is not plain' % safe(crate))
    base = crate_dir(crate)
    tests = os.path.join(root, *base.split('/'), 'tests')
    if not os.path.isdir(root):
        raise CouldNotLook('the root %s is not a folder that can be read' % safe(root))
    if not os.path.isdir(tests):
        raise CouldNotLook('the tests folder %s/tests is missing' % base)
    cache = {} if cache is None else cache
    why, ignored, whole, helpers, readers = {}, [], [], [], []
    known = [None]

    def progs():
        if known[0] is None:
            known[0] = programs(tests)
        return known[0]
    for raw in paths:
        p = raw.rstrip('\r\n')
        if p.startswith('./'):
            p = p[2:]
        if not p.strip() or not p.startswith(base + '/'):
            continue                                       # empty, or outside this crate: not this script's
        rel = p[len(base) + 1:]
        parts = rel.split('/')
        if parts[0] not in ('src', 'tests') or len(parts) < 2:
            continue                                       # the crate's Cargo.toml, build.rs, benches/: rule 6
        if '\x00' in p or any(x in ('', '.', '..') for x in parts):
            if parts[0] == 'tests':
                ignored.append((p, 'not a plain path'))
            continue
        if parts[0] == 'src':
            if (p, rel, None) not in readers:
                readers.append((p, rel, None))             # a file under src/: by its name in a string (rule 3)
            continue
        rest = parts[1:]
        if len(rest) == 1:
            f = rest[0]
            if not f.endswith('.rs'):
                if (p, rel, None) not in readers:
                    readers.append((p, rel, None))         # a data file directly in tests/: by its name (rule 3)
            elif not NAME.fullmatch(f[:-3]):
                ignored.append((p, 'not a plain program name'))
            elif not os.path.isfile(os.path.join(tests, f)):
                ignored.append((p, 'no such file under the root: deleted, not selected'))
            else:
                why[f[:-3]] = 'changed'
            continue
        if not NAME.fullmatch(rest[0]):
            ignored.append((p, 'not a plain folder name'))
        elif os.path.isfile(os.path.join(tests, rest[0], 'main.rs')):
            why[rest[0]] = 'changed'                       # tests/<dir>/main.rs: a test program of its own
        elif (rest[0], p, rel) not in helpers:
            helpers.append((rest[0], p, rel))
    for folder in sorted({h[0] for h in helpers}):
        users = [n for n in sorted(progs()) if includes(progs()[n], folder, cache)]
        for n in users:
            why.setdefault(n, 'includes changed helper tests/%s' % folder)
        if not users:                                      # no program includes the folder: its files are read, if at all, by name
            readers += [(p, rel, d) for d, p, rel in helpers if d == folder]
    for p, rel, folder in readers:
        users = [n for n in sorted(progs()) if any(names(lit, rel, folder) for lit in read_program(progs()[n], cache)[1])]
        for n in users:
            why.setdefault(n, 'names changed file %s in a string' % safe(rel)[:120])
        if users:
            continue
        if rel.startswith('tests/') and rel.endswith('.md'):
            ignored.append((p, 'a note under tests/ (the observer, 9 Dec): selects nothing'))
        elif rel.startswith('tests/') and not rel.endswith('.rs'):
            whole.append((p, 'a changed test data file that no test program names: the crate runs whole, so that the change cannot go unseen'))
        elif rel.startswith('tests/'):
            ignored.append((p, 'no test program includes or names it'))
        # a src/ file (code or data: templates and catalogues are compiled into the lib) that no program names: nothing
        # beyond the lib tests, which are another step (the observer's ruling, 9 Dec)
    if any(r.startswith('src/') for _, r, _ in readers):
        for n in SRC_WALKERS.get(crate, ()):
            if n in progs():
                why.setdefault(n, 'walks src/ (a census or fingerprint guard): runs on any src/ change of its crate')
    return {'whole': whole, 'names': sorted(why), 'why': why, 'ignored': ignored}


def select(paths, root, crate=DEFAULT_CRATE):
    """answer(), as (sorted program names, {name: why}, [(path, reason)] ignored, is the answer WHOLE)."""
    a = answer(paths, root, crate)
    return a['names'], a['why'], a['ignored'], bool(a['whole'])


def main(argv):
    root, crates = '.', []
    args = list(argv[1:])
    if args == ['--selftest']:
        return selftest()
    while args:
        if args[0] in ('--root', '--crate') and len(args) >= 2:
            if args[0] == '--root':
                root = args[1]
            else:
                crates.append(args[1])
            args = args[2:]
        else:
            sys.stderr.write('usage: check-tests-lane-api-select.py [--root <repo>] [--crate <name>]... < changed-paths   |   --selftest\n')
            return 2
    several = len(crates) > 1
    crates = crates or [DEFAULT_CRATE]
    try:
        if len(set(crates)) != len(crates):
            raise CouldNotLook('a crate is named twice')
        lines = sys.stdin.buffer.read().decode('utf-8', 'replace').split('\n')
        cache = {}
        got = [(c, answer(lines, root, c, cache)) for c in crates]       # every crate is looked at before a word is printed
    except CouldNotLook as e:
        sys.stderr.write('could not look: %s\n' % e)
        return 2
    except OSError as e:
        sys.stderr.write('could not look: %s\n' % type(e).__name__)
        return 2
    out = []
    for c, a in got:
        tag = (' ' + c) if several else ''
        if a['whole']:
            for p, reason in a['whole']:
                sys.stderr.write('whole%s: %s: %s\n' % (tag, safe(p), reason))
            out.append('WHOLE' + tag)
        else:
            for n in a['names']:
                sys.stderr.write('why%s %s: %s\n' % (tag, n, a['why'][n]))
            out.append(('SELECT%s %s' % (tag, ' '.join(a['names']))) if a['names'] else 'NONE' + tag)
        for p, reason in a['ignored']:
            sys.stderr.write('ignored %s: %s\n' % (safe(p), reason))
    sys.stdout.write('\n'.join(out) + '\n')
    return 0


def _literal_checks():
    cache = {}
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'x.rs')
        with open(p, 'w') as fh:
            fh.write('// "in/a/comment.txt"\n/* "in/a/block.txt" */\nlet c = \'"\'; let a = "plain.txt"; let b = r#"raw "quoted" file.txt"#;\nlet m = "two\nlines.txt";\nlet e = "esc\\"aped.txt"; let l: &\'static str = "life.txt";\n')
        lits = read_program(p, cache)[1]
    return lits == ['plain.txt', 'raw "quoted" file.txt', 'two\nlines.txt', 'esc\\"aped.txt', 'life.txt']


def selftest():
    """Builds made-up trees in a temp folder and checks the rules both ways. Exit 0 when every check passes."""
    import shutil
    import subprocess
    import tempfile
    t = tempfile.mkdtemp(prefix='api-select-selftest-')
    bad = []

    def check(name, cond):
        print(('PASS ' if cond else 'FAIL ') + name)
        if not cond:
            bad.append(name)

    def tree(files):
        r = tempfile.mkdtemp(dir=t)
        for rel, text in files.items():
            p = os.path.join(r, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w') as fh:
                fh.write(text)
        return r

    def run(root, paths, extra=()):
        r = subprocess.run([sys.executable, '-I', os.path.abspath(__file__)] + (['--root', root] if root is not None else []) + list(extra),
                           input='\n'.join(paths) + ('\n' if paths else ''), capture_output=True, text=True, cwd=t)
        return r.returncode, r.stdout, r.stderr
    T = crate_dir(DEFAULT_CRATE) + '/tests/'
    try:
        r1 = tree({T + 'a_tests.rs': 'mod common;\n#[test] fn a() {}\n', T + 'b_tests.rs': '    pub mod common;\n', T + 'c_tests.rs': '// mod common;\nfn x() { let s = "mod common;"; }\n',
                   T + 'd_tests.rs': '#[path = "support/share_email.rs"]\nmod share_email;\n', T + 'e_tests.rs': '#[path="support/fake_ocr.rs"] mod fake_ocr;\n',
                   T + 'f_tests.rs': 'mod commonx;\nmod xcommon;\n#[path = "supportx/a.rs"] mod a;\n', T + 'g_tests.rs': 'fn f() { let p = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/fixtures/x.json"); }\n// fixtures/ in a comment\n', T + 'h_tests.rs': 'let r = r#"see seed.sql here"#;\n', T + 'common/mod.rs': '', T + 'common/harness.rs': '', T + 'support/share_email.rs': '',
                   T + 'fixtures/x.json': '{}', T + 'unnamed_data/y.bin': '', T + 'seed.sql': '', T + 'whole/main.rs': '', T + 'whole/part.rs': '', T + 'NOTES.md': '', 'backend/crates/sample_project-api/src/lib.rs': '',
                   'backend/crates/other/tests/a_tests.rs': '', T + 'unnamed_data/z.rs': '',
                   T + 'pin_tests.rs': 'const SRC: &str = include_str!("../src/routes/users.rs");\n// "src/lib.rs" in a comment\n',
                   T + 'walk_tests.rs': 'let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("src/walked");\n', T + 'ocr_tests.rs': 'let pdf = dir.join("scan.pdf");\n',
                   'backend/crates/sample_project-api/src/routes/users.rs': '', 'backend/crates/sample_project-api/src/testdata/scan.pdf': '', 'backend/crates/sample_project-api/src/templates/mail.html': '',
                   'backend/crates/third/tests/t_tests.rs': ''})
        check('a changed program that exists is selected, with why "changed"', run(r1, [T + 'a_tests.rs']) == (0, 'SELECT a_tests\n', 'why a_tests: changed\n'))
        check('two changed programs: one line, unique, sorted', run(r1, [T + 'd_tests.rs', T + 'a_tests.rs', T + 'a_tests.rs'])[:2] == (0, 'SELECT a_tests d_tests\n'))
        rc, out, err = run(r1, [T + 'gone_tests.rs'])
        check('a deleted program (no such file under the root) is NOT selected, and it is said', (rc, out) == (0, 'NONE\n') and err == 'ignored %sgone_tests.rs: no such file under the root: deleted, not selected\n' % T)
        rc, out, err = run(r1, [T + 'common/harness.rs'])
        check('a changed helper: its two users are selected, the non-users are not (a comment, a string, a longer name do not count)',
              (rc, out) == (0, 'SELECT a_tests b_tests\n') and err == 'why a_tests: includes changed helper tests/common\nwhy b_tests: includes changed helper tests/common\n')
        check('a helper included by #[path = "<dir>/...": both spellings of the attribute', run(r1, [T + 'support/share_email.rs'])[:2] == (0, 'SELECT d_tests e_tests\n'))
        check('a program that changed AND includes a changed helper is said once, as changed',
              run(r1, [T + 'a_tests.rs', T + 'common/mod.rs'])[2] == 'why a_tests: changed\nwhy b_tests: includes changed helper tests/common\n')
        rc, out, err = run(r1, [T + 'fixtures/x.json'])
        check('changed test data in tests/fixtures/: the program naming "fixtures/" in a string is selected (not one naming it in a comment)',
              (rc, out) == (0, 'SELECT g_tests\n') and err == 'why g_tests: names changed file tests/fixtures/x.json in a string\n')
        rc, out, err = run(r1, [T + 'unnamed_data/y.bin'])
        check('a DATA file that no program includes or names: WHOLE, so that a data edit cannot go unseen', (rc, out) == (0, 'WHOLE\n') and err.startswith('whole: %sunnamed_data/y.bin: a changed test data file that no test program names' % T))
        rc, out, err = run(r1, [T + 'unnamed_data/z.rs'])
        check('a .rs file in a tests folder that no program includes or names: nothing, and it is said', (rc, out) == (0, 'NONE\n') and err == 'ignored %sunnamed_data/z.rs: no test program includes or names it\n' % T)
        rc, out, err = run(r1, [T + 'seed.sql'])
        check('a data file directly in tests/ is selected by its name in a string (a raw string counts)', (rc, out) == (0, 'SELECT h_tests\n'))
        check('a folder with its own main.rs is a test program: selected as changed', run(r1, [T + 'whole/part.rs']) == (0, 'SELECT whole\n', 'why whole: changed\n'))
        check('a change under src/ alone selects nothing and says nothing', run(r1, ['backend/crates/sample_project-api/src/lib.rs', 'backend/Cargo.lock', 'README.md']) == (0, 'NONE\n', ''))
        check('a test of ANOTHER crate is not this script\'s', run(r1, ['backend/crates/other/tests/a_tests.rs']) == (0, 'NONE\n', ''))
        check('a .md note under tests/ that no program names selects nothing (the observer: notes)', run(r1, [T + 'NOTES.md'])[:2] == (0, 'NONE\n'))
        C = 'backend/crates/sample_project-api/'
        check('a changed .rs file under src/ that a program names by its path is a changed test input: that program', run(r1, [C + 'src/routes/users.rs']) == (0, 'SELECT pin_tests\n', 'why pin_tests: names changed file src/routes/users.rs in a string\n'))
        check('a changed .rs file under src/ that NO program names selects nothing (lib tests only) and says nothing', run(r1, [C + 'src/lib.rs']) == (0, 'NONE\n', ''))
        check('a program that names only a FOLDER under src/ ("src/walked") names no file in it: a .rs or data file there selects nothing (lib tests)',
              run(r1, [C + 'src/walked/deep/zeta.rs'])[:2] == (0, 'NONE\n') and run(r1, [C + 'src/walked/deep/zeta.json'])[:2] == (0, 'NONE\n'))
        check('a data file under src/ is selected by its file name in a string', run(r1, [C + 'src/testdata/scan.pdf'])[:2] == (0, 'SELECT ocr_tests\n'))
        check('a data file under src/ that no program names selects nothing (lib tests: the observer, templates are compiled into the lib)', run(r1, [C + 'src/templates/mail.html'])[:2] == (0, 'NONE\n'))
        check('WHOLE wins over a selection: one line, the word alone', run(r1, [T + 'a_tests.rs', T + 'unnamed_data/y.bin'])[1] == 'WHOLE\n')
        check('part of a longer file name does not count ("scan.pdf" does not name can.pdf)', run(r1, [C + 'src/testdata/can.pdf'])[:2] == (0, 'NONE\n'))
        r5 = tree({T + 'pr_2026_07_12_cold_ratchet_tests.rs': 'fn walk() {}\n', T + 'classification_label_write_invalidation_audit.rs': '', T + 'other_tests.rs': '',
                   'backend/crates/sample_project-api/src/lib.rs': '', 'backend/crates/other/tests/pr_2026_07_12_cold_ratchet_tests.rs': ''})
        check('a lone src/*.rs change selects exactly the crate\'s SRC_WALKERS that exist (the observer, 9 Dec)',
              run(r5, [C + 'src/lib.rs'])[:2] == (0, 'SELECT classification_label_write_invalidation_audit pr_2026_07_12_cold_ratchet_tests\n'))
        check('SRC_WALKERS are per crate: another crate\'s src change does not select a program of the same name there', run(r5, ['backend/crates/other/src/x.rs'], ['--crate', 'other'])[:2] == (0, 'NONE\n'))
        check('a tests/ change alone does not select the SRC_WALKERS', run(r5, [T + 'other_tests.rs'])[:2] == (0, 'SELECT other_tests\n'))
        O = 'backend/crates/other/'
        check('--crate names the crate to read: its own program', run(r1, [O + 'tests/a_tests.rs', T + 'a_tests.rs'], ['--crate', 'other']) == (0, 'SELECT a_tests\n', 'why a_tests: changed\n'))
        check('with no --crate the crate is sample_project-api, as before', run(r1, [O + 'tests/a_tests.rs', T + 'd_tests.rs'])[:2] == (0, 'SELECT d_tests\n'))
        rc, out, err = run(r1, [O + 'tests/a_tests.rs', T + 'd_tests.rs', T + 'unnamed_data/y.bin'], ['--crate', 'other', '--crate', 'sample_project-api', '--crate', 'third'])
        check('several --crate: one line for each crate in the order given, the crate as the second word: SELECT, WHOLE and NONE',
              (rc, out) == (0, 'SELECT other a_tests\nWHOLE sample_project-api\nNONE third\n') and 'why other a_tests: changed\n' in err and 'whole sample_project-api: ' in err)
        check('a crate name that is not plain, a crate with no tests folder, a crate named twice: exit 2, nothing on stdout',
              all(run(r1, [], a)[:2] == (2, '') for a in (['--crate', '../x'], ['--crate', 'A'], ['--crate', 'nosuch'], ['--crate', 'other', '--crate', 'other'], ['--crate', 'other', '--crate', 'nosuch'])))
        hostile = [T + 'a b.rs', T + '$(id).rs', T + '-x.rs', T + 'a;b.rs', T + "it's.rs", T + '../../../etc/passwd.rs', T + 'x' * 200 + '.rs', T + '`id`/mod.rs', T + 'a|b/mod.rs', T + '..//x.rs', T + 'a\x1b[31m.rs']
        rc, out, err = run(r1, hostile + [T + 'a_tests.rs'])
        check('hostile names are never selected: each is ignored, and the plain one beside them is selected', (rc, out) == (0, 'SELECT a_tests\n') and err.count('\nignored ') + err.startswith('ignored ') == len(hostile))
        check('nothing that is not printable reaches the output', all(ch.isprintable() or ch == '\n' for ch in out + err))
        check('every selected name is plain', all(NAME.fullmatch(n) for n in out.split()[1:]))
        check('empty input: NONE, exit 0', run(r1, []) == (0, 'NONE\n', '') and run(r1, ['', '   ']) == (0, 'NONE\n', ''))
        check('a path given as ./<path>, and one with a carriage return, are read as the path', run(r1, ['./' + T + 'a_tests.rs\r'])[:2] == (0, 'SELECT a_tests\n'))
        check('an unreadable root: exit 2, nothing on stdout, the reason on stderr', run(os.path.join(t, 'no-such-root'), [T + 'a_tests.rs'])[:2] == (2, '')
              and run(os.path.join(t, 'no-such-root'), [])[2].startswith('could not look: '))
        r2 = tree({'backend/crates/sample_project-api/src/lib.rs': ''})
        check('a root with no tests folder: exit 2 (never NONE)', run(r2, [T + 'a_tests.rs'])[:2] == (2, '') and run(r2, [])[0] == 2)
        r3 = tree({T + 'a_tests.rs': 'mod common;\n', T + 'common/mod.rs': ''})
        os.symlink(os.path.join(t, 'nowhere'), os.path.join(r3, T + 'broken_tests.rs'))
        os.mkdir(os.path.join(r3, T + 'dir_tests.rs'))
        check('a program file that cannot be read while looking for a helper\'s users is NOT skipped quietly: a folder or a dead link named like a program is no program',
              run(r3, [T + 'common/mod.rs'])[:2] == (0, 'SELECT a_tests\n'))
        if os.geteuid() != 0:
            os.chmod(os.path.join(r3, T + 'a_tests.rs'), 0)
            check('a program file that cannot be opened: exit 2, never a shorter list', run(r3, [T + 'common/mod.rs'])[:2] == (2, ''))
            os.chmod(os.path.join(r3, T + 'a_tests.rs'), 0o644)
        check('with no --root the current folder is the root', subprocess.run([sys.executable, '-I', os.path.abspath(__file__)], input=T + 'a_tests.rs\n', capture_output=True, text=True, cwd=r1).stdout == 'SELECT a_tests\n')
        check('a string in a comment, a block comment or a char literal names nothing; a raw string and a string over two lines do', _literal_checks())
        check('an unknown option: exit 2', run(None, [], ['--bogus'])[0] == 2 and run(r1, [], ['--root'])[0] == 2)
    finally:
        shutil.rmtree(t, ignore_errors=True)
    print('%d failed' % len(bad) if bad else 'all passed')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
