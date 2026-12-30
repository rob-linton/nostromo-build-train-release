#!/bin/bash
if [ "${NOSTROMO_BUILD_TRAIN_LIVE_OPT_IN:-}" != "1" ]; then
  printf "%s\n" 'This command is part of the historical build system. Use sandbox/WALKTHROUGH.md for the offline example.' >&2
  return 78 2>/dev/null || exit 78
fi

# L8 5 Dec (observer 11:30 GUEST ROUTE (c)): the keys are data, never shell. Each gate token goes into the row's step text,
# so allowlist before anything runs (before slotdefault.sh picks a slot): head 40 hex; tagprefix [A-Za-z0-9_-]; gate list only "<top>/<path>.sh|.py" tokens, <top> one of scripts, Documentation, deploy, docs (L3 #85717, XO 5 Dec), .claude (the record of real keys, 48 h to 5 Dec 01:0xZ: stage-guest-l8-docs/RECORD-KEYS.txt),
# each with optional "+arg" parts of [A-Za-z0-9._=:,/-], one space apart, no "..". Anything else: ERROR ... refused, exit 2.
[[ "${1:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "ERROR gate key refused: head is not 40 hex"; exit 2; }
[[ "${2:-}" =~ ^[A-Za-z0-9_-]{1,64}$ ]] || { echo "ERROR gate key refused: tagprefix outside [A-Za-z0-9_-]"; exit 2; }
[[ "${3:-}" =~ ^(scripts|Documentation|deploy|docs|\.claude|keyservice|bench)/[A-Za-z0-9._/-]+\.(sh|py)(\+[A-Za-z0-9._=:,/-]+)*(\ (scripts|Documentation|deploy|docs|\.claude|keyservice|bench)/[A-Za-z0-9._/-]+\.(sh|py)(\+[A-Za-z0-9._=:,/-]+)*)*$ ]] && [[ "${3:-}" != *..* ]] \
  || { echo "ERROR gate key refused: the gate list is not scripts/, Documentation/, deploy/, docs/, .claude/ or keyservice/<path>.sh|.py tokens (allowed: letters, digits . _ / - and +args of . _ = : , / -)"; exit 2; }
# CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4 (L6 12 Dec, XO B second finding: moved ABOVE the slot pick, so an over-budget row never takes a pick or a PACE start). PR = L6_PLACE_PR, else L6_HEADCHECK word 1, else from the tag/hint.
. /var/tmp/example-lane/rr/overbudget.sh; _obp=${L6_HEADCHECK:-}; _obp=${L6_PLACE_PR:-${_obp%% *}}; if l6_overbudget "$_obp" "${2:-} ${SLOTPICK_TAGHINT:-}"; then exit 3; fi
# CAPTAIN ORDER 12 Dec 02:29 AEDT rule 2 (L6 12 Dec, XO): a lane HAND row on a DRAFT runs only what the change touches (rr/rule2.sh, L9). Above the slot pick, after rule 4. l6_rule2 returns 3 to refuse (|| exit 3); a missing helper refuses too (fail closed). Tokens: rr/rule2-tok.sh.
. /var/tmp/example-lane/rr/rule2-tok.sh; . /var/tmp/example-lane/rr/rule2.sh; l6_rule2 "$_obp" "${2:-} ${SLOTPICK_TAGHINT:-}" "${3:-}" || exit 3
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# HEADGATE (L6 12 Dec, optimiser order): after the slot pick, right before launch, a row whose sha is no longer its PR's GitHub head (or whose PR is merged/closed) is refused, exit 3 (rr/headgate.sh; PR as rule 4 above, cr*/l6dnsched*/lr rows PR-less; allowlist rr/headgate-allow.txt; a failed look launches; rr/HEADGATE-OFF = off). Missing helper: launches.
# STRIP AT CUT (L6 12 Dec, Captain via the optimiser): then l6_strip_at_cut (rr/headgate.sh, list rr/moved-to-cut.txt) takes every moved-to-cut gate out of the gate list (arg 3; STRIPPED-AT-CUT lines); none left = STRIPPED-AT-CUT EMPTY, exit 3. rr/STRIP-AT-CUT-OFF = off.
# DRAFT ONE-ROW (L6 12 Dec (Captain 08:09Z (a) / optimiser (A))): right after the head check, l6_draftone (rr/headgate.sh): every gate row on a draft PR is refused (REFUSE-DRAFT, exit 3; lp.sh res() gives the slot back), e.g. a cover placed while the PR was ready that got its slot after it went back to draft. The gate list words are allowlisted above, so they split safely. rr/DRAFT-ONE-OFF = off.
# shellcheck disable=SC2086
if . /var/tmp/example-lane/rr/headgate.sh 2>/dev/null; then _hgp=$(l6_headgate_pr "$_obp" "${2:-} ${SLOTPICK_TAGHINT:-}" "${1:-}"); l6_headgate "$_hgp" "${1:-}" "${2:-}" || [ $? != 3 ] || exit 3; l6_strip_at_cut "$_hgp" "${2:-} ${SLOTPICK_TAGHINT:-}" "${1:-}" gates ${3:-} || exit 3; set -- "${1:-}" "${2:-}" "${L6_SAC_STEPS[*]}" "${@:4}"; l6_draftone "$_hgp" "${2:-} ${SLOTPICK_TAGHINT:-}" "${1:-}" post ${3:-} || exit 3; else echo "HEADGATE-MISSING ${2:-} ${1:0:8}: rr/headgate.sh unreadable; launching as given" >&2; fi
# L6 2 Dec (XO ruling: a gate that cannot run in the arm runs where it can): run each named gate script with REAL cargo on a
# slot, one step each, serially, under the slot's own 6 h timeout; LOAD and STEPSECS printed. args: <head40> <tagprefix> "<gate scripts>".
# Gate scripts are repo paths (scripts/...). vector-wire gets DATABASE_URL on the slot's PG host; governance-safety-battery gets
# (L6 3 Dec, L8 #85229: check-day1-model-pack first builds sample_project-model-cli and gets SAMPLECI_MODEL_CLI, so its self-test can run)
# (L6 3 Dec, L8: test-build-update-iso gets SAMPLECI_CTL_TEST_BIN = sampleci-ctl's unit-test executable from cargo test --no-run, so its READER ARM runs)
# SAMPLECI_BATTERY_DB=1 + lanes 10-33 (its gate 5 / M4 makes its own test-lane DB; without the opt-in it is BLOCKED, L4 23:5xZ). Slot L6_SLOT.
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; TP=${2:?tagprefix}; G=${3:?gate scripts}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
# CAPTAIN ORDER 12 Dec 00:5x AEDT (relayed by observer-28; XO piece 1b, L6): no whole-crate tests-lane row FOR A CHANGE. Dropped here:
# the plain scripts/check-tests-lane.sh and every +args form, except +--self-test (the lane script's own self-test) and +--all for a
# release pre-cut row (tag crall), and +--all for the Captain's scheduled whole-suite row at main's tip (tag crsched; Captain
# order 12 Dec 18:06 AEDT, observer condition iv: the scheduled-row exception is named here, no other cr* tag gets +--all).
# Logged per gate; a row left with no gate is not launched.
G2=; for g in $G; do case "$g" in
  scripts/check-tests-lane.sh+--self-test) G2="$G2 $g";;
  # L6 12 Dec (Captain #3/#4 via optimiser: GATES34; Captain via XO "make sure everything applies to both branches"): + crschedi, the
  # SAME scheduled whole-suite row at integration/ExampleOrg-agents' tip (sched-wholesuite-v2.sh via gates34-sched.sh g34_whole). Named
  # here as observer condition iv asks; no other cr* tag gets +--all.
  scripts/check-tests-lane.sh+--all) case "$TP" in crall|crsched|crschedi) G2="$G2 $g";; *) echo "CAPTAIN-NO-WHOLECRATE ${H:0:8} $g dropped for $TP: +--all is the release pre-cut run (crall) and the scheduled main and int runs (crsched, crschedi) only";; esac;;
  scripts/check-tests-lane.sh|scripts/check-tests-lane.sh+*) echo "CAPTAIN-NO-WHOLECRATE ${H:0:8} $g dropped for $TP: no whole-crate run per change (Captain 12 Dec)";;
  *) G2="$G2 $g";; esac; done; G=${G2# }
[ -n "$G" ] || { echo "CAPTAIN-NO-WHOLECRATE NOLAUNCH ${H:0:8} $TP: no gate left, nothing launched"; exit 0; }
# L6 3 Dec 04:3xZ (XO, Captain's fix order): a tests-lane step runs only on a head that carries the observer's fix (#85235/#85236,
# the head's check-tests-lane.sh knows CHECK_TESTS_LANE_TEST_THREADS); on any other head the step is dropped (TL-NOFIX), never run,
# and a row left with no gate is not launched. L6_TL_NOFIX_OK=1 overrides (XO only).
case " $G " in *" scripts/check-tests-lane.sh "*|*" scripts/check-tests-lane.sh+"*) if [ "${L6_TL_NOFIX_OK:-0}" != 1 ]; then C6=/home/reviewer/src/sample_project6
  git -C $C6 cat-file -e "$H^{commit}" 2>/dev/null || timeout 120 git -C $C6 fetch -q origin "$H" 2>/dev/null
  if ! git -C $C6 show "$H:scripts/check-tests-lane.sh" 2>/dev/null | grep -q CHECK_TESTS_LANE_TEST_THREADS; then G2=
    for g in $G; do case "$g" in scripts/check-tests-lane.sh|scripts/check-tests-lane.sh+*) echo "TL-NOFIX ${H:0:8} $g dropped: head lacks the tests-lane fix (#85235/#85236)";; *) G2="$G2 $g";; esac; done
    G=${G2# }; [ -n "$G" ] || { echo "TL-NOFIX ${H:0:8}: no gate left, nothing launched"; exit 0; }; fi; fi;; esac
# L6 6 Dec (XO + observer 22:00 AEDT; rr/tl-dup.sh): ONE tests-lane copy per head. A hand row (tag not cover*) drops its
# check-tests-lane step when a cover row of it at this head is RUNNING or GREEN; a cover row (cover*) drops it when a lane GATE row
# of it is. Red/killed/unreadable copies do not count. R37 is not exempt. A row left with no gate is not launched.
case " $G " in *" scripts/check-tests-lane.sh "*|*" scripts/check-tests-lane.sh+"*) . ./tl-dup.sh
  # L6 8 Dec (XO 18:3xZ): crall, the pre-cut whole-suite run, never gives way to a cover copy at the cut head (the same exemption
  # as WCG EXEMPT-CRALL below); it always runs its own tests-lane step. Every other tag is unchanged.
  if [ "$TP" != crall ] && l6_tl_dup "$H" "$TP"; then G2=; for g in $G; do case "$g" in scripts/check-tests-lane.sh|scripts/check-tests-lane.sh+*) echo "TL-DUP ${H:0:8} $g dropped for $TP: a running/green copy exists";; *) G2="$G2 $g";; esac; done
    G=${G2# }; [ -n "$G" ] || { echo "TL-DUP ${H:0:8}: no gate left, nothing launched"; exit 0; }; fi;; esac
# L6 7 Dec (TEST-SCOPE-B guard, build-train a942745 lines 284-376; XO order + observer points a-d, 18:36 AEDT): the whole-crate
# due question at the gate-row launcher. Its OWN switch, rr/WHOLECRATE-GATEROW (L6_WCG_SWITCH overrides; absent or any first
# line other than record/on = OFF: no ask, no line, no file touched, the launch byte-identical to before). It is NOT the cover
# loop's rr/WHOLECRATE-WHEN-READY: that one is "on" since 07:38:11Z, and this guard installs in record. Only the PLAIN token
# scripts/check-tests-lane.sh is asked or dropped; +--self-test never; +--all only as the crall exemption; other +args logged.
#   record: asks wholecrate-due.py <PR> <head40> --record, drops nothing, writes no held marker (the cover loop's markers stay its
#           own), and after a launch reports --launched-today.
#   on:     DUE = launch, report --launched. NOT-DUE = that ONE step dropped (TL-NOTDUE line), the other gates launch, a row left
#           with no gate is not launched. A failed look counts in the cover loop's held marker launch/.wholecrate-held-<PR>-<h8>;
#           after WC_LOOKFAIL_N (3) in a row, or WC_MAX_AGE_S (24 h) after the first not-due, it launches as today (WC-FALLBACK).
#           No readable PR (observer point a): dropped like a not-due one; L6_TL_NOTDUE_OK=1 is the way through.
#   Exemptions, each one countable line (observer point b): L6_MOVED=1 (a mover's relaunch: neither asked nor reported), tag
#   prefix exactly crall (the pre-cut whole-suite run), L6_TL_NOTDUE_OK=1 (the XO's override; the launch record keeps it), and the
#   cover loop's one-time force file launch/.wholecrate-force-<PR>-<h8> (a hand row the XO orders run regardless: at on and
#   NOT-DUE it launches once and the file is consumed; one CHANGES line each, by the XO's terms).
#   PR: L6_PR from the caller; else one GitHub look for an open change whose head is this commit (a failure counts as a look).
#   Counters (observer point d): every event is one line in rr/gaterow-wcguard.log, "<UTC> WCG <EVENT> mode= path= tag= sha= pr=".
l6wcg_mode=off; l6wcg_f=${L6_WCG_SWITCH:-/var/tmp/example-lane/rr/WHOLECRATE-GATEROW}
[ -e "$l6wcg_f" ] && case "$(head -n 1 "$l6wcg_f" 2>/dev/null | tr -d ' \r\t')" in record) l6wcg_mode=record;; on) l6wcg_mode=on;; esac
l6wcg_rep=
if [ "$l6wcg_mode" != off ] && [[ " $G " == *" scripts/check-tests-lane.sh"* ]]; then
  RR=${RR:-/var/tmp/example-lane/rr}
  # L6 7 Dec (XO + observer 19:14): every caller runs this script under `timeout 200`, so $PPID is timeout and every row read
  # path=other (first guarded row l5tl14967g, rows-282t). Through a timeout parent, read ITS parent (the launcher, the placer...).
  l6wcg_pa=$(ps -o args= -p $PPID 2>/dev/null); case "$l6wcg_pa" in timeout\ *) l6wcg_pa=$(ps -o args= -p "$(ps -o ppid= -p $PPID 2>/dev/null | tr -d ' ')" 2>/dev/null);; esac
  case "${L6_WCG_PATH:-$l6wcg_pa}" in
    *postcut-rows*|*lp.sh*) l6wcg_path=launcher;; *autocover*) l6wcg_path=cover;; *tlplace*) l6wcg_path=placer;; *guest*) l6wcg_path=guest;;
    *coversplit*) l6wcg_path=coversplit;; *move*|*bandwait*|*requeue*) l6wcg_path=mover;; *) l6wcg_path=other;; esac
  [ -n "${L6_WCG_PATH:-}" ] && l6wcg_path=$L6_WCG_PATH
  # L6 7 Dec (XO + observer 19:32) [HUNK B, separate]: coversplit has several callers (autocover, bandwait-relaunch.py, guest-intake.py,
  # hand scripts), so its own name is not the path. autocover marks its launches WCG_CALLER=cover (not kept in the launch record).
  [ -z "${L6_WCG_PATH:-}" ] && [ "$l6wcg_path" = coversplit ] && [ "${WCG_CALLER:-}" = cover ] && l6wcg_path=cover
  l6wcg_pr=${L6_PR:-}; [[ "$l6wcg_pr" =~ ^[0-9]+$ ]] || l6wcg_pr=
  l6wcg() { local e=$1; shift; echo "WCG $e mode=$l6wcg_mode tag=$TP sha=${H:0:8} pr=${l6wcg_pr:--} $*"
    echo "$(date -u +%FT%TZ) WCG $e mode=$l6wcg_mode path=$l6wcg_path tag=$TP sha=${H:0:8} pr=${l6wcg_pr:--} $*" >> "$RR/gaterow-wcguard.log"; }
  l6wcg_drop() { local G2='' g; for g in $G; do [ "$g" = scripts/check-tests-lane.sh ] || G2="$G2 $g"; done; G=${G2# }
    echo "TL-NOTDUE ${H:0:8} scripts/check-tests-lane.sh dropped for $TP: $1"; [ -n "$G" ] || { l6wcg NOLAUNCH "no gate left, nothing launched"; exit 0; }; }
  l6wcg_carry() { local w= b=${WCG_ASKED_BY:-} k=${WCG_ASKED_KEY:-}   # [HUNK A] 0 = take the carried DUE; 1 = refused, asked as today
    case "$b" in cover|placer) ;; *) w="by '$b' is not cover or placer";; esac
    [ -n "$w" ] || [[ "$k" =~ ^[0-9a-f]{40}:[A-Za-z0-9._/-]+$ ]] || w="key '$k' malformed"
    [ -n "$w" ] || [ "${k%%:*}" = "$H" ] || w="key head ${k:0:8} is not ${H:0:8}"
    [ -n "$w" ] || [ -n "$l6wcg_pr" ] || w="no L6_PR with the answer"
    [ -z "$w" ] && return 0; l6wcg ASKED-BY-REFUSED "by=${b:--} key=${k:--} why=$w: asked as today"; return 1; }
  for l6wcg_g in $G; do case "$l6wcg_g" in scripts/check-tests-lane.sh+--self-test|scripts/check-tests-lane.sh) ;;
    scripts/check-tests-lane.sh+*) [ "$TP" = crall ] || l6wcg OTHERFORM "$l6wcg_g left alone, not asked";; esac; done
  if [ "${L6_MOVED:-0}" = 1 ]; then l6wcg EXEMPT-MOVED "a mover's relaunch: not asked, not reported"
  elif [ "$TP" = crall ]; then l6wcg EXEMPT-CRALL "TL-NOTDUE-EXEMPT crall: the pre-cut whole-suite run"
  elif [[ " $G " != *" scripts/check-tests-lane.sh "* ]]; then :   # only the self-test or another +args form: nothing to ask
  elif [ "${L6_TL_NOTDUE_OK:-0}" = 1 ]; then l6wcg EXEMPT-OVERRIDE "L6_TL_NOTDUE_OK=1 (XO): not asked"; [ -n "$l6wcg_pr" ] && l6wcg_rep=override
  # L6 7 Dec (XO + observer 19:32) [HUNK A]: a launch whose own caller asked and was answered DUE for this commit (the cover loop's
  # ready file, the placer's wc_gate) carries that answer in: WCG_ASKED_BY=cover|placer, WCG_ASKED_KEY=<head40>:<base>, L6_PR.
  # It is not asked again and its step is never dropped (a busy signer writer gave cover15986gf384 a LOOKFAIL at its slot).
  # Not L6_-prefixed, so the launch record does not keep them: a mover's relaunch is asked as today. A bad carry is refused.
  elif [ -n "${WCG_ASKED_BY:-}${WCG_ASKED_KEY:-}" ] && l6wcg_carry; then
    l6wcg ASKED-BY "by=$WCG_ASKED_BY key=$WCG_ASKED_KEY: the caller's own DUE answer for this commit; not asked again, never dropped"
    if [ "$l6wcg_mode" = record ]; then l6wcg_rep=today; else rm -f "$RR/launch/.wholecrate-held-$l6wcg_pr-${H:0:8}"; l6wcg_rep=launched; fi
  else
    l6wcg_look=ok
    if [ -z "$l6wcg_pr" ]; then
      l6wcg_o=$(timeout 60 "${L6_WCG_GH:-gh}" pr list -R ExampleOrg/sample_project --state open --search "$H" --json number,headRefOid -q ".[] | select(.headRefOid==\"$H\") | .number" 2>/dev/null </dev/null); l6wcg_rc=$?
      if [ $l6wcg_rc != 0 ]; then l6wcg_look=failed; l6wcg LOOKFAIL-PR "GitHub look rc=$l6wcg_rc"
      elif [ "$(echo "$l6wcg_o" | grep -cE '^[0-9]+$')" = 1 ]; then l6wcg_pr=$(echo "$l6wcg_o" | grep -E '^[0-9]+$'); l6wcg PR-LOOKED "from GitHub"
      else l6wcg_look=nopr; fi
    fi
    if [ "$l6wcg_look" = nopr ]; then
      if [ "$l6wcg_mode" = record ]; then l6wcg NOPR "no readable PR for ${H}: launches as today (record)"
      else l6wcg NOPR "no readable PR for ${H}: step dropped (on; L6_TL_NOTDUE_OK=1 is the way through)"; l6wcg_drop "no readable PR"; fi
    else
      l6wcg_hm="$RR/launch/.wholecrate-held-${l6wcg_pr:-nopr}-${H:0:8}"; l6wcg_now=$(date +%s)
      read -r l6wcg_first l6wcg_fails l6wcg_okey 2>/dev/null < "$l6wcg_hm" || { l6wcg_first=$l6wcg_now; l6wcg_fails=0; l6wcg_okey=-; }
      [[ "$l6wcg_first" =~ ^[0-9]+$ ]] || l6wcg_first=$l6wcg_now; [[ "$l6wcg_fails" =~ ^[0-9]+$ ]] || l6wcg_fails=0
      if [ "$l6wcg_look" = failed ]; then WC_RC=2; WC_KEY=; WC_WHY="no PR: GitHub look failed"
      else . "$RR/tlhold-int.sh"; wc_ask "$l6wcg_pr" "$H"; rm -f "$RR/launch/.wholecrate-spent-$$"; fi
      # L6 9 Dec (XO 16:2xZ, #85927: one stale-list look dropped the step from a one-shot row, which then read green without it):
      # a caller that does not ask again (every path but WC_REASK_PATHS, default "cover": autocover re-asks on its next round)
      # never drops the step on a failed look. It HOLDS and re-asks every WC_HOLD_WAIT_S (30) while this script's budget allows:
      # a re-ask starts only when SECONDS + wait + WC_HOLD_ASK_S (40, the re-ask's own timeout) <= WC_HOLD_BUDGET_S (150), inside
      # the callers' `timeout 200`. A fresh answer decides as before (DUE launches; NOT-DUE drops the step). A look still failing at
      # the budget launches as today (WC-FALLBACK kind=hold), the same outcome as WC_LOOKFAIL_N failed looks. One HOLD line per re-ask.
      l6wcg_hn=0; l6wcg_hfb=0
      if [ "$WC_RC" = 2 ] && [ "$l6wcg_mode" = on ] && [[ " ${WC_REASK_PATHS:-cover} " != *" $l6wcg_path "* ]]; then
        while [ "$WC_RC" = 2 ] && [ $((SECONDS + ${WC_HOLD_WAIT_S:-30} + ${WC_HOLD_ASK_S:-40})) -le "${WC_HOLD_BUDGET_S:-150}" ]; do
          l6wcg_hn=$((l6wcg_hn + 1)); l6wcg HOLD "n=$l6wcg_hn look failed (${WC_WHY:-?}); re-ask in ${WC_HOLD_WAIT_S:-30}s"
          sleep "${WC_HOLD_WAIT_S:-30}"
          if [ "$l6wcg_look" = failed ]; then
            l6wcg_o=$(timeout "${WC_HOLD_ASK_S:-40}" "${L6_WCG_GH:-gh}" pr list -R ExampleOrg/sample_project --state open --search "$H" --json number,headRefOid -q ".[] | select(.headRefOid==\"$H\") | .number" 2>/dev/null </dev/null)
            if [ "$(echo "$l6wcg_o" | grep -cE '^[0-9]+$')" = 1 ]; then l6wcg_pr=$(echo "$l6wcg_o" | grep -E '^[0-9]+$'); l6wcg_look=ok; l6wcg PR-LOOKED "from GitHub (hold n=$l6wcg_hn)"
              l6wcg_hm="$RR/launch/.wholecrate-held-${l6wcg_pr}-${H:0:8}"; else continue; fi
          fi
          . "$RR/tlhold-int.sh"; WC_TIMEOUT_S=${WC_HOLD_ASK_S:-40} wc_ask "$l6wcg_pr" "$H"; rm -f "$RR/launch/.wholecrate-spent-$$"
        done
        [ "$WC_RC" = 2 ] && l6wcg_hfb=1
      fi
      case $WC_RC in 0) l6wcg_v=DUE; l6wcg_fails=0;; 1) l6wcg_v=NOT-DUE; l6wcg_fails=0;; *) l6wcg_v=LOOKFAIL; l6wcg_fails=$((l6wcg_fails + 1));; esac
      l6wcg ASK "verdict=$l6wcg_v n=$l6wcg_fails key=${WC_KEY:--} why=${WC_WHY:--}"
      l6wcg_ff="$RR/launch/.wholecrate-force-${l6wcg_pr:-nopr}-${H:0:8}"
      if [ "$l6wcg_mode" = record ]; then l6wcg_rep=today
      elif [ "$WC_RC" = 0 ]; then rm -f "$l6wcg_hm"; l6wcg_rep=launched
      elif [ -e "$l6wcg_ff" ]; then rm -f "$l6wcg_ff" "$l6wcg_hm"; l6wcg EXEMPT-FORCE "force file $(basename "$l6wcg_ff") consumed: launches once"; l6wcg_rep=launched
      elif [ "$WC_RC" = 2 ] && [ "$l6wcg_fails" -ge "${WC_LOOKFAIL_N:-3}" ]; then rm -f "$l6wcg_hm"; l6wcg WC-FALLBACK "kind=looks n=$l6wcg_fails failed looks: launches as today"; l6wcg_rep=launched
      elif [ "$WC_RC" = 2 ] && [ "$l6wcg_hfb" = 1 ]; then rm -f "$l6wcg_hm"; l6wcg WC-FALLBACK "kind=hold n=$l6wcg_hn re-asks, the look still failing at the budget: launches as today"; l6wcg_rep=launched
      elif [ $((l6wcg_now - l6wcg_first)) -ge "${WC_MAX_AGE_S:-86400}" ]; then rm -f "$l6wcg_hm"; l6wcg WC-FALLBACK "kind=age held $((l6wcg_now - l6wcg_first))s: launches as today"; l6wcg_rep=launched
      else echo "$l6wcg_first $l6wcg_fails ${WC_KEY:-$l6wcg_okey}" > "$l6wcg_hm"; l6wcg_drop "${WC_WHY:-not due}"; fi
      [ -n "$l6wcg_pr" ] || l6wcg_rep=
    fi
  fi
  # after the launch (called inside the q subshell): report it, only when the launch record says DETACHED-LAUNCH rc=0
  l6wcg_report() { [ -n "$l6wcg_rep" ] && [[ " $G " == *" scripts/check-tests-lane.sh "* ]] || return 0
    grep -q 'DETACHED-LAUNCH rc=0' "${TP}-${H:0:8}-${L6_SLOT}.launch.out" 2>/dev/null || { l6wcg NOT-REPORTED "no DETACHED-LAUNCH rc=0"; return 0; }
    local lf=--launched; [ "$l6wcg_rep" = today ] && lf=--launched-today
    l6wcg REPORTED "$lf: $(timeout 60 python3 "${WC_DUE:-$RR/wholecrate-due.py}" $lf "$l6wcg_pr" "$H" 2>/dev/null </dev/null | tail -n 1 | cut -c1-160)"; }
fi
# L6 2 Dec 23:4xZ (XO MAJOR: check-tests-lane never finished; rc 124 = l5cg.sh TO=3600, and this row runs all steps under
# build_train REMOTE_RUN_TIMEOUT, default 21600 s): a row holding check-tests-lane gets 43200 s unless the caller set one.
# 23:5xZ: also vector-security-suites (7200 s alone) and any row of 6+ gates: the slot mover relaunches from the launch record
# without the caller env, so the cap must come from the row itself.
set -- $G; case " $G " in *check-tests-lane*|*check-vector-security-suites*) l6long=1;; *) [ $# -ge 6 ] && l6long=1 || l6long=0;; esac; set --
[ $l6long = 1 ] && { export BUILD_TRAIN_REMOTE_RUN_TIMEOUT=${BUILD_TRAIN_REMOTE_RUN_TIMEOUT:-43200}; echo "GATEROW-TIMEOUT ${BUILD_TRAIN_REMOTE_RUN_TIMEOUT}s (long row)"; }
# L6 4 Dec 10:2xZ (XO, observer ruling: #85638 lkrun red = port collision in the ephemeral range 32768-60999): until L1's
# script fix is on main, a row running test-lakekeeper-fips-runtime gets LK_RT_PG_PORT in 61000-65499 (it also uses +1, +2) via
# L6_STEP_ENV, env only. A caller's own LK_RT_PG_PORT wins. A mover relaunch re-runs this and draws a fresh port.
case " $G " in *test-lakekeeper-fips-runtime*) case " ${L6_STEP_ENV:-} " in *" LK_RT_PG_PORT="*) ;; *) L6_STEP_ENV="${L6_STEP_ENV:+$L6_STEP_ENV }LK_RT_PG_PORT=$((61000 + RANDOM % 4500))"; echo "GATEROW-LKPORT $L6_STEP_ENV";; esac;; esac
( . ./slot${L6_SLOT}-q.sh; P="$P|STEPSECS|LOAD|VERDICT|FAILED|COULD NOT LOOK|floor|^test result|PASS|FAIL|^GATEEV|^RCC-CONTEXTS-SHIPPED|^L6-LAKEKEEPER-BIN|^CHECK-TESTS-LANE-BASE|^TL-BASE-PRIOR|^TL-BASE-RESTORED|^NARROW-BASE-SCRIPTS "
case " $G " in *" scripts/test-secrets-gate.sh "*) P="$P|^L6-GITLEAKS-BIN";; esac   # optimiser 27 Dec: that row's log keeps the line
[ "${L6_GATEROW_CMDLINE:-0}" = 1 ] && P="$P|^GATE-CMD "   # L6 5 Dec (c): the row log keeps the GATE-CMD line (flag only)
# L6 13 Dec (XO install-first, observer on signer .49 STV): a row holding a self-test token in one of the other spellings
# (+--selftest, +self-test, +selftest; local-gates.tsv uses them for 6 scripts) keeps its GATE-CMD line too, flag or not.
case " $G " in *"+--selftest "*|*"+self-test "*|*"+selftest "*) l6stv=1;; *) l6stv=0;; esac
[ "${L6_GATEROW_CMDLINE:-0}" != 1 ] && [ $l6stv = 1 ] && P="$P|^GATE-CMD "
case " $G " in *"/tests/deploy-lane-refusal-test.sh "*) P="$P|^L6-CLOUD-CLI|REAL CLI";; esac   # optimiser 27 Dec: that row's log keeps the lines
# L6 5 Dec 01:0xZ (XO OK, L9 row-evidence fix; evidence only): the per-step result grep also keeps cargo's 'Running'/'Doc-tests' lines, so the signer can tie each 'test result' to its binary and crate (a green --all row then credits db/audit/iceberg). No test selection or verdict change.
eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/grep -E -A4/grep -E -A6/; s/tail -n 8/tail -n 30/; s#grep -E '\''^test result'\'' /tmp/l6o#grep -E '\''^ *Running |^ *Doc-tests |^test result'\'' /tmp/l6o#')"
# L6 12 Dec (XO minute 12:2xZ, disk mid-row; STAGED): a whole-suite row (check-tests-lane.sh +--all) starts the DISK-MIDROW watcher (rr/l6-diskmid.snip) right after
# its start guard: one line in the row log when host free falls under L6_MIDROW_FLOOR (500G); it never stops the row.
case " $G " in *" scripts/check-tests-lane.sh+--all "*) eval "$(declare -f q | sed 's#after clean; exit 3; }"#after clean; exit 3; }; l6dmF=${L6_MIDROW_FLOOR:-500}; l6dmtag=$tag; $(cat /var/tmp/example-lane/rr/l6-diskmid.snip)"#')";; esac
# L6 5 Dec (c; L9: exactly ONE GATE-CMD line per script per row): with the flag, the T: tail section of q() skips GATE-CMD
# lines (the P grep keeps the one line); without the flag q() is untouched.
if [ "${L6_GATEROW_CMDLINE:-0}" = 1 ] || [ "${l6stv:-0}" = 1 ]; then eval "$(declare -f q | sed 's#tail -n 30 \(/tmp/l6o[^;]*\);;#grep -av ^GATE-CMD \1 | tail -n 30;;#')"; fi
# Build-train optimiser 12 Dec (Captain's train; L6 defect 02:44Z: a 7-gate gaterow for #86239 was refused before launch, 132,425
# bytes over one ssh argument, MAX_ARG_STRLEN 131,071, after the base-tip overlay and the GATEEV snippet grew each step). As
# queue-X-l9union.sh has done since 4 Dec (L9, #85378), the row's command goes to the host on STDIN as its input file
# (detached-rr.py --stdin-input -> ~/review_lane/detached/<tag>.in, sha256-checked) and the row runs `bash <that file>`, so no
# size limit applies. A slot whose q() launches any other way keeps today's argv launch, said in one GATEROW-LAUNCH line.
l6qd=$(declare -f q); l6qo='-- "$c" > "$tag.launch.out" 2>&1 < /dev/null'
# L6 12 Dec (L9: l6ogc16299-065feb0e-3 uncredited, gate-map v2 reads no step command): since the stdin launch above (02:45:57Z) every
# gate row's log header held only `bash <tag>.in`, so the signer's @@GI collector found no `o=$(mktemp); <invocation> > $o ...`
# (about 200 rows on worker_b, 02:45Z-09:14Z, all 0). The row now first cats the .in into its log, unprefixed, then runs it: the
# same command detached-rr.py's auto .in path uses (L9 ruling, shape (a), 07:56Z). A .in holding a "== rc=N " line is not catted.
l6qn='--stdin-input -- "if grep -qE \"^== rc=[0-9]+ \" \"\$HOME/review_lane/detached/$tag.in\"; then echo \"DETACHED-IN-HEADER-SKIPPED tag=$tag: the input has a step-result line\"; else cat \"\$HOME/review_lane/detached/$tag.in\"; echo; fi; bash \"\$HOME/review_lane/detached/$tag.in\"" > "$tag.launch.out" 2>&1 <<< "$c"'
if [[ "$l6qd" == *"$l6qo"* ]]; then eval "${l6qd/"$l6qo"/"$l6qn"}"; echo "GATEROW-LAUNCH stdin-input (slot ${L6_SLOT})"; else echo "GATEROW-LAUNCH argv (slot ${L6_SLOT}: unknown q() launch line)"; fi
. /var/tmp/example-lane/rr/q-faildetail.sh   # FD (L7 draft): a failing step keeps its panic/assert lines and every [test-lane] line
# L6 3 Dec (XO/observer, tests-lane batch trial): L6_STEP_ENV="K=V ..." is exported at the start of every step of this row
# (names [A-Z_][A-Z0-9_]*, values [A-Za-z0-9._/:-]*, anything else refuses the launch). L6_ prefix: the launch record keeps it.
# XO 2 Dec 06:3xZ (fix A): gate scripts call scripts/test-lane.sh themselves; without this they got its default 10-15 (6 lanes
# per host, 600 s) while slot test steps share 10-33. Each step exports the slot range; Milvus pre keeps its explicit 13-15.
# L6 6 Dec (XO + observer 21:57 AEDT; tl-base.sh): a tests-lane step diffs from its PR's OWN base, read here from GitHub at
# launch, never from a caller: a caller's CHECK_TESTS_LANE_BASE in L6_STEP_ENV or GATEROW_PRE refuses the launch. Every other
# gate, and a head whose script lacks the variable, is byte-identical to before.
case " ${L6_STEP_ENV:-} ${GATEROW_PRE:-}" in *CHECK_TESTS_LANE_BASE*) echo "ERROR CHECK_TESTS_LANE_BASE refused: the launcher reads the PR's base itself"; exit 2;; esac
l6tlb=; l6tlc=; case " $G " in *" scripts/check-tests-lane.sh "*|*" scripts/check-tests-lane.sh+"*) . ./tl-base.sh; l6tlbo=$(mktemp); l6_tl_base "$H" > "$l6tlbo" 2>&1; cat "$l6tlbo"; sed "s|^|$(date -u +%FT%TZ) tag=$TP |" "$l6tlbo" >> /var/tmp/example-lane/rr/tl-base.log; rm -f "$l6tlbo"; l6tlb=$L6_TLB_PRE; l6tlc=$L6_TLB_POST; case " $G " in *" scripts/check-tests-lane.sh "*) [ -n "${L6_TLB_BASE:-}" ] && { L6_LAUNCH_ENV="${L6_LAUNCH_ENV:-}L6_TLB_BASE=$L6_TLB_BASE "; export L6_LAUNCH_ENV; };; esac;; esac
l6se=; if [ -n "${L6_STEP_ENV:-}" ]; then [[ "$L6_STEP_ENV" =~ ^[A-Z_][A-Z0-9_]*=[A-Za-z0-9._/:-]*(\ [A-Z_][A-Z0-9_]*=[A-Za-z0-9._/:-]*)*$ ]] || { echo "ERROR L6_STEP_ENV refused: $L6_STEP_ENV"; exit 2; }
  l6se="export $L6_STEP_ENV; echo L6-STEP-ENV $L6_STEP_ENV; "; fi
# Build-train optimiser 12 Dec (Captain 11:54 AEDT: "make the narrow test change work for every PR, even outstanding ones in the
# queue"; observer + XO: base-tip closure overlay). A row runs the gate scripts IN THE PR'S OWN CHECKOUT, so a head that predates
# #86274 ran the old whole-scope scripts. For the three narrowed gates (never their --self-test) the step now runs the scripts of
# the PR's BASE BRANCH TIP: all 20 files of their run-time closure (L6NB_FILES, read from the code), when that tip contains
# #86274 and the PR edits none of the 20 since merge-base(head, tip). Resolved HERE at launch, once per row, like tl-base.sh: the
# PR's base from GitHub (exactly one open PR for the head), a fresh fetch of origin/<base> into the fleet clone, the tip's blob
# sha per file. The step text carries only path:blob:mode triples; on the host the step fetches origin/<base> from the host
# mirror, checks every blob is present (else FAILED, the head's scripts run), writes them, and hides them from git through a
# THROWAWAY index copy (GIT_INDEX_FILE, skip-worktree only there) plus, for a file the head lacks, a throwaway excludes file
# (GIT_CONFIG_COUNT core.excludesFile, env only). The real index and config are never touched: a killed step leaves only
# modified/untracked files that the next row's checkout -f + clean -ffdx removes. After the gate the head's copies come back.
# Each narrowed step prints exactly ONE "NARROW-BASE-SCRIPTS ON|SKIPPED|NOT-NEEDED|FAILED ..." line (kept in the row log).
# Rev 2 (observer read, 12 Dec): with the overlay ON, check-bin-target-tests.sh and check-vector-security-suites.sh also get
# --base <mb> (mb = merge-base(head, base tip), resolved at launch; merge-base(HEAD, mb) = mb), so an integration PR is measured
# from its own base, not from origin/main. The step sets nbb only in its ON branch, so SKIPPED / NOT-NEEDED / FAILED add nothing
# (the head's own older scripts may not take --base). Never added to a token that already carries --all, --files, --base or
# --plan. check-tests-lane.sh gets NO base change: it takes only a branch name (CHECK_TESTS_LANE_BASE, tl-base.sh), and the XO
# ruled the tl base stays off until the signer's base guard is live; it keeps today's origin/main default, which is wider, so safe.
# Rev 2 also SKIPs the overlay, on a row with a tests-lane gate, when the base tip's lane-ignored-tests.tsv names a
# backend/crates/<crate>/tests/<bin>.rs the head lacks (the base's check-tests-lane.sh would exit 2, stale lane-ignored list).
L6NB_FILES="scripts/check-tests-lane.sh scripts/check-bin-target-tests.sh scripts/check-vector-security-suites.sh scripts/vector-security-suites.py scripts/build-lock.sh scripts/check-lockfile-only-advisories.py scripts/check-tests-lane-readers.py scripts/check-tests-lane-readers.tsv scripts/check-vector-security-suite-manifest.py scripts/ci-isolated-test-runner.sh scripts/lane-ignored-tests.tsv scripts/local-gates.tsv scripts/required-gates.py scripts/test-feature-policy.tsv scripts/test-lane.sh scripts/vector-security-suites.tsv scripts/lane-binary-floor.py scripts/lane-test-durations.tsv scripts/frontend-api-routes.json scripts/vector-security-matrix-exceptions.tsv"
l6nb_resolve() {
  local H=$1 C=${L6NB_CLONE:-/home/reviewer/src/sample_project6} M=${L6NB_NARROW_MERGE:-59f9dac61208d83c630e574d513dabdaa1ae64c0} prs n base tip mb ed f e bl hb mo spec= absent= nd=0 na=0 src stip mbm mbi root rt srcnote= IB=${L6NB_INT:-integration/ExampleOrg-agents}
  L6NB_PRE=; L6NB_POST=
  l6nb_say() { local m; m=$(printf '%s' "$1" | tr -cd 'A-Za-z0-9 ._:/,=#()+-'); L6NB_PRE="echo \"NARROW-BASE-SCRIPTS $m\"; "; echo "NARROW-BASE ${H:0:8} $m"; }   # quoted, safe chars only: the step text is shell
  git -C "$C" cat-file -e "$H^{commit}" 2>/dev/null || timeout 120 git -C "$C" fetch -q origin "$H" 2>/dev/null
  prs=$(timeout 30 ${L6NB_GH:-gh} api "repos/ExampleOrg/sample_project/commits/$H/pulls" -q "[.[]|select(.state==\"open\" and .head.sha==\"$H\")|.base.ref]|unique|.[]" 2>/dev/null)
  n=$(printf '%s\n' "$prs" | grep -c .)
  [ "$n" = 1 ] || { l6nb_say "SKIPPED $n open PR bases for this head (need exactly 1): the head scripts run"; return 0; }
  base=$prs
  { [[ "$base" =~ ^[A-Za-z0-9._/-]+$ ]] && [[ "$base" != *..* ]] && git check-ref-format "refs/heads/$base"; } || { l6nb_say "SKIPPED base name refused: the head scripts run"; return 0; }
  tip=; timeout 60 git -C "$C" fetch -q origin "+refs/heads/$base:refs/remotes/origin/$base" 2>/dev/null && tip=$(git -C "$C" rev-parse -q --verify "refs/remotes/origin/$base^{commit}" 2>/dev/null)
  [[ "$tip" =~ ^[0-9a-f]{40}$ ]] || { l6nb_say "SKIPPED fresh fetch of origin/$base FAILED: the head scripts run"; return 0; }
  src=$base; stip=$tip
  # Rev 3 (Captain 13:04 AEDT 12 Dec: "make the narrow tests start working asap"): a STACKED PR (base = another PR's branch) whose base
  # tip lacks #86274 takes the scripts from the stack's ROOT, main or integration/ExampleOrg-agents: integration when its merge-base
  # with the head is strictly newer than main's (the stack descends from int-only work), else main, and only when that root's fresh tip contains #86274. The diff base stays
  # merge-base(PR base tip, head), so the scope is the stacked PR's own; only the scripts' source changes. main and integration are
  # always on the host mirror (push-refs.sh), so the host blob check holds where a stacked branch's would not.
  if ! git -C "$C" merge-base --is-ancestor "$M" "$tip" 2>/dev/null; then
    case "$base" in main|"$IB") l6nb_say "NOT-NEEDED base=$base tip=${tip:0:10} lacks #86274 (${M:0:10}): the head scripts run"; return 0;; esac
    for rt in main "$IB"; do timeout 60 git -C "$C" fetch -q origin "+refs/heads/$rt:refs/remotes/origin/$rt" 2>/dev/null; done
    mbm=$(git -C "$C" merge-base refs/remotes/origin/main "$H" 2>/dev/null); mbi=$(git -C "$C" merge-base "refs/remotes/origin/$IB" "$H" 2>/dev/null)
    [[ "$mbm" =~ ^[0-9a-f]{40}$ && "$mbi" =~ ^[0-9a-f]{40}$ ]] || { l6nb_say "SKIPPED stacked base=$base lacks #86274 and the root merge-bases are unreadable: the head scripts run"; return 0; }
    if [ "$mbm" != "$mbi" ] && git -C "$C" merge-base --is-ancestor "$mbm" "$mbi" 2>/dev/null; then root=$IB; else root=main; fi   # equal merge-bases: the stack predates the int/main split, main
    stip=$(git -C "$C" rev-parse -q --verify "refs/remotes/origin/$root^{commit}" 2>/dev/null)
    { [[ "$stip" =~ ^[0-9a-f]{40}$ ]] && git -C "$C" merge-base --is-ancestor "$M" "$stip" 2>/dev/null; } || { l6nb_say "NOT-NEEDED stacked base=$base and its root $root ${stip:0:10} both lack #86274 (${M:0:10}): the head scripts run"; return 0; }
    src=$root; srcnote=" src=$root src_tip=${stip:0:10}"; fi
  mb=$(git -C "$C" merge-base "$tip" "$H" 2>/dev/null)
  [[ "$mb" =~ ^[0-9a-f]{40}$ ]] || { l6nb_say "SKIPPED no merge-base of the head and origin/$base ${tip:0:10}: the head scripts run"; return 0; }
  [ "$mb" = "$H" ] && { l6nb_say "SKIPPED the head is already in origin/$base ${tip:0:10}: the head scripts run"; return 0; }
  ed=$(git -C "$C" diff --name-only --no-renames "$mb" "$H" -- $L6NB_FILES 2>/dev/null) || { l6nb_say "SKIPPED could not diff the head against its merge-base ${mb:0:10}: the head scripts run"; return 0; }
  [ -z "$ed" ] || { l6nb_say "SKIPPED the PR edits closure file(s) $(echo $ed | tr ' ' ','): its own scripts run"; return 0; }
  if [ "${L6NB_HAS_TL:-0}" = 1 ]; then local lc lb lr lmiss=
    while IFS=$'\t' read -r lc lb lr; do case "$lc" in ''|'#'*) continue;; esac; [[ "$lc" =~ ^[A-Za-z0-9_-]+$ && "$lb" =~ ^[A-Za-z0-9_-]+$ ]] || continue
      git -C "$C" cat-file -e "$H:backend/crates/$lc/tests/$lb.rs" 2>/dev/null || lmiss="$lmiss $lc/$lb"; done < <(git -C "$C" show "$stip:scripts/lane-ignored-tests.tsv" 2>/dev/null)
    [ -z "$lmiss" ] || { l6nb_say "SKIPPED base lane-ignored list names tests the head lacks: $(echo $lmiss | tr ' ' ','): the head scripts run"; return 0; }; fi
  # L6 12 Dec (L9 finding on #86312 a8a45fdb: rc=2 COULD NOT LOOK, the int tip manifest named #85025's test file the head lacks): the
  # base vector manifest must not name a test target the head lacks, else the narrowed run cannot look. Then the head's own scripts
  # and manifest run (the head is behind its base: a re-stack brings the base rows).
  local vc vk vt vr vmiss=
  while IFS=$'\t' read -r vc vk vt vr _; do case "$vc" in ''|'#'*) continue;; esac; [ "$vk" = test ] || continue; [[ "$vc" =~ ^[A-Za-z0-9_-]+$ && "$vt" =~ ^[A-Za-z0-9_-]+$ ]] || continue
    git -C "$C" cat-file -e "$H:backend/crates/$vc/tests/$vt.rs" 2>/dev/null || vmiss="$vmiss $vc/$vt"; done < <(git -C "$C" show "$stip:scripts/vector-security-suites.tsv" 2>/dev/null)
  [ -z "$vmiss" ] || { l6nb_say "SKIPPED head behind base, re-stack: the base vector manifest names tests the head lacks: $(echo $vmiss | tr ' ' ',' | cut -c1-200): the head scripts and manifest run"; return 0; }
  for f in $L6NB_FILES; do
    e=$(git -C "$C" ls-tree "$stip" -- "$f" 2>/dev/null); [ -n "$e" ] || continue   # absent at the base tip: the head copy stays
    mo=${e%% *}; bl=${e#* blob }; bl=${bl%%$'\t'*}
    [[ "$bl" =~ ^[0-9a-f]{40}$ ]] && [[ "$mo" =~ ^1006[0-9]{2}$|^100755$ ]] || { l6nb_say "SKIPPED unreadable tree entry for $f at ${tip:0:10}: the head scripts run"; return 0; }
    hb=$(git -C "$C" rev-parse -q --verify "$H:$f" 2>/dev/null)
    [ "$hb" = "$bl" ] && continue
    [ -z "$hb" ] && { absent="$absent $f"; na=$((na+1)); }
    spec="$spec $f:$bl:$mo"; nd=$((nd+1))
  done
  [ $nd -gt 0 ] || { l6nb_say "NOT-NEEDED the head already has the base scripts (base=$base tip=${tip:0:10})"; return 0; }
  L6NB_PRE="nbb=; nbt=\$(git rev-parse --show-toplevel); nbi=; nbx=; nbp=; nbok=1; nbs=\"${spec# }\"; nba=\"${absent# }\"; [ $src = main ] || git -c gc.auto=0 fetch -q origin +refs/heads/$src:refs/remotes/origin/$src 2>/dev/null; for s in \$nbs; do b=\${s#*:}; b=\${b%%:*}; git cat-file -e \$b 2>/dev/null || nbok=; done; for s in \$nbs; do f=\${s%%:*}; case \" \$nba \" in *\" \$f \"*) ;; *) nbp=\"\$nbp \$f\";; esac; done; if [ -z \"\$nbok\" ]; then echo NARROW-BASE-SCRIPTS FAILED base=$base tip=${tip:0:10}: the base blobs are not on this host, the head scripts run; else nbi=\$(mktemp); cp \"\$(git rev-parse --absolute-git-dir)/index\" \$nbi || nbok=; for s in \$nbs; do f=\${s%%:*}; r=\${s#*:}; b=\${r%%:*}; m=\${r#*:}; [ -n \"\$nbok\" ] || break; git cat-file blob \$b > \"\$nbt/\$f\" || nbok=; [ \$m = 100755 ] && chmod 755 \"\$nbt/\$f\"; done; [ -n \"\$nbok\" ] && [ -n \"\$nbp\" ] && { GIT_INDEX_FILE=\$nbi git -C \"\$nbt\" update-index --skip-worktree -- \$nbp || nbok=; }; if [ -n \"\$nbok\" ] && [ -n \"\$nba\" ]; then nbx=\$(mktemp); nbg=\$(git config --path core.excludesFile 2>/dev/null || echo \${XDG_CONFIG_HOME:-\$HOME/.config}/git/ignore); [ -r \"\$nbg\" ] && cat \"\$nbg\" > \$nbx; for f in \$nba; do echo /\$f >> \$nbx; done; fi; if [ -n \"\$nbok\" ]; then export GIT_INDEX_FILE=\$nbi; [ -n \"\$nbx\" ] && export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.excludesFile GIT_CONFIG_VALUE_0=\$nbx; nbb=\"--base $mb\"; echo NARROW-BASE-SCRIPTS ON base=$base tip=${tip:0:10}$srcnote base_mb=${mb:0:10} files=$nd added=$na head=\$(git rev-parse --short=10 HEAD); else unset GIT_INDEX_FILE; [ -n \"\$nbp\" ] && git -C \"\$nbt\" checkout -q HEAD -- \$nbp; for f in \$nba; do rm -f \"\$nbt/\$f\"; done; rm -f \$nbi \$nbx; nbi=; echo NARROW-BASE-SCRIPTS FAILED base=$base tip=${tip:0:10}: the overlay could not be written, the head scripts run; fi; fi; "
  L6NB_POST="nbb=; if [ -n \"\$nbi\" ]; then unset GIT_INDEX_FILE GIT_CONFIG_COUNT GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0; [ -n \"\$nbp\" ] && git -C \"\$nbt\" checkout -q HEAD -- \$nbp; for f in \$nba; do rm -f \"\$nbt/\$f\"; done; rm -f \$nbi \$nbx; fi; "
  echo "NARROW-BASE ${H:0:8} ON-PLANNED base=$base tip=${tip:0:10}$srcnote files=$nd added=$na"; }
L6NB_PRE=; L6NB_POST=
l6nbneed=0; L6NB_HAS_TL=0; for l6t in $G; do case "${l6t%%+*}" in scripts/check-tests-lane.sh|scripts/check-bin-target-tests.sh|scripts/check-vector-security-suites.sh) [ "$l6t" != "${l6t%%+*}" ] && [ "${l6t#*+}" = "--self-test" ] || { l6nbneed=1; [ "${l6t%%+*}" = scripts/check-tests-lane.sh ] && L6NB_HAS_TL=1; };; esac; done
[ $l6nbneed = 1 ] && l6nb_resolve "$H"
A=(); for g in $G; do
  # L6 3 Dec 00:1xZ (XO: tests-lane --all on main): a token "scripts/x.sh+--a+--b" runs x.sh with args "--a --b"; the label
  # and GATEEV script stay x.sh. Args ride in the gate list (arg 3), so the launch record and a slot-mover relaunch keep them.
  ga=""; case "$g" in *+*) ga=" ${g#*+}"; ga=${ga//+/ }; g=${g%%+*};; esac
  pre=""; case "$g" in *check-vector-wire-conformance.sh) pre="env DATABASE_URL=postgresql://\$SAMPLECI_TEST_PG_HOST/postgres " ;; *milvus-pymilvus-e2e.sh) pre="env SAMPLECI_TEST_LANES=13-15 SAMPLECI_TEST_LANE_WAIT=1800 ../scripts/test-lane.sh " ;; *governance-safety-battery.sh) pre="env SAMPLECI_BATTERY_DB=1 SAMPLECI_TEST_LANES=10-33 SAMPLECI_TEST_LANE_WAIT=1800 " ;; *check-day1-model-pack.sh) pre="cargo build --locked -p sample_project-model-cli --bin sample_project-model >&2 && env SAMPLECI_MODEL_CLI=\${CARGO_TARGET_DIR:-target}/debug/sample_project-model " ;; *test-build-update-iso.sh) pre="env SAMPLECI_CTL_TEST_BIN=\$(cargo test --locked --manifest-path ../tools/sampleci-ctl/Cargo.toml --no-run 2>&1 | sed -n 's/^ *Executable unittests src\/main.rs (\(.*\))\$/\1/p' | tail -n 1) " ;; esac
  # L6 2 Dec (XO GO, gate-row evidence rule): the gate output goes to a file; l6-gateev.snip prints GATEEV lines over ALL of it
  # L6 2 Dec (XO GO (B), FSC band 1): GATEROW_PRE (e.g. "env FSL_LANE_LOCK=... ") is prepended to every gate command
  # XO 3 Dec 03:5xZ (observer 14:48): the gate's whole output is kept on the host in ~/review_lane/raw/gate-logs/ (the row keeps a
  # 30-line tail; a red tests-lane step had no failed test name on disk).
  # XO 3 Dec 03:1xZ: the per-slot band (LC_DB_PREFIX, own redis-server, own cargo/pending/FSL locks) now lives in every
  # slot*-q.sh q() (": XO-SLOT-BAND"), so every gate gets it, not only check-tests-lane.
  pre="${GATEROW_PRE:-}$pre"
  # L6 5 Dec 18:0xZ (XO GO): the build hosts have no gh, so check-required-contexts-are-produced.py always ended rc=2 there
  # (CANNOT DETERMINE = NO DATA). The dev box reads the live branch-protection contexts HERE, at launch, and ships them base64
  # in the step; the gate reads them through its own REQUIRED_CONTEXTS_JSON_FILE override (:152). A failed or malformed fetch
  # ships nothing: the step then runs exactly as before (rc=2, NO DATA). Every other gate's step text is unchanged.
  # L6_RCC_GH overrides the gh binary (tests only).
  l6rc=; case "$g" in *check-required-contexts-are-produced.py)
    if [ -z "${l6rcb+x}" ]; then l6rct=$(date -u +%FT%TZ)
      l6rcb=$(timeout 60 "${L6_RCC_GH:-gh}" api "repos/${SAMPLECI_PROTECTED_REPO:-ExampleOrg/sample_project}/branches/main/protection" --jq '.required_status_checks.contexts // []' 2>/dev/null \
        | python3 -I -c 'import json,re,sys,base64
d=json.loads(sys.stdin.read())
assert isinstance(d,list) and all(isinstance(c,str) and re.fullmatch(r"[A-Za-z0-9 ._()/:-]{1,120}",c) for c in d)
print(base64.b64encode(json.dumps(d).encode()).decode())' 2>/dev/null) || l6rcb=
      [[ "$l6rcb" =~ ^[A-Za-z0-9+/=]+$ ]] || l6rcb=
      if [ -n "$l6rcb" ]; then l6rcm="contexts fetched: $(echo "$l6rcb" | base64 -d)"; else l6rcm="fetch FAILED: nothing shipped, the gate stays NO DATA (rc=2)"; fi
      echo "$l6rct GATEROW-RCC ${TP}-${H:0:8} $l6rcm" >> gaterow-rcc.log; fi
    if [ -n "$l6rcb" ]; then l6rc="rcf=\$(mktemp); echo $l6rcb | base64 -d > \$rcf; echo RCC-CONTEXTS-SHIPPED fetched=$l6rct \$(cat \$rcf); "; pre="env REQUIRED_CONTEXTS_JSON_FILE=\$rcf $pre"; fi;;
  esac
  run=bash; case "$g" in *.py) run=python3;; esac  # L6 2 Dec: a .py gate runs under python3 (bash ../x.py failed #83784 debctl)
  # L6 4 Dec (XO item (3)): L6_GATEROW_ROOT_CWD=1 runs the gate itself from the repo root (env -C .., coreutils 9.4 on both hosts);
  # its wrappers (GATEROW_PRE, pre) and the GATEEV snippet still run from backend/. Unset or 0: the step text is byte-identical.
  gx="$run ../$g$ga"; [ "${L6_GATEROW_ROOT_CWD:-0}" = 1 ] && gx="env -C .. $run $g$ga"
  # L6 15 Dec (XO order 18:4xZ, L1 measured): gates that read repo-relative paths run from the repo root whatever the flag:
  # check-sampleci-mcp-confinement.sh opens deploy/sampleci/sampleci-mcp.service and failed rc=1 from backend/ on every head (main too).
  # The signer credits `env -C .. bash scripts/<gate>` for an unpinned gate (autosign-l9.py:1393). Other gates: unchanged.
  case "$g" in scripts/check-sampleci-mcp-confinement.sh) gx="env -C .. $run $g$ga";; esac
  l6nbx=; case "$g" in scripts/check-bin-target-tests.sh|scripts/check-vector-security-suites.sh) [ -n "$L6NB_PRE" ] && case " $ga " in *" --all "*|*" --files "*|*" --base "*|*" --plan "*|*" --self-test "*) ;; *) l6nbx=' ${nbb:-}';; esac;; esac; gx="$gx$l6nbx"   # rev 2: --base <mb> only when the step's overlay is ON (nbb set there); tl: none (comment above)
  # L6 6 Dec (XO MAJOR, #85912): a tests-lane step diffs from the slot clone's origin/main, which only moved when something pushed it
  # (56 of 58 slot clones sat at 47a10ee9, 5 Dec 18:03Z; 14 tl rows since 06:00Z ran on a stale base, 4 of them WHOLE-backend only
  # because of it). Each slot clone's origin IS the host mirror ~/sample_project, which push-refs keeps at main: one local fetch of main
  # right before the step. A failed fetch leaves the ref as it was and says so; the step runs either way.
  # Build-train optimiser 12 Dec (Captain: narrow tests): the narrow bin-target and vector gates diff from origin/main too, so they get the same fresh main.
  l6mf=; case "$g" in scripts/check-tests-lane.sh|scripts/check-tests-lane.sh+*|scripts/check-bin-target-tests.sh|scripts/check-bin-target-tests.sh+*|scripts/check-vector-security-suites.sh|scripts/check-vector-security-suites.sh+*) l6mf="git -c gc.auto=0 fetch -q origin +refs/heads/main:refs/remotes/origin/main 2>/dev/null && echo MAIN-FRESH origin/main=\$(git rev-parse --short=10 origin/main) || echo MAIN-FRESH-FAILED origin/main=\$(git rev-parse --short=10 origin/main 2>/dev/null); ";; esac
  # L6 5 Dec (XO, DoD-C1 item 1 (c); L9 credit needs the command): "GATE-CMD T:<label> <gate> <args>" goes into the row log
  # just before the gate runs, outside its output file.
  # Observer 15:57: GATE-CMD is printed ONLY on a new-style self-test row: the flag (set by whichever launcher answers the
  # signer's "gate=<script>+--self-test" need) AND a token whose args are EXACTLY --self-test. That step gets its own label
  # T:<name>+self-test (L9 gst v2), so it and the plain T:<name> row can stand at one head ("+" is in no gate path). Every
  # other step, flag or not (plain gates, a legacy +--self-test under its plain label, other args), is byte-identical.
  lb=$(basename $g .sh); l6gc=
  if [ "${L6_GATEROW_CMDLINE:-0}" = 1 ] && [ "$ga" = " --self-test" ]; then lb="$lb+self-test"; l6gc="echo GATE-CMD T:$lb $g$ga; "; fi
  # L6 13 Dec (XO install-first, signer .49 STV): the other self-test spellings (exactly one arg: --selftest, self-test, selftest)
  # are labelled T:<name>+self-test with their one GATE-CMD line (the real args), flag or not; the gate command is unchanged.
  case "$ga" in " --selftest"|" self-test"|" selftest") lb="$lb+self-test"; l6gc="echo GATE-CMD T:$lb $g$ga; ";; esac
  # L6 5 Dec 20:2xZ (XO, no root): the pinned FIPS Lakekeeper lives at ~/review_lane/tools/lakekeeper-0.13.8 on each build host. Every
  # gate step exports LAKEKEEPER_BIN to it ONLY when that file is executable there and the caller set none; otherwise nothing changes.
  l6lk="if [ -z \"\${LAKEKEEPER_BIN:-}\" ] && [ -x \$HOME/review_lane/tools/lakekeeper-0.13.8 ]; then export LAKEKEEPER_BIN=\$HOME/review_lane/tools/lakekeeper-0.13.8; echo L6-LAKEKEEPER-BIN \$LAKEKEEPER_BIN; fi; "
  # L6 6 Dec 07:5xZ (XO GO, -54 host owner; #85835/#85836): ONE gate only, scripts/test-monitoring-vector-targets.sh, gets the pinned
  # promtool/amtool already on each build host (~/review_lane/tools/monitoring-bin, prometheus 2.53.2 / alertmanager 0.27.0, the versions
  # deploy/sampleci/monitoring pins) first on PATH, ONLY when both files hash to -54's verified sha256; otherwise the step prints COULD NOT LOOK
  # and exits 3 (NO DATA) without running the gate. Nothing fetched or written on the host. Every other gate: l6mon empty, step text unchanged.
  l6mon=; [ "$g" = scripts/test-monitoring-vector-targets.sh ] && l6mon="M=\$HOME/review_lane/tools/monitoring-bin; if [ \"\$(sha256sum < \$M/promtool 2>/dev/null | cut -c1-64)\" = 0000000000000000000000000000000000000000000000000000000000000000 ] && [ \"\$(sha256sum < \$M/amtool 2>/dev/null | cut -c1-64)\" = 0000000000000000000000000000000000000000000000000000000000000000 ]; then export PATH=\"\$M:\$PATH\"; echo L6-MONITORING-BIN LOADED \$M promtool+amtool sha256 match; else echo L6-MONITORING-BIN NOT LOADED: COULD NOT LOOK, promtool/amtool sha256 mismatch or missing in \$M: NO DATA; exit 3; fi; "
  # Build-train optimiser 27 Dec (observer 10:40:41 AEDT; #90827): ONE gate only, scripts/test-secrets-gate.sh, finds the pinned gitleaks 8.30.1
  # in /home/builduser/bin first, through PATH= in its own command. The number is the PROGRAM's sha256, taken by unpacking the release archive
  # gitleaks_8.30.1_linux_x64.tar.gz after its own sha256 4cfbd04267c0c8fb...2470eb (#90827's recipe, train-host-user-data.yaml) was checked.
  # Path, version and sha256 are printed before the test. Any other bytes, or no file: the step is RED (rc 1) and the gate does not run; it
  # never falls back to /usr/bin/gitleaks. The program is asked for its version only after its bytes matched. Every other gate: text unchanged.
  l6gl=; [ "$g" = scripts/test-secrets-gate.sh ] && { l6gl="glb=/home/builduser/bin/gitleaks; gls=\$(sha256sum < \$glb 2>/dev/null | cut -c1-64); if [ \"\$gls\" = 0000000000000000000000000000000000000000000000000000000000000000 ] && glv=\$(timeout 10 \$glb version 2>&1) && [ \"\$glv\" = 8.30.1 ]; then echo L6-GITLEAKS-BIN path=\$glb version=\$glv sha256=\$gls match; else echo \"L6-GITLEAKS-BIN RED path=\$glb version=\${glv:-not asked} sha256=\${gls:-no file}: not the pinned 8.30.1, the gate did not run\"; exit 1; fi; "
    gx="PATH=/home/builduser/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin $gx"; }
  l6nb=; l6nbr=; case "$g" in scripts/check-tests-lane.sh|scripts/check-bin-target-tests.sh|scripts/check-vector-security-suites.sh) [ "$ga" = " --self-test" ] || { l6nb=$L6NB_PRE; l6nbr=$L6NB_POST; };; esac   # build-train optimiser 12 Dec: base-tip closure overlay (above)
  l6tlx=; l6tly=; case "$g" in scripts/check-tests-lane.sh) l6tlx=$l6tlb; l6tly=$l6tlc;; esac   # L6 6 Dec: tl-base prefix, the tests-lane gate only (not its self-test)
  # Build-train optimiser 27 Dec (observer + XO 27 Dec; #90537, #90962, #90043): the TWO deploy-lane-refusal tests only find the real aws 2.31.35 and
  # az 2.90.0 through PATH= in their own command, last, so strace, python3 and all else come from the system. Before the test the whole program
  # folder (every file and link, 33,537 files, about 2 s) is hashed and compared, and no system folder may hold either name; folder (its name has the versions) and
  # sha256 are printed. The signer refuses a row with the word P-A-T-H anywhere but in the command (lane 9), so the check does without it. Anything else: the step is RED (rc 1) and the test does not run. The folder is made by install-cloud-cli.sh, which checks both archives.
  case "$g" in deploy/cloudformation/tests/deploy-lane-refusal-test.sh|deploy/azure/tests/deploy-lane-refusal-test.sh)
    l6mon="ccd=/home/builduser/opt/cloud-cli-aws2.31.35-az2.90.0; ccs=\$(cd \$ccd 2>/dev/null && { find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum; find . -type l -printf '%p -> %l\\n' | LC_ALL=C sort; } | sha256sum | cut -c1-64); ccb=; for ccf in /usr/local/sbin /usr/local/bin /usr/sbin /usr/bin /sbin /bin; do for ccn in aws az; do [ -x \$ccf/\$ccn ] && ccb=\$ccf/\$ccn; done; done; if [ \"\$ccs\" = 0000000000000000000000000000000000000000000000000000000000000000 ] && [ -z \"\$ccb\" ] && [ -x \$ccd/bin/aws ] && [ -x \$ccd/bin/az ]; then echo L6-CLOUD-CLI folder=\$ccd sha256=\$ccs match; else echo \"L6-CLOUD-CLI RED folder=\$ccd sha256=\${ccs:-no folder} system-copy=\${ccb:-none}: not the pinned programs, the test did not run\"; exit 1; fi; "
    gx="PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/home/builduser/opt/cloud-cli-aws2.31.35-az2.90.0/bin $gx";; esac
  l6st=; case "$(basename "$g")" in test-*) l6st="unset CHECK_TESTS_LANE_BATCH RUST_TEST_THREADS LC_DB_PREFIX CARGO_TARGET_DIR; ";; esac   # L6 2 Dec 09:3xZ (XO): +LC_DB_PREFIX CARGO_TARGET_DIR (test-ci-isolated-test-runner failed 10+1 arms on the slot values). L6 2 Dec: a self-test asserts the gate DEFAULTS (test-check-tests-lane wants --batch 25); the slot-wide batch-100 export must not reach it
  # L6 15 Dec (XO + L7, S19.7; same as build-train train/node_d/sched-loop.sh:85-113): the whole-crate --all row of the release
  # pre-cut (crall) and the scheduled runs (crsched, crschedi) runs the KMIP test server for the S19 KMIP suites: a separate
  # T:kmip-start step before, CHECK_TESTS_LANE_KMIP=require in the env of the gated step only (its label and GATE-CMD unchanged,
  # signer GC3), and a T:kmip-stop step after (a row runs every step, so it stops on a red too). Only when the head's
  # check-tests-lane.sh has kmip_interop_env (#86842); the package is fetched at host bring-up (rr/WORKER_B-BRINGUP.md item 9).
  l6km=; case "$TP" in crall|crsched|crschedi) [ "$g" = scripts/check-tests-lane.sh ] && [ "$ga" = " --all" ] \
    && { git -C /home/reviewer/src/sample_project6 cat-file -e "$H:scripts/check-tests-lane.sh" 2>/dev/null || timeout 120 git -C /home/reviewer/src/sample_project6 fetch -q --no-write-fetch-head origin "$H" 2>/dev/null; \
         git -C /home/reviewer/src/sample_project6 cat-file -e "$H:scripts/check-tests-lane.sh" 2>/dev/null || { echo "ERROR L6-KMIP cannot read ${H:0:8}:scripts/check-tests-lane.sh in the sample_project6 clone: no KMIP start/require/stop on this row" >&2; false; }; } \
    && git -C /home/reviewer/src/sample_project6 show "$H:scripts/check-tests-lane.sh" 2>/dev/null | grep -q kmip_interop_env \
    && { l6km="export CHECK_TESTS_LANE_KMIP=require; echo L6-KMIP require; "; A+=("T:kmip-start|( cd .. && timeout 900 bash scripts/kmip-test-server/start.sh start )"); };; esac
  # L6 20 Dec (observer ~18:26 ruling via XO; STAGED, observer reads the diff): GATE-MAIN-COPY. A gate script newer than the head
  # (absent at the row sha, e.g. scripts/check-audit-writes-counted.py on the 39 heads based before #87856) made python3/bash exit 2
  # on every such row. When the gate script is ABSENT at the head (checked here, at launch, in the sample_project6 clone), the step builds
  # a throwaway worktree of the head merged with the host's fresh origin/main (a local merge commit, never pushed), prints one
  # GATE-MAIN-COPY line naming the script, main and the merged tree, and runs MAIN's copy there. The GATEEV snippet still runs from the
  # row's own tree, so it reports src=adhoc (the script is not the head's own): the signer credits it only by a rule keyed on that line.
  # Observer 18:31: a failed or conflicted merge, or a main without the script, is a RED step: one "GATE-MAIN-COPY RED ... FAILED ..."
  # line in the row log AND in the gate output (GATEEV bad), rc forced to 1. Never a skip, never NO DATA. A gate PRESENT at the head runs
  # the head's own copy even when main's is newer: step text byte-identical (l6mcp/l6mcr/l6mcq empty). L6_GATE_MAIN_COPY=0 turns it
  # off; L6NB_CLONE names the clone (tests).
  l6mcp=; l6mcr=; l6mcq=
  if [ "${L6_GATE_MAIN_COPY:-1}" = 1 ]; then l6mcC=${L6NB_CLONE:-/home/reviewer/src/sample_project6}
    git -C "$l6mcC" cat-file -e "$H^{commit}" 2>/dev/null || timeout 120 git -C "$l6mcC" fetch -q --no-write-fetch-head origin "$H" 2>/dev/null
    # Observer 18:36 (3): a COMPILING gate run from the throwaway tree would build into the slot's shared CARGO_TARGET_DIR
    # (remote-target-l6, exported by the row header) from a different source path. Until after 44 FINAL the guard covers only
    # non-compiling gates: main's copy (main sha by ls-remote, fetched into refs/l2sim only) that mentions cargo gets NO guard
    # (step text byte-identical to live). Main unresolvable = no guard (old behaviour). Main without the script = guard = RED.
    l6mcM=$(timeout 60 git -C "$l6mcC" ls-remote origin refs/heads/main 2>/dev/null | cut -f1)
    [ -n "$l6mcM" ] && { git -C "$l6mcC" cat-file -e "$l6mcM^{commit}" 2>/dev/null || timeout 120 git -C "$l6mcC" fetch -q --no-write-fetch-head origin "$l6mcM:refs/l2sim/mc-main" 2>/dev/null; }
    l6mcK=; [ -n "$l6mcM" ] && git -C "$l6mcC" cat-file -e "$l6mcM^{commit}" 2>/dev/null || l6mcK=unknown-main
    [ -z "$l6mcK" ] && git -C "$l6mcC" show "$l6mcM:$g" 2>/dev/null | grep -qE '(^|[^A-Za-z0-9_./-])cargo([^A-Za-z0-9_-]|$)' && l6mcK=compiling
    if [ -z "$l6mcK" ] && git -C "$l6mcC" cat-file -e "$H^{commit}" 2>/dev/null && ! git -C "$l6mcC" cat-file -e "$H:$g" 2>/dev/null; then
      l6mcp="mcO=\$(pwd); mcH=\$(git rev-parse HEAD); git -c gc.auto=0 fetch -q origin +refs/heads/main:refs/remotes/origin/main 2>/dev/null; mcM=\$(git rev-parse -q --verify origin/main^{commit}); mcT=\$HOME/review_lane/mc-wt/${TP}-${H:0:8}-\$\$; mcok=; mcn=; mcred=; rm -rf \"\$mcT\"; mkdir -p \$HOME/review_lane/mc-wt; if [ -n \"\$mcM\" ] && git worktree add -q --detach \"\$mcT\" \"\$mcH\" 2>/dev/null; then if git -C \"\$mcT\" -c user.name=l6-gate-main-copy -c user.email=l6@localhost -c commit.gpgsign=false merge -q --no-ff --no-edit -m l6-gate-main-copy-local-never-pushed \"\$mcM\" >/dev/null 2>&1; then mcok=1; else mcn=\$(git -C \"\$mcT\" diff --name-only --diff-filter=U | wc -l); fi; fi; if [ -n \"\$mcok\" ] && [ -e \"\$mcT/$g\" ]; then echo \"GATE-MAIN-COPY script=$g main=\${mcM:0:8} tree=merge(\${mcH:0:8},\${mcM:0:8}) at=\$(git -C \"\$mcT\" rev-parse --short=8 HEAD): the script is absent at the head; main's copy runs over the head merged with main\"; cd \"\$mcT/backend\"; else mcred=\"GATE-MAIN-COPY RED script=$g main=\${mcM:0:8} head=\${mcH:0:8}: FAILED \${mcok:+main has no $g}\${mcok:-to merge the head with main (conflicts in \${mcn:-?} file(s))}; the gate cannot run, so this step is red (rc 1)\"; echo \"\$mcred\"; fi; "
      l6mcr="cd \"\$mcO\"; [ -n \"\${mcred:-}\" ] && { echo \"\$mcred\" >> \$o; r=1; }; "
      l6mcq="cd \"\$mcO\" 2>/dev/null; [ -n \"\${mcT:-}\" ] && { git worktree remove --force \"\$mcT\" 2>/dev/null || rm -rf \"\$mcT\"; git worktree prune 2>/dev/null; }; "
    fi
  fi
  A+=("T:$lb|( export SAMPLECI_TEST_LANES=10-33 SAMPLECI_TEST_LANE_WAIT=1800; ${l6lk}${l6mon}${l6gl}${l6st}${l6se}${l6km}echo LOAD-START \$(cut -d' ' -f1-3 /proc/loadavg); t0=\$(date +%s); o=\$(mktemp); ${l6rc}${l6gc}${l6mf}${l6nb}${l6tlx}${l6mcp}${pre}$gx > \$o 2>&1; r=\$?; ${l6mcr}${l6nbr}${l6tly} cat \$o; G=$g; $(cat /var/tmp/example-lane/rr/l6-gateev.snip); mkdir -p \$HOME/review_lane/raw/gate-logs; cp \$o \$HOME/review_lane/raw/gate-logs/${TP}-${H:0:8}-\$(basename $g .sh)-\$(date -u +%H%M%S).log 2>/dev/null; echo GATE-LOG-KEPT \$HOME/review_lane/raw/gate-logs/${TP}-${H:0:8}-\$(basename $g .sh); rm -f \$o; echo STEPSECS=\$(( \$(date +%s)-t0 )) LOAD-END \$(cut -d' ' -f1-3 /proc/loadavg); ${l6mcq}exit \$r )")
  [ -n "$l6km" ] && A+=("T:kmip-stop|( cd .. && timeout 300 bash scripts/kmip-test-server/start.sh stop )")
done
. "${L6_FOLD_TX_SH:-/var/tmp/example-lane/rr/fold-translate.sh}" && l6_fold_wrap_q || { echo "ERROR: fold translator (fold-translate.sh) missing or no q(); nothing launched"; exit 2; }   # L6 13 Dec (XO ruling): q translates `cargo test -p sample_project-api --test <stem>` at a fold sha (FOLD-TX), sets L6_KEEP_X for fold markers, refuses = ERROR, no launch; pre-fold: byte-identical
q ${TP}-${H:0:8}-${L6_SLOT} $H "${A[@]}" || exit $?   # L6 13 Dec: a fold refusal (rc 2) skips the WCG report
[ "$l6wcg_mode" != off ] && declare -F l6wcg_report >/dev/null && l6wcg_report   # TEST-SCOPE-B guard: report the launch (switch on only)
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error|^FOLD-TX|^TL-DUP |^TL-BASE |^WCG |^TL-NOTDUE|^NARROW-BASE |^GATEROW-LAUNCH '
)
