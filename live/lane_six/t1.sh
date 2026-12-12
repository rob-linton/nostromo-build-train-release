#!/usr/bin/env bash
# scripts/test-s1325-guide-measure.sh: the gate for scripts/s1325-guide-measure.py (S13.25 MEASURE).
#
# Runs the script's own self-test: a stdlib fixture (a local https stand-in for guide-check, a synthetic labelled set in
# English and Swedish), the grading of both hard bars both ways, the could-not-look cases, and 11 mutants that must each
# be killed. No live API, no network, no key.
#
# Output, in the gate-evidence shape: one "  ok  <group> check <n>" line per self-test check and one
# "  ok  mutant <name> killed" line per mutant, then "TEST-S1325-GUIDE-MEASURE: PASS". The check lines carry only each
# check's group (chunks, bar, red, ...), because several checks are named after the verdict they expect the grader to
# give, and those words would read as a failure of this gate. Exit 0 only when the self-test exits 0, prints
# "SELFTEST VERDICT=PASS" with no surviving mutant, and every count is above zero; otherwise the self-test's full output is
# printed and the last line is "TEST-S1325-GUIDE-MEASURE: FAIL".
#
# In plain English: this proves the measuring script grades correctly, and that a broken grader would be caught,
# before anyone trusts its numbers.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
out="$(python3 -I "$here/s1325-guide-measure.py" --self-test 2>&1)"; rc=$?

fail() { printf '%s\n' "$out" | tail -n 40; echo "reason: $1"; echo "TEST-S1325-GUIDE-MEASURE: FAIL"; exit 1; }

[ "$rc" -eq 0 ] || fail "the self-test exited $rc"
last="$(printf '%s\n' "$out" | tail -n 1)"
[[ "$last" =~ ^SELFTEST\ VERDICT=PASS\ .*survived=none$ ]] || fail "no 'SELFTEST VERDICT=PASS ... survived=none' last line"

checks=0; mutants=0
while IFS= read -r line; do
  if [[ "$line" =~ ^ok[[:space:]]+([a-z0-9-]+): ]]; then
    checks=$((checks + 1)); printf '  ok  %s check %d\n' "${BASH_REMATCH[1]}" "$checks"
  elif [[ "$line" =~ ^MUTANT\ ([a-z0-9_]+):\ killed ]]; then
    mutants=$((mutants + 1)); printf '  ok  mutant %s killed\n' "${BASH_REMATCH[1]}"
  fi
done <<< "$out"

[ "$checks" -gt 0 ] || fail "no self-test check lines were read"
[ "$mutants" -gt 0 ] || fail "no killed-mutant lines were read"
echo "self-test: $checks checks, $mutants mutants killed"
echo "TEST-S1325-GUIDE-MEASURE: PASS"
