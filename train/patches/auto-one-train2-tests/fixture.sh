#!/bin/bash
# fixture.sh <auto-one.sh> <train2_tests.py>: the tests a PR lists on its TRAIN2-TESTS: line are placed once per head, and only those.
# Needs the product clone (read only) with the heads of #87321, #87324 and #87329. Launches nothing: auto-one runs with AUTO_ONE_DRY=1 on a
# scratch rr/ whose launch/ is empty, and the row launcher it names is a stub that fails the fixture if it is ever called.
set -u; F=$(readlink -f "${1:?auto-one.sh}"); export T2=$(readlink -f "${2:?train2_tests.py}"); D=$(dirname "$(readlink -f "$0")")
export G=${FIX_GIT:-/home/reviewer/src/sample_project6} PYTHONDONTWRITEBYTECODE=1; LIVE=/var/tmp/example-lane/rr
T=$(mktemp -d /tmp/t2fix.XXXX); trap 'rm -rf "$T"' EXIT; export T; pass=0; fail=0
chk() { if [[ "$3" == $2 ]]; then pass=$((pass + 1)); echo "PASS $1"; else fail=$((fail + 1)); echo "FAIL $1 (got: ${3:0:300})"; fi; }
H21=2e996d550cfe932c7fe4f7e6fcadab01b3bd9e17; H24=fa4da754a49c5e7ad075e9abc10efaa0f4221a88; H29=34853e3cd6879649a0b3012b8b839730fd28bca6
mkdir -p $T/l; python3 -I -m py_compile "$T2" || exit 1
body() { printf 'Some text\n%s\nmore\n' "$1" > $T/body; }
plan() { python3 -I "$T2" plan "$1" "$2" --git "$G" --launch $T/l --body $T/body ${3:+--steps "$3"}; }
steps() { grep -c '^STEP ' <<< "$1"; }
rec() { python3 -I - "$T/l/$1.json" "$2" "$3" <<'PY'    # a launch record: <tag> <head> <file with one step per line>
import json, shlex, sys
json.dump({'sha': sys.argv[2], 'args': ' '.join(shlex.quote(x) for x in ['tag', sys.argv[2]] + open(sys.argv[3]).read().split('\n') if x), 'env': ''}, open(sys.argv[1], 'w'))
PY
}
echo "== the line itself"
python3 - <<'PY' > $T/unit; cat $T/unit; pass=$((pass + $(grep -c ^PASS $T/unit))); fail=$((fail + $(grep -c ^FAIL $T/unit)))
import importlib.util, os, sys
sp = importlib.util.spec_from_file_location('t2', os.environ['T2']); t = importlib.util.module_from_spec(sp); sp.loader.exec_module(t)
def ck(n, c): print(('PASS ' if c else 'FAIL ') + n)
R = lambda x: t.read('a\n' + x + '\nb'); E = lambda x: t._entry(x)
ck('no line is "none"', t.read('text').state == 'none' and t.read(None).state == 'none')
ck('the word in prose is no line (#87244)', t.read('the TRAIN2-TESTS: line is read by nobody').state == 'none')
ck('[] is "empty"', R('TRAIN2-TESTS: []').state == 'empty')
for b in ('TRAIN2-TESTS:', 'TRAIN2-TESTS: none', 'TRAIN2-TESTS: ["-p x --lib"', 'TRAIN2-TESTS: {"a": 1}', 'TRAIN2-TESTS: []\nTRAIN2-TESTS: []'):
    ck('a broken line is "unreadable", not "none": ' + repr(b[:40]), R(b).state == 'unreadable')
ok = ['-p sample_project-api --lib compliance::', '-p sample_project-api --features test-license-injection --test pr_x_tests', '--features sample_project-crypto/test-short-key-cache --test api_23 -- pr_a_tests::',
      '-p sample_project-api --test api_19 -- m::', '--manifest-path ../tools/sampleci-ctl/Cargo.toml -- kms_', '-p sampleci-agent --features runner --lib', '-p sample_project-api --test api_08 -- --test-threads=1 pr_a::',
      '--manifest-path ../keyservice/Cargo.toml -p keyservice-api --test pr_a', '-p sampleci-ctl --manifest-path ../tools/sampleci-ctl/Cargo.toml --bin sampleci-ctl -- one two']
for x in ok: ck('understood: ' + x, not E(x).refused and len(E(x).atoms) == 1)
for x in ['--features a,b', '-- foo', '-p x --test', '--test some_file', '-p x --lib -- --skip foo', '-p x --release --lib', '-p ../x --lib', '-p x --manifest-path /etc/Cargo.toml --lib',
          '-p x --manifest-path ../../x/Cargo.toml --lib', '-p x -p y --lib', '--config a=b -p x --lib', '', 7, ['-p x --lib'],
          '-p x --lib; id', '-p x --lib $(id)', '-p x --lib `id`', "-p x --lib 'a", '-p x --lib | id', '-p x --lib > /tmp/y', '-p x --lib\nid', '-p x --test ../../a', '-p x --lib && id', '-p x --lib "a"', '-p x --lib a\\b']:
    ck('refused, by name: ' + repr(x), bool(E(x).refused) and not E(x).atoms and E(x).raw == (x if isinstance(x, str) else str(x)))
ck('a whole crate is read as one', [a.kind for a in E('-p sampleci-agent --features runner --no-fail-fast').atoms] == ['crate'])
ck('--lib --tests is read as both', [a.kind for a in E('-p sampleci-agent --features runner,pg --lib --tests').atoms] == ['lib', 'tests'])
ck('two tests in one entry are two tests', [a.name for a in E('-p sampleci-agent --test a --test b').atoms] == ['a', 'b'])
H = '34853e3cd6879649a0b3012b8b839730fd28bca6'; G = os.environ['G']
def at(x): return t.resolve([E(x)], H, G)[0]
for x, w in (('-p sample_project-api --test pr_no_such_tests', 'no test file'), ('-p no-such-crate --lib', 'no crate'), ('-p sample_project-api --features nope --lib a::', 'no feature nope'), ('-p sampleci-mcp --features no-such-crate/x --lib', 'no feature')):
    ck('not at this head: ' + x, w in at(x).refused)
# values read from the PR's own files: a repo whose Cargo.toml and test file try to put shell text into the step
import subprocess, shutil
def evil(name, feat='x; id', tname='t', req='y; id'):
    d = os.environ['T'] + '/evil'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d + '/tools/x/src'); os.makedirs(d + '/tools/x/tests')
    open(d + '/tools/x/Cargo.toml', 'w').write(f'[package]\nname = {name}\n[features]\n"{feat}" = []\nok = []\n[[test]]\nname = "{tname}"\npath = "tests/t.rs"\nrequired-features = ["{req}"]\n')
    open(d + '/tools/x/src/lib.rs', 'w').write(''); open(d + '/tools/x/tests/t.rs', 'w').write(f'#![cfg(feature = "{feat}")]\n')
    g = lambda *a: subprocess.run(['git', '-C', d, '-c', 'user.email=t@example.invalid', '-c', 'user.name=t', *a], capture_output=True, text=True, check=True).stdout
    g('init', '-q'); g('add', '-A'); g('commit', '-qm', 'x'); return d, g('rev-parse', 'HEAD').strip()
def ev(x, *a): d, h = evil(*a); e = t.resolve([E(x)], h, d)[0]; return e, [t.step(y, h) for y in e.atoms]
for nm in ('"x; touch PWNED #"', '"$(id)"', '"X`id`"', '"-x"', '"x\\nid"', '7', '["x"]'):
    e, st = ev('--manifest-path ../tools/x/Cargo.toml --lib', nm); ck("a package name that is not a crate name is refused: " + nm, 'valid name' in e.refused and not st)
e, st = ev('--manifest-path ../tools/x/Cargo.toml --lib', '"x"'); ck('... and a proper one is placed', len(st) == 1 and '-p x --lib' in st[0])
e, st = ev('--manifest-path ../tools/x/Cargo.toml --test t', '"x"'); ck("shell text in the PR's feature names is in no step", len(st) == 1 and 'id' not in st[0] and ';' not in st[0])
A = at('-p sample_project-api --features test-license-injection --test pr_2026_08_29_gap6_compliance_release_real_license_tests').atoms[0]; nx = lambda f, tail, prog=A.program: f'( ../scripts/nextest-lanes.sh --slots 2 --fresh test -- --locked -p sample_project-api{f} --test {prog} {tail} --no-fail-fast ) > $R 2>&1'
F = ' --features test-license-injection,dev-mock-storage'; me = f"-E '(binary(={A.program}) & test(/^{A.stem}::/))'"
ck('covers: the step it builds itself', t.covers(A, t.step(A, H).split('|', 1)[1]))
ck('covers: the same file with the feature, beside another file', t.covers(A, nx(F, f"-E 'binary(={A.program}) & (test(/^zz::/) | test(/^{A.stem}::/))'")))
ck('covers: the whole program', t.covers(A, nx(F, f"-E 'binary(={A.program})'")))
ck('not: a run without the listed feature', not t.covers(A, nx('', me)))
ck('not: another file of the program', not t.covers(A, nx(F, f"-E 'binary(={A.program}) & test(/^zz::/)'")))
ck('not: one test of the file', not t.covers(A, nx(F, f"-E 'binary(={A.program}) & test(/^{A.stem}::one/)'")))
ck('not: a narrowed file', not t.covers(A, nx(F, f"-E 'binary(={A.program}) & test(/^{A.stem}::/) & test(/x/)'")))
ck('not: everything but the file', not t.covers(A, nx(F, f"-E 'binary(={A.program}) & not test(/^{A.stem}::/)'")))
ck('not: an API file under plain cargo (nextest only)', not t.covers(A, f'( @TL@ cargo test --locked -p sample_project-api{F} --test {A.stem} -- --test-threads=1 )'))
L = at('-p sampleci-mcp --features mcp-server --lib').atoms[0]
ck('covers: --lib of another crate, plain cargo', t.covers(L, '( @TL@ cargo test --locked -p sampleci-mcp --features mcp-server --lib -- --test-threads=1 )'))
ck('not: --lib narrowed to one module', not t.covers(L, '( @TL@ cargo test --locked -p sampleci-mcp --features mcp-server --lib plan:: -- --test-threads=1 )'))
T = at('-p sampleci-agent --features pg --test control_pg').atoms[0]; W = at('-p sampleci-agent --features pg').atoms[0]; S = at('-p sampleci-agent --features pg --tests').atoms[0]
cg = lambda x: f'( @TL@ cargo test --locked --no-fail-fast {x} -- --test-threads=1 > $R 2>&1; r=$?; grep -aE "^test result:" $R; exit $r )'
ck('covers: --tests runs a listed file of that crate (#87217)', t.covers(T, cg('-p sampleci-agent --features pg --tests')) and not t.covers(T, cg('-p sampleci-agent --features runner --tests')) and not t.covers(T, cg('-p sampleci-mcp --features pg --tests')))
ck('covers: a whole crate, by a whole-crate step with its features (#87340)', t.covers(W, cg('-p sampleci-agent --features pg')) and not t.covers(W, cg('-p sampleci-agent')))
ck('not: a whole crate by --tests, --lib, one file or a filter', not any(t.covers(W, cg('-p sampleci-agent --features pg ' + x)) for x in ('--tests', '--lib', '--test control_pg', 'foo::')))
ck('covers: --tests by --tests or the whole crate, not by --lib', t.covers(S, cg('-p sampleci-agent --features pg --tests')) and t.covers(S, cg('-p sampleci-agent --features pg')) and not t.covers(S, cg('-p sampleci-agent --features pg --lib')))
B = at('-p sampleci-ctl --manifest-path ../tools/sampleci-ctl/Cargo.toml --bin sampleci-ctl -- one two').atoms[0]; m = '--manifest-path ../tools/sampleci-ctl/Cargo.toml -p sampleci-ctl '
ck('covers: --bins runs a listed program (#87214), narrowed only by the same filters', t.covers(B, cg(m + '--bins')) and not t.covers(B, '( cargo test ' + m + '--bins -- one )'))
ck('the whole API crate is refused', 'never run for one change' in at('-p sample_project-api').refused and 'never run' in at('-p sample_project-api --tests').refused)
q = lambda x: at('-p sampleci-agent --features pg --test control_pg' + x).atoms[0]; I = q(' -- --ignored'); c = lambda x: cg('-p sampleci-agent --features pg --test control_pg').replace('--test-threads=1', '--test-threads=1' + x)
ck('-- --ignored is read, and only after "--" (#87348)', I.ignored and not T.ignored and bool(E('-p sampleci-agent --ignored --test control_pg').refused) and bool(E('-p x --lib -- --include-ignored').refused))
ck('covers: an --ignored entry by a step with --ignored, not by a plain one', t.covers(I, c(' --ignored')) and not t.covers(I, c('')) and not t.covers(I, cg('-p sampleci-agent --features pg')))
ck('covers: a plain entry by --include-ignored, not by --ignored', t.covers(T, c(' --include-ignored')) and not t.covers(T, c(' --ignored')))
AI = A._replace(ignored=True); F2 = f"-E 'binary(={A.program}) & test(/^{A.stem}::/)'"
ck('the same under nextest', t.covers(AI, nx(F, F2 + ' --run-ignored only')) and not t.covers(AI, nx(F, F2)) and t.covers(A, nx(F, F2 + ' --run-ignored=all')) and not t.covers(A, nx(F, F2 + ' --run-ignored ignored-only')) and not t.covers(A, nx(F, F2 + ' --run-ignored x')))
ck('not: --lib without the feature', not t.covers(L, '( @TL@ cargo test --locked -p sampleci-mcp --lib -- --test-threads=1 )'))
sp = importlib.util.spec_from_file_location('sg', '/var/tmp/lane-nine/autosign-l9.py'); sg = importlib.util.module_from_spec(sp); av = sys.argv; sys.argv = ['x']; sp.loader.exec_module(sg); sys.argv = av
ck("the live signer's own reader credits the API step to the file", ('sample_project-api', {('stem', A.stem, A.program)}) in sg.nx_step_units(t.step(A, H).split('|', 1)[1]))
PY
echo "== real heads"
cp $D/line-17321.txt $T/body; o=$(AUTOONE_RSJ='{}' plan 17321 $H21)
chk "#87321: all 39 listed tests are planned"        39  "$(steps "$o")"
chk "... each with its own label"                    39  "$(grep -oE '^STEP T:[A-Za-z0-9_-]+\|' <<< "$o" | sort -u | wc -l)"
grep '^STEP ' <<< "$o" | sed 's/^STEP //' > $T/s21; rec row-${H21:0:8}-a $H21 $T/s21
J() { python3 -I -c 'import json,sys; l=[x.split("|")[0][2:] for x in open(sys.argv[2]).read().split("\n") if x]; r=sys.argv[4:]; print(json.dumps({sys.argv[1]: [sys.argv[3], [x for x in l if not any(y in x for y in r)], l if sys.argv[3]=="ended" else []]}))' "$@"; }
o=$(AUTOONE_RSJ=$(J row-${H21:0:8}-a $T/s21 queued) plan 17321 $H21);             chk "... none again while that row waits or runs" 0 "$(steps "$o")"
o=$(AUTOONE_RSJ=$(J row-${H21:0:8}-a $T/s21 ended) plan 17321 $H21);              chk "... none again once green" 0 "$(steps "$o")"
o=$(AUTOONE_RSJ=$(J row-${H21:0:8}-a $T/s21 ended zip_clearance) plan 17321 $H21); chk "... a red one is not run again at the same head" 0 "$(steps "$o")"
                                                                                  chk "... and the log names it" '*T2-RED-AT-HEAD*zip_clearance*' "$o"
o=$(AUTOONE_RSJ="{\"row-${H21:0:8}-a\": [\"notrun\", [], []]}" plan 17321 $H21);  chk "... all again when that row never ran" 39 "$(steps "$o")"
o=$(env -u AUTOONE_RSJ python3 -I "$T2" plan 17321 $H21 --git "$G" --launch $T/l --body $T/body); chk "... none when the row store cannot be read" 0 "$(steps "$o")"
echo '{' > $T/l/bad-${H21:0:8}-z.json; o=$(AUTOONE_RSJ='{}' plan 17321 $H21);     chk "... none, and a note, beside a launch record that cannot be read" '*unreadable*' "$o"; rm -f $T/l/*
cp $D/line-17324.txt $T/body; o=$(AUTOONE_RSJ='{}' plan 17324 $H24)
chk "#87324 at 95fce3cb: all 3 entries"              3  "$(steps "$o")"
chk "... --lib keeps its filter"                     *"--lib -E 'test(~compliance::)'"* "$o"
chk "... the listed feature is in the step"          *test-license-injection*pr_2026_08_29_gap6* "$(grep gap6 <<< "$o")"
grep gap6 <<< "$o" | sed 's/^STEP //; s/test-license-injection/other-feature/g' > $T/nf; rec row-${H24:0:8}-a $H24 $T/nf
o=$(AUTOONE_RSJ=$(J row-${H24:0:8}-a $T/nf ended) plan 17324 $H24);               chk "... a green run without the feature does not count" 3 "$(steps "$o")"; rm -f $T/l/*
cp $D/line-17329.txt $T/body; o=$(AUTOONE_RSJ='{}' plan 17329 $H29);              chk "#87329: both tests" 2 "$(steps "$o")"
echo "== lines that place nothing, or a part"
body 'TRAIN2-TESTS: ["-p sample_project-api --lib'; o=$(plan 17329 $H29);            chk "a malformed line places nothing" 0 "$(steps "$o")"
                                                                                  chk "... and says so" 'NOTE T2-HAND-ROW the TRAIN2-TESTS line: the line is not a JSON list*' "$o"
body "TRAIN2-TESTS: [\"-p sampleci-mcp --lib; touch $T/PWNED\", \"-p sampleci-mcp --lib \$(touch $T/PWNED)\", \"-p sampleci-mcp --features mcp-server --lib\"]"
o=$(AUTOONE_RSJ='{}' plan 17329 $H29);                                            chk "shell characters: only the clean entry is placed" 1 "$(steps "$o")"
                                                                                  chk "... the two others are named" 2 "$(grep -c 'T2-HAND-ROW "-p sampleci-mcp --lib.*touch' <<< "$o")"
                                                                                  chk "... and their text is in no step" 0 "$(grep '^STEP' <<< "$o" | grep -c PWNED)"
body 'TRAIN2-TESTS: ["-p sampleci-agent --features pg", "-p sampleci-agent --features runner --lib --tests"]'; o=$(AUTOONE_RSJ='{}' plan 17329 $H29)
chk "whole crates: never placed, only the --lib beside one is" '1 --lib' "$(steps "$o") $(grep '^STEP' <<< "$o" | grep -oE -- '--(lib|tests)' | sort -u | xargs)"
chk "... and each is named for a hand row" 2 "$(grep -c 'T2-HAND-ROW.*a whole crate' <<< "$o")"
body 'TRAIN2-TESTS: ["-p sampleci-agent --features pg --test control_pg -- --ignored"]'; o=$(AUTOONE_RSJ='{}' plan 17329 $H29)
chk "an --ignored entry: not placed, named for a hand row" '0 *T2-HAND-ROW*tests marked*' "$(steps "$o") $o"
body 'nothing here'; chk "no line: no output at all" '' "$(plan 17329 $H29)"
body 'TRAIN2-TESTS: []'; chk "an empty list: no output at all" '' "$(plan 17329 $H29)"
body "TRAIN2-TESTS: [$(for i in $(seq 41); do printf '%s"-p sampleci-mcp --lib m%s::"' "$([ $i = 1 ] || echo ,)" $i; done)]"; o=$(plan 17329 $H29)
chk "41 tests: above the limit, none placed" 0 "$(steps "$o")"; chk "... and says so" '*41 tests listed, auto-one places at most 40*' "$o"
echo "== auto-one end to end (dry, scratch rr/)"
mkdir -p $T/rr/launch; for x in $LIVE/*; do b=${x##*/}; case "$b" in launch|auto-one.log|AUTO-ONE-OFF|T2TESTS-OFF|guest_gate.py) ;; *.sh|*.py|*.txt|*.tsv|COVER-ONE-ROW|CLIPPY-AT-CUT) ln -s "$x" $T/rr/$b;; esac; done
echo 'print("FLEET fixture")' > $T/rr/guest_gate.py   # the live one asks GitHub for an OPEN PR at the head; these heads move on
printf '#!/bin/bash\ntouch %s/LAUNCHED\n' $T > $T/rows.sh; printf '#!/bin/bash\necho "LOOK ok verdict=REFUSE reasons=1"; echo "WHY T: thing"\necho "WHY T2: listed test not run green at d0c591db: sample_project-api pr_2026_04_23_vcr_tests (entry \"-p sample_project-api --test pr_2026_04_23_vcr_tests\")"\n' > $T/why.sh; echo 'exit 0' > $T/dup.sh
a1() { env AUTO_ONE_DRY=1 AUTOONE_RR=$T/rr AUTOONE_LOG=$T/log AUTOONE_ROWS=$T/rows.sh AUTOONE_COVERSPLIT=$T/rows.sh AUTOONE_DUPCHK=$T/dup.sh AUTOONE_T2PY="$T2" AUTOONE_T2BODY=$T/body AUTOONE_WHY_CMD="bash $T/why.sh" ${4:-X=1} bash "$F" $1 $2 $3 MERGEABLE CLEAN 2>&1; }
B29=${FIX_BASE:-main}
cp $D/line-17329.txt $T/body; o=$(a1 17329 $H29 $B29);          chk "#87329: the listed test no step ran joins auto-one's row" '*T:t2-sample_project-api-pr_2026_04_23_vcr_tests-*' "$(grep 'would place l6one17329' <<< "$o")"
                                                                chk "... the other is already in auto-one's own step: not run twice" '1 1' "$(grep 'would place l6one17329' <<< "$o" | grep -oE 'T:t2-[^ ]+' | wc -l) $(grep -c '^  T:sample_project-api-named|.*pr_2026_12_17_refuse_removing_shared_location_tests' <<< "$o")"
                                                                chk "... in one row"                            1 "$(grep -c 'would place l6one' <<< "$o")"
                                                                chk "... no plan error"                         0 "$(grep -cE 'PLAN-ERROR|AUTOONE-ERROR|WHY-UNREAD' <<< "$o")"
n0=$(grep 'would place l6one17329' <<< "$o" | grep -oE ' T:[^ ]+' | grep -vc t2-)
cp $D/line-17324.txt $T/body; o=$(a1 17324 $H24 $B29);          chk "#87324 at 95fce3cb: the --lib test and both files run in that row" 3 "$(grep -E '^  T:' <<< "$o" | grep -oE "test\\(~compliance::\\)|pr_2026_08_28_compliance_license_gate_both_halves_tests::/|pr_2026_08_29_gap6_compliance_release_real_license_tests::/" | sort -u | wc -l)"
body 'no line'; o=$(a1 17329 $H29 $B29);                        chk "no line: the same row as before, nothing more" "$n0 0" "$(grep 'would place l6one17329' <<< "$o" | grep -oE ' T:[^ ]+' | grep -vc t2-) $(grep -c t2- <<< "$o")"
cp $D/line-17329.txt $T/body; o=$(a1 17329 $H29 $B29 AUTOONE_T2TESTS=0); chk "AUTOONE_T2TESTS=0 is the old behaviour" 0 "$(grep -c t2- <<< "$o")"
touch $T/rr/T2TESTS-OFF; o=$(a1 17329 $H29 $B29);               chk "rr/T2TESTS-OFF is the old behaviour" 0 "$(grep -c t2- <<< "$o")"; rm -f $T/rr/T2TESTS-OFF
o=$(T2=/nonexistent; a1 17329 $H29 $B29);                       chk "a missing reader: the old row, and a note" '*T2: rr/train2_tests.py failed*would place l6one17329*' "$(tr '\n' ' ' <<< "$o")"
body "TRAIN2-TESTS: [\"-p sampleci-mcp --lib; touch $T/PWNED\"]"; o=$(a1 17329 $H29 $B29); chk "shell characters reach the log as text only" '*T2-HAND-ROW "-p sampleci-mcp --lib? touch*' "$o"
# the planner must not take a listed test for its crate's own need
echo 'T:t2-sample_project-db-x-12345678|( @TL@ cargo test --locked -p sample_project-db --test x -- --test-threads=1 )' > $T/s; rec l6one1-${H29:0:8}-a $H29 $T/s; cp $T/l/*.json $T/rr/launch/
awk '/^cv9\(\) \{/{on=1; next} on && /^PY$/{exit} on' "$F" > $T/cv9.py
chk "a listed test covers itself, not its crate" 'LAB t2-sample_project-db-x-12345678' "$(AUTOONE_RSJ="{\"l6one1-${H29:0:8}-a\": [\"ended\", [\"t2-sample_project-db-x-12345678\"], [\"t2-sample_project-db-x-12345678\"]]}" python3 -I $T/cv9.py $T/rr/launch ${H29:0:8} $H29 1)"
chk "nothing was launched and nothing from a line ran" 'none' "$(ls $T/LAUNCHED $T/PWNED 2>/dev/null || echo none)"
echo "RESULT $pass passed, $fail failed"; [ $fail = 0 ]
