#!/bin/bash
# L6 6 Dec (XO ruling (2), Captain 22:00 "the only full run on the train should be the pre-release cut"): NOFULL. A whole frontend flutter test (mode full)
# is refused HERE, before any slot pick: prints one "ERROR NOFULL ..." line, launches nothing, exit 3 (10 Dec, observer: a refused launch is a failure; was exit 0) (the launcher goes on to its next
# row). Exempt only the release cut's own pre-cut run, which sets L6_CUT_FULL=1 from the run sheet. Main-based tests-lane rows
# never come through this script. To reverse: restore the .bak of this file.
[ "${1:-}" != full ] || [ "${L6_CUT_FULL:-0}" = 1 ] || { echo "ERROR NOFULL refused: whole frontend suite ${L6_FETAG:-?} ${2:0:8} (Captain 22:00; mode full)"; exit 3; }
# CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4 (L6 12 Dec, XO resume order): a change past 40 launched jobs gets no further train job until the XO decides (rr/overbudget.sh). Before the slot pick. PR = L6_PLACE_PR, else L6_HEADCHECK word 1, else from the tag/hint.
. /var/tmp/example-lane/rr/overbudget.sh; _obp=${L6_HEADCHECK:-}; _obp=${L6_PLACE_PR:-${_obp%% *}}; if l6_overbudget "$_obp" "${L6_FETAG:-} ${SLOTPICK_TAGHINT:-}"; then exit 3; fi
# CAPTAIN ORDER 12 Dec 02:29 AEDT rule 2 (L6 12 Dec, XO): a lane HAND row on a DRAFT runs only what the change touches (rr/rule2.sh, L9). Above the slot pick, after rule 4. l6_rule2 returns 3 to refuse (|| exit 3); a missing helper refuses too (fail closed). Tokens: rr/rule2-tok.sh.
. /var/tmp/example-lane/rr/rule2-tok.sh; . /var/tmp/example-lane/rr/rule2.sh; l6_rule2 "$_obp" "${L6_FETAG:-${SLOTPICK_TAGHINT:-}} ${SLOTPICK_TAGHINT:-}" "$(case ${1:-} in core) echo packages/sampleci_core/;; sui) echo packages/ExampleOrg_ui/;; *) echo frontend/;; esac)" || exit 3
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# L6 1 Dec generic frontend Flutter rows (pinned 3.44.2). args: <mode analyze|lint|full|sui|core|file(L6_FETEST)> <head40>. Tag ${L6_FETAG}-<mode>-<sha8>-<slot>. full = pub get + analyze + whole frontend suite (grade NEW-only vs a main run).
(
set -u; cd /var/tmp/example-lane/rr
M=${1:?mode}; H=${2:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot${L6_SLOT}-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 600/; s/tail -n 8/tail -n 300/')"; L6_NEED=10; L6_CAP=200
FL='export PATH=$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
TG=${L6_FETAG:?L6_FETAG}
st(){ local t=$1; shift; echo "T:$t|bash -o pipefail -c '$FL; mkdir -p \$HOME/review_lane/raw/$TG; R=\$HOME/review_lane/raw/$TG/${H:0:8}-$t.out; cd .. && ( $* ) > \$R 2>&1; r=\$?; echo $t-RC=\$r; grep -E \"\\[E\\]|error •|warning •|No issues|issues found|Some tests failed|All tests passed|doubled-label scan|ceiling|^[0-9:]+ \\+[0-9]+.*-[0-9]+: .*\\[E\\]\" \$R | head -n 80; tail -n 3 \$R; exit \$r'"; }
case $M in
analyze) A=("$(st pubget "cd frontend && flutter pub get --enforce-lockfile")" "$(st analyze "cd frontend && flutter analyze --no-fatal-infos")") ;;
core) A=("$(st corepubget "cd packages/sampleci_core && flutter pub get")" "$(st coreanalyze "cd packages/sampleci_core && flutter analyze --no-fatal-infos")" "$(st coretest "cd packages/sampleci_core && flutter test --reporter expanded")") ;;
file) F=${L6_FETEST:?L6_FETEST}; A=("$(st pubget "cd frontend && flutter pub get --enforce-lockfile")" "$(st file "cd frontend && flutter test --reporter expanded $F")") ;;
sui) A=("$(st suipubget "cd packages/ExampleOrg_ui && flutter pub get")" "$(st suianalyze "cd packages/ExampleOrg_ui && flutter analyze --no-fatal-infos")" "$(st suitest "cd packages/ExampleOrg_ui && flutter test --reporter expanded")") ;;
lint) A=("$(st pubget "cd frontend && flutter pub get --enforce-lockfile")" "$(st lint "cd frontend && flutter test --reporter expanded test/lint/no_doubled_semantics_label_test.dart")") ;;
full) A=("$(st pubget "cd frontend && flutter pub get --enforce-lockfile")" "$(st analyze "cd frontend && flutter analyze --no-fatal-infos")" "$(st full "cd frontend && flutter test --reporter expanded")") ;;
*) echo BAD-MODE; exit 2;;
esac
q $TG-$M-${H:0:8}-${L6_SLOT} $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error'
)
