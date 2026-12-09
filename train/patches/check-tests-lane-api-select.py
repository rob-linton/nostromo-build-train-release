#!/usr/bin/env python3
"""check-tests-lane-api-select.py: which integration test programs of sample_project-api a change needs.

The Captain's order, 9 Dec 2026: "narrow the API crate runs to the tests that changed". The crate has over a thousand
integration test programs (backend/crates/sample_project-api/tests/<name>.rs), and a change to the crate ran all of them.
This prints the ones the change itself touches. Python 3, standard library only; it reads files under --root and
writes nothing.

  usage: git diff --name-only <base> <head> | check-tests-lane-api-select.py [--root <repo>]
         check-tests-lane-api-select.py --selftest

  input   changed paths on standard input, one a line, relative to the repo root
  stdout  exactly ONE line:  SELECT <name> <name> ...   (unique, sorted; each [A-Za-z0-9_][A-Za-z0-9_-]{0,127})
                         or  NONE
  stderr  why <name>: changed
          why <name>: includes changed helper tests/<dir>
          ignored <path>: <reason>            for a path under the crate's tests folder that it cannot place
  exit    0 answered; 2 could not look (the root or the tests folder cannot be read, a read error): never 0 on a
          failed read

The rules
  1. backend/crates/sample_project-api/tests/<name>.rs changed, and the file EXISTS under --root  ->  <name>
     (a path that is no longer there was deleted: not selected).
  2. a file under backend/crates/sample_project-api/tests/<dir>/ changed  ->  every program tests/*.rs that includes that
     helper folder, by a line of one of the two forms the tree uses (read at product commit 1557a6819e, 9 Dec 2026:
     `mod common;` in 774 programs, `mod vector_support;` 65, `mod mcp_harness;` 42, `mod retrieval_eval_common;` 2;
     `#[path = "support/share_email.rs"]` 30, `#[path = "support/fake_ocr.rs"]` 4, `#[path = "common/mod.rs"]` 2,
     `#[path = "common/license_signing.rs"]` 1, `#[path = "common/license.rs"]` 1):
         mod <dir>;                     at the start of a line (spaces and `pub`, `pub(crate)` before it allowed)
         #[path = "<dir>/...            anywhere in a line (spaces around `=` and inside `#[` allowed)
     When tests/<dir>/main.rs exists, <dir> is a test program of its own (Cargo's rule) and is selected as changed.
  3. anything else  ->  nothing: a change under src/ alone selects no program (the crate's lib tests are another step);
     a path outside the crate's tests folder is not this script's to place and is not mentioned.
  4. test DATA (the observer's ruling, 9 Dec 2026: "a changed test data file is a changed test"): a changed file under
     tests/<dir>/ that NO program includes by the two forms above (tests/fixtures/ today) selects every program whose
     source names "<dir>/" inside a string literal; a changed file directly in tests/ that is not a .rs program selects
     every program whose source names its file name inside a string literal. If no program names it, that is said on
     stderr and nothing is selected (the lib tests still run: another step)."""
import os
import re
import sys

CRATE_TESTS = 'backend/crates/sample_project-api/tests'
NAME = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,127}')
READ_MAX = 4 * 1024 * 1024       # at most this much of one program file is read; a larger file is a read error


class CouldNotLook(Exception):
    pass


def safe(text):
    """Other people's text for one printed line: every character that is not printable is written as its code."""
    return ''.join(ch if ch.isprintable() else ch.encode('unicode_escape').decode('ascii') for ch in str(text))[:300]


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


def includes(path, folder):
    """Does this program file include the helper folder, by one of the two forms? A file that cannot be read is an error."""
    try:
        with open(path, 'rb') as fh:
            raw = fh.read(READ_MAX + 1)
    except OSError as e:
        raise CouldNotLook('%s cannot be read (%s)' % (safe(path), type(e).__name__))
    if len(raw) > READ_MAX:
        raise CouldNotLook('%s is over %d bytes' % (safe(path), READ_MAX))
    text = raw.decode('utf-8', 'replace')
    d = re.escape(folder)
    return re.search(r'(?m)^[ \t]*(?:pub(?:\([a-z:_ ]+\))?[ \t]+)?mod[ \t]+%s[ \t]*;' % d, text) is not None \
        or re.search(r'#[ \t]*\[[ \t]*path[ \t]*=[ \t]*"%s/' % d, text) is not None


def names_in_string(path, needle):
    """Does this program file name `needle` inside a string literal ("...", r"...", r#"..."#)? A file that cannot be
    read is an error, as in includes()."""
    try:
        with open(path, 'rb') as fh:
            raw = fh.read(READ_MAX + 1)
    except OSError as e:
        raise CouldNotLook('%s cannot be read (%s)' % (safe(path), type(e).__name__))
    if len(raw) > READ_MAX:
        raise CouldNotLook('%s is over %d bytes' % (safe(path), READ_MAX))
    text = raw.decode('utf-8', 'replace')
    return re.search(r'"(?:[^"\\\n]|\\.)*?%s' % re.escape(needle), text) is not None


def select(paths, root):
    """The changed paths and the repo root -> (sorted program names, {name: why}, [(path, reason)] ignored).
    Raises CouldNotLook when the root or the tests folder cannot be read."""
    tests = os.path.join(root, *CRATE_TESTS.split('/'))
    if not os.path.isdir(root):
        raise CouldNotLook('the root %s is not a folder that can be read' % safe(root))
    if not os.path.isdir(tests):
        raise CouldNotLook('the tests folder %s is missing' % CRATE_TESTS)
    why, ignored, helpers, datafiles = {}, [], [], []
    known = None
    for raw in paths:
        p = raw.rstrip('\r\n')
        if p.startswith('./'):
            p = p[2:]
        if not p.strip() or not p.startswith(CRATE_TESTS + '/'):
            continue                                       # empty, or outside the crate's tests folder: not this script's
        rest = p[len(CRATE_TESTS) + 1:]
        parts = rest.split('/')
        if '\x00' in p or any(x in ('', '.', '..') for x in parts):
            ignored.append((p, 'not a plain path'))
            continue
        if len(parts) == 1:
            if not rest.endswith('.rs'):
                if NAME.fullmatch(rest.replace('.', '_')) and (rest, p) not in datafiles:
                    datafiles.append((rest, p))            # test data directly in tests/: rule 4, by its file name
                else:
                    ignored.append((p, 'not a plain file name'))
            elif not NAME.fullmatch(rest[:-3]):
                ignored.append((p, 'not a plain program name'))
            elif not os.path.isfile(os.path.join(tests, rest)):
                ignored.append((p, 'no such file under the root: deleted, not selected'))
            else:
                why[rest[:-3]] = 'changed'
            continue
        if not NAME.fullmatch(parts[0]):
            ignored.append((p, 'not a plain folder name'))
        elif os.path.isfile(os.path.join(tests, parts[0], 'main.rs')):
            why[parts[0]] = 'changed'                      # tests/<dir>/main.rs: a test program of its own
        elif (parts[0], p) not in helpers:
            helpers.append((parts[0], p))
    for folder in sorted({d for d, _ in helpers}):
        if known is None:
            known = programs(tests)
        users = [n for n in sorted(known) if includes(known[n], folder)]
        for n in users:
            why.setdefault(n, 'includes changed helper tests/%s' % folder)
        if not users:                                      # test data in a folder: rule 4, by "<dir>/" in a string
            users = [n for n in sorted(known) if names_in_string(known[n], folder + '/')]
            for n in users:
                why.setdefault(n, 'names changed test data tests/%s/ in a string' % folder)
        if not users:
            ignored += [(p, 'no test program includes the folder tests/%s (by `mod %s;` or `#[path = "%s/`) or names "%s/" in a string' % (folder, folder, folder, folder))
                        for d, p in helpers if d == folder]
    for name, p in datafiles:
        if known is None:
            known = programs(tests)
        users = [n for n in sorted(known) if names_in_string(known[n], name)]
        for n in users:
            why.setdefault(n, 'names changed test data tests/%s in a string' % name)
        if not users:
            ignored.append((p, 'no test program names "%s" in a string' % name))
    return sorted(why), why, ignored


def main(argv):
    root = '.'
    args = list(argv[1:])
    if args == ['--selftest']:
        return selftest()
    if len(args) == 2 and args[0] == '--root':
        root = args[1]
    elif args:
        sys.stderr.write('usage: check-tests-lane-api-select.py [--root <repo>] < changed-paths   |   --selftest\n')
        return 2
    try:
        lines = sys.stdin.buffer.read().decode('utf-8', 'replace').split('\n')
        names, why, ignored = select(lines, root)
    except CouldNotLook as e:
        sys.stderr.write('could not look: %s\n' % e)
        return 2
    except OSError as e:
        sys.stderr.write('could not look: %s\n' % type(e).__name__)
        return 2
    for n in names:
        sys.stderr.write('why %s: %s\n' % (n, why[n]))
    for p, reason in ignored:
        sys.stderr.write('ignored %s: %s\n' % (safe(p), reason))
    sys.stdout.write(('SELECT ' + ' '.join(names) if names else 'NONE') + '\n')
    return 0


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
    T = CRATE_TESTS + '/'
    try:
        r1 = tree({T + 'a_tests.rs': 'mod common;\n#[test] fn a() {}\n', T + 'b_tests.rs': '    pub mod common;\n', T + 'c_tests.rs': '// mod common;\nfn x() { let s = "mod common;"; }\n',
                   T + 'd_tests.rs': '#[path = "support/share_email.rs"]\nmod share_email;\n', T + 'e_tests.rs': '#[path="support/fake_ocr.rs"] mod fake_ocr;\n',
                   T + 'f_tests.rs': 'mod commonx;\nmod xcommon;\n#[path = "supportx/a.rs"] mod a;\n', T + 'g_tests.rs': 'fn f() { let p = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/fixtures/x.json"); }\n// fixtures/ in a comment\n', T + 'h_tests.rs': 'let r = r#"see seed.sql here"#;\n', T + 'common/mod.rs': '', T + 'common/harness.rs': '', T + 'support/share_email.rs': '',
                   T + 'fixtures/x.json': '{}', T + 'unnamed_data/y.bin': '', T + 'seed.sql': '', T + 'whole/main.rs': '', T + 'whole/part.rs': '', T + 'NOTES.md': '', 'backend/crates/sample_project-api/src/lib.rs': '',
                   'backend/crates/other/tests/a_tests.rs': ''})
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
              (rc, out) == (0, 'SELECT g_tests\n') and err == 'why g_tests: names changed test data tests/fixtures/ in a string\n')
        rc, out, err = run(r1, [T + 'unnamed_data/y.bin'])
        check('a data folder no program includes or names selects nothing, and the path is said', (rc, out) == (0, 'NONE\n') and err.startswith('ignored %sunnamed_data/y.bin: no test program includes the folder tests/unnamed_data' % T))
        rc, out, err = run(r1, [T + 'seed.sql'])
        check('a data file directly in tests/ is selected by its name in a string (a raw string counts)', (rc, out) == (0, 'SELECT h_tests\n'))
        check('a folder with its own main.rs is a test program: selected as changed', run(r1, [T + 'whole/part.rs']) == (0, 'SELECT whole\n', 'why whole: changed\n'))
        check('a change under src/ alone selects nothing and says nothing', run(r1, ['backend/crates/sample_project-api/src/lib.rs', 'backend/Cargo.lock', 'README.md']) == (0, 'NONE\n', ''))
        check('a test of ANOTHER crate is not this script\'s', run(r1, ['backend/crates/other/tests/a_tests.rs']) == (0, 'NONE\n', ''))
        check('a file directly in the tests folder that no program names is said, and selects nothing', run(r1, [T + 'NOTES.md'])[1:] == ('NONE\n', 'ignored %sNOTES.md: no test program names "NOTES.md" in a string\n' % T))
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
        check('an unknown option: exit 2', run(None, [], ['--bogus'])[0] == 2 and run(r1, [], ['--root'])[0] == 2)
    finally:
        shutil.rmtree(t, ignore_errors=True)
    print('%d failed' % len(bad) if bad else 'all passed')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
