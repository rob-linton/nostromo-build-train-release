#!/bin/bash
# CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4 (L6 12 Dec, XO resume order): a change past 40 launched jobs gets no further train job until the XO decides (rr/overbudget.sh). Before the slot pick. PR = L6_PLACE_PR, else L6_HEADCHECK word 1, else from the tag/hint.
. /var/tmp/example-lane/rr/overbudget.sh; _obp=${L6_HEADCHECK:-}; _obp=${L6_PLACE_PR:-${_obp%% *}}; if l6_overbudget "$_obp" "${1:-} ${SLOTPICK_TAGHINT:-}"; then exit 3; fi
# CAPTAIN ORDER 12 Dec 02:29 AEDT rule 2 (L6 12 Dec, XO): a lane HAND row on a DRAFT runs only what the change touches (rr/rule2.sh, L9). Above the slot pick, after rule 4. l6_rule2 returns 3 to refuse (|| exit 3); a missing helper refuses too (fail closed). Tokens: rr/rule2-tok.sh.
. /var/tmp/example-lane/rr/rule2-tok.sh; . /var/tmp/example-lane/rr/rule2.sh; l6_rule2 "$_obp" "${1:-} ${SLOTPICK_TAGHINT:-}" "$(l6_r2tok "${@:3}")" || exit 3
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# L1 generic row: args <tagprefix> <head40> <step>...; a step's literal @TL@ becomes the slot's test-lane wrapper,
# the database is picked by the slot prelude and L6 RAM cap (XO 2 Dec: no disk-PG pin). DB ROW: launch only in L1's L9 window.
(
set -u; cd /var/tmp/example-lane/rr
T=${1:?tagprefix}; H=${2:?sha}; shift 2; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot${L6_SLOT}-q.sh; P="$P|^test result|panicked|FAILED|^warning|^error|^ *--> |^E2E-|passed|failed"
eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 40/')"
. /var/tmp/example-lane/rr/q-faildetail.sh   # FD (L7 draft): a failing step keeps its panic/assert lines and every [test-lane] line
# Observer 08:39 / 09:25 (XO 5 Dec): while cluster-mode is off by the Captain's order (gated-rows.py PER_PR_EXCLUDE holds
# sample_project-api[cluster-mode]; cluster-mode-off.py, fail closed: unknown = on), the step labelled exactly
# T:node-fingerprint (a cluster-only source scan) does not run, so no member waits on it. It is REPLACED by an instant
# step T:node-fingerprint-SKIPPED that prints why, so the row log and every "== rc=" summary show the scan did NOT run
# (a green row is never read as "the fingerprint scan passed"). Never silent; only-skipped rows do not launch.
steps=(); real=0; for s in "$@"; do
  if [ "${s%%|*}" = T:node-fingerprint ] && python3 -I ./cluster-mode-off.py ./gated-rows.py >/dev/null 2>&1; then
    echo "SKIPPED T:node-fingerprint: cluster-mode is off (gated-rows.py PER_PR_EXCLUDE; observer 08:39)"
    steps+=("T:node-fingerprint-SKIPPED|echo SKIPPED T:node-fingerprint, the fingerprint scan did NOT run: cluster-mode is off by the Captain order, gated-rows.py PER_PR_EXCLUDE, observer 08:39"); continue; fi
  steps+=("${s//@TL@/$TL}"); real=$((real+1)); done
[ $real -gt 0 ] || { echo "ERROR: no step left to launch for ${T} (only skipped steps)"; exit 2; }
q ${T}-${H:0:8}-${L6_SLOT} $H "${steps[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error|^SKIPPED '
)
