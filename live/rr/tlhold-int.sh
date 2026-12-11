# tlhold-int.sh (L6 2 Dec, L9 request under the XO trio-hold rule 10:2xZ): sourced by autocover.sh. tlhold_filter <PR> <gate list> [<head40>]
# prints the gate list to launch. While $RR/TL-HOLD-INT exists, an integration/ExampleOrg-agents PR loses scripts/check-tests-lane.sh
# (logs "TL-HOLD-INT: tests-lane deferred"). Main PRs keep it. A base that cannot be read while the flag exists is deferred too
# (logged; the arm's NOT-RUN line keeps it visible). TLHOLD_BASE=<branch> overrides the gh lookup (fixture).
# L6 7 Dec (option B phase 1, TEST-SCOPE-B section 4; XO): after the TL-HOLD-INT step, wc_filter (below) decides the whole-crate
# gate when the caller passes the head. With the switch file absent it changes nothing.
tlhold_filter() {
  local p=$1 k=$2 b
  # CAPTAIN ORDER 12 Dec 00:5x AEDT (relayed by observer-28; XO piece 1a, L6): no whole-crate tests-lane run FOR A CHANGE on any path.
  # The cover loop never launches the plain scripts/check-tests-lane.sh gate (it is dropped and logged before every branch below:
  # TL-HOLD-INT, DUE, WC-FALLBACK, over-age, WC_TODAY). The pre-cut crall (scripts/check-tests-lane.sh+--all, a hand row) never comes here.
  if [[ " $k " == *" scripts/check-tests-lane.sh "* ]]; then
    echo "${now:-$(date -u +%TZ)} CAPTAIN-NO-WHOLECRATE: tests-lane dropped #$p ${3:0:8} (no whole-crate run per change; Captain 12 Dec)" >> "${LOG:-/dev/stderr}"
    k=" $k "; k=${k// scripts\/check-tests-lane.sh / }; k=${k# }; k=${k% }; [ -n "$k" ] || { echo ""; return; }; fi
  # CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4 (L6): a change past 40 launched jobs gets no cover launch until the XO decides (rr/overbudget.sh).
  . /var/tmp/example-lane/rr/overbudget.sh; local l6ob; if l6ob=$(l6_overbudget "$p" "cover$p"); then echo "${now:-$(date -u +%TZ)} $l6ob (cover gates ${k// /,})" >> "${LOG:-/dev/stderr}"; echo ""; return; fi
  if [ ! -e "${TLHOLD_FLAG:-$RR/TL-HOLD-INT}" ] || [[ " $k " != *" scripts/check-tests-lane.sh "* ]]; then wc_filter "$p" "$k" "${3:-}"; return; fi
  b=${TLHOLD_BASE-$(gh pr view "$p" -R ExampleOrg/sample_project --json baseRefName -q .baseRefName 2>/dev/null)}
  case "$b" in
    main) wc_filter "$p" "$k" "${3:-}"; return;;
    integration/ExampleOrg-agents) echo "${now:-} TL-HOLD-INT: tests-lane deferred #$p (base $b)" >> "${LOG:-/dev/stderr}";;
    *) echo "${now:-} TL-HOLD-INT: tests-lane deferred #$p (base '${b}' unread or other)" >> "${LOG:-/dev/stderr}";;
  esac
  k=" $k "; k=${k// scripts\/check-tests-lane.sh / }; k=${k# }; echo "${k% }"
}

# ---- option B phase 1: the whole-crate run waits until the commit is ready (L6 7 Dec, XO; TEST-SCOPE-B sections 3-4) ----
# Switch: $RR/WHOLECRATE-WHEN-READY (WC_SWITCH overrides). Absent, or a first line other than "record"/"on" = today (no ask).
#   record = today's launches unchanged, plus one ask of wholecrate-due.py per pass for each commit whose cover list has the
#            whole-crate gate (the script writes the record), with a held marker so later passes keep asking until the first DUE.
#   on     = the whole-crate gate is dropped from the cover list until the answer is DUE. After WC_LOOKFAIL_N (3) failed looks in
#            a row, or a marker older than WC_MAX_AGE_S (24 h), it launches as today (WC-FALLBACK). A DUE launch carries the
#            ready-class hint word "wcready" (U_TAG, read by slotdefault.sh) when it is the only gate in that launch.
# Due call: timeout WC_TIMEOUT_S python3 $WC_DUE <PR> <head40> --record (-54: --record writes the record; NOT-DUE answers are
#   reused by the script for 300-900 s, DUE and failed looks never); its last stdout line is
#   "<PR> <head40> DUE|NOT-DUE|NO-LOOK key=<head40:base> class=<text> why=<text>" (-54/L9 interface, 7 Dec). DUE needs exit 0
#   AND the token DUE; NOT-DUE needs exit 1 AND the token NOT-DUE; anything else (exit 2, a timeout's 124, a crash, a mismatch)
#   is a failed look and is never DUE.
# Markers (read only by autocover): launch/.wholecrate-held-<PR>-<h8> = "<first epoch> <failed looks> <key>";
#   launch/.wholecrate-key-<PR>-<h8> = the key of the last whole-crate launch that FOLLOWED A DUE, written by autocover's
#   cover_finish from its "--launched" report (never a placeholder key ending ":?", review HIGH-1): a DUE under a NEW key (base
#   retargeted) launches once more
#   (launch/.wholecrate-force-<PR>-<h8> lets it past gate_launched once); launch/.wholecrate-ready-<PR>-<h8> = this pass's DUE.
# Budget: due calls stop for the pass after WC_BUDGET_S (180) seconds in all (launch/.wholecrate-spent-<pass pid>); a commit not
#   asked keeps its marker (record: gate kept; on: gate held, no failed look counted).
WC_GATE=scripts/check-tests-lane.sh
wc_mode() { local f=${WC_SWITCH:-$RR/WHOLECRATE-WHEN-READY} m; [ -e "$f" ] || { echo off; return; }
  m=$(head -n 1 "$f" 2>/dev/null | tr -d ' \r\t'); case "$m" in record|on) echo "$m";; *) echo off;; esac; }
wc_log() { echo "${now:-$(date -u +%TZ)} $*" >> "${LOG:-/dev/stderr}"; }
wc_drop() { local k=" $1 "; k=${k// scripts\/check-tests-lane.sh / }; k=${k# }; echo "${k% }"; }
# wc_ask <PR> <head40>: sets WC_RC (0 DUE, 1 NOT-DUE, 2 failed look), WC_KEY, WC_CLASS, WC_WHY; adds its seconds to the budget file
wc_ask() { local p=$1 H=$2 o rc t0 v sp; t0=$(date +%s); sp="$RR/launch/.wholecrate-spent-$$"
  o=$(timeout "${WC_TIMEOUT_S:-150}" python3 "${WC_DUE:-$RR/wholecrate-due.py}" "$p" "$H" --record 2>/dev/null </dev/null); rc=$?
  o=$(tail -n 1 <<< "$o")
  echo $(( $(cat "$sp" 2>/dev/null || echo 0) + $(date +%s) - t0 )) > "$sp"
  v=$(awk '{print $3}' <<< "$o"); WC_KEY=$(grep -oE 'key=[^ ]+' <<< "$o" | head -n 1 | cut -c5-)
  WC_CLASS=$(sed -nE 's/.* class=(.*) why=.*/\1/p' <<< "$o"); WC_WHY=$(sed -nE 's/.* why=(.*)$/\1/p' <<< "$o" | cut -c1-200)
  local same=0; [ "$(awk '{print $1" "$2}' <<< "$o")" = "$p $H" ] && same=1
  if [ "$rc" = 0 ] && [ "$v" = DUE ] && [ $same = 1 ]; then WC_RC=0
  elif [ "$rc" = 1 ] && [ "$v" = NOT-DUE ] && [ $same = 1 ]; then WC_RC=1
  else WC_RC=2; WC_WHY="rc=$rc verdict='${v}' ${WC_WHY:-}"; fi; }
# L6 9 Dec 18:5xZ (XO MAJOR, cover-path WCG drop; 48 h: 31 LOOKFAIL drops on 6 PRs, all docs-only, "a writer was needed"): a WC-FALLBACK
# here also writes launch/.wholecrate-force-<PR>-<h8>, so the gaterow guard downstream honours this decision once (EXEMPT-FORCE,
# queue-X-gaterow.sh, which consumes it) instead of asking again and dropping the step on its own first LOOKFAIL (#86119: 71 min NOT-RUN).
wc_filter() {
  local p=$1 k=$2 H=$3 m h8 hm first fails okey now_s sp
  m=$(wc_mode); if [ "$m" = off ] || [ -z "$H" ] || [ "${WC_TODAY:-0}" = 1 ]; then echo "$k"; return; fi   # WC_TODAY=1: autocover's expiry fallback
  h8=${H:0:8}; hm="$RR/launch/.wholecrate-held-$p-$h8"
  if [[ " $k " != *" $WC_GATE "* ]]; then [ -e "$hm" ] && { rm -f "$hm"; wc_log "WC-CLEAR mode=$m #$p $h8: the whole-crate gate is no longer listed"; }; echo "$k"; return; fi
  now_s=$(date +%s); read -r first fails okey 2>/dev/null < "$hm" || { first=$now_s; fails=0; okey=-; }
  [[ "$first" =~ ^[0-9]+$ ]] || first=$now_s; [[ "$fails" =~ ^[0-9]+$ ]] || fails=0
  sp="$RR/launch/.wholecrate-spent-$$"
  if [ "$(cat "$sp" 2>/dev/null || echo 0)" -ge "${WC_BUDGET_S:-180}" ]; then
    echo "$first $fails ${okey:--}" > "$hm"; wc_log "WC-DEFER mode=$m #$p $h8: due-call budget spent this pass (asked next pass)"
    if [ "$m" = record ]; then echo "$k"; else wc_drop "$k"; fi; return; fi
  wc_ask "$p" "$H"
  case $WC_RC in 0|1) fails=0;; *) fails=$((fails + 1));; esac
  local tag; case $WC_RC in 0) tag=WC-DUE;; 1) tag=WC-NOTDUE;; *) tag=WC-LOOKFAIL;; esac
  wc_log "$tag mode=$m #$p $h8 n=$fails key=${WC_KEY:--} class=${WC_CLASS:--} why=${WC_WHY:--}"
  if [ "$m" = record ]; then   # today's launches; keep asking until the first DUE so the record has its "when"
    if [ "$WC_RC" = 0 ]; then rm -f "$hm"; else echo "$first $fails ${WC_KEY:-$okey}" > "$hm"; fi
    echo "$k"; return; fi
  if [ "$WC_RC" = 0 ]; then   # on, DUE: launch it; a new key after an earlier DUE launch (base retargeted) is let past once
    rm -f "$hm"; local kf="$RR/launch/.wholecrate-key-$p-$h8"
    if [ -e "$kf" ] && [ -n "${WC_KEY:-}" ] && [[ "$(cat "$kf")" != *:\? ]] && [ "$(cat "$kf")" != "$WC_KEY" ]; then : > "$RR/launch/.wholecrate-force-$p-$h8"; wc_log "WC-RETARGET #$p $h8 key $(cat "$kf") -> $WC_KEY: one more launch"; fi
    printf '%s\n' "${WC_KEY:-}" > "$RR/launch/.wholecrate-ready-$p-$h8"; echo "$k"; return; fi   # L6 7 Dec (XO + observer 19:32): the file holds this DUE's key (autocover carries it to the guard)
  if [ "$WC_RC" = 2 ] && [ "$fails" -ge "${WC_LOOKFAIL_N:-3}" ]; then
    rm -f "$hm"; : > "$RR/launch/.wholecrate-force-$p-$h8"; wc_log "WC-FALLBACK #$p $h8 n=$fails failed looks: launches as today (force file for the guard)"; echo "$k"; return; fi
  if [ $((now_s - first)) -ge "${WC_MAX_AGE_S:-86400}" ]; then
    rm -f "$hm"; : > "$RR/launch/.wholecrate-force-$p-$h8"; wc_log "WC-FALLBACK #$p $h8 held $((now_s - first))s: launches as today (force file for the guard)"; echo "$k"; return; fi
  echo "$first $fails ${WC_KEY:-$okey}" > "$hm"; wc_log "WC-HELD #$p $h8 (whole-crate gate waits for DUE)"; wc_drop "$k"
}
