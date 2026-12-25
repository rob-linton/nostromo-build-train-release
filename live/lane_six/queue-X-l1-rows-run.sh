#!/bin/bash
[ -z "${L6_CI_ONLY_STEPS:-}" ] || [ "$(printf '%s\n' "${@:3}")" = "$L6_CI_ONLY_STEPS" ] || { echo "CI-ONLY-MISMATCH ${1:-}: the row's steps differ from L6_CI_ONLY_STEPS (the signed-head allowance in lp.sh); nothing picked, nothing launched"; exit 3; }   # L6 12 Dec (optimiser): FIRST line, before budget/headgate/slot pick
# CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4 (L6 12 Dec, XO B second finding: moved ABOVE the slot pick, so an over-budget row never takes a pick or a PACE start). PR = L6_PLACE_PR, else L6_HEADCHECK word 1, else from the tag/hint.
. /var/tmp/example-lane/rr/overbudget.sh; _obp=${L6_HEADCHECK:-}; _obp=${L6_PLACE_PR:-${_obp%% *}}; if l6_overbudget "$_obp" "${1:-} ${SLOTPICK_TAGHINT:-}"; then exit 3; fi
# CAPTAIN ORDER 12 Dec 02:29 AEDT rule 2 (L6 12 Dec, XO): a lane HAND row on a DRAFT runs only what the change touches (rr/rule2.sh, L9). Above the slot pick, after rule 4. l6_rule2 returns 3 to refuse (|| exit 3); a missing helper refuses too (fail closed). Tokens: rr/rule2-tok.sh.
. /var/tmp/example-lane/rr/rule2-tok.sh; . /var/tmp/example-lane/rr/rule2.sh; l6_rule2 "$_obp" "${1:-} ${SLOTPICK_TAGHINT:-}" "$(l6_r2tok "${@:3}")" || exit 3
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# HEADGATE (L6 12 Dec, optimiser order): after the slot pick, right before launch, a row whose sha is no longer its PR's GitHub head (or whose PR is merged/closed) is refused, exit 3 (rr/headgate.sh; PR as rule 4 above, cr*/l6dnsched*/lr rows PR-less; allowlist rr/headgate-allow.txt; a failed look launches; rr/HEADGATE-OFF = off). Missing helper: launches.
# STRIP AT CUT (L6 12 Dec, Captain via the optimiser): then l6_strip_at_cut (rr/headgate.sh, list rr/moved-to-cut.txt) takes every moved-to-cut step out of this row (STRIPPED-AT-CUT lines; the steps below are the kept ones); none left = STRIPPED-AT-CUT EMPTY, exit 3. rr/STRIP-AT-CUT-OFF = off.
# DRAFT ONE-ROW (L6 12 Dec (Captain 08:09Z (a) / optimiser (A))): right after the head check, l6_draftone (rr/headgate.sh) judges the RAW steps at the exact sha: a draft PR gets one narrow row per head (REFUSE-DRAFT, exit 3; lp.sh res() gives the slot back). rr/DRAFT-ONE-OFF = off.
if . /var/tmp/example-lane/rr/headgate.sh 2>/dev/null; then _hgp=$(l6_headgate_pr "$_obp" "${1:-} ${SLOTPICK_TAGHINT:-}" "${2:-}"); l6_headgate "$_hgp" "${2:-}" "${1:-}" || [ $? != 3 ] || exit 3; l6_strip_at_cut "$_hgp" "${1:-} ${SLOTPICK_TAGHINT:-}" "${2:-}" rows "${@:3}" || exit 3; set -- "${1:-}" "${2:-}" "${L6_SAC_STEPS[@]}"; l6_draftone "$_hgp" "${1:-} ${SLOTPICK_TAGHINT:-}" "${2:-}" post "${@:3}" || exit 3; else echo "HEADGATE-MISSING ${1:-} ${2:0:8}: rr/headgate.sh unreadable; launching as given" >&2; fi
# L1 generic row: args <tagprefix> <head40> <step>...; a step's literal @TL@ becomes the slot's test-lane wrapper,
# the database is picked by the slot prelude and L6 RAM cap (XO 2 Dec: no disk-PG pin). DB ROW: launch only in L1's L9 window.
(
set -u; cd /var/tmp/example-lane/rr
T=${1:?tagprefix}; H=${2:?sha}; shift 2; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot${L6_SLOT}-q.sh; P="$P|^ *Running |^ *Doc-tests |^test result|panicked|FAILED|^warning|^error|^ *--> |^E2E-|passed|failed"   # L6 10 Dec (XO 14:1xZ): |^GATEEV is appended below ONLY when a step was GATEEV-wrapped, so a pinned step (T:lk-build, 9 Dec pin) keeps its byte-exact command text
eval "$(declare -f q | sed -f /tmp/lane_six/q-rows-run.sed)"   # L6 5 Dec: Running + result lines in ONE ordered pass (L9: signer ties a result to the Running line before it)
. "${L6_FOLD_TX_SH:-/var/tmp/example-lane/rr/fold-translate.sh}" || { echo "ERROR: fold translator (fold-translate.sh) missing; nothing launched"; exit 2; }   # L6 13 Dec (XO): l6_fold_tx, fold step translator
. /var/tmp/example-lane/rr/q-faildetail.sh   # FD (L7, observer OK 12 Dec 10:1x; XO YES for this copy): a failing step keeps its panic/assert lines and every [test-lane] line in an FD-KEPT side file
# Observer 08:39 / 09:25 (XO 5 Dec): while cluster-mode is off by the Captain's order (gated-rows.py PER_PR_EXCLUDE holds
# sample_project-api[cluster-mode]; cluster-mode-off.py, fail closed: unknown = on), the step labelled exactly
# T:node-fingerprint (a cluster-only source scan) does not run, so no member waits on it. It is REPLACED by an instant
# step T:node-fingerprint-SKIPPED that prints why, so the row log and every "== rc=" summary show the scan did NOT run
# (a green row is never read as "the fingerprint scan passed"). Never silent; only-skipped rows do not launch.
# Optimiser 25 Dec: the row's sample_project-api test steps share one build where only harmless features differ (api-one-build.sh); a missing helper or any doubt: every step as before.
l6aob=0; . "${L6_AOB_SH:-/var/tmp/example-lane/rr/api-one-build.sh}" 2>/dev/null && l6aob=1 && l6_aob_scan "$H" "$@"
steps=(); real=0; for s in "$@"; do
  if [ "${s%%|*}" = T:node-fingerprint ] && python3 -I ./cluster-mode-off.py ./gated-rows.py >/dev/null 2>&1; then
    echo "SKIPPED T:node-fingerprint: cluster-mode is off (gated-rows.py PER_PR_EXCLUDE; observer 08:39)"
    steps+=("T:node-fingerprint-SKIPPED|echo SKIPPED T:node-fingerprint, the fingerprint scan did NOT run: cluster-mode is off by the Captain order, gated-rows.py PER_PR_EXCLUDE, observer 08:39"); continue; fi
  # L6 13 Dec (XO ruling, fold translator; gates L2's fold PR): at a fold sha (tests/fold/groups.tsv at $H) a `cargo test -p sample_project-api
  # --test <stem>` command becomes one run per stem with the sha's scripts/api-test-fold.py, each after its own "=== fold stem" marker
  # (FOLD-TX line). A pre-fold sha, or a step without sample_project-api + --test: byte-identical. Refused (FOLD-TX-REFUSED): no launch.
  [ "$l6aob" = 1 ] && { l6_api_one_build "$s"; s=$L6_AOB_STEP; }
  l6_fold_tx "$H" "$s" || { echo "ERROR: fold translation refused for ${T} step ${s%%|*} at ${H:0:8} (FOLD-TX-REFUSED above); nothing launched"; exit 2; }; s=$L6_FTX_STEP
  case "$s" in *api-fold-ci-run.sh*) st="${s//@TL@/env FOLD_FRESH_DB=1 $TL}";; *) st="${s//@TL@/$TL}";; esac   # L6 19 Dec (observer ~15:05 via XO, #87681 merged): an api fold step (api-fold-ci-run.sh) runs its lane with FOLD_FRESH_DB=1, a fresh lane DB before each file, as GitHub does
  # L9 10 Dec (observer ruling via XO, wrong-verdict class): a BARE gate step (bash ../scripts/x.sh, python3 ../scripts/x.py or the
  # env -C .. forms, label = the gate's own T:<x>) gets queue-X-gaterow's step shape and its GATEEV lines (l6-gateev.snip), so the
  # signer's existing strict reader grades it as a gate row. Every other step is unchanged (rowsrun-gateev.sh).
  [ -n "${l9gev+x}" ] || { . "${L9_ROWSRUN_GATEEV:-/var/tmp/example-lane/rr/rowsrun-gateev.sh}" && l9gev=1 || l9gev=0; }
  if [ "$l9gev" = 1 ]; then n=$(l9_rowsrun_gateev "$st"); [ "$n" != "$st" ] && { echo "GATEEV-WRAP ${st%%|*}"; st=$n; l6gw=1; }; fi
  # XO 5 Dec (L2 backlog: 50 PRs blocked on clippy): every cargo clippy call in a row step carries --all-targets (the signer
  # credits a clippy step only with it). clippy-at.py adds it where missing and says so; a step with no clippy is untouched.
  case "$st" in *"cargo clippy"*) n=$(printf '%s' "$st" | python3 -I /tmp/lane_six/clippy-at.py) || n=$st
    [ -n "$n" ] && [ "$n" != "$st" ] && { echo "CLIPPY-ALL-TARGETS added: ${st%%|*}"; st=$n; };; esac
  # CAPTAIN ORDER 12 Dec 00:5x AEDT (relayed by observer-28; XO piece 1b, L6): a T:check-tests-lane step, or any step running
  # scripts/check-tests-lane.sh other than its --self-test / test-check-tests-lane.sh, is DROPPED for a change (l<N>tl, tlg_step rows).
  # Release pre-cut rows (tag prefix cr*) keep it.
  case "$T" in cr*) ;; *) l6cw=0; [ "${st%%|*}" = T:check-tests-lane ] && l6cw=1
    case "$st" in *test-check-tests-lane.sh*|*"check-tests-lane.sh --self-test"*) ;; *scripts/check-tests-lane.sh*) l6cw=1;; esac
    [ $l6cw = 1 ] && { echo "CAPTAIN-NO-WHOLECRATE ${H:0:8} step ${st%%|*} dropped for $T: no whole-crate run per change (Captain 12 Dec)"; continue; };; esac
  # L6 6 Dec (XO + observer 22:00 AEDT; rr/tl-dup.sh): a hand step running scripts/check-tests-lane.sh is DROPPED when a cover row of
  # it at this head is RUNNING or GREEN (one copy per head; R37 not exempt). Other steps: unchanged.
  case "$st" in *test-check-tests-lane.sh*) ;; */check-tests-lane.sh*) [ -n "${l6tld+x}" ] || { . ./tl-dup.sh; l6_tl_dup "$H" "$T" && l6tld=1 || l6tld=0; }
    [ "$l6tld" = 1 ] && { echo "TL-DUP ${H:0:8} step ${st%%|*} dropped for $T: a running/green cover copy exists"; continue; };; esac
  # L6 10 Dec (observer 14:2xZ): a PINNED step (signer compares its command bytes; L6_PINNED_LABELS) must not share a row
  # with a GATEEV-wrapped step, because |^GATEEV goes into the row-wide filter P and would change the pinned bytes.
  case " ${L6_PINNED_LABELS:-T:lk-build} " in *" ${st%%|*} "*) l6pin=1;; esac
  steps+=("$st"); real=$((real+1)); done
[ "${l6gw:-0}" = 1 ] && [ "${l6pin:-0}" = 1 ] && { echo "ERROR: pinned and GATEEV steps in one row; split them (${T})"; exit 2; }
[ "${l6gw:-0}" = 1 ] && P="$P|^GATEEV"
# L6 12 Dec (L9 fold signer): a row with a step that runs scripts/api-fold-ci-run.sh keeps its "=== fold stem/build" marker lines through L6_KEEP_X, read by the slot q() Running-line grep (no head cap); empty for every other row, so their commands stay byte-identical. L6 13 Dec: also a step the fold translator rewrote ("=== fold stem" marker commands)
L6_KEEP_X=; case "${steps[*]}" in *api-fold-ci-run*|*"=== fold stem"*) [ "${l6pin:-0}" = 1 ] && { echo "ERROR: pinned and fold steps in one row; split them (${T})"; exit 2; }; L6_KEEP_X='|^=== fold (stem |build: )';; esac
[ $real -gt 0 ] || { echo "ERROR: no step left to launch for ${T} (only skipped steps)"; exit 2; }
q ${T}-${H:0:8}-${L6_SLOT} $H "${steps[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error|^SKIPPED |^CLIPPY-ALL-TARGETS |^TL-DUP |^GATEEV-WRAP |^CAPTAIN-NO-WHOLECRATE |^OVER-BUDGET |^FOLD-TX|^API-ONE-BUILD '
)
