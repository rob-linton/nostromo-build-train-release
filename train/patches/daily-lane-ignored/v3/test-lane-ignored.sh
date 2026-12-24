#!/bin/bash
# test-lane-ignored.sh <folder with steps.main.txt, run.sh, groups.tsv>: what the daily step does with the product's list of switched-off tests. A stub stands for
# test-lane.sh: nothing is built. Exit 0 = all pass.
set -u; D=$(readlink -f "${1:?folder}"); S=$D/steps.main.txt GR=$D/groups.tsv; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
C=$(sed -n 's/^T:lane-ignored|//p' "$S"); [ -n "$C" ] || { echo "FAIL no T:lane-ignored step"; exit 1; }
ck() { if eval "$2"; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1 (rc=$rc)"; sed 's/^/       /' <<< "$out"; fi; }
tree() { rm -rf "$T/r"; mkdir -p "$T/r/backend" "$T/r/scripts"; : > "$T/r/scripts/lane-ignored-tests.tsv"; : > "$T/r/res"
  printf '%s\n' '#!/bin/bash' 'echo "$* PREREQ=${SAMPLECI_TEST_REQUIRE_PREREQS:-} M8=${VECTORDROP_M8_X:-unset}" >> "$RT/calls"; b=$(sed -E "s/.*--test ([a-z0-9_]+) .*/\1/" <<< "$*"); read -r p f r < <(grep "^$b " "$RT/res" | cut -d" " -f2-); echo "test result: ok. ${p:-0} passed; ${f:-0} failed; 0 ignored"; exit ${r:-0}' > "$T/r/scripts/test-lane.sh"; chmod +x "$T/r/scripts/test-lane.sh"; }
row() { mkdir -p "$T/r/backend/crates/$1/tests"; printf '%s\t%s\towner\treason\n' "$1" "$2" >> "$T/r/scripts/lane-ignored-tests.tsv"; for i in $(seq "$3"); do echo '#[ignore = "x"]'; done > "$T/r/backend/crates/$1/tests/$2.rs"; echo "$2 $4 $5 $6" >> "$T/r/res"; }
go() { out=$(cd "$T/r/backend" && RT=$T/r SEL="-p sample_project-policy -p sample_project-arrow-flight" FEAT=sample_project-arrow-flight/engine,x/y VECTORDROP_M8_X=1 SAMPLECI_TEST_REQUIRE_PREREQS= bash -c "$C" 2>&1); rc=$?; calls=$(cat "$T/r/calls" 2>/dev/null); }
n=0; while IFS=$'\t' read -r g re; do grep -qE "$re" <<< lane-ignored && n=$((n+1)) && one=$g; done < "$GR"
rc=0 out="groups=$n ${one:-}"; ck "one group names the step: crates-b" '[ $n = 1 ] && [ "$one" = crates-b ]'
tree; echo '# comment' >> "$T/r/scripts/lane-ignored-tests.tsv"; row sample_project-policy a_tests 5 5 0 0; row sample_project-arrow-flight b_tests 3 3 0 0; go
ck "all pass: green, every row run" '[ $rc = 0 ] && [ "$(wc -l <<< "$calls")" = 2 ]'
ck "ignored tests only, a skip is red, no M8 variable" '[ "$(grep -c -- "-- --ignored .*PREREQ=1 M8=unset" <<< "$calls")" = 2 ]'
ck "the job's own crates and features, so nothing is built a second way" '[ "$(grep -c -- "cargo test --locked -p sample_project-policy -p sample_project-arrow-flight --features sample_project-arrow-flight/engine,x/y --test" <<< "$calls")" = 2 ]'
tree; row c1 a_tests 2 1 1 101; row c2 b_tests 1 1 0 0; go; ck "one red: red, and the rows after it still run" '[ $rc = 1 ] && grep -q "RED c1 a_tests" <<< "$out" && grep -q "ok c2 b_tests" <<< "$out"'
tree; row c1 a_tests 3 2 0 0; go; ck "a test that did not run is red" '[ $rc = 1 ] && grep -q "ran=2 of 3" <<< "$out"'
tree; row c1 a_tests 0 0 0 0; go; ck "a file with nothing switched off any more is red (the list is stale)" '[ $rc = 1 ]'
tree; row c1 a_tests 1 0 0 101; rm "$T/r/backend/crates/c1/tests/a_tests.rs"; go; ck "a listed file that is gone is red" '[ $rc = 1 ]'
tree; row c1 a_tests 1 1 0 0; row c2 b_tests 1 0 1 101; truncate -s -1 "$T/r/scripts/lane-ignored-tests.tsv"; go
ck "a last row with no line end is still run, and its red counts" '[ $rc = 1 ] && grep -q "ok c1 a_tests" <<< "$out" && grep -q "RED c2 b_tests" <<< "$out"'
tree; go; ck "an empty list is red" '[ $rc = 1 ]'; rm "$T/r/scripts/lane-ignored-tests.tsv"; go; ck "no list is red" '[ $rc = 1 ]'
# the real run.sh, with stubs for what it calls: which jobs run the step, and when
job() { rm -rf "$T/j"; mkdir -p "$T/j/repo/.github/full-run" "$T/j/repo/scripts" "$T/j/repo/backend" "$T/j/home" "$T/j/bin"; cp "$D/run.sh" "$D/groups.tsv" "$T/j/repo/.github/full-run/"
  printf 'T:lane-ignored|echo "SEL=$SEL FEAT=$FEAT"; exit %s\nT:gated-x|true\n' "$2" > "$T/j/repo/.github/full-run/steps.txt"; [ "${3:-}" = none ] && sed -i /lane-ignored/d "$T/j/repo/.github/full-run/steps.txt"
  echo 'print("-p one -p two"); print("one/f"); print("")' > "$T/j/repo/.github/full-run/crates.py"; mkdir -p "$T/j/repo/.github/full-run/azr"
  for f in .github/full-run/symbols.sh .github/full-run/azr/install.sh scripts/test-lane.sh scripts/ci-isolated-test-runner.sh; do printf '#!/bin/bash\nexit 0\n' > "$T/j/repo/$f"; chmod +x "$T/j/repo/$f"; done
  for b in sudo cargo sleep loginctl; do printf '#!/bin/bash\nexit 0\n' > "$T/j/bin/$b"; chmod +x "$T/j/bin/$b"; done; printf '#!/bin/bash\nexec /bin/sleep 300\n' > "$T/j/bin/sleep"
  sed -i 's/^( while :; do echo "MEM .*$/:/; s/; sleep 2$/; :/' "$T/j/repo/.github/full-run/run.sh"; git -C "$T/j/repo" init -q
  out=$(HOME=$T/j/home PATH=$T/j/bin:$PATH GITHUB_STEP_SUMMARY= timeout 60 bash "$T/j/repo/.github/full-run/run.sh" "$1" 2>&1); rc=$?; res=$(cut -f1,2 "$T/j/home/demo/res-$1.tsv" | tr '\t\n' ' ;'); log=$(cat "$T/j/home/demo/lane-ignored.log" 2>/dev/null); }
job crates-b 0; ck "crates-b: the step runs, last, with the job's crates and features" '[ $rc = 0 ] && [ "$res" = "0 T:whole-unit-crates-b;0 T:whole-integration-crates-b;0 T:lane-ignored;" ] && [ "$log" = "SEL=-p one -p two FEAT=one/f" ]'
job crates-b 1; ck "its red is the job's red, and the two before it keep their results" '[ $rc = 1 ] && [ "$res" = "0 T:whole-unit-crates-b;0 T:whole-integration-crates-b;1 T:lane-ignored;" ]'
job crates-a 0; ck "crates-a does not run it" '[ $rc = 0 ] && [[ "$res" != *lane-ignored* ]]'
job gated 0; ck "gated, the job short of disk, does not run it" '[[ "$res" != *lane-ignored* && "$res" == *gated-x* ]]'
job crates-b 0 none; ck "a list of steps without it (integration): crates-b as before" '[ $rc = 0 ] && [ "$res" = "0 T:whole-unit-crates-b;0 T:whole-integration-crates-b;" ]'
echo "$ok ok, $bad failed"; [ $bad = 0 ]
