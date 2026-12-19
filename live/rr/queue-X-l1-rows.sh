#!/bin/bash
# CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4 (L6 12 Dec, XO resume order): a change past 40 launched jobs gets no further train job until the XO decides (rr/overbudget.sh). Before the slot pick. PR = L6_PLACE_PR, else L6_HEADCHECK word 1, else from the tag/hint.
. /var/tmp/example-lane/rr/overbudget.sh; _obp=${L6_HEADCHECK:-}; _obp=${L6_PLACE_PR:-${_obp%% *}}; if l6_overbudget "$_obp" "${1:-} ${SLOTPICK_TAGHINT:-}"; then exit 3; fi
# CAPTAIN ORDER 12 Dec 02:29 AEDT rule 2 (L6 12 Dec, XO): a lane HAND row on a DRAFT runs only what the change touches (rr/rule2.sh, L9). Above the slot pick, after rule 4. l6_rule2 returns 3 to refuse (|| exit 3); a missing helper refuses too (fail closed). Tokens: rr/rule2-tok.sh.
. /var/tmp/example-lane/rr/rule2-tok.sh; . /var/tmp/example-lane/rr/rule2.sh; l6_rule2 "$_obp" "${1:-} ${SLOTPICK_TAGHINT:-}" "$(l6_r2tok "${@:3}")" || exit 3
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# STRIP AT CUT (L6 12 Dec, leak (b), XO via coordinator; a16309r-0845fe8f-8 launched 09:00Z through this launcher with no strip): after the
# slot pick, the same l6_strip_at_cut call as /tmp/lane_six/queue-X-l1-rows-run.sh:11 (rr/headgate.sh, list rr/moved-to-cut.txt) takes every
# moved-to-cut step out of this row (STRIPPED-AT-CUT lines); none left = STRIPPED-AT-CUT EMPTY, exit 3. PR-less rows (cr*, gatedcr*,
# l6dnsched*, a tag with no PR such as l6cbx base rows), a PR in rr/CUT3-KEEP.txt and rr/headgate-allow.txt stems keep every step (the
# helper's own rules). rr/STRIP-AT-CUT-OFF = off. headgate.sh unreadable: launches as given, one STRIP-MISSING line.
if . /var/tmp/example-lane/rr/headgate.sh 2>/dev/null && declare -F l6_strip_at_cut >/dev/null; then _hgp=$(l6_headgate_pr "$_obp" "${1:-} ${SLOTPICK_TAGHINT:-}" "${2:-}"); l6_strip_at_cut "$_hgp" "${1:-} ${SLOTPICK_TAGHINT:-}" "${2:-}" rows "${@:3}" || exit 3; set -- "${1:-}" "${2:-}" "${L6_SAC_STEPS[@]}"; else echo "STRIP-MISSING ${1:-} ${2:0:8}: rr/headgate.sh unreadable; launching as given" >&2; fi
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
  case "$s" in *api-fold-ci-run.sh*) steps+=("${s//@TL@/env FOLD_FRESH_DB=1 $TL}");; *) steps+=("${s//@TL@/$TL}");; esac; real=$((real+1)); done   # L6 19 Dec (observer ~15:05 via XO, #87681 merged): an api fold step (api-fold-ci-run.sh) runs its lane with FOLD_FRESH_DB=1, a fresh lane DB before each file, as GitHub does
[ $real -gt 0 ] || { echo "ERROR: no step left to launch for ${T} (only skipped steps)"; exit 2; }
. "${L6_FOLD_TX_SH:-/var/tmp/example-lane/rr/fold-translate.sh}" && l6_fold_wrap_q || { echo "ERROR: fold translator (fold-translate.sh) missing or no q(); nothing launched"; exit 2; }   # L6 13 Dec (XO ruling): q translates `cargo test -p sample_project-api --test <stem>` at a fold sha (FOLD-TX), sets L6_KEEP_X for fold markers, refuses = ERROR, no launch; pre-fold: byte-identical
q ${T}-${H:0:8}-${L6_SLOT} $H "${steps[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error|^SKIPPED |^FOLD-TX'
)
