#!/bin/bash
# test-lane-ignored.sh <steps.main.txt> <groups.tsv>: what the daily step does with the product's list of switched-off tests. A stub stands for
# test-lane.sh: nothing is built. Exit 0 = all pass.
set -u; S=$(readlink -f "${1:?steps.main.txt}"); GR=$(readlink -f "${2:?groups.tsv}"); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
C=$(sed -n 's/^T:gated-lane-ignored|//p' "$S"); [ -n "$C" ] || { echo "FAIL no T:gated-lane-ignored step"; exit 1; }
ck() { if eval "$2"; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1 (rc=$rc)"; sed 's/^/       /' <<< "$out"; fi; }
tree() { rm -rf "$T/r"; mkdir -p "$T/r/backend" "$T/r/scripts"; : > "$T/r/scripts/lane-ignored-tests.tsv"; : > "$T/r/res"
  printf '%s\n' '#!/bin/bash' 'echo "$* PREREQ=${SAMPLECI_TEST_REQUIRE_PREREQS:-} M8=${VECTORDROP_M8_X:-unset}" >> "$RT/calls"; b=$(sed -E "s/.*--test ([a-z0-9_]+) .*/\1/" <<< "$*"); read -r p f r < <(grep "^$b " "$RT/res" | cut -d" " -f2-); echo "test result: ok. ${p:-0} passed; ${f:-0} failed; 0 ignored"; exit ${r:-0}' > "$T/r/scripts/test-lane.sh"; chmod +x "$T/r/scripts/test-lane.sh"; }
row() { mkdir -p "$T/r/backend/crates/$1/tests"; printf '%s\t%s\towner\treason\n' "$1" "$2" >> "$T/r/scripts/lane-ignored-tests.tsv"; for i in $(seq "$3"); do echo '#[ignore = "x"]'; done > "$T/r/backend/crates/$1/tests/$2.rs"; echo "$2 $4 $5 $6" >> "$T/r/res"; }
go() { out=$(cd "$T/r/backend" && RT=$T/r VECTORDROP_M8_X=1 SAMPLECI_TEST_REQUIRE_PREREQS= bash -c "$C" 2>&1); rc=$?; calls=$(cat "$T/r/calls" 2>/dev/null); }
grep -qP '^gated\t' "$GR" && grep -qE "$(sed -n 's/^gated\t//p' "$GR")" <<< gated-lane-ignored && ok=1 || { bad=1; echo "FAIL the gated group does not pick the step"; }
tree; echo '# comment' >> "$T/r/scripts/lane-ignored-tests.tsv"; row sample_project-policy a_tests 5 5 0 0; row sample_project-arrow-flight b_tests 3 3 0 0; go
ck "all pass: green, every row run" '[ $rc = 0 ] && [ "$(wc -l <<< "$calls")" = 2 ]'
ck "ignored tests only, a skip is red, no M8 variable" '[ "$(grep -c -- "-- --ignored .*PREREQ=1 M8=unset" <<< "$calls")" = 2 ]'
ck "arrow-flight gets its engine feature, the other none" 'grep -q "arrow-flight --features engine" <<< "$calls" && ! grep -q "policy --features" <<< "$calls"'
tree; row c1 a_tests 2 1 1 101; row c2 b_tests 1 1 0 0; go; ck "one red: red, and the rows after it still run" '[ $rc = 1 ] && grep -q "RED c1 a_tests" <<< "$out" && grep -q "ok c2 b_tests" <<< "$out"'
tree; row c1 a_tests 3 2 0 0; go; ck "a test that did not run is red" '[ $rc = 1 ] && grep -q "ran=2 of 3" <<< "$out"'
tree; row c1 a_tests 0 0 0 0; go; ck "a file with nothing switched off any more is red (the list is stale)" '[ $rc = 1 ]'
tree; row c1 a_tests 1 0 0 101; rm "$T/r/backend/crates/c1/tests/a_tests.rs"; go; ck "a listed file that is gone is red" '[ $rc = 1 ]'
tree; row c1 a_tests 1 1 0 0; row c2 b_tests 1 0 1 101; truncate -s -1 "$T/r/scripts/lane-ignored-tests.tsv"; go
ck "a last row with no line end is still run, and its red counts" '[ $rc = 1 ] && grep -q "ok c1 a_tests" <<< "$out" && grep -q "RED c2 b_tests" <<< "$out"'
tree; go; ck "an empty list is red" '[ $rc = 1 ]'; rm "$T/r/scripts/lane-ignored-tests.tsv"; go; ck "no list is red" '[ $rc = 1 ]'
echo "$ok ok, $bad failed"; [ $bad = 0 ]
