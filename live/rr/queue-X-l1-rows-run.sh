#!/bin/bash
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# L1 generic row: args <tagprefix> <head40> <step>...; a step's literal @TL@ becomes the slot's test-lane wrapper,
# the database is picked by the slot prelude and L6 RAM cap (XO 2 Dec: no disk-PG pin). DB ROW: launch only in L1's L9 window.
(
set -u; cd /var/tmp/example-lane/rr
T=${1:?tagprefix}; H=${2:?sha}; shift 2; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot${L6_SLOT}-q.sh; P="$P|^ *Running |^ *Doc-tests |^test result|panicked|FAILED|^warning|^error|^ *--> |^E2E-|passed|failed"   # L6 10 Dec (XO 14:1xZ): |^GATEEV is appended below ONLY when a step was GATEEV-wrapped, so a pinned step (T:lk-build, 9 Dec pin) keeps its byte-exact command text
eval "$(declare -f q | sed -f /var/tmp/example-lane/rr/q-rows-run.sed)"   # L6 5 Dec: Running + result lines in ONE ordered pass (L9: signer ties a result to the Running line before it)
. "${L6_FOLD_TX_SH:-/var/tmp/example-lane/rr/fold-translate.sh}" || { echo "ERROR: fold translator (fold-translate.sh) missing; nothing launched"; exit 2; }   # L6 13 Dec (XO): l6_fold_tx, fold step translator
# Observer 08:39 / 09:25 (XO 5 Dec): while cluster-mode is off by the Captain's order (gated-rows.py PER_PR_EXCLUDE holds
# sample_project-api[cluster-mode]; cluster-mode-off.py, fail closed: unknown = on), the step labelled exactly
# T:node-fingerprint (a cluster-only source scan) does not run, so no member waits on it. It is REPLACED by an instant
# step T:node-fingerprint-SKIPPED that prints why, so the row log and every "== rc=" summary show the scan did NOT run
# (a green row is never read as "the fingerprint scan passed"). Never silent; only-skipped rows do not launch.
steps=(); real=0; for s in "$@"; do
  if [ "${s%%|*}" = T:node-fingerprint ] && python3 -I ./cluster-mode-off.py ./gated-rows.py >/dev/null 2>&1; then
    echo "SKIPPED T:node-fingerprint: cluster-mode is off (gated-rows.py PER_PR_EXCLUDE; observer 08:39)"
    steps+=("T:node-fingerprint-SKIPPED|echo SKIPPED T:node-fingerprint, the fingerprint scan did NOT run: cluster-mode is off by the Captain order, gated-rows.py PER_PR_EXCLUDE, observer 08:39"); continue; fi
  # L6 13 Dec (XO ruling, fold translator; gates L2's fold PR): at a fold sha (tests/fold/groups.tsv at $H) a `cargo test -p sample_project-api
  # --test <stem>` command becomes one run per stem with the sha's scripts/api-test-fold.py, each after its own "=== fold stem" marker
  # (FOLD-TX line). A pre-fold sha, or a step without sample_project-api + --test: byte-identical. Refused (FOLD-TX-REFUSED): no launch.
  l6_fold_tx "$H" "$s" || { declare -F _sd_unpick >/dev/null && _sd_unpick fold-tx; echo "ERROR: fold translation refused for ${T} step ${s%%|*} at ${H:0:8} (FOLD-TX-REFUSED above); nothing launched"; printf '%s NOT-LAUNCHED %s pr=%s head=%s why=error :: %s\n' "$(date -u +%FT%TZ)" "$T-${H:0:8}" "${L6_PLACE_PR:--}" "${H:0:8}" "FOLD-TX-REFUSED ${T} step ${s%%|*} at ${H:0:8}: fold translation refused, nothing launched (queue-X-l1-rows-run.sh; L6 20 Dec, observer YES 16:59)" >> "${L6_PLACEMENTS:-/var/tmp/example-lane/rr/placements.log}" 2>/dev/null; exit 2; }; s=$L6_FTX_STEP
  case "$s" in *api-fold-ci-run.sh*) st="${s//@TL@/env FOLD_FRESH_DB=1 $TL}";; *) st="${s//@TL@/$TL}";; esac
  # L6 23 Dec (observer's order via XO, install-first; #88918 refused 3x on T:sample_storage-s3_wal_pending_write_gate): the WAL pending-write
  # gate test needs an AOF Redis (the plain lane runs appendonly no), so ANY step that runs pr_2026_10_12_s3_wal_pending_write_gate_tests
  # goes on scripts/test-lane.sh --aof-redis, for every change and every row form (@TL@ hand steps and the gated row's literal $TL).
  case "$st" in *pr_2026_10_12_s3_wal_pending_write_gate_tests*) case "$st" in *"$TL --aof-redis "*|*'$TL --aof-redis '*) ;; *)
    st="${st//"$TL cargo "/"$TL --aof-redis cargo "}"; st="${st//'$TL cargo '/'$TL --aof-redis cargo '}"; echo "WAL-AOF ${st%%|*}: on the --aof-redis lane";; esac;; esac   # L6 19 Dec (observer ~15:05 via XO, #87681 merged): an api fold step (api-fold-ci-run.sh) runs its lane with FOLD_FRESH_DB=1, a fresh lane DB before each file, as GitHub does
  # L9 10 Dec (observer ruling via XO, wrong-verdict class): a BARE gate step (bash ../scripts/x.sh, python3 ../scripts/x.py or the
  # env -C .. forms, label = the gate's own T:<x>) gets queue-X-gaterow's step shape and its GATEEV lines (l6-gateev.snip), so the
  # signer's existing strict reader grades it as a gate row. Every other step is unchanged (rowsrun-gateev.sh).
  [ -n "${l9gev+x}" ] || { . "${L9_ROWSRUN_GATEEV:-/var/tmp/example-lane/rr/rowsrun-gateev.sh}" && l9gev=1 || l9gev=0; }
  if [ "$l9gev" = 1 ]; then n=$(l9_rowsrun_gateev "$st"); [ "$n" != "$st" ] && { echo "GATEEV-WRAP ${st%%|*}"; st=$n; l6gw=1; }; fi
  # XO 5 Dec (L2 backlog: 50 PRs blocked on clippy): every cargo clippy call in a row step carries --all-targets (the signer
  # credits a clippy step only with it). clippy-at.py adds it where missing and says so; a step with no clippy is untouched.
  case "$st" in *"cargo clippy"*) n=$(printf '%s' "$st" | python3 -I /var/tmp/example-lane/rr/clippy-at.py) || n=$st
    [ -n "$n" ] && [ "$n" != "$st" ] && { echo "CLIPPY-ALL-TARGETS added: ${st%%|*}"; st=$n; };; esac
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
# L6 12 Dec (L9 fold signer; L6 13 Dec: or a step the fold translator rewrote, "=== fold stem" marker commands): a row with a step that runs scripts/api-fold-ci-run.sh keeps its "=== fold stem/build" marker lines through L6_KEEP_X, read by the slot q() Running-line grep (no head cap); empty for every other row, so their commands stay byte-identical
L6_KEEP_X=; case "${steps[*]}" in *api-fold-ci-run*|*"=== fold stem"*) [ "${l6pin:-0}" = 1 ] && { echo "ERROR: pinned and fold steps in one row; split them (${T})"; exit 2; }; L6_KEEP_X='|^=== fold (stem |build: )';; esac
[ $real -gt 0 ] || { echo "ERROR: no step left to launch for ${T} (only skipped steps)"; exit 2; }
q ${T}-${H:0:8}-${L6_SLOT} $H "${steps[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error|^SKIPPED |^CLIPPY-ALL-TARGETS |^TL-DUP |^GATEEV-WRAP |^FOLD-TX'
)
