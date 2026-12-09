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
eq(run(R, [T + 'ENDPOINTS.md'])[:2], (0, 'NONE\n'), 'a .md note directly in the tests folder: selects nothing (the observer: notes)')
eq(run(R, [T + 'alpha_tests.rs.bak'])[1], 'WHOLE\n', 'a name that only begins like a program is no program: it is a data file nobody names, so WHOLE')
eq(run(R, ['backend/crates/sample_project-db/tests/alpha_tests.rs', 'backend/crates/sample_project-apix/tests/alpha_tests.rs', 'x/' + T + 'alpha_tests.rs']), (0, 'NONE\n', ''), 'a test of ANOTHER crate, or the same path under another folder, is not selected and not mentioned')

print('# rule 2: a changed helper folder')
eq(run(R, [T + 'common/harness.rs']), (0, 'SELECT alpha_tests beta_tests pubcrate_tests pubmod_tests\n', ''.join('why %s: includes changed helper tests/common\n' % n for n in ('alpha_tests', 'beta_tests', 'pubcrate_tests', 'pubmod_tests'))),
   'a changed file in tests/common/: every program with a `mod common;` line (also `pub mod`, `pub(crate) mod`), and no other: not a comment, a string, `mod commons;`, `mod uncommon;` or `use crate::common`')
eq(run(R, [T + 'support/fake_ocr.rs'])[1], 'SELECT ocr_tests share_tests tight_tests\n', 'a changed file in tests/support/: every program with `#[path = "support/...` (any file of the folder, with or without spaces), and not "supportive/" or "x/support/"')
eq(run(R, [T + 'vector_support/mod.rs'])[1], 'SELECT beta_tests\n', 'one user')
eq(run(R, [T + 'common/mod.rs', T + 'common/harness.rs', T + 'support/share_email.rs'])[1], 'SELECT alpha_tests beta_tests ocr_tests pubcrate_tests pubmod_tests share_tests tight_tests\n', 'two helper folders: the users of both, each once')
eq(run(R, [T + 'alpha_tests.rs', T + 'common/mod.rs'])[2].splitlines()[0], 'why alpha_tests: changed', 'a program that changed and includes a changed helper is said once, as changed')
rc, out, err = run(R, [T + 'fixtures/a.json'])
check('a DATA file in a folder NO program includes or names: WHOLE, and stderr says which file and why', (rc, out) == (0, 'WHOLE\n')
      and err == 'whole: %sfixtures/a.json: a changed test data file that no test program names: the crate runs whole, so that the change cannot go unseen\n' % T)
# rule 3 (the observer's ruling, 9 Dec: a changed test data file is a changed test): a program naming the folder in a string
import tempfile as _tf, shutil as _sh
_R4 = _tf.mkdtemp(prefix='api-select-r4-')
for _rel, _txt in ((T + 'data_tests.rs', 'fn p() -> &str { "tests/fixtures/x.json" }\n'), (T + 'other_tests.rs', '// fixtures/ only in a comment\nfn q() {}\n'),
                   (T + 'fixtures/x.json', '{}'), (T + 'seed.sql', ''), (T + 'raw_tests.rs', 'const S: &str = r#"load seed.sql"#;\n')):
    _p = os.path.join(_R4, _rel); os.makedirs(os.path.dirname(_p), exist_ok=True); open(_p, 'w').write(_txt)
eq(run(_R4, [T + 'fixtures/x.json']), (0, 'SELECT data_tests\n', 'why data_tests: names changed file tests/fixtures/x.json in a string\n'), 'rule 3: a changed file in tests/fixtures/ selects the program naming "fixtures/" in a string, not one naming it in a comment')
eq(run(_R4, [T + 'seed.sql'])[:2], (0, 'SELECT raw_tests\n'), 'rule 3: a data file directly in tests/ is selected by its name in a raw string')
_sh.rmtree(_R4, ignore_errors=True)
eq(run(R, [T + 'nowhere/x.rs'])[1], 'NONE\n', 'a folder that is not there (deleted) selects nothing')
eq(run(R, [T + 'own/part.rs']), (0, 'SELECT own\n', 'why own: changed\n'), 'a folder with its own main.rs is a test program by Cargo\'s rule: selected as changed')
eq(run(R, [T + 'common/deep/er/x.rs'])[1], 'SELECT alpha_tests beta_tests pubcrate_tests pubmod_tests\n', 'a file deeper inside the helper folder counts for the folder')

print('# rule 3: anything else selects nothing')
eq(run(R, ['backend/crates/sample_project-api/src/routes/users.rs']), (0, 'NONE\n', ''), 'a changed .rs file under src/ that no program names: NONE (the lib tests are another step: the Captain\'s rule), and nothing on stderr')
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
names, why, ignored, whole = S.select([T + 'alpha_tests.rs', T + 'common/mod.rs', T + 'a b.rs'], R)
eq((names, why['alpha_tests'], why['beta_tests'], [p for p, _ in ignored], whole), (['alpha_tests', 'beta_tests', 'pubcrate_tests', 'pubmod_tests'], 'changed', 'includes changed helper tests/common', [T + 'a b.rs'], False),
   'select(): the same answer as a function (the replay imports it by path)')

print('# readers (rule 3), WHOLE (rule 5), and what selects nothing (rule 4)')
C = 'backend/crates/sample_project-api/'
RR = tree({T + 'inc_tests.rs': 'const A: &str = include_str!("../src/routes/users.rs");\n', T + 'pin_tests.rs': 'let p = manifest.join("src/middleware/auth.rs");\n', T + 'full_tests.rs': 'let p = "backend/crates/sample_project-api/src/tasks/sweep.rs";\n',
           T + 'fmt_tests.rs': 'let p = format!("{}/src/tasks/sweep.rs", root);\n', T + 'walk_tests.rs': 'let d = Path::new(env!("CARGO_MANIFEST_DIR")).join("src"); let e = read_dir("../src/ocr/");\n',
           T + 'name_tests.rs': 'let f = dir.join("sample.pdf");\n', T + 'raw_tests.rs': 'let f = r#"see "auth.rs" here"#;\n',
           T + 'comment_tests.rs': '// "only_comment.rs" and "data_in_comment.bin"\n/* "in_block.bin" */\nfn t() {}\n', T + 'longer_tests.rs': 'let a = "xsample.pdf"; let b = "sample.pdfx"; let c = "sample_pdf"; let d = "my-sample.pdf"; let e = "a.sample.pdf";\n',
           T + 'data_tests.rs': 'let j = load("/tests/golden/expect.json");\n', T + 'dir_tests.rs': 'let d = "golden2/";\n', T + 'top_tests.rs': 'let s = include_str!("seed.sql");\n',
           T + 'sentence_tests.rs': 'let m = "uses single-node golden3"; let n = "mygolden3/"; let o = "golden3x/y";\n',
           T + 'golden/expect.json': '', T + 'golden2/other.bin': '', T + 'golden3/x.bin': '', T + 'golden3/helper.rs': '', T + 'seed.sql': '', T + 'unnamed.sql': '',
           C + 'src/routes/users.rs': '', C + 'src/ocr/sample.pdf': '', C + 'Cargo.toml': '', C + 'build.rs': '', 'backend/crates/sample_project-db/tests/q_tests.rs': ''})
DBX = 'backend/crates/sample_project-db/'
sel = lambda paths, **kw: run(RR, paths, **kw)[1].strip()
eq(run(RR, [C + 'src/routes/users.rs']), (0, 'SELECT inc_tests\n', 'why inc_tests: names changed file src/routes/users.rs in a string\n'),
   'a changed src file: the program that includes it as text (include_str!("../src/routes/users.rs")), with its why')
eq(sel([C + 'src/middleware/auth.rs']), 'SELECT pin_tests raw_tests', 'a source-pin guard that names the path ("src/middleware/auth.rs"), and a program that names the file inside a raw string')
eq(sel([C + 'src/tasks/sweep.rs']), 'SELECT fmt_tests full_tests', 'the file name at the end of a longer path ("backend/crates/sample_project-api/src/...") or after a "{}" of a format string')
eq(sel([C + 'src/ocr/sample.pdf']), 'SELECT name_tests', 'a data file under src/: by its file name in a string; "xsample.pdf", "sample.pdfx", "sample_pdf", "my-sample.pdf" and "a.sample.pdf" are other names')
eq(run(RR, [C + 'src/routes/only_comment.rs', C + 'src/lib.rs', C + 'src/ocr/walked.rs']), (0, 'NONE\n', ''),
   'rule 4: a changed .rs file under src/ that NO program names (a name in a comment does not count; nor does a program that only names the folder "src" or "../src/ocr/") selects nothing and says nothing')
eq(run(RR, [C + 'src/ocr/other.pdf'])[:2], (0, 'NONE\n'), 'the observer\'s ruling: a changed DATA file under src/ that no program names selects nothing beyond the lib tests (a program naming only its folder does not name it)')
eq(run(RR, [C + 'src/ocr/data_in_comment.bin'])[:2], (0, 'NONE\n'), 'a name in a comment does not count: nothing selected')
eq(sel([C + 'src/in_block.bin']), 'NONE', 'nor does a name in a block comment')
eq(sel([T + 'golden/expect.json']), 'SELECT data_tests', 'test data in tests/<dir>/ that no program includes: the program naming "/tests/golden/..." in a string')
eq(sel([T + 'golden2/new.bin']), 'SELECT dir_tests', 'test data: the program naming the folder "golden2/" in a string, for any file of it')
eq(sel([T + 'golden3/x.bin']), 'WHOLE', 'a data folder named only as a word ("uses single-node golden3") or as part of a longer name ("mygolden3/", "golden3x/y") is not named: WHOLE')
eq(run(RR, [T + 'golden3/helper.rs'])[1:], ('NONE\n', 'ignored %sgolden3/helper.rs: no test program includes or names it\n' % T), 'a .rs file in a tests folder that no program includes or names: nothing, and it is said (not WHOLE: it is no data)')
eq((sel([T + 'seed.sql']), sel([T + 'unnamed.sql'])), ('SELECT top_tests', 'WHOLE'), 'a data file directly in tests/: by its name in a string; one nobody names: WHOLE')
eq(run(RR, [T + 'inc_tests.rs', C + 'src/routes/users.rs'])[1:], ('SELECT inc_tests\n', 'why inc_tests: changed\n'), 'a program that is itself changed AND names a changed file: its why stays "changed"')
eq(sel([C + 'src/routes/users.rs', T + 'unnamed.sql']), 'WHOLE', 'WHOLE wins over a selection: the word alone on the line')
eq(run(RR, [C + 'src/routes/users.rs', T + 'unnamed.sql'])[2].count('\n'), 1, 'and then stderr says why it is WHOLE, not a why line for each program')
eq(sel([C + 'Cargo.toml', C + 'build.rs', C + 'benches/b.rs', C + 'README.md', 'backend/Cargo.lock', 'backend/migrations/1.sql']), 'NONE', 'rule 6: the crate\'s own manifest and build script, a bench, the workspace lock, a migration: nothing here (never WHOLE)')
eq(sel([C + 'src/../tests/top_tests.rs', C + 'src/./x.pdf', C + 'src//x.pdf']), 'NONE', 'a src path with .., . or an empty part is not placed (and is not a data file that forces WHOLE)')
HS = [C + 'src/$(id).pdf', C + 'src/a b.bin', C + "src/it's.json", C + 'src/-rf.dat', C + 'src/a;b.sql', C + 'src/x\x1b[31m.bin']
rc, out, err = run(RR, HS)
check('hostile data file names under src/ select nothing: never a name on stdout, nothing unprintable on stderr', (rc, out) == (0, 'NONE\n') and all(ch.isprintable() or ch == '\n' for ch in err))
RH = tree({T + 'h_tests.rs': 'let a = "$(id).pdf"; let b = "x.*"; let c = "a b.bin";\n'})
eq((run(RH, [C + 'src/$(id).pdf', C + 'src/a b.bin'])[1], run(RH, [C + 'src/xyz'])[1]), ('SELECT h_tests\n', 'NONE\n'), 'a file name is looked for as plain text: "$(id).pdf" names that file, and "x.*" is no pattern that names xyz')
eq([S.names(l, 'src/ocr/sample.pdf') for l in ('sample.pdf', 'src/ocr/sample.pdf', '../src/ocr/sample.pdf', '/src/ocr/sample.pdf', '{}/src/ocr/sample.pdf', 'a/b/sample.pdf', 'see sample.pdf here', 'xsample.pdf then sample.pdf', 'sample.pdf.bak')],
   [True] * 9, 'names(): the file name, alone or at the end of a path, also later in a string after a longer name')
eq([S.names(l, 'src/ocr/sample.pdf') for l in ('xsample.pdf', 'sample.pdfx', 'sample_pdf', 'sample.pdf_x', 'my-sample.pdf', 'a.sample.pdf', 'src/ocr/sample', 'src/ocr/', 'src', 'ocr/', 'src/routes/users.rs', 'src/ocr/other.pdf', '')],
   [False] * 13, 'names(): not part of a longer name, not the folder alone, not another file of the folder')
eq([S.names(l, 'tests/golden/x.json', 'golden') for l in ('golden/', '/tests/golden/y.json', 'x.json', 'a/golden/', 'tests/golden', 'golden', 'uses golden', 'mygolden/', 'my-golden/', 'goldenx/', 'golden.d/')],
   [True, True, True, True, False, False, False, False, False, False, False], 'names(): test data: "<dir>/" in the string, or the file name; not the folder with no slash, a word in a sentence, or a longer name')
eq((S.select([C + 'src/ocr/other.pdf'], RR), S.select([C + 'src/routes/users.rs'], RR), S.select([DBX + 'tests/q_tests.rs'], RR, 'sample_project-db')[0]),
   (([], {}, [], False), (['inc_tests'], {'inc_tests': 'names changed file src/routes/users.rs in a string'}, [], False), ['q_tests']),
   'select(), as the replay calls it: names, why, ignored, and whether the crate runs WHOLE; a third argument names the crate')
eq(S.names('golden/', 'src/golden/x.json'), False, 'names(): the folder form is for test data only: with no folder given, "golden/" names nothing')

eq(S.select([T + 'unnamed.sql'], RR), ([], {}, [], True), 'select(): the fourth thing is True when the crate runs WHOLE (a test data file no program names)')
RM = tree({T + 'toml_tests.rs': 'let m = read("Cargo.toml"); let b = "build.rs"; let w = "weird.pdf"; let k = "bench.rs";\n', T + 'pr_2026_07_12_cold_ratchet_tests.rs': 'fn walk() {}\n',
           C + 'Cargo.toml': '', C + 'build.rs': '', C + 'src/weird.pdf': '', C + 'benches/bench.rs': ''})
eq(run(RM, [C + 'Cargo.toml', C + 'build.rs', C + 'benches/bench.rs']), (0, 'NONE\n', ''),
   'rule 6: the crate\'s own Cargo.toml, build.rs and benches are not files a program can name: a program holding "Cargo.toml" in a string is not selected, and no walker runs')
eq(run(RM, [C + 'src/weird.pdf'])[1], 'SELECT pr_2026_07_12_cold_ratchet_tests toml_tests\n', 'while the plain path under src/ selects the program that names it, and the walker')
eq(run(RM, [C + 'src/./weird.pdf', C + 'src//weird.pdf', C + 'src/../src/weird.pdf', C + 'src/x/../weird.pdf']), (0, 'NONE\n', ''),
   'a src path with ., .. or an empty part is not placed: not the program that names the file, not the walkers, and nothing said')
HT = [T + 'nodir/x\x1b[31m.bin', T + 'nodir/$(id).json', T + 'a\tb.dat']
rc, out, err = run(RR, HT)
check('hostile test data names that no program names: the word WHOLE alone, and each whole line on stderr is printable (the escape is written as its code)',
      (rc, out) == (0, 'WHOLE\n') and err.count('\n') == 3 and all(l.startswith('whole: ') for l in err.splitlines()) and all(ch.isprintable() or ch == '\n' for ch in err) and '\\x1b' in err and '\\t' in err)

print('# the observer\'s ruling, 9 Dec: src walkers, notes under tests/, src data')
W5 = ('classification_label_write_invalidation_audit', 'pr_1703_followup_parked_library_query_audit', 'pr_2026_07_12_cold_ratchet_tests',
      'pr_2026_07_27_node_fingerprint_single_implementation_tests', 'pr_2026_10_09_label_source_write_site_census_tests')
eq(S.SRC_WALKERS, {'sample_project-api': W5}, 'SRC_WALKERS is the five sample_project-api programs of the ruling, and no other crate')
OW = 'backend/crates/other/'
RW = tree(dict({T + W5[0] + '.rs': '', T + W5[2] + '.rs': 'fn walk() {}\n', T + 'plain_tests.rs': 'let d = "golden/";\n', T + 'named_tests.rs': 'let f = "users.rs"; let n = include_str!("NAMED.md");\n',
                T + 'golden/x.json': '', T + 'NAMED.md': '', T + 'NOTES.md': '', T + 'notes/README.md': '', C + 'src/lib.rs': '', C + 'src/tpl/mail.html': ''},
               **{OW + 'tests/' + n + '.rs': '' for n in W5}, **{OW + 'tests/o_tests.rs': '', OW + 'src/lib.rs': ''}))
WHY = 'walks src/ (a census or fingerprint guard): runs on any src/ change of its crate'
eq(run(RW, [C + 'src/lib.rs']), (0, 'SELECT %s %s\n' % (W5[0], W5[2]), 'why %s: %s\nwhy %s: %s\n' % (W5[0], WHY, W5[2], WHY)),
   'any src/ change of sample_project-api selects its SRC_WALKERS: exactly those that EXIST in the tree (two of the five here), each with its why')
eq(run(RW, [C + 'src/tpl/mail.html'])[1], 'SELECT %s %s\n' % (W5[0], W5[2]), 'a DATA file under src/ that no program names: the walkers and nothing else (never WHOLE)')
eq(run(RW, [C + 'src/routes/users.rs'])[1], 'SELECT %s named_tests %s\n' % (W5[0], W5[2]), 'a src file a program names: that program AND the walkers')
eq(run(RW, [OW + 'src/lib.rs'], ['--root', RW, '--crate', 'other']), (0, 'NONE\n', ''),
   'SRC_WALKERS are per crate: a src change of ANOTHER crate selects nothing there, though it has programs of the same five names')
eq(run(RW, [OW + 'src/lib.rs', C + 'src/lib.rs'], ['--root', RW, '--crate', 'other', '--crate', 'sample_project-api'])[1], 'NONE other\nSELECT sample_project-api %s %s\n' % (W5[0], W5[2]), 'and asked together, only sample_project-api gets them')
eq(run(RW, [OW + 'src/lib.rs'])[1], 'NONE\n', 'another crate\'s src change is no src change of sample_project-api: no walker')
eq(run(RW, [T + 'plain_tests.rs'])[1:], ('SELECT plain_tests\n', 'why plain_tests: changed\n'), 'a tests-only change (a program) does not select the walkers')
eq(run(RW, [T + 'golden/x.json'])[1], 'SELECT plain_tests\n', 'nor does a tests-only change of a data file some program names')
eq(run(RW, [T + 'nodata/y.bin'])[:2], (0, 'WHOLE\n'), 'nor one that answers WHOLE')
eq(run(RW, [C + 'Cargo.toml', C + 'build.rs', 'backend/Cargo.lock'])[1], 'NONE\n', 'nor the crate\'s manifest or build script')
eq(run(RW, [T + W5[2] + '.rs', C + 'src/lib.rs'])[2], 'why %s: %s\nwhy %s: changed\n' % (W5[0], WHY, W5[2]), 'a walker that is itself changed keeps the why "changed"')
NOTE = 'a note under tests/ (the observer, 9 Dec): selects nothing'
eq(run(RW, [T + 'NOTES.md']), (0, 'NONE\n', 'ignored %sNOTES.md: %s\n' % (T, NOTE)), 'a .md directly under tests/ that no program names is a note: nothing selected, and it is said')
eq(run(RW, [T + 'notes/README.md']), (0, 'NONE\n', 'ignored %snotes/README.md: %s\n' % (T, NOTE)), 'so is a .md in a tests folder that no program includes')
eq(run(RW, [T + 'NAMED.md']), (0, 'SELECT named_tests\n', 'why named_tests: names changed file tests/NAMED.md in a string\n'), 'a .md that a program NAMES is a changed test input: that program, not a note')
eq([run(RW, [T + f])[1] for f in ('notes.md.bin', 'x.mdx', 'notes/a.md.json')], ['WHOLE\n'] * 3, 'only a name that ENDS in .md is a note: "notes.md.bin", "x.mdx" and "a.md.json" are test data nobody names: WHOLE')
eq(run(RW, [T + 'NOTES.md', T + 'nodata/y.bin'])[1], 'WHOLE\n', 'a note beside an unnamed data file does not undo the WHOLE')
eq(run(RW, [C + 'src/README.md', C + 'src/doc/notes.md'])[1:], ('SELECT %s %s\n' % (W5[0], W5[2]), 'why %s: %s\nwhy %s: %s\n' % (W5[0], WHY, W5[2], WHY)), 'a .md under src/ is a src change like any other: the walkers, and it is not said as a note')

print('# --crate (lane 6\'s spec): any crate, and several at once')
RC = tree({T + 'a_tests.rs': 'mod common;\n', T + 'common/mod.rs': '', 'backend/crates/sample_project-db/tests/q_tests.rs': 'let s = include_str!("../src/queries/libs.rs");\n', 'backend/crates/sample_project-db/tests/r_tests.rs': '',
           'backend/crates/sample_project-db/src/queries/libs.rs': '', 'backend/crates/sampleci-mcp/tests/m_tests.rs': '', 'backend/crates/no-tests/src/lib.rs': '', C + 'src/x.rs': ''})
DB = 'backend/crates/sample_project-db/'
CH = [T + 'a_tests.rs', DB + 'tests/r_tests.rs', DB + 'src/queries/libs.rs', DB + 'tests/data/seed.bin']
eq(run(RC, CH), (0, 'SELECT a_tests\n', 'why a_tests: changed\n'), 'no --crate: sample_project-api, the old one-line form, and another crate\'s files are not mentioned')
eq(run(RC, CH, ['--root', RC, '--crate', 'sample_project-api']), (0, 'SELECT a_tests\n', 'why a_tests: changed\n'), 'a single --crate sample_project-api: the same line, no crate word')
eq(run(RC, CH[:3], ['--root', RC, '--crate', 'sample_project-db']), (0, 'SELECT q_tests r_tests\n', 'why q_tests: names changed file src/queries/libs.rs in a string\nwhy r_tests: changed\n'), 'a single --crate of another crate: ITS tests folder is read, the old one-line form')
eq(run(RC, CH, ['--root', RC, '--crate', 'sample_project-db'])[:2], (0, 'WHOLE\n'), 'and its unnamed data file answers WHOLE for it')
rc, out, err = run(RC, CH, ['--crate', 'sample_project-db', '--root', RC, '--crate', 'sample_project-api', '--crate', 'sampleci-mcp'])
eq((rc, out), (0, 'WHOLE sample_project-db\nSELECT sample_project-api a_tests\nNONE sampleci-mcp\n'), 'several --crate: one line for each, in the order given, the crate as the second word: WHOLE <crate>, SELECT <crate> <names>, NONE <crate>')
eq(err, 'whole sample_project-db: %stests/data/seed.bin: a changed test data file that no test program names: the crate runs whole, so that the change cannot go unseen\nwhy sample_project-api a_tests: changed\n' % DB, 'and stderr carries the crate too')
eq(run(RC, CH[:3], ['--root', RC, '--crate', 'sample_project-api', '--crate', 'sample_project-db'])[1], 'SELECT sample_project-api a_tests\nSELECT sample_project-db q_tests r_tests\n', 'two crates: each its own programs, nothing mixed')
for what, args in (('a crate with no tests folder', ['--crate', 'no-tests']), ('a crate that is not there', ['--crate', 'nosuch']), ('a crate name with a slash', ['--crate', '../sample_project-api']), ('a capital letter', ['--crate', 'sample_project-api']),
                   ('a name with a slash that still points at a real folder', ['--crate', 'sample_project-api/../sample_project-api']), ('an empty name', ['--crate', '']), ('a name with a space', ['--crate', 'a b']), ('$(id)', ['--crate', '$(id)']), ('a crate named twice', ['--crate', 'sample_project-api', '--crate', 'sample_project-api']),
                   ('one good crate and one with no tests folder', ['--crate', 'sample_project-api', '--crate', 'no-tests']), ('--crate with no name', ['--crate'])):
    eq(run(RC, CH, ['--root', RC] + args)[:2], (2, ''), '--crate: %s: exit 2, and NOT ONE line on stdout (no answer for the good crate either)' % what)
check('a crate name is checked before it is ever joined to a path', all(not S.CRATE.fullmatch(x) for x in ('../x', 'a/b', 'A', '', '-x', 'a b', 'x' * 65)) and S.CRATE.fullmatch('sample_project-arrow-flight') and S.CRATE.fullmatch('sampleci_x'))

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
for paths in ([T + 'alpha_tests.rs'], [T + 'common/mod.rs'], [], [T + 'gone.rs'], HOSTILE, [T + 'ENDPOINTS.md']):
    rc, out, err = run(R, paths)
    check('stdout is exactly ONE line, SELECT <names>, NONE or WHOLE (%d paths in)' % len(paths), out.count('\n') == 1 and (out in ('NONE\n', 'WHOLE\n') or out.startswith('SELECT ')) and all(l.startswith(('why ', 'ignored ', 'whole: ')) for l in err.splitlines()))
src = open(SCRIPT).read()
check('the file stands alone: standard library only, no import from this repo', [l.split()[1].split('.')[0] for l in src.splitlines() if l.startswith(('import ', 'from '))] == ['os', 're', 'sys']
      and sorted(set(l.split()[1] for l in src.splitlines() if l.startswith('    import '))) == ['shutil', 'subprocess', 'tempfile'])
lit = lambda text: (open(os.path.join(TMP, 'lit.rs'), 'w').write(text), S.read_program(os.path.join(TMP, 'lit.rs'), {})[1])[1]
eq(lit('// "c.txt"\n/* "b.txt"\n "b2.txt" */\nlet q = \'"\'; let a = "plain.txt"; let r = r#"raw "q" f.txt"#; let rr = r"r2.txt"; let by = b"bytes.bin";\nlet m = "two\nlines.txt"; let e = "es\\"c.txt"; fn f<\'a>(x: &\'a str) { "life.txt" }\n'),
   ['plain.txt', 'raw "q" f.txt', 'r2.txt', 'bytes.bin', 'two\nlines.txt', 'es\\"c.txt', 'life.txt'],
   'the string literals of a program: not a comment, a block comment or a char literal; a raw string, a byte string, a string over two lines, an escaped quote, and a lifetime does not open one')
check('it writes nothing outside its self-test, reads a program file in ONE place, and searches for a name from the input as plain text (or escaped), never as a pattern of its own',
      src.count('open(') == 3 and src.count("open(path, 'rb')") == 1 and src.count('def read_program(') == 1 and src.count("open(p, 'w')") == 2 and 'only_re' not in src
      and src.count('re.compile(') == 5 and src.count('re.search(') == 2 and src.count('re.escape(') == 1 and 'd = re.escape(folder)' in src and 're.match(' not in src and 're.sub(' not in src)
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
eq((A.answer_of((['a'], {'a': 'changed'}, [], True)), A.answer_of((['a'], {}, [('p', 'r')], False))[3], A.answer_of((['a'], {}, []))), ((['a'], {'a': 'changed'}, [], True), False, (['a'], {}, [], False)),
   'the replay reads the WHOLE answer as the fourth thing, and takes the first form of the file (three things, no WHOLE) too')
sel, path = A.load_select(os.path.join(TMP, 'no-product'))
check('the replay holds no copy of the rule: it imports the ONE file by path (train/patches when the product checkout has none)', os.path.samefile(path, os.path.join(HERE, '..', 'patches', 'check-tests-lane-api-select.py'))
      and 'mod[ \\t]+' not in open(REPLAY).read() and '#[path' not in open(REPLAY).read().split('"""', 2)[2])
P = tree({'scripts/check-tests-lane-api-select.py': open(os.path.join(HERE, '..', 'patches', 'check-tests-lane-api-select.py')).read().replace("DEFAULT_CRATE = 'sample_project-api'", "MARK = 1\nDEFAULT_CRATE = 'sample_project-api'")})
check('when the product checkout has its own copy, that is the one imported', getattr(A.load_select(P)[0], 'MARK', 0) == 1)
check('the replay opens the store read-only and writes only where --out says', "?mode=ro" in open(REPLAY).read() and open(REPLAY).read().count("'w')") == 2)

shutil.rmtree(TMP, ignore_errors=True)
print('%d failed' % bad if bad else 'all passed')
sys.exit(1 if bad else 0)
