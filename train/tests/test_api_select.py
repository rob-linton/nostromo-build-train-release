#!/usr/bin/env python3
"""test_api_select.py: the selection of sample_project-api's test programs for a change
(train/patches/check-tests-lane-api-select.py, ONE standalone file that lane 6 ships to the product byte for byte), and
the pure parts of its replay (train/bin/measure/api_narrow_replay.py).
Made-up trees in a temp folder; no network, no live store, no product checkout.
API_SELECT_UNDER_TEST and API_REPLAY_UNDER_TEST name other copies to test (the planted-fault runner uses them)."""
import importlib.util, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.environ.get('API_SELECT_UNDER_TEST') or os.path.join(HERE, '..', 'patches', 'check-tests-lane-api-select.py')
REPLAY = os.environ.get('API_REPLAY_UNDER_TEST') or os.path.join(HERE, '..', 'bin', 'measure', 'api_narrow_replay.py')
sys.dont_write_bytecode = True
TMP = tempfile.mkdtemp(prefix='test-api-select-')
os.environ.update(TRAIN_V3_STATE=os.path.join(TMP, 'state'), TRAIN_RR=os.path.join(TMP, 'rr'), TRAIN_PRODUCT_CHECKOUT=os.path.join(TMP, 'no-product'))
bad = 0


def check(name, cond):
    global bad
    print(('PASS ' if cond else 'FAIL ') + name)
    bad += 0 if cond else 1


def eq(got, want, name):
    check(name, got == want)
    if got != want:
        print('   got:  %r\n   want: %r' % (got, want))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


S = load('api_select', SCRIPT)
T = 'backend/crates/sample_project-api/tests/'


def tree(files):
    r = tempfile.mkdtemp(dir=TMP)
    for rel, text in files.items():
        p = os.path.join(r, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w').write(text)
    return r


def run(root, paths, args=None, cwd=None):
    r = subprocess.run([sys.executable, '-I', SCRIPT] + (args if args is not None else ['--root', root]), input='\n'.join(paths) + ('\n' if paths else ''), capture_output=True, text=True, cwd=cwd or TMP)
    return r.returncode, r.stdout, r.stderr


# A tree in the shapes the real one uses (read at product commit 1557a6819e): `mod common;`, `#[path = "support/x.rs"]`.
R = tree({T + 'alpha_tests.rs': 'mod common;\n\n#[tokio::test]\nasync fn a() {}\n', T + 'beta_tests.rs': 'mod common;\nmod vector_support;\n', T + 'gamma_tests.rs': '#[test]\nfn g() {}\n',
          T + 'share_tests.rs': '#[path = "support/share_email.rs"]\nmod share_email;\n', T + 'ocr_tests.rs': '    #[path = "support/fake_ocr.rs"]\n    mod fake_ocr;\n',
          T + 'tricky_tests.rs': '// mod common;\n/// mod common;\nlet s = "mod common;";\nmod commons;\nmod uncommon;\nuse crate::common;\n#[path = "supportive/a.rs"] mod a;\n#[path = "x/support/a.rs"] mod b;\n',
          T + 'pubmod_tests.rs': 'pub mod common;\n', T + 'pubcrate_tests.rs': 'pub(crate) mod common ;\n', T + 'tight_tests.rs': '#[path="support/share_email.rs"]mod share_email;\n',
          T + 'common/mod.rs': 'pub mod harness;\n', T + 'common/harness.rs': '', T + 'support/share_email.rs': '', T + 'support/fake_ocr.rs': '', T + 'vector_support/mod.rs': '',
          T + 'fixtures/a.json': '{}', T + 'own/main.rs': 'mod part;\n', T + 'own/part.rs': '', T + 'ENDPOINTS.md': '', T + 'alpha_tests.rs.bak': '',
          'backend/crates/sample_project-api/src/routes/users.rs': '', 'backend/crates/sample_project-api/Cargo.toml': '', 'backend/crates/sample_project-db/tests/alpha_tests.rs': '',
          'backend/Cargo.lock': '', 'backend/Cargo.toml': ''})

print('# rule 1: a changed program that exists')
eq(run(R, [T + 'alpha_tests.rs']), (0, 'SELECT alpha_tests\n', 'why alpha_tests: changed\n'), 'a changed program is selected: one line on stdout, one why line on stderr')
eq(run(R, [T + 'gamma_tests.rs', T + 'alpha_tests.rs', T + 'gamma_tests.rs'])[1], 'SELECT alpha_tests gamma_tests\n', 'several: unique and sorted')
eq(run(R, [T + 'gone_tests.rs']), (0, 'NONE\n', 'ignored %sgone_tests.rs: no such file under the root: deleted, not selected\n' % T), 'a deleted program (the path is not under the root) is NOT selected, and it is said')
eq(run(R, [T + 'gone_tests.rs', T + 'alpha_tests.rs'])[1], 'SELECT alpha_tests\n', 'a deleted program beside a changed one: only the one that exists')
eq(run(R, [T + 'ENDPOINTS.md'])[1:], ('NONE\n', 'ignored %sENDPOINTS.md: no test program names "ENDPOINTS.md" in a string\n' % T), 'a file in the tests folder that is not a .rs file is no program')
eq(run(R, [T + 'alpha_tests.rs.bak'])[1], 'NONE\n', 'a name that only begins like a program is no program')
eq(run(R, ['backend/crates/sample_project-db/tests/alpha_tests.rs', 'backend/crates/sample_project-apix/tests/alpha_tests.rs', 'x/' + T + 'alpha_tests.rs']), (0, 'NONE\n', ''), 'a test of ANOTHER crate, or the same path under another folder, is not selected and not mentioned')

print('# rule 2: a changed helper folder')
eq(run(R, [T + 'common/harness.rs']), (0, 'SELECT alpha_tests beta_tests pubcrate_tests pubmod_tests\n', ''.join('why %s: includes changed helper tests/common\n' % n for n in ('alpha_tests', 'beta_tests', 'pubcrate_tests', 'pubmod_tests'))),
   'a changed file in tests/common/: every program with a `mod common;` line (also `pub mod`, `pub(crate) mod`), and no other: not a comment, a string, `mod commons;`, `mod uncommon;` or `use crate::common`')
eq(run(R, [T + 'support/fake_ocr.rs'])[1], 'SELECT ocr_tests share_tests tight_tests\n', 'a changed file in tests/support/: every program with `#[path = "support/...` (any file of the folder, with or without spaces), and not "supportive/" or "x/support/"')
eq(run(R, [T + 'vector_support/mod.rs'])[1], 'SELECT beta_tests\n', 'one user')
eq(run(R, [T + 'common/mod.rs', T + 'common/harness.rs', T + 'support/share_email.rs'])[1], 'SELECT alpha_tests beta_tests ocr_tests pubcrate_tests pubmod_tests share_tests tight_tests\n', 'two helper folders: the users of both, each once')
eq(run(R, [T + 'alpha_tests.rs', T + 'common/mod.rs'])[2].splitlines()[0], 'why alpha_tests: changed', 'a program that changed and includes a changed helper is said once, as changed')
rc, out, err = run(R, [T + 'fixtures/a.json'])
check('a data folder NO program includes by the two forms or names in a string selects nothing, and the path is said', (rc, out) == (0, 'NONE\n') and err == 'ignored %sfixtures/a.json: no test program includes the folder tests/fixtures (by `mod fixtures;` or `#[path = "fixtures/`) or names "fixtures/" in a string\n' % T)
# rule 4 (the observer's ruling, 9 Dec: a changed test data file is a changed test): a program naming the folder in a string
import tempfile as _tf, shutil as _sh
_R4 = _tf.mkdtemp(prefix='api-select-r4-')
for _rel, _txt in ((T + 'data_tests.rs', 'fn p() -> &str { "tests/fixtures/x.json" }\n'), (T + 'other_tests.rs', '// fixtures/ only in a comment\nfn q() {}\n'),
                   (T + 'fixtures/x.json', '{}'), (T + 'seed.sql', ''), (T + 'raw_tests.rs', 'const S: &str = r#"load seed.sql"#;\n')):
    _p = os.path.join(_R4, _rel); os.makedirs(os.path.dirname(_p), exist_ok=True); open(_p, 'w').write(_txt)
eq(run(_R4, [T + 'fixtures/x.json']), (0, 'SELECT data_tests\n', 'why data_tests: names changed test data tests/fixtures/ in a string\n'), 'rule 4: a changed file in tests/fixtures/ selects the program naming "fixtures/" in a string, not one naming it in a comment')
eq(run(_R4, [T + 'seed.sql'])[:2], (0, 'SELECT raw_tests\n'), 'rule 4: a data file directly in tests/ is selected by its name in a raw string')
_sh.rmtree(_R4, ignore_errors=True)
eq(run(R, [T + 'nowhere/x.rs'])[1], 'NONE\n', 'a folder that is not there (deleted) selects nothing')
eq(run(R, [T + 'own/part.rs']), (0, 'SELECT own\n', 'why own: changed\n'), 'a folder with its own main.rs is a test program by Cargo\'s rule: selected as changed')
eq(run(R, [T + 'common/deep/er/x.rs'])[1], 'SELECT alpha_tests beta_tests pubcrate_tests pubmod_tests\n', 'a file deeper inside the helper folder counts for the folder')

print('# rule 3: anything else selects nothing')
eq(run(R, ['backend/crates/sample_project-api/src/routes/users.rs']), (0, 'NONE\n', ''), 'a change under src/ alone: NONE (the lib tests are another step), and nothing on stderr')
eq(run(R, ['backend/Cargo.lock', 'backend/Cargo.toml', 'backend/crates/sample_project-api/Cargo.toml', 'README.md', 'backend/migrations/1_x.sql']), (0, 'NONE\n', ''), 'the workspace lock and manifest, the crate\'s manifest, a migration: not this script\'s to place')
eq(run(R, []), (0, 'NONE\n', ''), 'empty input: NONE, exit 0')
eq(run(R, ['', '  ', '\t']), (0, 'NONE\n', ''), 'blank lines are no paths')
eq(run(R, ['./' + T + 'alpha_tests.rs\r'])[1], 'SELECT alpha_tests\n', 'a path written ./<path>, or with a carriage return, is read as the path')

print('# hostile names')
HOSTILE = [T + 'a b.rs', T + '$(id).rs', T + '`id`.rs', T + 'a;b.rs', T + "it's.rs", T + 'a"b.rs', T + '-rf.rs', T + 'a|b.rs', T + '../../../../etc/passwd.rs', T + '..//x.rs', T + './alpha_tests.rs',
           T + 'x' * 5000 + '.rs', T + 'ａlpha_tests.rs', T + 'alphа_tests.rs', T + 'a\x1b[31mb.rs', T + 'a\x00b.rs', T + 'a\tb.rs', T + '.rs', T + '$(id)/mod.rs', T + 'a b/mod.rs', T + '-x/mod.rs', T + '../common/mod.rs']
# hostile names that really ARE files under the root (a guest can add a file of any name): still never selected
RH = tree({T + 'ok_tests.rs': '', T + 'a b.rs': '', T + '$(id).rs': '', T + '-rf.rs': '', T + 'a;b.rs': '', T + "it's.rs": '', T + 'ok;evil.rs': '', T + 'ok evil.rs': '', T + 'ａlpha_tests.rs': '', T + 'x' * 200 + '.rs': '',
           T + 'a$b/main.rs': '', T + '-x/main.rs': '', T + 'common/mod.rs': ''})
REAL = [T + 'a b.rs', T + '$(id).rs', T + '-rf.rs', T + 'a;b.rs', T + "it's.rs", T + 'ok;evil.rs', T + 'ok evil.rs', T + 'ａlpha_tests.rs', T + 'x' * 200 + '.rs', T + 'a$b/main.rs', T + '-x/main.rs']
rc, out, err = run(RH, REAL + [T + 'ok_tests.rs'])
eq((rc, out, len([l for l in err.splitlines() if l.startswith('ignored ') and ('not a plain program name' in l or 'not a plain folder name' in l)])), (0, 'SELECT ok_tests\n', len(REAL)),
   'hostile names that EXIST as files (a space, $(), a leading dash, ;, a quote, a plain start with a hostile rest, a look-alike letter, 200 characters, a hostile folder with main.rs): none is selected, each is said as not plain')
eq(run(R, [T + 'common/../alpha_tests.rs', T + 'common/./mod.rs', T + 'common//mod.rs'])[1:], ('NONE\n', ''.join('ignored %s: not a plain path\n' % p for p in (T + 'common/../alpha_tests.rs', T + 'common/./mod.rs', T + 'common//mod.rs'))),
   'a path with .., . or an empty part is not placed at all: it does not count as a file of the helper folder it begins with')
rc, out, err = run(R, HOSTILE + [T + 'alpha_tests.rs'])
eq((rc, out), (0, 'SELECT alpha_tests\n'), '%d hostile names (a space, $(), backticks, ;, quotes, a leading dash, |, .., look-alike letters, 5,000 characters, an escape, a NUL, a tab): NONE is selected; the plain one beside them is' % len(HOSTILE))
eq(len([l for l in err.splitlines() if l.startswith('ignored ')]), len(HOSTILE), 'each hostile path is ignored, and said')
check('nothing that is not printable reaches stdout or stderr, and no line is over 500 characters', all(ch.isprintable() or ch == '\n' for ch in out + err) and all(len(l) < 500 for l in err.splitlines()))
check('every selected name, in every case above, is plain', all(S.NAME.fullmatch(n) for n in out.split()[1:]))
names, why, ignored = S.select([T + 'alpha_tests.rs', T + 'common/mod.rs', T + 'a b.rs'], R)
eq((names, why['alpha_tests'], why['beta_tests'], [p for p, _ in ignored]), (['alpha_tests', 'beta_tests', 'pubcrate_tests', 'pubmod_tests'], 'changed', 'includes changed helper tests/common', [T + 'a b.rs']),
   'select(): the same answer as a function (the replay imports it by path)')

print('# could not look: exit 2, never 0')
eq(run(os.path.join(TMP, 'no-such-root'), [T + 'alpha_tests.rs'])[:2], (2, ''), 'a root that is not there: exit 2, nothing on stdout')
check('the reason is on stderr', run(os.path.join(TMP, 'no-such-root'), [])[2].startswith('could not look: the root '))
R2 = tree({'backend/crates/sample_project-api/src/lib.rs': ''})
eq((run(R2, [T + 'alpha_tests.rs'])[:2], run(R2, [])[:2], run(R2, ['README.md'])[0]), ((2, ''), (2, ''), 2), 'a root with no tests folder: exit 2 whatever the input (never NONE)')
R3 = tree({T + 'a_tests.rs': 'mod common;\n', T + 'b_tests.rs': 'mod common;\n', T + 'common/mod.rs': ''})
if os.geteuid() != 0:
    os.chmod(os.path.join(R3, T + 'b_tests.rs'), 0)
    eq(run(R3, [T + 'common/mod.rs'])[:2], (2, ''), 'a program file that cannot be read while looking for a helper\'s users: exit 2, never a shorter list')
    eq(run(R3, [T + 'a_tests.rs'])[:2], (0, 'SELECT a_tests\n'), 'with no helper changed no program file is read, so that file is not in the way')
    os.chmod(os.path.join(R3, T + 'b_tests.rs'), 0o644)
open(os.path.join(R3, T + 'huge_tests.rs'), 'w').write('// pad\n' * 700000)
eq(run(R3, [T + 'common/mod.rs'])[:2], (2, ''), 'a program file over 4 MB is a read error, not a file to skip')
os.remove(os.path.join(R3, T + 'huge_tests.rs'))
os.symlink(os.path.join(TMP, 'nowhere'), os.path.join(R3, T + 'dead_tests.rs')); os.mkdir(os.path.join(R3, T + 'dir_tests.rs'))
eq(run(R3, [T + 'common/mod.rs', T + 'dead_tests.rs', T + 'dir_tests.rs'])[:2], (0, 'SELECT a_tests b_tests\n'), 'a dead link or a folder named like a program is no program')
eq(run(None, [T + 'alpha_tests.rs'], ['--bogus'], cwd=R)[:2], (2, ''), 'an unknown option: exit 2 and nothing on stdout, also where the current folder would have answered')
eq(run(None, [], ['--root'])[0], 2, '--root with no folder: exit 2')
eq(run(None, [T + 'alpha_tests.rs'], [], cwd=R)[:2], (0, 'SELECT alpha_tests\n'), 'with no --root the current folder is the root')

print('# the contract of the output, and the file itself')
for paths in ([T + 'alpha_tests.rs'], [T + 'common/mod.rs'], [], [T + 'gone.rs'], HOSTILE):
    rc, out, err = run(R, paths)
    check('stdout is exactly ONE line, SELECT <names> or NONE (%d paths in)' % len(paths), out.count('\n') == 1 and (out == 'NONE\n' or out.startswith('SELECT ')) and all(l.startswith(('why ', 'ignored ')) for l in err.splitlines()))
src = open(SCRIPT).read()
check('the file stands alone: standard library only, no import from this repo', [l.split()[1].split('.')[0] for l in src.splitlines() if l.startswith(('import ', 'from '))] == ['os', 're', 'sys']
      and sorted(set(l.split()[1] for l in src.splitlines() if l.startswith('    import '))) == ['shutil', 'subprocess', 'tempfile'])
check('it writes nothing outside its self-test: it opens files to read only, and builds no regex or command from the input but with the name escaped', src.count("open(") == 3 and src.count("open(path, 'rb')") == 2 and "open(p, 'w')" in src and 're.escape(folder)' in src and 're.escape(needle)' in src and 'only_re' not in src)
r = subprocess.run([sys.executable, '-I', SCRIPT, '--selftest'], capture_output=True, text=True)
check('its own --selftest passes (exit 0, "all passed")', r.returncode == 0 and r.stdout.strip().endswith('all passed') and 'FAIL' not in r.stdout)

print('# the replay\'s pure parts')
A = load('api_narrow_replay', REPLAY)
eq([A.per_change(s, k, pr) for s, k, pr in (('l4tls86033', 'lane', 86033), ('cover85863gf384', 'cover', 85863), ('a86105tls', 'other', 86105), ('l4lotl', 'lane', None), ('crall', 'other', None),
                                            ('crall', 'other', 7), ('cr3bin', 'other', 7), ('crfe-full', 'other', 7), ('cut39-clippy-prod', 'release', None), ('x7', 'release', 7), ('precut', 'other', 7), ('l9precut39', 'other', 7))],
   [True, True, True, False, False, False, False, False, False, False, False, False], 'per_change: a row the store gives a change number, not a release\'s pre-cut row (named for the cut, or of the kind release)')
eq(A.classify(['backend/crates/sample_project-api/src/a.rs', 'backend/crates/sample_project-db/src/b.rs', 'backend/Cargo.lock', 'docs/x.md']), {'api': True, 'whole': True, 'db_set': False, 'other': ['sample_project-db']},
   'classify: the change touches the API crate, another crate, and the workspace lock file (WHOLE-backend, the script\'s own rule)')
eq(A.classify(['backend/crates/sample_project-api/Cargo.lock', 'tools/x/Cargo.lock', 'Cargo.lock', 'backend/Cargo.lock.bak'])['whole'], False, 'classify: only backend/Cargo.toml and backend/Cargo.lock are WHOLE-backend: not a crate\'s or a tool\'s own file')
eq((A.classify(['backend/Cargo.toml'])['whole'], A.classify(['backend/migrations/1.sql'])['db_set'], A.classify(['x/y.sql'])['db_set'], A.classify(['backend/crates/sample_project-db/src/b.rs'])['api']), (True, True, True, False),
   'classify: the workspace manifest; a migration or any .sql file pulls the API crate in by the script\'s DB set')
eq((A.cached_files({'files': ['a', 'b'], 'nfiles': 2}), A.cached_files({'files': ['a'] * 100, 'nfiles': 150})[1], A.cached_files({'files': None, 'nfiles': 3}), A.cached_files({}), A.cached_files(None)),
   ((['a', 'b'], False), True, (None, False), (None, False), (None, False)), 'cached_files: a list shorter than the count beside it is CUT SHORT; a list never read is no list')
M = A.model_from([(1, 600), (1, 700), (1, 800), (2, 710), (3, 900), (7, 1000), (9, 1100), (0, 5), (12, 1200)])
eq((M[1], M[2][0], M[6]), ((700, 600, 800, 3), 710, (1100, 1000, 1200, 3)), 'model_from: the measured seconds by how many programs a row named: median, 25th and 75th percentile, and how many rows; six or more together')
eq([A.estimate(M, k, 1400, 6000)[0] for k in (0, 1, 2, 3, 4, 5, 6, 20)], [700, 700, 710, 900, 700, 700, 1100, 1100], 'estimate: 0 selected uses the 1-program figure; 1 to 5 their own (the 1-program figure where none was measured); 6 to 20 the "6 or more" figure')
eq(A.estimate(M, 700, 1400, 6000), (700 + 5300 * 0.5, 600 + 5400 * 0.5, 800 + 5200 * 0.5), 'estimate: over 20 selected (a shared helper): the fixed part and a share of the rest by programs selected over programs ran')
eq((A.estimate(M, 1, 1400, 50), A.estimate(M, 1400, 1400, 6000)[0]), ((50, 50, 50), 6000), 'estimate: never more than the row\'s measured seconds (a row that failed in 50 s stays 50; every program selected saves nothing)')
eq((A.estimate(M, 1, 1400, 6000, whole=True), A.estimate({}, 1, 1400, 6000)), ((6000, 6000, 6000), (6000, 6000, 6000)), 'estimate: a WHOLE-backend row is left as it is; with no measured rows there is no estimate, so no saving is claimed')
sel, path = A.load_select(os.path.join(TMP, 'no-product'))
check('the replay holds no copy of the rule: it imports the ONE file by path (train/patches when the product checkout has none)', os.path.samefile(path, os.path.join(HERE, '..', 'patches', 'check-tests-lane-api-select.py'))
      and 'mod[ \\t]+' not in open(REPLAY).read() and '#[path' not in open(REPLAY).read().split('"""', 2)[2])
P = tree({'scripts/check-tests-lane-api-select.py': open(os.path.join(HERE, '..', 'patches', 'check-tests-lane-api-select.py')).read().replace("CRATE_TESTS = 'backend", "MARK = 1\nCRATE_TESTS = 'backend")})
check('when the product checkout has its own copy, that is the one imported', getattr(A.load_select(P)[0], 'MARK', 0) == 1)
check('the replay opens the store read-only and writes only where --out says', "?mode=ro" in open(REPLAY).read() and open(REPLAY).read().count("'w')") == 2)

shutil.rmtree(TMP, ignore_errors=True)
print('%d failed' % bad if bad else 'all passed')
sys.exit(1 if bad else 0)
