#!/bin/bash
if [ "${NOSTROMO_BUILD_TRAIN_LIVE_OPT_IN:-}" != "1" ]; then
  printf "%s\n" 'This command is part of the historical build system. Use sandbox/WALKTHROUGH.md for the offline example.' >&2
  return 78 2>/dev/null || exit 78
fi

# slotpick.sh (L9, S8.9 lever 5, XO GO 1 Dec): print the slot letter with the SHORTEST queue right now, for
#   L6_SLOT=$(bash slotpick.sh [letters...]) bash queue-X-<kind>.sh $H
# instead of a slot letter fixed in the command file. Read-only: it reads each slot's lock file on its build host
# (HOLDER + WAITING lines, the build-vm-queue.sh format) and takes no lock; the row then queues through L6's own
# slot<x>-q.sh / q() exactly as before, so the lane (/tmp/test-lanes) and build-lock conventions are unchanged.
# Letters: default every slot (letters, digits, 2-char ids). Vec rows and milvus rows are no longer pinned (XO 1 Dec
# ~12:40Z: each vec leg has its own test lane, each milvus run its own server on an ephemeral port), nor chat/Flutter
# rows (L6 ~12:50Z: both hosts have Flutter 3.44.2 + node v24.22.3; queue-X-fe/chatfull fail loudly, exit 7, without
# them). Pass letters per call only to pin a kind. A pick made in the last 90 s counts as one more waiter on that slot until its WAITING
# line shows up, so a burst of launches spreads out instead of piling on one slot.
# Score in minutes = (holder + waiting + recent picks) x SLOTPICK_JOB_MIN (default 15, L6/XO 1 Dec; was 6; the XO's measured median job is
# 4.2 min) + SLOTPICK_COLD_MIN (default 30, L6: a cold api build is 25-40 min) when the slot's cargo target is cold
# (< 1000 files in remote-target-l6/debug/deps). SLOTPICK_COLD_MIN=0 for rows that build nothing (chat, lint).
# worker_b uses SLOTPICK_COLD_MIN_WORKER_B (default 0, XO 1 Dec ~13:0xZ: fill its empty cold slots now; 1.7 TB free),
# so an empty cold worker_b slot beats any slot that already holds a job. worker_a keeps SLOTPICK_COLD_MIN.
# If no candidate host can be read it prints NOTHING and exits 3 (L9 2 Dec, XO: never a fixed-letter fallback).
# A letter that is not a known slot (see host_of) is dropped with a warning; if none is left it prints NOTHING, so the
# queue-X script's own ${L6_SLOT:-<x>} default (the old pinned slot) applies. stdin is never read (a waiter's
# `while read` loop over its command file must keep its remaining lines).
set -uo pipefail
exec </dev/null
_spt_t0=$EPOCHREALTIME   # SLOTPICK-TIMING (below): the call's start; read only when the flag is on
# L6 23 Dec 10:4xZ (XO GO "install first, observer reviews after"; optimiser's cut under the Captain's order to drive cuts):
# A214, REFUSING LIVE (the Captain's "go" 10:42Z, relayed by the optimiser and the XO; supersedes the log-only install).
# PUSH-FIRST GUARD, the 13 Dec rule (rr/CHANGES): a hand or lane row runs only at an open PR's CURRENT head. OPT-IN BY CALLER: it
# judges a call only when SLOTPICK_SHA (40 hex) is set, which the L6 launcher template's lr()/pick() and slotdefault.sh (for
# queue-X-l1-rows-run.sh only) do; every other caller (auto-one, autocover, gated, cut, union, package, tip checks) is untouched.
# It never refuses: a sha on origin/main or origin/integration/ExampleOrg-agents (tip checks, packages, bisects); a CRIT-flagged row (SLOTPICK_CRIT=1, or its #PR in
# crit-prs.txt); a train, cut or package row (first hint word cr*, gatedcr*, gated*, cover*, autocover*, l6one*, pkg*, *pkd*,
# tipcheck*, CUT*); a hint carrying
# PREPUSH-OK:a|b|c <reason> (the rule's three exceptions, logged EXCEPTION), or RED-OF:#<PR> on a commit that is an ancestor of
# that PR's current head (the failing-test commit; logged EXCEPTION RED-OF; a non-ancestor is refused; tree copies are not exempt). FAIL OPEN: rr/pr-heads.tsv (SLOTPICK_PRHEADS)
# unreadable or its "# written <epoch>" header older than 600 s, or any gh error, places the row (logged FAIL-OPEN). A miss is
# re-checked once through gh (an open PR whose head is the sha; compare main...sha identical/behind = on main), cached 10 min in
# rr/pushfirst-cache.tsv. A refusal prints REFUSED-PUSHFIRST, exits 5 and writes one line to rr/pushfirst-refusals.log (the
# reason the lane reads). Undo: touch rr/PUSHFIRST-OFF (SLOTPICK_PUSHFIRST_DIR overrides where the switch, list, cache and
# log live: tests only). SLOTPICK_PUSHFIRST_ONLY=1 (tests only) answers PUSHFIRST-PASS <why> after the guard and exits 0.
case "$0" in */*) _v3d0=${0%/*};; *) _v3d0=.;; esac; _pf_d=${SLOTPICK_PUSHFIRST_DIR:-$_v3d0}; _pf_sha=${SLOTPICK_SHA:-}
if [ ! -e "$_pf_d/PUSHFIRST-OFF" ] && [[ "$_pf_sha" =~ ^[0-9a-f]{40}$ ]]; then
  _pf_h=${SLOTPICK_TAGHINT:-}; _pf_h=${_pf_h//[$'\t\n']/ }; _pf_log=$_pf_d/pushfirst-refusals.log; _pf_why=
  _pf_l() { [ "$1" != REFUSE ] && tail -n 400 "$_pf_log" 2>/dev/null | grep -qF -- " $1 ${_pf_sha:0:8} hint=$_pf_h${2:+ : $2}" && return 0   # a waiting row re-asks every ~35 s: log a pass once per 400 lines
    echo "$(date -u +%FT%TZ) $1 ${_pf_sha:0:8} hint=$_pf_h${2:+ : $2}" >> "$_pf_log" 2>/dev/null; }
  _pf_ref() { local ln; ln=$(grep -oE '^l[0-9]+' <<< "$_pf_st"); _pf_l REFUSE "tag=$_pf_st lane=${ln:-?} sha=$_pf_sha : $1"
    echo "PUSHFIRST-REFUSED ${_pf_sha:0:8} $_pf_st: $1" >&2; echo REFUSED-PUSHFIRST; exit 5; }
  _pf_pr=; [[ "$_pf_h" =~ \#([0-9]+) ]] && _pf_pr=${BASH_REMATCH[1]}
  _pf_st=${_pf_h%% *}; [[ "$_pf_st" == queue-X-*.sh ]] && { _pf_st=${_pf_h#* }; _pf_st=${_pf_st%% *}; }   # slotdefault's hint: "<script> <tag> <sha> ..."
  if [ "${SLOTPICK_CRIT:-0}" = 1 ]; then _pf_why=crit
  elif [ -n "$_pf_pr" ] && awk -v p="$_pf_pr" '$1 == p {f = 1} END {exit !f}' "${SLOTPICK_CRITLIST:-$_v3d0/crit-prs.txt}" 2>/dev/null; then _pf_why=crit-list
  elif [[ "$_pf_st" =~ ^(cr|gatedcr|gated|cover|autocover|l6one|pkg|tipcheck|CUT) ]] || [[ "$_pf_st" == *pkd* ]]; then _pf_why=train
  elif [[ "$_pf_h" =~ RED-OF:\#([0-9]+) ]]; then _pf_rp=${BASH_REMATCH[1]}; _pf_gh=$(command -v gh 2>/dev/null || echo /usr/bin/gh)
    # observer refinement via XO (23 Dec): RED-OF:#<PR> places a failing-test commit only when it is an ancestor of (or equal
    # to) that PR's CURRENT head: compare <sha>...<head> status ahead or identical. A gh error fails open as elsewhere.
    # XO ruling 23 Dec: RED-OF is checked FIRST, so a hint with both RED-OF:#<PR> and PREPUSH-OK:c is placed only if the ancestry holds
    _pf_f=${SLOTPICK_PRHEADS:-$_pf_d/pr-heads.tsv}; _pf_w=$(head -n 1 "$_pf_f" 2>/dev/null | awk '$1 == "#" && $2 == "written" && $3 ~ /^[0-9]+$/ {print $3}'); _pf_rh=
    [ -n "$_pf_w" ] && [ $(( $(date +%s) - _pf_w )) -le 600 ] && _pf_rh=$(awk -F'\t' -v p="$_pf_rp" '$1 == p {print $2; exit}' "$_pf_f" 2>/dev/null); _pf_r3=0
    [ -n "$_pf_rh" ] || { _pf_rh=$(timeout 20 "$_pf_gh" pr view "$_pf_rp" -R ExampleOrg/sample_project --json state,headRefOid -q 'select(.state == "OPEN") | .headRefOid' 2>/dev/null); _pf_r3=$?; }
    if [ $_pf_r3 != 0 ]; then _pf_why=fail-open-gh; _pf_l FAIL-OPEN "RED-OF #$_pf_rp: gh error reading the PR head"
    elif ! [[ "$_pf_rh" =~ ^[0-9a-f]{40}$ ]]; then _pf_ref "RED-OF #$_pf_rp: not an open PR; not an open PR head: push it, or tag PREPUSH-OK:<a|b|c> <reason>, or tag RED-OF:#<PR> for the failing-test commit"
    else _pf_s=$(timeout 20 "$_pf_gh" api "repos/ExampleOrg/sample_project/compare/$_pf_sha...$_pf_rh" -q .status 2>&1); _pf_r4=$?
      if [ $_pf_r4 = 0 ] && { [ "$_pf_s" = ahead ] || [ "$_pf_s" = identical ]; }; then _pf_why=red-of; _pf_l EXCEPTION "RED-OF #$_pf_rp ancestor of ${_pf_rh:0:8} ($_pf_s)"
      elif [ $_pf_r4 = 0 ] || [[ "$_pf_s" =~ \(HTTP\ (404|422)\) ]]; then _pf_ref "RED-OF #$_pf_rp: not an ancestor of its head ${_pf_rh:0:8}; not an open PR head: push it, or tag PREPUSH-OK:<a|b|c> <reason>, or tag RED-OF:#<PR> for the failing-test commit"
      else _pf_why=fail-open-gh; _pf_l FAIL-OPEN "RED-OF #$_pf_rp: gh error on compare"; fi; fi
  elif [[ "$_pf_h" =~ PREPUSH-OK:([abc])([^[:alnum:]]|$) ]]; then _pf_why=exception-${BASH_REMATCH[1]}; _pf_l EXCEPTION "PREPUSH-OK:${BASH_REMATCH[1]}"
  else _pf_f=${SLOTPICK_PRHEADS:-$_pf_d/pr-heads.tsv}; _pf_w=$(head -n 1 "$_pf_f" 2>/dev/null | awk '$1 == "#" && $2 == "written" && $3 ~ /^[0-9]+$/ {print $3}')
    if [ -z "$_pf_w" ] || [ $(( $(date +%s) - _pf_w )) -gt 600 ]; then _pf_why=fail-open-list; _pf_l FAIL-OPEN "pr-heads.tsv unreadable or older than 600 s"
    elif awk -F'\t' -v h="$_pf_sha" '$2 == h {f = 1} END {exit !f}' "$_pf_f" 2>/dev/null; then _pf_why=pr-head
    else _pf_c=$_pf_d/pushfirst-cache.tsv; _pf_now=$(date +%s)
      _pf_v=$(awk -F'\t' -v h="$_pf_sha" -v t0="$(( _pf_now - 600 ))" '$1 == h && $2 >= t0 {v = $3} END {print v}' "$_pf_c" 2>/dev/null)
      if [ -z "$_pf_v" ]; then _pf_gh=$(command -v gh 2>/dev/null || echo /usr/bin/gh)
        _pf_o=$(timeout 20 "$_pf_gh" api "repos/ExampleOrg/sample_project/commits/$_pf_sha/pulls" -q ".[] | select(.state == \"open\" and .head.sha == \"$_pf_sha\") | .number" 2>&1); _pf_r1=$?
        if [ $_pf_r1 = 0 ] && [ -n "$_pf_o" ]; then _pf_v=pr-head-gh
        elif [ $_pf_r1 != 0 ] && [[ "$_pf_o" =~ \(HTTP\ (404|422)\) ]]; then _pf_v=refuse   # GitHub does not have the commit: never pushed
        elif [ $_pf_r1 != 0 ]; then _pf_v=fail-open-gh
        else _pf_s=$(timeout 20 "$_pf_gh" api "repos/ExampleOrg/sample_project/compare/main...$_pf_sha" -q .status 2>/dev/null)
          case "$_pf_s" in identical|behind) _pf_v=onmain;;
            ahead|diverged) _pf_s=$(timeout 20 "$_pf_gh" api "repos/ExampleOrg/sample_project/compare/integration/ExampleOrg-agents...$_pf_sha" -q .status 2>/dev/null)
              case "$_pf_s" in identical|behind) _pf_v=onmain;; ahead|diverged) _pf_v=refuse;; *) _pf_v=fail-open-gh;; esac;;
            *) _pf_v=fail-open-gh;; esac; fi
        [ "$_pf_v" != fail-open-gh ] && printf '%s\t%s\t%s\n' "$_pf_sha" "$_pf_now" "$_pf_v" >> "$_pf_c" 2>/dev/null; fi
      case "$_pf_v" in onmain) _pf_why=onmain; _pf_l ONMAIN;; pr-head-gh) _pf_why=pr-head-gh;; fail-open-gh) _pf_why=fail-open-gh; _pf_l FAIL-OPEN "gh error";;
        *) _pf_ref "not an open PR head: push it, or tag PREPUSH-OK:<a|b|c> <reason>, or tag RED-OF:#<PR> for the failing-test commit";; esac; fi; fi
  [ "${SLOTPICK_PUSHFIRST_ONLY:-}" = 1 ] && { echo "PUSHFIRST-PASS $_pf_why"; exit 0; }
fi
[ "${SLOTPICK_PUSHFIRST_ONLY:-}" = 1 ] && { echo "PUSHFIRST-PASS not-judged"; exit 0; }
# v3 hand-over (operator's order, 6 Dec 2026; ExampleOrg/build-train train/sched/README.md; lane 6 review H1, M1, M2, L1, L2, L5 applied).
# With NEITHER flag file beside this script, the three lines below do two file tests and nothing else.
# rr/SCHED-V3-ON (its first word = the sha256 of the installed engine, written by train/sched/install-engine.sh --switch-on):
# the decision engine ~/train-v3/sched/pick.py answers this call. The path is fixed and the engine's test switches are
# cleared from the environment (unless rr/SCHED-V3-TESTMODE exists, which only test fixtures create). It is RUN, not exec'd,
# under a hard timeout (300 s: this picker's own worst case is 2 hosts x 2 reads x 40 s + the 90 s lock wait = 250 s), and it
# writes nothing if this bash has gone by the time it has decided. Accepted answers: exit 0 with nothing or one of the slots
# this call offered; exit 3 with nothing or PAUSED; exit 4 with nothing, or HOLD / HOLD-FASTPOLL when the caller asked for
# them. ANYTHING else (a flag that does not name the installed engine; 111 = the engine's own fault, or a host over a
# revert-over bar, which the engine never acts on in this mode; 124/137 = timeout; a crash; an answer outside the contract):
# the flag is set aside in one rename (SCHED-V3-ON.tripped-<UTC>), one line goes to rr/sched-v3-fallback.log and one
# "# <epoch> SCHED-V3-TRIP" line to the ledger, and THIS call is answered by the bash below (which then applies its own
# revert rules as always).
# rr/SCHED-V3-SHADOW (and no SCHED-V3-ON): for 1 call in N (the file's first line, else 5; 0 = none) the engine is asked,
# AFTER this call is decided, recorded and its lock released, what it would have answered, on the host readings this call
# itself made (it makes no ssh of its own; decide only, background, 20 s limit); it appends one line to
# ~/train-v3/sched-shadow.jsonl and can change neither the output nor the exit code.
case "$0" in */*) _v3d=${0%/*};; *) _v3d=.;; esac; _v3sh=
# Build-train session 10 Dec (XO + observer, MEASUREMENT ONLY; hypothesis: with rr/ORDERED-K 1 starts follow the head's
# polling, not free slots). SLOTPICK-TIMING: OFF unless rr/SLOTPICK-TIMING exists beside this script or SLOTPICK_TIMING=1
# (SLOTPICK_TIMING=0 forces it off; the SLOTPICK_V3_LIST=1 self-call never logs). Off, it costs one file test and a few
# assignments, and no answer, exit code, stderr byte or file differs. On, every call appends ONE line to rr/slotpick-timing.log
# (SLOTPICK_TIMING_LOG overrides) from an EXIT trap, so every exit path writes it: space-separated key=value fields (start/end
# epoch ms, total ms, host-read ms, the wait at each flock, the answers-log word and a finer outcome, the caller's class, rank
# and head state, ord_tlfull, ord_r1, the hint percent-encoded). The trap first lets the v3 shadow run (it chains to it: this
# is still the only EXIT trap), then releases the ledger lock (fd 9), THEN builds and appends the line in one printf with >>
# (under 4 KB: one O_APPEND write). It writes nothing to stdout or stderr and never changes the exit code. Undo: rm the flag.
_spt=; _spt_o=; _sptw=; _spt_r0=; _spt_r1=; _sptl_load=; _sptl_tl=; _sptl_main=; _spt_acq=; _sptlrc=
_sptf() { local _a=$EPOCHREALTIME _r; flock "${@:2}"; _r=$?; [ -n "$_spt" ] && { printf -v "_sptl_$1" '%s %s' "$_a" "$EPOCHREALTIME"; _sptlrc=$_r; [ $_r = 0 ] && _spt_acq=$EPOCHREALTIME; }; return $_r; }
if [ "${SLOTPICK_V3_LIST:-}" != 1 ] && [ "${SLOTPICK_TIMING:-}" != 0 ] && { [ "${SLOTPICK_TIMING:-}" = 1 ] || [ -e "$_v3d/SLOTPICK-TIMING" ]; }; then
  _spt=1; _sptlog=${SLOTPICK_TIMING_LOG:-$_v3d/slotpick-timing.log}; declare -A TLC L5   # declared again (unchanged) below; the trap may run before that line
  _spt_us() { local v=${1//[.,]/}; [[ "$v" =~ ^[0-9]+$ ]] && printf -v "$2" '%s' "$(( 10#$v ))" || printf -v "$2" '%s' 0; }   # EPOCHREALTIME -> microseconds
  _spt_ms2() { local a b; [ -n "$1" ] && [ -n "$2" ] || { printf -v "$3" '%s' -; return; }; _spt_us "$1" a; _spt_us "$2" b; printf -v "$3" '%s' "$(( (b - a) / 1000 ))"; }
  _spt_enc() { local v=${1:0:300}; v=${v//%/%25}; v=${v// /%20}; v=${v//$'\t'/%09}; v=${v//$'\n'/%0A}; v=${v//$'\r'/%0D}; printf -v "$2" '%s' "${v:--}"; }
  _spt_ret() { return "$1"; }
  _spt_exit() { local rc=$? e1=$EPOCHREALTIME a b ms rd lwl lwt lwm lkh why hd r1 tf p1 p2 hk wid hid hn rk ln lo to
    [ "$BASHPID" = "$$" ] || return 0
    [ -n "${_v3sh:-}" ] && { _spt_ret "$rc"; _v3_shadow "$@"; }   # the sampled v3 shadow call, exactly as its own trap did (it needs $? = rc)
    exec 9>&-   # the ledger lock is released here (the process is exiting anyway): nothing below runs under it
    _spt_us "$_spt_t0" a; _spt_us "$e1" b; ms=$(( (b - a) / 1000 ))
    _spt_ms2 "$_spt_r0" "$_spt_r1" rd
    _spt_ms2 "${_sptl_load% *}" "${_sptl_load#* }" lwl; _spt_ms2 "${_sptl_tl% *}" "${_sptl_tl#* }" lwt; _spt_ms2 "${_sptl_main% *}" "${_sptl_main#* }" lwm
    _spt_ms2 "$_spt_acq" "$e1" lkh
    case "$_spt_o" in '') why=NOANS; [ -n "${_v3ok:-}" ] && { why=V3; _spt_o="V3:${_v3a:--}"; };; HOLD:) why=${_sptw:-HOLD};; WAIT:) why=WAIT;; WAIT-UNLOCKED:) why=WAIT-UNLOCKED;;
      PAUSED) why=PAUSED;; NONE) why=NONE;; WARN:) why=WARN;; *) why=PICK;; esac
    hd=-; r1=-; tf=-; rk=-
    if [ -n "${ORD:-}" ]; then
      [ -n "${TLCAP:-}" ] && { ord_tlfull && tf=1 || tf=0; }
      if [ -n "${OUPT:-}" ]; then rk=${ORANK:-}; ord_is_head && hd=1 || hd=0
        if [ "$hd" = 0 ] && [ -n "${ORDR1:-}" ] && [ "$tf" = 1 ]; then
          case $why in WAIT) r1=0;; PICK|WARN) r1=1;; *) ord_r1 && r1=1 || r1=0;; esac; fi   # WAIT/PICK: the gate's own answer; else read now, unlocked
      elif [ -n "${_hrk:-}" ]; then rk=$_hrk; fi; fi
    p1=-; p2=-; [ -n "${PACE:-}" ] && { p1=0; p2=0; [[ "$PACE" == *" worker_a("* ]] && p1=1; [[ "$PACE" == *" worker_b("* ]] && p2=1; }
    lo=${OVER:-}; lo=${lo# }; lo=${lo// /,}; to=${TLOVER:-}; to=${to# }; to=${to// /,}; to=${to//\//:}   # hosts over LOAD-HOLD / TL-CAP ("worker_a(4:3)")
    hk=${SLOTPICK_TAGHINT:-}; _spt_enc "$hk" hn; _spt_enc "${OID:-}" wid; _spt_enc "${OHEAD:-}" hid
    printf -v ln 'v=1 t0=%s t1=%s ms=%s rc=%s out=%s why=%s fast=%s pid=%s rd=%s lkw_load=%s lkw_tl=%s lkw_main=%s lkrc=%s lkheld=%s ord=%s k=%s r1on=%s cls=%s mec=%s rank=%s head=%s hcls=%s hwait=%s tlfull=%s r1=%s tlcap=%s tlc1=%s tlc2=%s load1=%s load2=%s pace1=%s pace2=%s ldover=%s tlover=%s opid=%s wid=%s headid=%s hint=%s src=%s' \
      "$(( a / 1000 ))" "$(( b / 1000 ))" "$ms" "$rc" "${_spt_o:--}" "$why" "${OFAST:-0}" "$$" "$rd" "$lwl" "$lwt" "$lwm" "${_sptlrc:--}" "$lkh" \
      "${ORD:-0}" "${ORDK:--}" "${ORDR1:-0}" "${OCLS:--}" "${OMEC:--}" "${rk:--}" "$hd" "${OHEADC:--}" "${OHEADW:--}" "$tf" "$r1" "${TLCAP:--}" "${TLC[worker_a]:--}" "${TLC[worker_b]:--}" \
      "${L5[worker_a]:--}" "${L5[worker_b]:--}" "$p1" "$p2" "${lo:--}" "${to:--}" "${OPID:--}" "$wid" "$hid" "$hn" "${_spsr_worker_a:--}/${_spsr_worker_b:--}"
    { printf '%s\n' "${ln:0:3900}" >> "$_sptlog"; } 2>/dev/null
    return 0; }
  trap '_spt_exit "$@"' EXIT
fi
if [ "${SLOTPICK_V3_LIST:-}" = 1 ]; then :   # the list-only run (below): no engine, no shadow
elif [ -e "$_v3d/SCHED-V3-ON" ]; then
  _v3e=/home/reviewer/train-v3/sched/pick.py; _v3t=300; _v3want=
  if [ -e "$_v3d/SCHED-V3-TESTMODE" ]; then _v3e=${SCHED_V3_ENGINE:-$_v3e}; _v3t=${SCHED_V3_TIMEOUT_S:-300}
  else unset SCHED_V3_TEST_NOW SCHED_V3_FAULT SCHED_V3_FAULT_AT SCHED_V3_FAULT_SLEEP SCHED_V3_DEADLINE_S SCHED_V3_DRY SCHED_V3_DECISION_LOG SCHED_V3_SHADOW_LOG; fi
  read -r _v3want _ < "$_v3d/SCHED-V3-ON" 2>/dev/null; _v3have=$(sha256sum "$_v3e" 2>/dev/null); _v3have=${_v3have%% *}; _v3ok=
  if [ ${#_v3have} = 64 ] && [ "${_v3want:-}" = "$_v3have" ]; then
    _v3a=$( { _v3w=$(SCHED_V3_HANDOVER=1 SCHED_V3_BASH_PID=$$ SCHED_V3_DIR="$_v3d" SCHED_V3_PPID=$PPID timeout -k 5 "$_v3t" python3 -I -S "$_v3e" "$@" 3>&1 1>&4 4>&-); printf '\n%s\n%s.' $? "${_v3w:0:200}"; } 4>&1 )
    _v3w=${_v3a##*$'\n'}; _v3w=${_v3w%.}; _v3a=${_v3a%$'\n'*}; _v3r=${_v3a##*$'\n'}; _v3a=${_v3a%$'\n'*}; _v3a=${_v3a%$'\n'}   # the engine's reason (its fd 3), exit code, stdout
    case "$_v3r:$_v3a" in 0:|3:|3:PAUSED|4:) _v3ok=1;; 4:HOLD) [ "${SLOTPICK_HOLD_OK:-0}" = 1 ] && _v3ok=1;;
      4:HOLD-FASTPOLL) [ "${SLOTPICK_HOLD_OK:-0}" = 1 ] && [ "${SLOTPICK_FASTPOLL_OK:-0}" = 1 ] && _v3ok=1;;
      # a slot is accepted only when THIS picker could have given it to THIS call: it must be in the picker's own candidate
      # list for these arguments and this environment (the letters given or the default list; SLOTPICK_HEAVY with the
      # caller's SLOTPICK_HEAVY_SLOTS and SLOTPICK_HEAVY_OK; the avoid files; rr/SLOT-EXCLUSIVE), which the picker prints when
      # run again with SLOTPICK_V3_LIST=1 (it stops before any host is read or anything is written). No slot list is kept
      # here. 6 Dec: the first version accepted only a letter among the arguments, and every launcher calls with none.
      # (The list is read whole into a variable and matched there. A pipe into `grep -q` is wrong here: grep leaves at its
      # first match, the list's writer can then die of SIGPIPE, and under this script's `pipefail` the check fails for a
      # slot that IS in the list: about 1 time in 10 for an early slot, the observer's measurement, 7 Dec.)
      0:[a-z0-9]|0:[a-z0-9][a-z0-9]) _v3L=$(SLOTPICK_V3_LIST=1 bash "$0" "$@" 2>/dev/null </dev/null) || _v3L=
        case $'\n'"$_v3L"$'\n' in *$'\n'"$_v3a"$'\n'*) _v3ok=1;; esac;; esac
    [ -n "$_v3ok" ] && { [ -n "$_v3a" ] && printf '%s\n' "$_v3a"; exit "$_v3r"; }
    case "$_v3r" in 0|3|4) _v3w="its answer '${_v3a:0:40}' is not one this picker gives to this call";; esac
  else _v3r=112; _v3w="rr/SCHED-V3-ON names engine '${_v3want:0:12}' but the installed engine is '${_v3have:0:12}'"; fi
  _v3u=$(date -u +%Y%m%dT%H%M%SZ); _v3m="SCHED-V3-TRIP: the engine exited $_v3r (${_v3w:-no reason given}): rr/SCHED-V3-ON set aside; the bash picker answers this call and every later one"
  echo "$_v3u exit=$_v3r reason=${_v3w:-none given} hint=${SLOTPICK_TAGHINT:-}" >> "$_v3d/sched-v3-fallback.log" 2>/dev/null
  mv "$_v3d/SCHED-V3-ON" "$_v3d/SCHED-V3-ON.tripped-$_v3u" 2>/dev/null && { echo "slotpick: $_v3m" >&2; echo "# $(date +%s) $_v3m" >> "${SLOTPICK_LEDGER:-/var/tmp/example-lane/rr/slotpick-recent.txt}" 2>/dev/null; }
elif [ -e "$_v3d/SCHED-V3-SHADOW" ]; then
  _v3n=; read -r _v3n _ < "$_v3d/SCHED-V3-SHADOW" 2>/dev/null; [[ "${_v3n:-}" =~ ^[0-9]{1,5}$ ]] || _v3n=5; _v3n=$((10#$_v3n))   # 0 = no call is sampled
  _v3_shadow() { local r=$? o= l= e=/home/reviewer/train-v3/sched/pick.py; [ "$BASHPID" = "$$" ] || return 0; case $r in 0|3|4) ;; *) return 0;; esac
    [ -e "$_v3d/SCHED-V3-TESTMODE" ] && e=${SCHED_V3_ENGINE:-$e}
    l=$(tail -n 1 "${LED:-/dev/null}" 2>/dev/null); exec 9>&-   # this call's last ledger line, read under the lock; then the lock is released
    # the two waiter lists this call saw are written for the engine only now, after the lock is released; the engine removes them
    [ -n "${_v3ut:-}" ] && { { [ -n "${_v3wr:-}" ] && printf %s "${_v3wa[@]}" > "$OWF.v3pre.$$"; printf '%s\n' "${_v3wb[@]}" > "$OWF.v3post.$$"; } 2>/dev/null; }
    case $r in 0) o=${best:-};; 3) [ -e "$_v3d/SLOTPICK-PAUSE" ] && o=PAUSED;; 4) [ "${SLOTPICK_HOLD_OK:-0}" = 1 ] && { o=HOLD; [ -n "${ORD:-}" ] && [ "${SLOTPICK_FASTPOLL_OK:-0}" = 1 ] && [[ "$l" == *"; HEAD-FASTPOLL: "* ]] && o=HOLD-FASTPOLL; };; esac
    ( export SCHED_V3_DRY=1 SCHED_V3_HOSTREADS=1 SCHED_V3_HOSTREAD_worker_a="${_v3o_worker_a:-}" SCHED_V3_HOSTREAD_worker_b="${_v3o_worker_b:-}" SCHED_V3_DIR="$_v3d" SCHED_V3_PPID="$PPID" SCHED_V3_BASH_OUT="$o" SCHED_V3_BASH_RC="$r" SCHED_V3_BASH_NOW="${now:-}" SCHED_V3_BASH_LAST="$l" SCHED_V3_BASH_LOADS="${LOADS:-}" SCHED_V3_BASH_HEADW="${OHEADW:-}" SCHED_V3_BASH_UPSERT_T="${_v3ut:-}" SCHED_V3_BASH_WPRE="$([ -n "${_v3ut:-}" ] && echo "$OWF.v3pre.$$")" SCHED_V3_BASH_WPOST="$([ -n "${_v3ut:-}" ] && echo "$OWF.v3post.$$")"
      [ -n "${ORD:-}" ] && [ -n "${OID:-}" ] && export SLOTPICK_WAITER_ID="$OID" SLOTPICK_WAITER_PID="${OPID:-}"
      exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&-; exec timeout -k 2 20 python3 -I -S "$e" "$@" ) </dev/null >/dev/null 2>&1 &
    return 0; }
  # This is the picker's ONLY EXIT trap, and it is set only on a sampled call. A later change that adds another EXIT trap to
  # this script must chain to _v3_shadow (or the two will replace each other): lane 6 review, 6 Dec.
  [ "$_v3n" -gt 0 ] && [ $(( RANDOM % _v3n )) = 0 ] && { _v3sh=1; [ -n "$_spt" ] || trap '_v3_shadow "$@"' EXIT; }   # SLOTPICK-TIMING on: its trap calls _v3_shadow
fi
host_of() { case $1 in h|i|j|k|p|q|r|s|x|y|z|a|b|c|d|e|f|g|1b|1c|1d|1e) echo worker_a;; l|m|n|o|t|u|v|w|2|3|4|5|6|7|8|9|0|1|2b|2c|2d|2e|2f|2g|2h|2i|2j|2k|2l|2m|2n|2o|2p|2q|2r|2s|2t|2u|2v|2w|2x|2y|2z|4a|4b|4c|4d|4e|4f|4g|4h|4i|4j|4k|4l|4m|4n|4o|4p|4q|4r|4s|4t|4u) echo worker_b;; 3[a-x]) echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: no row is queued, moved, started or read there; no third build machine unless the Captain directs it" >&2; exit 3;; *) echo "";; esac; }
L=(); for a in "$@"; do for x in $a; do
  if [ -n "$(host_of "$x")" ]; then L+=("$x"); else echo "slotpick: ignoring unknown slot letter '$x'" >&2; fi; done; done
[ $# -gt 0 ] || L=(b c d e f g h i j k l m n o p q r s t u v w x y z a 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g 1b 1c 1d 1e 2h 2i 2j 2k 2l 2m 2n 2o 2p 2q 2r 2s 2t 2u 2v 2w 2x 2y 2z 4a 4b 4c 4d 4e 4f 4g 4h 4i 4j 4k 4l 4m 4n 4o 4p 4q 4r 4s 4t 4u)
# L9 (XO disk-cause ruling 2): full sample_project-api builds (cut pre-proofs, every-row --all runs) go only to 3 named slots
# per host, so the other slots' targets stay near 100G. Call those with SLOTPICK_HEAVY=1 (letters passed are then ignored).
# L6 2 Dec 17:0xZ (XO: heavy rows could not use idle capacity): + b d (worker_a) and 2c 2g (worker_b); disk 37% and 20% used of 7.8T, RAM 185G (106G free on worker_b); heavy only means a big target (cap 260G). Before: 10 heavy jobs on 6 heavy slots with 12 slots free.
# L6 1 Dec 17:57Z (XO PRIORITY, observer 04:56: 31 heavy rows queued while worker_a sat idle): + h i p x (worker_a:
# busy 50% over 5 s, / 6020G free, RAM 133G available at 17:56Z; none on worker_b, at 88% with load 159).
# L6 12 Dec (optimiser ask 04:43Z, worker_a stopped for good): +8 worker_b slots 2h..2o, NEW ids (not re-homed worker_a
# letters: 30 guest rows launched on h..s to worker_a in the last 24 h would read NOLOG on worker_b and shut the guest
# cap). Each takes the heavy/light role of the worker_a letter it replaces: 2h=h 2i=i 2l=p heavy; 2j=j 2k=k 2m=q 2n=r
# 2o=s HEAVY_OK. In plain English: eight new slots on the running machine do the jobs of eight on the stopped one.
HEAVY=(${SLOTPICK_HEAVY_SLOTS:-g a c 0 1 n b d 2c 2g h i p x 2h 2i 2l})
# L6 1 Dec 18:4xZ (XO, observer 05:22: light rows held the new heavy slots while light slots sat empty, and heavy rows
# waited 42-52 min): HEAVY_OK = light slots that may ALSO take a heavy row (worker_a's: 6 TB free, ~50% busy; none on
# worker_b, at 88%). A heavy pick scores HEAVY + HEAVY_OK (HEAVY_OK +1 min on ties, so reserved heavy slots go first);
# a light pick never takes a HEAVY slot while any non-HEAVY candidate is empty (see the two-pass pick below).
HEAVY_OK=(${SLOTPICK_HEAVY_OK:-j k q r s y z e f 2j 2k 2m 2n 2o 2p 2q 2r 2s 2t 2u 2v 2w 2x 2y 2z 4a 4b 4c 4d 4e 4f 4g 4h 4i 4j 4k 4l 4m 4n 4o 4p 4q 4r 4s 4t 4u})
LIGHTPICK=1; [ "${SLOTPICK_HEAVY:-0}" = 1 ] && { L=("${HEAVY[@]}" "${HEAVY_OK[@]}"); LIGHTPICK=0; }
is_heavy() { local h; for h in "${HEAVY[@]}"; do [ "$h" = "$1" ] && return 0; done; return 1; }
is_heavy_ok() { local h; for h in "${HEAVY_OK[@]}"; do [ "$h" = "$1" ] && return 0; done; return 1; }
# L9 (XO DISK PAUSE): while rr/SLOTPICK-PAUSE exists, refuse every pick. stdout gets "PAUSED" (no such slot file, so a caller's
# `L6_SLOT=$(bash slotpick.sh)` launch fails at `. ./slotPAUSED-q.sh` instead of falling back to slot j), stderr says why, exit 3.
# L6 9 Dec 12:4xZ (XO + observer terms, step A: count head turns without touching the ledger): one line per answer to a side
# file, rr/slotpick-answers.log (SLOTPICK_ANSWERS_LOG overrides): "<epoch> <hint> <first word of the answer>" (a slot letter for a
# pick; HOLD:, WAIT:, WARN:, PAUSED or NONE otherwise), appended without the lock like $LED.lockbusy (one short O_APPEND write).
# slotpick-recent.txt's line format is untouched: PACE, the start gap, fill-read and the watchdog parse it.
ALOG=${SLOTPICK_ANSWERS_LOG:-$(dirname "$0")/slotpick-answers.log}
# L6 13 Dec (Captain 22:45 AEDT 'Yes, build it', XO): critical-row start order. A critical caller's PICK line carries the word CRIT
# between the hint and the slot ("<epoch> <hint> CRIT <slot>"; only the pick line, never a HOLD/WAIT line), so the slot stays the
# last word for the readers that take $NF / w[-1] (watchdog.py picked_stems, lp.sh) and start_waits.py finds 'CRIT' in the words.
alog() { _spt_o=$1; local h=${SLOTPICK_TAGHINT:-nohint}; h=${h//[$'\t\n']/ }; echo "$(date +%s) $h${2:+ $2} $1" >> "$ALOG" 2>/dev/null; }
if [ -e "$(dirname "$0")/SLOTPICK-PAUSE" ]; then alog PAUSED; echo "slotpick: PAUSED: disk ($(head -c 120 "$(dirname "$0")/SLOTPICK-PAUSE"))" >&2; echo PAUSED; exit 3; fi
# L6 15 Dec (the Captain 19:38 AEDT via the optimiser, "downsize the build train to half the size"; observer 19:39 AEDT): worker_b
# is now c7i.12xlarge (48 vCPU, 96 GiB; was 96/192), so 16 of its 32 slots stop taking rows. A slot letter named in rr/SLOTS-RETIRED
# (letters, any whitespace, # comments) is never a candidate, letters passed explicitly included. host_of is unchanged, so old
# logs of a retired slot still map to their host. Remove the file (or a letter) to bring slots back.
RTD=$(sed 's/#.*//' "$(dirname "$0")/SLOTS-RETIRED" 2>/dev/null | tr -s ' \t\n' ' ')
if [ -n "${RTD// /}" ]; then K=(); for x in "${L[@]}"; do case " $RTD " in *" $x "*) ;; *) K+=("$x");; esac; done
  [ ${#K[@]} -gt 0 ] || { echo "slotpick: every candidate slot is in SLOTS-RETIRED" >&2; alog NONE; exit 0; }; L=("${K[@]}"); fi
# L9 2 Dec (XO URGENT disk): a host named in rr/SLOTPICK-AVOID (one host per line: worker_a|worker_b) is never picked,
# letters passed explicitly included, unless every candidate is avoided (then nothing is printed, as for no slot).
AV=$(dirname "$0")/SLOTPICK-AVOID
AVL=$(cat "$AV" 2>/dev/null)
# L6 2 Dec 22:5xZ (XO: a PG-down avoid is for DB rows only, unions keep running): the RAM PG guard flags live in
# rr/SLOTPICK-AVOID-DB.d/ (and a hand rr/SLOTPICK-AVOID-DB); they apply unless the caller sets SLOTPICK_DB=0 (L9 23:2xZ review HIGH 1: default 1, so direct callers such as pp-loop2, slot-mover and wcmd are DB rows; unions pass 0).
[ "${SLOTPICK_DB:-1}" = 1 ] && AVL="$AVL
$(cat "$AV"-DB "$AV"-DB.d/* 2>/dev/null)"
if [ -n "$AVL" ]; then K=(); for x in "${L[@]}"; do grep -qx "$(host_of "$x")" <<< "$AVL" || K+=("$x"); done
  [ ${#K[@]} -gt 0 ] || { echo "slotpick: every candidate host is in SLOTPICK-AVOID" >&2; alog NONE; exit 0; }; L=("${K[@]}"); fi
# L9 2 Dec 23:3xZ (XO: no row may queue behind a pinned exclusive row): a slot named in rr/SLOT-EXCLUSIVE ("<slot> <owner tag>
# <why>", one per line) is never offered, letters passed explicitly included; slotdefault.sh refuses a launch pinned to it.
EXL=$(awk 'NF && $1 !~ /^#/ {print $1}' "$(dirname "$0")/SLOT-EXCLUSIVE" 2>/dev/null)
if [ -n "$EXL" ]; then K=(); for x in "${L[@]}"; do grep -qx "$x" <<< "$EXL" || K+=("$x"); done; L=("${K[@]}"); fi
[ ${#L[@]} -gt 0 ] || { echo "slotpick: no known slot letter in: $*; printing nothing (queue-X default applies)" >&2; alog NONE; exit 0; }
[ "${SLOTPICK_V3_LIST:-}" = 1 ] && { printf '%s\n' "${L[@]}"; exit 0; }   # v3 hand-over check: this call's candidate slots, one a line; no host read, nothing written
BH=${SLOTPICK_BH:-/var/tmp/example-lane/rr/bh-train.sh}; export SLOTPICK_BH=$BH; LED=${SLOTPICK_LEDGER:-/var/tmp/example-lane/rr/slotpick-recent.txt}; now=$(date +%s)
# L9 2 Dec (XO): every stderr line also goes to the ledger as a '# <epoch>' line (callers often send stderr to /dev/null),
# and the scoring + ledger write is serialised on the ledger lock, so two launches seconds apart no longer take the same free slot.
say() { echo "slotpick: $*" >&2; echo "# $(date +%s) $*" >> "$LED" 2>/dev/null; }
declare -A N W A HOT L5 TLC; JM=${SLOTPICK_JOB_MIN:-15}; CM=${SLOTPICK_COLD_MIN:-0}  # L9 2 Dec (XO): worker_a cold penalty 0 until its slots are warm again (was 30)
[[ "$JM" =~ ^[0-9]+$ ]] || JM=15; [[ "$CM" =~ ^[0-9]+$ ]] || CM=30
CM2=${SLOTPICK_COLD_MIN_WORKER_B:-0}; [[ "$CM2" =~ ^[0-9]+$ ]] || CM2=0
# L6 14 Dec (Captain 23:33 AEDT DAILY SYNC "Burst + 25 min pause (Recommended)"; XO): CRIT-WINDOW BURST, ONE mechanism. While
# rr/CRIT-WINDOW-BURST (SLOTPICK_BURST_FILE overrides, for tests) is LIVE, rows of the PR it names go to the head of the order and
# are exempt from the start gap, the pick charge and the anti-starvation alternation, for at most CWMAX (6) starts per rolling
# CWWIN (60) s across both hosts. Format, first non-comment line, in this order: "pr=<4-6 digits> until=<10-digit epoch>
# who=<word> why=<text>". LIVE = that line parses, now < until <= now + 1800 + CWSLACK (120) (the switch ends with the int-merge
# pause: at the PR's merge (rm the file, or its crit=window token leaves rr/crit-prs.txt) or 30 min after its push, whichever
# first), and the PR's rr/crit-prs.txt line (no override) carries the token crit=window (crit=redfix and crit=release lift
# nothing; the list is the one the red-fix rule reads, SLOTPICK_CRITLIST overrides). A row "of the PR" = its tag hint's first
# "#<digits>" equals pr. Independent of the red-fix order (crit=redfix + until=, class 1, 3-row cap): neither reads the other's
# switch or count; a burst row ranks class 0, so while the burst is live and under its cap it goes ahead of a red-fix row too. Anything else (missing, unreadable, malformed,
# expired, too long, another PR, not crit=window, a state file that cannot be read or written) lifts NOTHING: plain arrival
# order. Unchanged for every row: LOAD-HOLD (a burst row never starts on a host whose load5 is over rr/LOAD-HOLD), TL-CAP,
# SCHED-HOLD, the ledger line and its charge (a burst pick still counts against every later pick). How: the rank awks give a
# waiter of the PR class 0 (ahead of every class-5 row; the alternation demotes only class 1, so a burst row is never demoted);
# a burst caller skips the unlocked herd cut and the head test (any burst row may start, not only the first); the PACE loop
# keeps its refusal reason (CWEX) instead of refusing the host; the 13 Dec CRIT trial (hold 100) is skipped for it. The count
# (state file $(dirname $LED)/slotpick-burst-state, SLOTPICK_BURST_STATE overrides: "session <pr> <until> <t0> <who>" then one
# "S <epoch> <slot> <hint>" per burst start) is re-read and written only under the ledger lock (fd 9). Each use is logged to
# rr/crit-window-burst.log (SLOTPICK_BURST_LOG): the switch's start and lift minutes (also one line each to rr/CHANGES,
# SLOTPICK_BURST_CHANGES overrides) and every burst start; a burst pick's answers-log line carries the word BURST (after CRIT
# when both), so start_waits.py can tell ordinary waits from burst ones. With no switch file and no state file this block reads
# two names and changes no answer, exit, stderr byte, ledger line or file. Undo: rm rr/CRIT-WINDOW-BURST (or let until pass).
# In plain English: for up to 30 minutes, the window's sync PR may start up to 6 rows a minute ahead of the queue and without
# the per-host spacing, but never on a host already over the load limit.
# L6 15 Dec v3 STAGED (XO 01:xxZ: the Captain's 14 Dec 23:33 answer is the spec, "For the sync only, once a day: its checks
# start back to back (load limit kept) and merges to the chat branch pause about 25 minutes while it lands"). Changes from v2:
# (1) no crit=window token in rr/crit-prs.txt: the switch file alone names the PR; (2) SYNC PR ONLY: the session opens (under
# the lock, cw_lk) only after one gh read shows the PR open, base integration/ExampleOrg-agents and a title starting "merge: main"
# or "sync: main" (case-insensitive; SLOTPICK_BURST_GH overrides gh for tests); a failed or negative read opens nothing and is
# logged once per pr:until (BURST-REFUSED, marker $CWS.refused); (3) ONCE A DAY: a pr:until other than the one a session
# opened within the last CWDAY (79200 s = 22 h) never opens (CWST=daily-used; the opens are kept in $CWS.days, one
# "<epoch> <pr> <until>" line each, SLOTPICK_BURST_DAYS overrides; unreadable = fail closed), so a rewritten until is a second
# burst and is refused; (4) LOAD LIMIT KEPT: a burst start is exempt from the start gap only, no longer from the pick charge
# (14 Dec: 51 starts in 30 min, picks at load5 88 + 17 x 3 = 139 over hold 90); (5) a burst row ranks first and starts only
# once its session is open (the top-of-file read no longer sets CWBP before the gh check). The 25-min int-merge pause is in
# automerge-l9.sh (REFUSE SYNC-PAUSE for every other PR to a non-main target while the open session's until is ahead and the
# switch file is present). The XO writes until = now + 1500 for the 25 min; the 1800 + CWSLACK cap is unchanged.
CWMAX=6; CWWIN=60; CWSLACK=120; CWDAY=79200
CWF=${SLOTPICK_BURST_FILE:-$(dirname "$0")/CRIT-WINDOW-BURST}; CWS=${SLOTPICK_BURST_STATE:-$(dirname "$LED")/slotpick-burst-state}
CWL=${SLOTPICK_BURST_LOG:-$(dirname "$0")/crit-window-burst.log}; CWC=${SLOTPICK_BURST_CHANGES:-$(dirname "$0")/CHANGES}
CWD=${SLOTPICK_BURST_DAYS:-$CWS.days}
CWPR=; CWUN=; CWWHO=; CWWHY=; CWST=absent; CWP0=; CWU0=; CWME=; CWBP=; CWX=; CWBS=; CWN=0; declare -A CWEX
cw_iso() { date -u -d "@$1" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || echo "@$1"; }
cw_read() { local l; CWPR=; CWUN=; CWWHO=; CWWHY=; CWST=absent; CWP0=; CWU0=
  [ -e "$CWF" ] || return 0; CWST=invalid; [ -f "$CWF" ] && [ -r "$CWF" ] || return 0
  l=$(awk 'NF && $1 !~ /^#/ {print; exit}' "$CWF" 2>/dev/null); l=${l%"${l##*[![:space:]]}"}
  [[ "$l" =~ ^pr=([0-9]{4,6})[[:space:]]+until=([0-9]{10})[[:space:]]+who=([^[:space:]]+)[[:space:]]+why=([^[:space:]].*)$ ]] || return 0
  CWP0=${BASH_REMATCH[1]}; CWU0=${BASH_REMATCH[2]}
  [ "$CWU0" -gt "$EPOCHSECONDS" ] || { CWST=expired; return 0; }
  [ "$CWU0" -le $(( EPOCHSECONDS + 1800 + CWSLACK )) ] || { CWST=toolong; return 0; }
  # v3 (once a day): any open in the last CWDAY s for another pr:until refuses; an unreadable day file fails closed
  if [ -e "$CWD" ]; then [ -r "$CWD" ] || { CWST=daily-unreadable; return 0; }
    awk -v t=$(( EPOCHSECONDS - CWDAY )) -v k="$CWP0 $CWU0" '$1 ~ /^[0-9]+$/ && $1 > t && ($2 " " $3) != k {f = 1} END {exit !f}' "$CWD" 2>/dev/null && { CWST=daily-used; return 0; }; fi
  CWST=live; CWPR=$CWP0; CWUN=$CWU0; CWWHO=${BASH_REMATCH[3]}; CWWHY=${BASH_REMATCH[4]}; return 0; }
# the burst starts in the last CWWIN s; fail closed (CWMAX, no place) when the state cannot be read or written
cw_count() { CWN=$CWMAX; [ -w "$(dirname "$CWS")" ] || return 0; [ -e "$CWS" ] || { CWN=0; return 0; }; [ -r "$CWS" ] && [ -w "$CWS" ] || return 0
  CWN=$(awk -v t=$(( EPOCHSECONDS - CWWIN )) '$1 == "S" && $2 ~ /^[0-9]+$/ && $2 > t {n++} END {print n + 0}' "$CWS" 2>/dev/null); [[ "${CWN:-}" =~ ^[0-9]+$ ]] || CWN=$CWMAX; return 0; }
cw_read
cw_open() { local h hp hu; [ -r "$CWS" ] || return 1; read -r h hp hu _ < "$CWS" 2>/dev/null; [ "$h $hp $hu" = "session $CWPR $CWUN" ]; }   # v3: the session for THIS switch is open (gh-checked)
if [ -n "$CWPR" ]; then cw_count; [ "$CWN" -lt "$CWMAX" ] && cw_open && CWBP=$CWPR
  [[ "${SLOTPICK_TAGHINT:-}" =~ \#([0-9]+) ]] && [ "${BASH_REMATCH[1]}" = "$CWPR" ] && CWME=1; fi
# under the ledger lock (fd 9; called at each place the lock is taken): close a session whose switch is no longer live (one LIFT
# line to the log and to CHANGES; lifted = until when it expired, else the minute this call saw it gone), open one for a newly
# live switch (one START line to each), then re-count: CWBP (the PR whose waiters rank first) and CWX (this caller may burst).
cw_lk() { local h= hp= hu= ht= hw= why lt n; CWBP=; CWX=
  # L6 15 Dec (observer 01:08 AEDT, MINOR at 14:05:54Z): re-read the switch HERE, under the lock, before judging the session. A
  # caller whose cw_read (top of file) predates the switch saw "absent" and, once it held the lock, lifted the live session
  # (a stray LIFT/START pair and a reset count). CWME is NOT recomputed: such a caller still does not burst this call.
  cw_read
  [ -e "$CWS" ] || [ -n "$CWPR" ] || return 0
  if [ -e "$CWS" ]; then [ -r "$CWS" ] || return 0; read -r h hp hu ht hw _ < "$CWS" 2>/dev/null
    [ "$h" = session ] && [[ "$hp$hu$ht" =~ ^[0-9]+$ ]] || return 0   # a state file without its header: fail closed (no lift; rm it by hand)
    if [ "$hp:$hu" != "$CWPR:$CWUN" ]; then lt=$EPOCHSECONDS; why=$CWST
      if [ "$hu" -le "$EPOCHSECONDS" ]; then why=expired; lt=$hu; elif [ "$CWST" = live ]; then why=replaced
      elif [ "$CWST" = absent ]; then why=removed; fi
      n=$(awk '$1 == "S"' "$CWS" 2>/dev/null | wc -l)
      rm -f "$CWS" 2>/dev/null || return 0
      echo "$(cw_iso "$EPOCHSECONDS") BURST-LIFT pr=$hp until=$(cw_iso "$hu") started=$(cw_iso "$ht") lifted=$(cw_iso "$lt") reason=$why starts=$n who=$hw" >> "$CWL" 2>/dev/null
      echo "$(cw_iso "$EPOCHSECONDS") L6 slotpick CRIT-WINDOW-BURST lift: pr=#$hp at $(cw_iso "$lt") ($why; $n burst starts since $(cw_iso "$ht"); switch who=$hw)" >> "$CWC" 2>/dev/null
      h=; fi; fi
  [ -n "$CWPR" ] || return 0
  if [ "$h" != session ]; then [ -w "$(dirname "$CWS")" ] || return 0
    # v3 SYNC PR ONLY: one gh read at open; refused = no session, one BURST-REFUSED line per pr:until
    local gj gv; gj=$(timeout 20 ${SLOTPICK_BURST_GH:-gh} pr view "$CWPR" --json state,baseRefName,title 2>/dev/null)
    gv=$(printf '%s' "$gj" | python3 -c 'import json,re,sys
try: d=json.load(sys.stdin)
except Exception: print("gh-unreadable"); sys.exit()
if d.get("state")!="OPEN": print("state-"+str(d.get("state"))); sys.exit()
if d.get("baseRefName")!="integration/ExampleOrg-agents": print("base-"+str(d.get("baseRefName"))); sys.exit()
if not re.match(r"(?i)(merge|sync): main\b", d.get("title") or ""): print("title-not-sync"); sys.exit()
print("sync")' 2>/dev/null)
    if [ "$gv" != sync ]; then
      [ "$(cat "$CWS.refused" 2>/dev/null)" = "$CWPR $CWUN" ] || { echo "$CWPR $CWUN" > "$CWS.refused" 2>/dev/null
        echo "$(cw_iso "$EPOCHSECONDS") BURST-REFUSED pr=$CWPR until=$(cw_iso "$CWUN") reason=${gv:-gh-unreadable} who=$CWWHO (v3: the sync PR only)" >> "$CWL" 2>/dev/null; }
      CWBP=; CWX=; return 0; fi
    echo "$EPOCHSECONDS $CWPR $CWUN" >> "$CWD" 2>/dev/null || return 0
    printf 'session %s %s %s %s\n' "$CWPR" "$CWUN" "$EPOCHSECONDS" "$CWWHO" > "$CWS.tmp.$$" 2>/dev/null && mv "$CWS.tmp.$$" "$CWS" 2>/dev/null || return 0
    echo "$(cw_iso "$EPOCHSECONDS") BURST-START pr=$CWPR until=$(cw_iso "$CWUN") who=$CWWHO why=$CWWHY cap=$CWMAX/${CWWIN}s" >> "$CWL" 2>/dev/null
    echo "$(cw_iso "$EPOCHSECONDS") L6 slotpick CRIT-WINDOW-BURST start: pr=#$CWPR until $(cw_iso "$CWUN") (who=$CWWHO; why=$CWWHY; up to $CWMAX starts per ${CWWIN}s)" >> "$CWC" 2>/dev/null; fi
  cw_count; [ "$CWN" -lt "$CWMAX" ] && { CWBP=$CWPR; [ -n "$CWME" ] && CWX=1; }; return 0; }
# L6 5 Dec 20:4xZ (XO GO: stage + stub test + flag-off install; flag ON only on the XO's word): ORDERED PICKER, design
# /var/tmp/lane_six/PICKER-DESIGN.md. Everything below is inert unless the flag file exists (SLOTPICK_ORDERED_FLAG, default
# rr/PICKER-ORDERED): with it absent no variable, file, line or exit differs from the file without this block. With it, each
# caller is a waiter (rr/slotpick-waiters.tsv, tab-separated: id class enq seen pid lastwait hint), read and written only under
# the ledger lock (fd 9); PACE and LOAD-HOLD are unchanged; a start PACE allows goes only to the HEAD: lowest class (1 release,
# 2 members, 3 one-thing, 4 ready <36 h, 5 the rest; a class-4/5 waiter older than SLOTPICK_AGE_UP_S, 3 h, moves up one class),
# then oldest enq, then id. Others get HOLD as for PACE. The head, while PACE holds, gets HEAD-FASTPOLL (stdout HOLD-FASTPOLL
# only for a caller that sets SLOTPICK_FASTPOLL_OK=1), so its launcher re-polls in 5 s instead of 30 s.
ORDF=${SLOTPICK_ORDERED_FLAG:-$(dirname "$0")/PICKER-ORDERED}; ORD=; [ -e "$ORDF" ] && ORD=1
if [ -n "$ORD" ]; then
  OWF=${SLOTPICK_WAITERS:-$(dirname "$0")/slotpick-waiters.tsv}; OCD=${SLOTPICK_CLASS_DIR:-$(dirname "$0")}
  OC4=${SLOTPICK_CLASS4_JSON:-$(dirname "$0")/class-ready-prs.json}; OC4AGE=${SLOTPICK_CLASS4_MAX_AGE_S:-1800}
  OSTALE=${SLOTPICK_WAITER_STALE_S:-600}; OAGE=${SLOTPICK_AGE_UP_S:-10800}; OWLOG=${SLOTPICK_WAIT_LOG_S:-60}
  # L6 9 Dec 21:3xZ (Captain's never-stop order; observer direction via XO: class 5 starved, 313 waiters, 163 over 2 h, #85364 on
  # a third 4-hour wait): AGING. A waiter rises one class per SLOTPICK_AGE_STEP_S (3600) waited, never above class
  # SLOTPICK_AGE_FLOOR (2), so class 0-2 rows are never moved and class-1 release rows are never passed. It replaces the old
  # one-step rule (class 4-5 up one after SLOTPICK_AGE_UP_S). "Waited" counts from the row's FIRST ask, not this waiter line's
  # enqueue: rr/slotpick-first-ask.tsv (SLOTPICK_FIRSTASK) keeps "<hint>\t<first>\t<last>" per row hint. A new waiter line takes
  # <first> as its enq when a line for the same hint left the list (pruned: the re-placers wx-replace and old-giveup re-ask with
  # the same hint) at most SLOTPICK_FIRSTASK_GAP_S (3600) ago; otherwise it starts fresh. A pick deletes the hint's entry, so a
  # later row with the same hint starts at 0. Aging only reorders; it adds no starts.
  OAGESTEP=${SLOTPICK_AGE_STEP_S:-3600}; OAGEFL=${SLOTPICK_AGE_FLOOR:-2}; OFAF=${SLOTPICK_FIRSTASK:-$(dirname "$0")/slotpick-first-ask.tsv}; OFAGAP=${SLOTPICK_FIRSTASK_GAP_S:-3600}
  [[ "$OAGESTEP" =~ ^[0-9]+$ ]] && [ "$OAGESTEP" -gt 0 ] || OAGESTEP=3600; [[ "$OAGEFL" =~ ^[0-9]+$ ]] || OAGEFL=2; [[ "$OFAGAP" =~ ^[0-9]+$ ]] || OFAGAP=3600
  [[ "$OC4AGE" =~ ^[0-9]+$ ]] || OC4AGE=1800; [[ "$OSTALE" =~ ^[0-9]+$ ]] || OSTALE=600; OHSIL=${SLOTPICK_HEAD_SILENT_S:-120}; [[ "$OHSIL" =~ ^[0-9]+$ ]] || OHSIL=120; [[ "$OAGE" =~ ^[0-9]+$ ]] || OAGE=10800; [[ "$OWLOG" =~ ^[0-9]+$ ]] || OWLOG=60
  OPR=$(grep -oE '#[0-9]+' <<< "${SLOTPICK_TAGHINT:-}" | head -n 1 | tr -d '#')
  [ -n "$OPR" ] || OPR=$(tr ' ' '\n' <<< "${SLOTPICK_TAGHINT:-}" | grep -m 1 -xE '[0-9]{4,6}')
  # L6 9 Dec 07:1xZ (observer order via XO; -54's replay: 11 release rows answered class 5 with the change number only in the row
  # name, l3tls16100 for 115 min): with no "#N" and no bare number word, take the first 4-6 digit run of the FIRST hint word, cut at
  # its first "-" (l3tls16100 -> 16100). A sha8 or slot after a "-" is never read; a run of 7+ digits (a date) is never taken.
  [ -n "$OPR" ] || OPR=$(w=$(awk '{print $1; exit}' <<< "${SLOTPICK_TAGHINT:-}"); w=${w%%-*}; grep -oE '[0-9]+' <<< "$w" | awk 'length($0) >= 4 && length($0) <= 6 {print; exit}')
  oin() { awk -v p="$OPR" 'NF && $1 !~ /^#/ && $1 == p {f = 1} END {exit !f}' "$OCD/$1" 2>/dev/null; }
  OCLS=5   # fail closed: a missing or unreadable class file, or a stale class-4 cache, never raises a class
  # L6 5 Dec 21:4xZ (XO trial conditions 1 and 2): a merge-gating union row (queue-X-l9union.sh: the union check of a signed,
  # queued change and the post-merge union, chat steps included) is class 1 by its script name, set here so a mover relaunch
  # keeps it. A class-file line "tag:<stem>" classes a row whose hint has a word starting with <stem>: release rows carry no PR
  # number (rows-306's hint is "gatedr36 #int"). Keep stems long enough to name one row family.
  OHINT0=${SLOTPICK_TAGHINT:-}; OHINT0=${OHINT0//[$'\t\n']/ }
  otag() { _sp_h=" $OHINT0 " awk 'BEGIN {h = ENVIRON["_sp_h"]} NF && $1 ~ /^tag:./ {if (index(h, " " substr($1, 5)) > 0) f = 1} END {exit !f}' "$OCD/$1" 2>/dev/null; }
  # L6 6 Dec 05:2xZ (XO ruling on -54's v3ctl batches 12: chat unions ran ~100 s but waited 18-58 min behind class-1 release
  # rows): a union launch is CLASS 0, ahead of class 1 (it still pays PACE, the start gap and its load points under the hold).
  # L6 12 Dec ~18:5xZ (XO panel MAJOR 1, Captain 08:09Z "do all four" item (d)): the CLASS LISTS ARE RETIRED. Every waiter is
  # class 5, so the waiters rank in plain order (enqueue time). rr/class-release.txt and rr/class-members.txt moved to rr/retired/.
  # The old chain below runs only while $OCD/CLASS-LISTS-ON exists (the revert switch; absent = retired).
  # L6 13 Dec (Captain 22:45 AEDT 'Yes, build it', XO): critical-row start order. With the lists retired, a caller whose launch env
  # has SLOTPICK_CRIT=1 (auto-one sets it on rows for a PR whose base is main) is class 1. Its waiter line records that class, so
  # it is a critical waiter exactly while its line exists (it ends at its pick, ord_drop, or when its pid dies, the prune). No
  # ordinary row reaches class 1 (aging stops at SLOTPICK_AGE_FLOOR, 2), so a critical waiter ranks ahead of every ordinary one;
  # the sort (class, enq, id) is unchanged. ORDER ONLY: nothing in the gate path (LOAD-HOLD, TL-CAP, PACE, the start gap, the
  # charge, the lock) reads OCRIT; a critical pick is held by each exactly as any pick. Anti-starvation: ord_lc_read (below).
  # With CLASS-LISTS-ON (the revert switch) the flag does nothing: class 1 is the release class there.
  OCRIT=; OCRITR=; OCRON=; OCDEM=
  # L6 14 Dec (XO GO 09:4xZ; optimiser spec; observer withdrew both KEEPs 20:37 AEDT): CRIT ORDER REVERTED under the Captain's clause
  # 'reverted if ordinary runs wait 25% longer' (broken 03-07Z 14 Dec). OCRIT kept for the CRIT answers word only; class stays 5.
  # Optimiser 14 Dec (the Captain in the optimiser session, ~12:5xZ: "yes, send lane 6 the redfix spec with the 3-row cap"):
  # RED-FIX start order, the only class-1 route. A caller is class 1 (ahead of ordinary waiters) only when ALL hold:
  #  (a) it is flagged (SLOTPICK_CRIT=1);
  #  (b) the PR of its hint (the first "#<digits>" in SLOTPICK_TAGHINT) is the first word of a line of rr/crit-prs.txt
  #      (SLOTPICK_CRITLIST overrides) carrying the token crit=redfix AND a token until=<epoch> still in the future (no until=,
  #      a non-number or a past one: not class 1; the line's writer removes it when the fix merges or the base is green, and
  #      until= is the backstop);
  #  (c) fewer than SLOTPICK_RFIX_CAP (3) picks for that PR carried RFIX in the last SLOTPICK_RFIX_WIN (7200) s of the answers
  #      log (its last 40000 lines). Past the cap its rows wait in arrival order (class 5) with the CRIT word only.
  # crit=window and crit=release give nothing (the Captain 23:33 AEDT: arrival order for everything; the daily sync's burst is
  # separate). Missing or unreadable list, no #PR in the hint: not class 1. ORDER ONLY: no gate reads OCRITR.
  if [ ! -e "$OCD/CLASS-LISTS-ON" ]; then OCLS=5; OCRON=1; [ "${SLOTPICK_CRIT:-0}" = 1 ] && OCRIT=1; _rfp=   # L6 20 Dec (observer YES 10:10 AEDT via XO): a listed line + the cap is enough, no SLOTPICK_CRIT=1
      if [[ "${SLOTPICK_TAGHINT:-}" =~ \#([0-9]+) ]]; then _rfp=${BASH_REMATCH[1]}; elif [[ "${SLOTPICK_TAGHINT:-}" =~ (^|[[:space:]])([0-9]{4,6})g[0-9a-z]+([[:space:]]|$) ]]; then _rfp=${BASH_REMATCH[2]}; fi   # no "#PR": a gated tag word "17811gd992"
      [ -n "$_rfp" ] && awk -v p="$_rfp" -v now="$(date +%s)" '$1 == p && / crit=redfix([ \t]|$)/ { for (i = 2; i <= NF; i++) if ($i ~ /^until=[0-9]+$/ && substr($i, 7) + 0 > now) f = 1 } END {exit !f}' "${SLOTPICK_CRITLIST:-$(dirname "$0")/crit-prs.txt}" 2>/dev/null \
        && [ "$(tail -n 40000 "$ALOG" 2>/dev/null | awk -v p="#$_rfp" -v t0="$(( $(date +%s) - ${SLOTPICK_RFIX_WIN:-7200} ))" '$1 >= t0 && / RFIX / { for (i = 2; i < NF; i++) if ($i == p || $i == "#" p || $i ~ ("^" substr(p, 2) "g[0-9a-z]+$")) { n++; break } } END {print n + 0}')" -lt "${SLOTPICK_RFIX_CAP:-3}" ] \
        && { OCLS=1; OCRITR=1; }   # the cap also counts "##PR" and gated "PRg..." pick lines
      # L6 23 Dec 10:1xZ (observer ruling via XO, installed under the Captain's 12 Dec order): READY BEFORE NO-PR within the same
      # class. A class-5 caller whose PR (OPR: the hint's "#<digits>", else a 4-6 digit tag word) is an open NON-draft PR in
      # rr/class-ready-prs.txt (class-ready-writer.sh, every 300 s; ignored when older than SLOTPICK_READY_MAX_AGE_S, 1800) ranks
      # class 4, ahead of class-5 no-PR rows. A CRIT-flagged caller (SLOTPICK_CRIT=1: package build, main-red probes, the cut's rows)
      # also ranks 4, so the rule never puts a ready row ahead of them. ORDER ONLY: no gate, cap, PACE or LOAD-HOLD changes; a no-PR
      # row still takes a free slot when no ready row waits. Undo: touch rr/READY-FIRST-OFF.
      if [ "$OCLS" = 5 ] && [ ! -e "$OCD/READY-FIRST-OFF" ]; then _rdf=${SLOTPICK_READY_LIST:-$(dirname "$0")/class-ready-prs.txt}
        if [ -n "${OCRIT:-}" ]; then OCLS=4
        elif [ -n "${OPR:-}" ] && [ -r "$_rdf" ] && [ $(( $(date +%s) - $(stat -c %Y "$_rdf" 2>/dev/null || echo 0) )) -le "${SLOTPICK_READY_MAX_AGE_S:-1800}" ] && grep -qxF -- "$OPR" "$_rdf"; then OCLS=4; fi; fi
  elif [ "${OHINT0%% *}" = queue-X-l9union.sh ]; then OCLS=0
  elif oin class-release.txt || otag class-release.txt; then OCLS=1; elif oin class-members.txt || otag class-members.txt; then OCLS=2
  elif oin class-onething.txt || otag class-onething.txt; then OCLS=3
  elif [ -n "$OPR" ]; then
    if [ -r "$OC4" ] && [ $(( $(date +%s) - $(stat -c %Y "$OC4" 2>/dev/null || echo 0) )) -le "$OC4AGE" ] && python3 -I -c '
import json, sys, time, calendar
for x in json.load(open(sys.argv[1])):
    if str(x.get("number")) == sys.argv[2] and not x.get("isDraft") and time.time() - calendar.timegm(time.strptime(x["updatedAt"], "%Y-%m-%dT%H:%M:%SZ")) <= 36 * 3600: sys.exit(0)
sys.exit(1)' "$OC4" "$OPR" 2>/dev/null; then OCLS=4; fi; fi
  # the waiter's pid is the caller's caller (SLOTPICK_WAITER_PID overrides): every caller runs slotpick in a $( ) subshell that
  # exits after each call, so $PPID would read as dead at the next call; its parent (the pick loop, the launcher or the queue-X
  # script) lives as long as the row waits, and dies when the launcher is stopped (then the line is pruned)
  OPID=${SLOTPICK_WAITER_PID:-$(ps -o ppid= -p "$PPID" 2>/dev/null | tr -d ' ')}; [[ "$OPID" =~ ^[0-9]+$ ]] || OPID=$PPID
  OID=${SLOTPICK_WAITER_ID:-${SLOTPICK_TAGHINT:-nohint}|$OPID}; OID=${OID//$'\t'/ }; OID=${OID//$'\n'/ }
  OHINT=${SLOTPICK_TAGHINT:-}; OHINT=${OHINT//$'\t'/ }; OHINT=${OHINT//$'\n'/ }
  OHEAD=; OHEADC=; OHEADW=; OMEC=$OCLS; ORANK=0; OLW=0
  # Build-train session 10 Dec (observer + XO ruling; measured 15:59-16:56Z: in 21 of 57 minutes the head was a check-tests-lane
  # row held only by "HOLD: TL-CAP" on both hosts, 0 picks while other rows waited and 27 slots stood empty; and after a pick the
  # new head's next ask, median 19 s of its 30-31 s re-poll, was 90% of the gap between picks). rr/ORDERED-K, read once here
  # before any lock: its first word, digits only, 1 or more (over 10 counts as 10). Absent, unreadable, empty, not a number or 0:
  # NEITHER rule below applies and every answer is as before. With a valid value, at the pick-or-WAIT gate only (ord_may_pick):
  #  rule 1: a waiter whose only refusal is the kind cap does not hold the line. While TL-CAP is on and BOTH hosts were read by
  #    this call at or over it, a waiter whose recorded hint is a check-tests-lane row (the caller's own TLKIND hint test; its
  #    SLOTPICK_KIND is not recorded, so a row marked only by that still holds the line) is skipped when ranking; class order
  #    still holds among the rest. A capped tests-lane caller is refused by TL-CAP itself, as before.
  #  rule 2: the first K waiters the caps allow may pick while their class (after the age-up) equals the first allowed waiter's.
  # HEAD-FASTPOLL and every other head test stay ord_is_head (the true head). PACE, LOAD-HOLD, TL-CAP and the rest apply to every
  # pick as before; a rank 2..K pick is written and dropped from the line exactly as a head pick. Undo: rm rr/ORDERED-K.
  ORDK=; ORDR1=; { read -r ORDK _ < "$(dirname "$0")/ORDERED-K"; } 2>/dev/null
  if [[ "${ORDK:-}" =~ ^[0-9]{1,6}$ ]] && [ $(( 10#$ORDK )) -ge 1 ]; then ORDK=$(( 10#$ORDK )); ORDR1=1; [ "$ORDK" -le 10 ] || ORDK=10; else ORDK=1; fi
  # prune (seen older than OSTALE s, or a pid that is gone), upsert this caller (enq kept, seen and pid refreshed), rank
  # L6 13 Dec (Captain 22:45 AEDT 'Yes, build it', XO): critical-row start order, ANTI-STARVATION. $(dirname $LED)/slotpick-last-crit
  # (SLOTPICK_LASTCRIT overrides) holds one line "<epoch> <0|1> <hint>": was the LAST start a critical one. It is read and written
  # only under the ledger lock (fd 9): read at the top of ord_upsert (every caller of ord_upsert holds the lock), written at the pick
  # (ord_lc_write, after the ledger line). When the last start was critical, this call ranks every class-1 (critical) waiter as
  # class 9, behind every ordinary waiter (dm=1 in the rank awks; no aging for it): the next start goes to the ordinary head when
  # an ordinary waiter is listed; with none listed the critical waiters keep their own order. So while ordinary rows wait, at most
  # every second start is critical. Missing/unreadable file = 0 (no demotion). Lists on (OCRON empty): never read, never applied.
  OLCF=${SLOTPICK_LASTCRIT:-$(dirname "$LED")/slotpick-last-crit}
  # L6 13 Dec (XO, observer reads CHANGES): the demotion EXPIRES. Only a critical start within SLOTPICK_LASTCRIT_TTL s (180) demotes the
  # critical waiters; an older one does not. Tonight (17:02-17:16Z) last-crit=1 demoted the CRIT rows behind an ordinary head that
  # LOAD-HOLD 90 refused while the trial's CRIT bar (100) would have let them go: nothing started for ~15 min. A non-numeric stamp = 0 (old).
  ord_lc_read() { local _t _c=; OCDEM=; [ -n "$OCRON" ] || return 0; { read -r _t _c _ < "$OLCF"; } 2>/dev/null; [[ "${_t:-}" =~ ^[0-9]+$ ]] || _t=0
    [ "${_c:-}" = 1 ] && [ $(( $(date +%s) - _t )) -lt "${SLOTPICK_LASTCRIT_TTL:-180}" ] && OCDEM=1; return 0; }
  ord_lc_write() { printf '%s %s %s\n' "$now" "$([ -n "$OCRITR" ] && echo 1 || echo 0)" "${OHINT:-nohint}" > "$OLCF.tmp.$$" 2>/dev/null && mv "$OLCF.tmp.$$" "$OLCF"; return 0; }
  ord_upsert() { local t id c e sn pd lw h out=() me= gone=() fa; t=$(date +%s); OUPT=$t
    ord_lc_read
    [ -n "${_v3sh:-}" ] && { _v3ut=$t; _v3wr=; _v3wa=(); [ -r "$OWF" ] && { _v3wr=1; mapfile _v3wa < "$OWF"; }; }   # v3 shadow, sampled calls only: the list before this update, kept in memory (a builtin: no process is started under the lock)
    if [ -r "$OWF" ]; then while IFS=$'\t' read -r id c e sn pd lw h; do [ -n "$id" ] || continue
        [[ "$c$e$sn$pd" =~ ^[0-9]+$ ]] || continue; { [ "$sn" -ge $(( t - OSTALE )) ] && [ -d "/proc/$pd" ]; } || { [ "$id" != "$OID" ] && [ -n "$h" ] && gone+=("$h"); continue; }
        if [ "$id" = "$OID" ]; then me="$id"$'\t'"$OCLS"$'\t'"$e"$'\t'"$t"$'\t'"$OPID"$'\t'"${lw:-0}"$'\t'"$OHINT"; OLW=${lw:-0}; else out+=("$id"$'\t'"$c"$'\t'"$e"$'\t'"$sn"$'\t'"$pd"$'\t'"${lw:-0}"$'\t'"$h"); fi
      done < "$OWF"; fi
    fa=; [ -n "$me" ] || { fa=$(ord_fa_take "$t"); me="$OID"$'\t'"$OCLS"$'\t'"$fa"$'\t'"$t"$'\t'"$OPID"$'\t'0$'\t'"$OHINT"; }
    [ ${#gone[@]} -gt 0 ] && ord_fa_left "$t" "${gone[@]}"
    out+=("$me"); printf '%s\n' "${out[@]}" > "$OWF.tmp.$$" && mv "$OWF.tmp.$$" "$OWF"
    [ -n "${_v3sh:-}" ] && _v3wb=("${out[@]}")   # v3 shadow: the list after this update, as just written (who survived the prune)
    # L6 12 Dec (XO order B, observer YES in principle; measured 14:30Z: 80 of 107 WAIT answers behind a head silent > 90 s): a waiter
    # whose own last ask ("seen") is over SLOTPICK_HEAD_SILENT_S (120 s = two missed 60 s HOLD sleeps) old is left out of the RANKING
    # (not pruned: it keeps its line, and its next ask puts it back in its place), so a silent head no longer holds the line for the
    # 600 s prune. 0 = off (the old ranking). The caller itself is never left out. In plain English: a queue head that stopped
    # asking steps aside until it asks again.
    local r; r=$(_sp_me=$OID awk -F'\t' -v t="$t" -v st="$OAGESTEP" -v fl="$OAGEFL" -v dm="${OCDEM:-0}" -v hs="$OHSIL" -v bp="$CWBP" 'BEGIN {me = ENVIRON["_sp_me"]} hs > 0 && $1 != me && t - $4 > hs {next} {c = $2; if (dm == 1 && c == 1) c = 9; else if (c > fl) {c = c - int((t - $3) / st); if (c < fl) c = fl}; if (bp != "" && match($7, /#[0-9]+/) && substr($7, RSTART + 1, RLENGTH - 1) == bp) c = 0; print c "\t" $3 "\t" $1}' "$OWF" | LC_ALL=C sort -t$'\t' -k1,1n -k2,2n -k3,3 \
      | _sp_me=$OID awk -F'\t' -v t="$t" 'BEGIN {me = ENVIRON["_sp_me"]} NR == 1 {hd = $3; hc = $1; hw = t - $2} $3 == me {rk = NR; mc = $1} END {print hc "\037" hw "\037" rk "\037" mc "\037" hd}')
    IFS=$'\037' read -r OHEADC OHEADW ORANK OMEC OHEAD <<< "$r"; }
  ord_is_head() { [ "$OHEAD" = "$OID" ]; }
  # rr/ORDERED-K (above). ord_tlhint: a recorded hint names a check-tests-lane row (the TLKIND hint test; SLOTPICK_KIND unknown).
  # ord_tlfull: TL-CAP is on and both hosts' tests-lane counts, read by this call, are at or over it. ord_r1: the caller's place
  # among the waiters the caps allow (same age-up and sort as ord_upsert, on the list it wrote; builtins per waiter).
  ord_tlhint() { [[ " $1 " =~ check-tests-lane|[[:space:]]l[0-9]+(tl|lt)[a-z]{0,3}[0-9]{4,6}[a-z]?[[:space:]]|[[:space:]]crall-[0-9a-f]{8}[[:space:]] ]] && ! [[ " $1 " =~ [[:space:]]tlscope=none[[:space:]] ]]; }
  ord_tlfull() { [ "${TLCAP:-0}" -gt 0 ] && [ -n "${TLC[worker_a]:-}" ] && [ -n "${TLC[worker_b]:-}" ] && [ "${TLC[worker_a]}" -ge "$TLCAP" ] && [ "${TLC[worker_b]}" -ge "$TLCAP" ]; }
  ord_r1() { local c e id h n=0 hc=
    while IFS=$'\037' read -r c e id h; do
      if [ "$id" = "$OID" ]; then [ -n "$hc" ] || hc=$c; [ $(( n + 1 )) -le "$ORDK" ] && [ "$c" = "$hc" ]; return; fi
      ord_tlhint "$h" && continue
      n=$(( n + 1 )); [ -n "$hc" ] || hc=$c; [ "$n" -ge "$ORDK" ] && return 1
    done < <(_sp_me=$OID awk -F'\t' -v t="$OUPT" -v st="$OAGESTEP" -v fl="$OAGEFL" -v dm="${OCDEM:-0}" -v hs="$OHSIL" -v bp="$CWBP" 'BEGIN {me = ENVIRON["_sp_me"]} hs > 0 && $1 != me && t - $4 > hs {next} {c = $2; if (dm == 1 && c == 1) c = 9; else if (c > fl) {c = c - int((t - $3) / st); if (c < fl) c = fl}; if (bp != "" && match($7, /#[0-9]+/) && substr($7, RSTART + 1, RLENGTH - 1) == bp) c = 0; print c "\037" $3 "\037" $1 "\037" $7}' "$OWF" | LC_ALL=C sort -t$'\037' -k1,1n -k2,2n -k3,3)
    return 1; }
  ord_may_pick() { [ -n "$CWX" ] && return 0; ord_is_head && return 0
    [ -n "${FILLON:-}" ] && [[ "${ORANK:-}" =~ ^[0-9]+$ ]] && [ "$ORANK" -ge 1 ] && [ "$ORANK" -le "${FFTOT:-0}" ] && { say "FILL: rank $ORANK is within the $FFTOT free slot(s): may pick (rr/FILL-FREE)"; return 0; }   # L6 23 Dec FILL-FREE (herd cut above): class order kept, the first FFTOT ranks fill the free slots
    [ -n "$ORDR1" ] && ord_tlfull && { ord_r1; return; }
    [ "$ORDK" -gt 1 ] && [[ "${ORANK:-}" =~ ^[0-9]+$ ]] && [ "$ORANK" -le "$ORDK" ] && [ -n "${OHEADC:-}" ] && [ "${OMEC:-}" = "$OHEADC" ]; }   # the pick-or-WAIT gate only
  ord_drop() { [ -r "$OWF" ] || return 0; _sp_me=$OID awk -F'\t' 'BEGIN {me = ENVIRON["_sp_me"]} $1 != me' "$OWF" > "$OWF.tmp.$$" && mv "$OWF.tmp.$$" "$OWF"
    [ -n "$OHINT" ] && [ -r "$OFAF" ] && { _sp_k=$OHINT awk -F'\t' 'BEGIN {k = ENVIRON["_sp_k"]} $1 != k' "$OFAF" > "$OFAF.tmp.$$" && mv "$OFAF.tmp.$$" "$OFAF"; }; return 0; }
  # AGING first-ask (above). ord_fa_take <now>: print the enq for a NEW waiter line (the hint's <first> if its line left the list at
  # most OFAGAP ago, else <now>) and record "<hint> <first> <now>"; entries untouched for 24 h are dropped. ord_fa_left <now>
  # <hint>...: stamp <last> = now on the entries of lines the prune removed. Under the ledger lock (ord_upsert's callers hold it).
  ord_fa_take() { local t=$1 f; [ -n "$OHINT" ] || { echo "$t"; return; }
    f=$( [ -r "$OFAF" ] && _sp_k=$OHINT awk -F'\t' -v t="$t" -v g="$OFAGAP" 'BEGIN {k = ENVIRON["_sp_k"]} $1 == k && $2 ~ /^[0-9]+$/ && $3 ~ /^[0-9]+$/ && t - $3 <= g && $2 <= t {print $2; exit}' "$OFAF")
    [ -n "$f" ] || f=$t
    { [ -r "$OFAF" ] && _sp_k=$OHINT awk -F'\t' -v t="$t" 'BEGIN {k = ENVIRON["_sp_k"]} $1 != k && $3 ~ /^[0-9]+$/ && t - $3 < 86400' "$OFAF"; printf '%s\t%s\t%s\n' "$OHINT" "$f" "$t"; } > "$OFAF.tmp.$$" && mv "$OFAF.tmp.$$" "$OFAF"
    echo "$f"; }
  ord_fa_left() { local t=$1; shift; [ -r "$OFAF" ] || return 0
    printf '%s\n' "$@" | awk -F'\t' -v t="$t" -v OFS='\t' 'NR == FNR {g[$0] = 1; next} ($1 in g) {$3 = t} 1' - "$OFAF" > "$OFAF.tmp.$$" && mv "$OFAF.tmp.$$" "$OFAF"; }
  ord_wait() { local t; t=$(date +%s); [ $(( t - OLW )) -ge "$OWLOG" ] || return 0
    say "WAIT: head is $OHEAD (class $OHEADC, waiting ${OHEADW}s); you are $OID (class $OMEC), ${ORANK}th (ordered picker)${OCRIT:+; critical}${OCDEM:+; the last start was critical: an ordinary row goes next}"
    _sp_me=$OID awk -F'\t' -v OFS='\t' -v t="$t" 'BEGIN {me = ENVIRON["_sp_me"]} $1 == me {$6 = t} 1' "$OWF" > "$OWF.tmp.$$" && mv "$OWF.tmp.$$" "$OWF"; }
fi
# L6 9 Dec 12:4xZ (observer ruling via XO, step B, the herd cut; -54 12:20-12:30Z: about 1,250 WAIT answers and 7 picks in 10 min,
# the heads got no answers of their own behind the flock herd): a caller already listed in the waiters at rank SLOTPICK_HERD_RANK
# (11) or worse, listed with the class it has now, whose own "seen" is under SLOTPICK_HERD_SEEN_S (300 s, half of OSTALE) old, is
# answered WAIT at once from an UNLOCKED read of the waiters file: no host read, no lock, no pick, no ledger or waiters write (one
# answers-log line). Anyone else (not listed, rank 1-10, seen 300 s or older, class changed) goes on to the lock and upserts as
# before, so a waiter's "seen" is refreshed at least every 300 s and the 600 s prune never drops a live waiter. The rank is the one
# ord_upsert computes (the same prune rule, the class-4/5 age-up, the same sort). PACE and LOAD-HOLD are unchanged.
FILLB=; [ -r "$(dirname "$0")/FILL-FREE" ] && FILLB=$(awk '$1 ~ /^[0-9]+(\.[0-9]+)?$/ {print $1; exit}' "$(dirname "$0")/FILL-FREE" 2>/dev/null)   # L6 23 Dec FILL-FREE (below)
if [ -n "$ORD" ] && [ -r "$OWF" ] && { [ -z "$CWME" ] || [ -z "$CWBP" ]; }; then   # CRIT-WINDOW BURST: a burst caller (CWME, under its cap) skips the herd cut
  OHS=${SLOTPICK_HERD_SEEN_S:-$(( OSTALE / 2 ))}; [[ "$OHS" =~ ^[0-9]+$ ]] || OHS=300; OHR=${SLOTPICK_HERD_RANK:-11}; [[ "$OHR" =~ ^[0-9]+$ ]] || OHR=11
  # L6 23 Dec (Captain 23:47-23:49Z via optimiser + observer + XO: "every slot used 100% of the time until the queue clears", "start by
  # filling them all, and only then back off if there is CPU pressure"): rr/FILL-FREE (ABSENT = off, exactly as before) holds one
  # number, the load5 brake (144 = 3 x 48 cores). With it present, the free-slot count the last locked pick saw (rr/.slotpick-free,
  # "<epoch> <free>", at most 120 s old) widens the herd rank: ranks 1..free reach the lock, so a waiter past rank 11 can take a
  # free slot. Undo: rm rr/FILL-FREE.
  if [ -n "$FILLB" ]; then _ffe=; _ffn=; [ -r "$(dirname "$0")/.slotpick-free" ] && read -r _ffe _ffn < "$(dirname "$0")/.slotpick-free"
    [[ "${_ffe:-}${_ffn:-}" =~ ^[0-9]+$ ]] && [ $(( $(date +%s) - _ffe )) -le 120 ] && [ "$_ffn" -ge "$OHR" ] && OHR=$(( _ffn + 1 )); fi
  # rr/ORDERED-K: ranks 1..K always reach the gate under the lock; and for a caller that is not a tests-lane row the rank here
  # leaves out the tests-lane waiters (rule 1 may skip them once the hosts are read), so it never answers unlocked a caller
  # that could be among the first K waiters the caps allow. A tests-lane caller keeps the plain rank (if the cap is full it is
  # refused itself; if not, no waiter is skipped).
  _hx=; if [ -n "$ORDR1" ]; then [ "$ORDK" -gt 1 ] && [ "$OHR" -le "$ORDK" ] && OHR=$(( ORDK + 1 )); _hx=1; [ "${SLOTPICK_KIND:-}" = tests-lane ] && _hx=
    [[ " ${SLOTPICK_TAGHINT:-} " =~ check-tests-lane|[[:space:]]l[0-9]tl[0-9]{4,6}[a-z]?[[:space:]] ]] && ! [[ " ${SLOTPICK_TAGHINT:-} " =~ [[:space:]]tlscope=none[[:space:]] ]] && _hx=; fi
  _ht=$(date +%s); _hl=(); _hmc=; _hms=; _hld=(); _hcr=
  while IFS=$'\t' read -r id c e sn pd lw h; do [ -n "$id" ] || continue
    [[ "$c$e$sn$pd" =~ ^[0-9]+$ ]] || continue; [ "$sn" -ge $(( _ht - OSTALE )) ] || continue; [ -d "/proc/$pd" ] || continue
    [ "$id" = "$OID" ] && { _hmc=$c; _hms=$sn; }
    cc=$c; if [ "$c" -gt "$OAGEFL" ]; then cc=$(( c - (_ht - e) / OAGESTEP )); [ "$cc" -ge "$OAGEFL" ] || cc=$OAGEFL; fi; _hl+=("$cc"$'\t'"$e"$'\t'"$id")
    [ -n "$OCRON" ] && { [ "$c" = 1 ] && { cc=9; _hcr=1; }; _hld+=("$cc"$'\t'"$e"$'\t'"$id"); }   # critical order: the same list with the anti-starvation demotion
    [ -n "$_hx" ] && [ "$id" != "$OID" ] && ord_tlhint "$h" && { _hl[-1]+=$'\tT'; [ -n "$OCRON" ] && _hld[-1]+=$'\tT'; }   # rr/ORDERED-K: a tests-lane waiter, left out of the herd rank below
  done < "$OWF"
  # L6 13 Dec (Captain 22:45 AEDT 'Yes, build it', XO): critical-row start order. The herd cut reads no lock, so it cannot know
  # for sure whether the next start is demoted (ord_lc_read): with a critical waiter listed, the rank is taken in BOTH orders
  # (plain, and critical rows demoted) and the better one decides. So it never answers WAIT-UNLOCKED to a caller that would be
  # the head (or among the first K) in either order: the critical head, and the ordinary head that takes the start after a
  # critical one, always reach the lock.
  [ -n "$_hcr" ] || _hld=()
  if [ -n "$_hmc" ] && [ "$_hmc" = "$OCLS" ] && [ $(( _ht - _hms )) -lt "$OHS" ]; then
    if [ -n "$_hx" ]; then _hrn=; IFS=$'\037' read -r _hrk _hrn <<< "$(printf '%s\n' "${_hl[@]}" | LC_ALL=C sort -t$'\t' -k1,1n -k2,2n -k3,3 | _sp_me=$OID awk -F'\t' 'BEGIN {me = ENVIRON["_sp_me"]} $4 != "T" {n++} $3 == me {print NR "\037" n; exit}')"
      if [ ${#_hld[@]} -gt 0 ]; then IFS=$'\037' read -r _hrk2 _hrn2 <<< "$(printf '%s\n' "${_hld[@]}" | LC_ALL=C sort -t$'\t' -k1,1n -k2,2n -k3,3 | _sp_me=$OID awk -F'\t' 'BEGIN {me = ENVIRON["_sp_me"]} $4 != "T" {n++} $3 == me {print NR "\037" n; exit}')"
        [ "${_hrn2:-0}" -lt "${_hrn:-0}" ] && _hrn=$_hrn2; fi   # the better rank in either order decides (the text keeps the plain rank)
    else _hrn=
    _hrk=$(printf '%s\n' "${_hl[@]}" | LC_ALL=C sort -t$'\t' -k1,1n -k2,2n -k3,3 | _sp_me=$OID awk -F'\t' 'BEGIN {me = ENVIRON["_sp_me"]} $3 == me {print NR; exit}')
      if [ ${#_hld[@]} -gt 0 ]; then _hrk2=$(printf '%s\n' "${_hld[@]}" | LC_ALL=C sort -t$'\t' -k1,1n -k2,2n -k3,3 | _sp_me=$OID awk -F'\t' 'BEGIN {me = ENVIRON["_sp_me"]} $3 == me {print NR; exit}')
        _hrn=$_hrk; [ "${_hrk2:-0}" -lt "${_hrk:-0}" ] && _hrn=$_hrk2; fi; fi   # the better rank in either order decides (the text keeps the plain rank)
    if [ "${_hrn:-${_hrk:-0}}" -ge "$OHR" ]; then   # rr/ORDERED-K: _hrn, the rank without the tests-lane waiters, decides; the text keeps the plain rank
      echo "slotpick: WAIT-UNLOCKED: you are $OID (class $OCLS), ${_hrk}th, seen $(( _ht - _hms ))s ago: no lock, no pick, no write (herd cut; retry next round)" >&2
      alog WAIT-UNLOCKED:; [ "${SLOTPICK_HOLD_OK:-0}" = 1 ] && echo HOLD; exit 4; fi; fi
fi
# HOLD's stdout: unchanged unless the ordered head asked for the fast poll
ord_holdout() { [ "${SLOTPICK_HOLD_OK:-0}" = 1 ] || return 0
  if [ -n "$ORD" ] && [ "${OFAST:-}" = 1 ] && [ "${SLOTPICK_FASTPOLL_OK:-0}" = 1 ]; then echo HOLD-FASTPOLL; else echo HOLD; fi; }
# Build-train session 11 Dec 2026 (the observer's load-cache ruling; STAGED): SLOTPICK-SAMPLE. OFF unless rr/SLOTPICK-SAMPLE
# exists beside this script or the caller sets SLOTPICK_SAMPLE=1 (SLOTPICK_SAMPLE=0 forces it off). On, a host's read comes
# from the train's load sampler (load-sampler.sh with LOAD_SAMPLER_PICKREAD_EVERY set) instead of an ssh call, ONLY when
# its file <SLOTPICK_SAMPLE_DIR>/picker-read-<host>.latest
#   SAMPLE v=1 host=<host> t=<epoch taken just before the sampler's ssh call>
#   SLOT <slot> <HOLDER+WAITING lines> <deps entries> <holder since_utc as an epoch, or ->     (one per slot of the host)
#   <the read's other lines exactly as this script's read prints them: HOSTLOAD, TLCOUNT, ..., SLOTPICK-READ-OK>
# names this host, is at most 30 s old by its own t (SLOTPICK_SAMPLE_MAX_AGE may only LOWER the 30), is not from the future,
# ends with SLOTPICK-READ-OK, has a well-formed line for EVERY slot this call reads on the host, and the caller is not a
# check-tests-lane-class launch while TL-CAP is on (its own TL-CAP count is always read live; SLOTPICK_SAMPLE_TL_LIVE=0
# lifts that). Otherwise the host is read over ssh exactly as before. The sample is turned into the very text the ssh read
# returns (this call's slots in this call's order, the holder age computed now from since_utc as the host does, the other
# lines verbatim), so every rule below reads the same variables with the same meaning; a pick made since the sample is
# already counted by the 90 s ledger count in score() (30 < 90), as for a live read. The timing line's src= says, per host
# (worker_a/worker_b): s<age in s> (the sample), L (read live: switch off), Lmiss, Lold, Lfut, Lbad, Lhost, Lslot (the
# sample was refused for that reason) or Ltl (a capped tests-lane caller), - (host not read). Undo: rm rr/SLOTPICK-SAMPLE.
SPS=; [ "${SLOTPICK_SAMPLE:-}" != 0 ] && { [ "${SLOTPICK_SAMPLE:-}" = 1 ] || [ -e "$_v3d/SLOTPICK-SAMPLE" ]; } && SPS=1
SPSD=${SLOTPICK_SAMPLE_DIR:-/home/reviewer/train-v3}; SPSM=30
[[ "${SLOTPICK_SAMPLE_MAX_AGE:-}" =~ ^[0-9]{1,2}$ ]] && [ "$((10#$SLOTPICK_SAMPLE_MAX_AGE))" -lt 30 ] && SPSM=$((10#$SLOTPICK_SAMPLE_MAX_AGE))
_spstl=; if [ -n "$SPS" ] && [ "${SLOTPICK_SAMPLE_TL_LIVE:-1}" != 0 ]; then   # the TL-CAP test below (TLCAP, TLKIND), made early
  _spsc=$(awk 'NF && $1 !~ /^#/ {print $1; exit}' "$(dirname "$0")/TL-CAP" 2>/dev/null); [[ "${_spsc:-}" =~ ^[0-9]+$ ]] || _spsc=0
  [ "${SLOTPICK_KIND:-}" = tests-lane ] && _spstl=1
  [[ " ${SLOTPICK_TAGHINT:-} " =~ check-tests-lane|[[:space:]]l[0-9]tl[0-9]{4,6}[a-z]?[[:space:]] ]] && _spstl=1
  [[ " ${SLOTPICK_TAGHINT:-} " =~ [[:space:]]tlscope=none[[:space:]] ]] && [ "${SLOTPICK_KIND:-}" != tests-lane ] && _spstl=
  [ "$_spsc" -gt 0 ] || _spstl=; fi
sps_read() { local h=$1 f="$SPSD/picker-read-$1.latest" l t n x a o= r= v; local -A m=()
  [ -r "$f" ] && [ -f "$f" ] || { _spsr=Lmiss; return 1; }
  mapfile -t _spsl 2>/dev/null < "$f" || { _spsr=Lbad; return 1; }
  [[ "${_spsl[0]:-}" =~ ^SAMPLE\ v=1\ host=([a-z0-9]+)\ t=([0-9]{1,11})$ ]] || { _spsr=Lbad; return 1; }
  [ "${BASH_REMATCH[1]}" = "$h" ] || { _spsr=Lhost; return 1; }
  t=${BASH_REMATCH[2]}; n=$EPOCHSECONDS
  [ "$t" -le "$n" ] || { _spsr=Lfut; return 1; }
  [ $(( n - t )) -le "$SPSM" ] || { _spsr=Lold; return 1; }
  [ "${#_spsl[@]}" -ge 3 ] && [ "${_spsl[-1]}" = SLOTPICK-READ-OK ] || { _spsr=Lbad; return 1; }
  for l in "${_spsl[@]:1}"; do
    if [[ "$l" =~ ^SLOT\ ([a-z0-9]{1,2})\ ([0-9]+)\ ([0-9]+)\ ([0-9]{1,11}|-)$ ]]; then m[${BASH_REMATCH[1]}]="${BASH_REMATCH[2]} ${BASH_REMATCH[3]} ${BASH_REMATCH[4]}"
    elif [[ "$l" == "SLOT "* ]]; then _spsr=Lbad; return 1
    else r+="$l"$'\n'; fi; done
  for x in "${mine[@]}"; do [ -n "${m[$x]:-}" ] || { _spsr=Lslot; return 1; }
    v=(${m[$x]}); if [ "${v[2]}" = - ]; then a=-1; else a=$(( (n - v[2]) / 60 )); fi; o+="$x ${v[0]} ${v[1]} $a"$'\n'; done
  out=$o${r%$'\n'}; _spsr=s$(( n - t )); return 0; }
_spt_r0=$EPOCHREALTIME   # SLOTPICK-TIMING: host reads start
for host in worker_a worker_b; do   # worker_c terminated (Captain 2 Dec 21:36 AEDT)
  mine=(); for x in "${L[@]}"; do [ "$(host_of "$x")" = "$host" ] && mine+=("$x"); done
  [ ${#mine[@]} -gt 0 ] || continue
  # L9 2 Dec (XO 02:57): a slot with NO lock file is EMPTY (count 0; the queue tool removes it when nobody holds or waits),
  # never invisible: before this, worker_b's empty slots were skipped and held slot B won the ties on letter order.
  # The read must end with SLOTPICK-READ-OK; a failed read is retried once, then a loud WARN names the host (never a silent drop).
  # L6 22 Dec, XO/Captain pending: a HOLDER line whose lock has no live holder (no entry for the file's dev:inode in
  # /proc/locks, the check build-vm-queue.sh status uses) is a dead row's leftover: read it as free (age -1, count = WAITING
  # lines only). Before this, 7 worker_b slots sat skipped 215-356 min as 'held over 45 min' after their rows were reaped:
  # the age came from the dead line's since_utc text, and the queue edit that drops such a line (build-vm-queue.sh:76) never
  # came because the picker skipped the slot. A live holder still reads its real age and is still skipped past SLOTPICK_STALE_MIN.
  # Optimiser 25 Dec 2026 (L6's slot t, 02:20Z): /proc/locks comes in several reads and an entry can be missed while other locks
  # change, so one look can call a live holder dead and hand its slot to a second row (six auto-one rows in three days). Dead only
  # when three looks 0.1 s apart all miss it.
  rcmd="for x in ${mine[*]}; do f=~/locks/BUILD-VM-IN-USE-\${x^^}.lock; c=0; [ -e \$f ] && c=\$(grep -cE '^(HOLDER|WAITING)' \$f); a=-1; h=\$(grep -m1 '^HOLDER' \$f 2>/dev/null | grep -o 'since_utc\":\"[^\"]*' | cut -d'\"' -f3); if [ -n \"\$h\" ] && ! { d=\$(stat -c %d \$f); k=\$(printf '%02x:%02x:%s' \$(( (d >> 8) & 0xfff )) \$(( (d & 0xff) | ((d >> 12) & 0xfff00) )) \$(stat -c %i \$f)); g=1; for q in 1 2 3; do awk -v k=\"\$k\" '\$2 != \"->\" && \$6 == k {g=1} END {exit !g}' /proc/locks && { g=0; break; }; [ \$q = 3 ] || sleep 0.1; done; [ \$g = 0 ]; }; then h=; c=\$(grep -c '^WAITING' \$f); fi; [ -n \"\$h\" ] && a=\$(( (\$(date +%s) - \$(date -d \"\$h\" +%s 2>/dev/null || date +%s)) / 60 )); echo \$x \$c \$(ls ~/review_lane-\$x/remote-target-l6/debug/deps 2>/dev/null | wc -l) \$a; done; if [ -r ~/.slotpick-hostload ]; then cat ~/.slotpick-hostload; else echo HOSTLOAD \$(cut -d' ' -f1 /proc/loadavg) \$(nproc) \$(vmstat 1 2 | tail -n 1 | awk '{print \$16}') \$(cut -d' ' -f2 /proc/loadavg); fi; n=0; for f in \$(find ~/review_lane/detached -maxdepth 1 -name '*.sh' -mmin -\${TLWIN:-300} 2>/dev/null); do grep -q check-tests-lane \$f || continue; grep -q DETACHED-END \${f%.sh}.log 2>/dev/null || n=\$((n+1)); done; echo TLCOUNT \$n; echo SLOTPICK-READ-OK"
  _spsr=L; out=; [ -n "$SPS" ] && { if [ -n "$_spstl" ]; then _spsr=Ltl; else sps_read "$host"; fi; }   # SLOTPICK-SAMPLE (above)
  if [ "${_spsr:0:1}" != s ]; then
  out=$(timeout 40 bash "$BH" "$host" run "$rcmd" 2>/dev/null) || true
  grep -qx SLOTPICK-READ-OK <<< "$out" || { out=$(timeout 40 bash "$BH" "$host" run "$rcmd" 2>/dev/null) || true; }
  grep -qx SLOTPICK-READ-OK <<< "$out" || { say "WARN: could not read $host's slot queues (2 tries); its slots ${mine[*]} are NOT scored this pick"; out=; }
  fi; printf -v "_spsr_$host" %s "$_spsr"
  [ -n "$_v3sh" ] && printf -v "_v3o_$host" %s "$out"   # v3 shadow: this call's own reading of the host, handed to the engine (no second ssh)
  while read -r x c w a; do [[ "$x" =~ ^[a-z0-9]{1,2}$ && "$c" =~ ^[0-9]+$ ]] && { N[$x]=$c; W[$x]=${w:-0}; A[$x]=${a:--1}; }; done <<< "$out"
  # L9 2 Dec 00:4xZ (XO MAJOR, worker_b jam: load 247 on 96 cores, iowait 63%): a host over SLOTPICK_HOT_LOAD_X10/10 (1.3) x its
  # cores, or at SLOTPICK_HOT_IOWAIT (20)% iowait or more, is HOT; a DB row's score there gets +SLOTPICK_HOT_MIN (600) min.
  read -r _ hl hn hw h5 <<< "$(grep -m1 '^HOSTLOAD ' <<< "$out")"
  read -r _ tlc <<< "$(grep -m1 '^TLCOUNT ' <<< "$out")"; [[ "${tlc:-}" =~ ^[0-9]+$ ]] && TLC[$host]=$tlc   # tests-lane rows resident (TL-CAP)
  [[ "${h5:-${hl:-}}" =~ ^[0-9]+(\.[0-9]+)?$ ]] && L5[$host]=${h5:-$hl}   # 5-min load (a 4-field HOSTLOAD stub: its load)
  if [[ "${hn:-}" =~ ^[0-9]+$ && "${hw:-}" =~ ^[0-9]+$ ]] && awk -v l="${hl:-0}" -v n="$hn" -v w="$hw" -v x="${SLOTPICK_HOT_LOAD_X10:-13}" -v iw="${SLOTPICK_HOT_IOWAIT:-20}" 'BEGIN {exit !(l * 10 > n * x || w >= iw)}'; then
    HOT[$host]="load ${hl} on ${hn} cores, iowait ${hw}%"; fi
done
_spt_r1=$EPOCHREALTIME   # SLOTPICK-TIMING: host reads end
# L9 2 Dec (review MED, XO): host reads run OUTSIDE the lock (a down host takes up to 4 x 40 s); the lock covers only
# reading the ledger, scoring and writing the pick, so a burst of launches is serialised in well under a second each.
# L9 2 Dec (XO/Captain: an overloaded build host is a test-environment FAULT; L6 split: the mover holds starts, slotpick does
# not pick): a host whose 5-min load is above rr/LOAD-HOLD (one number, default 90) is not a candidate. If EVERY read host is
# above it, slotpick prints HOLD and exits 4 (XO 2 Dec: never start a row on an overloaded host): the launcher and the mover
# keep the row queued and retry each round (L6 owns that wait; L9 owns the pick), so a row is neither started nor dropped.
# Ties go to the lower-load host (score +1 on the other). Both loads are logged on every pick.
# review M2: the first non-comment field, a number (a decimal is allowed); anything else -> 90; never below 1
LH=$(awk 'NF && $1 !~ /^#/ {print $1; exit}' "$(dirname "$0")/LOAD-HOLD" 2>/dev/null); [[ "${LH:-}" =~ ^[0-9]+(\.[0-9]+)?$ ]] || LH=90
awk -v l="$LH" 'BEGIN {exit !(l < 1)}' && LH=1
# L6 13 Dec (XO, observer YES, Captain 'Yes, build it'; 4-h trial): CRIT PACING TRIAL. While rr/CRIT-PACE-TRIAL
# (SLOTPICK_CRITPACE_FILE overrides) holds a future epoch on its first non-comment line ("until <epoch>"), a critical pick (OCRIT:
# SLOTPICK_CRIT=1 under the ordered picker with the class lists retired, above) is EXEMPT from the start gap and the pick charge
# (the PACE loop below skips its test) and its load hold is 100 instead of rr/LOAD-HOLD (never lower than rr/LOAD-HOLD), for at
# most 4 exempt starts per rolling 600 s across both hosts. The count lives in $(dirname $LED)/slotpick-crit-pace
# (SLOTPICK_CRITPACE_STATE overrides; one epoch per exempt start), read for the decision and written only under the ledger lock
# (fd 9): a critical pick in the trial takes that lock HERE, before the load hold, and keeps it to its exit (the lock line below
# sees it held), so two pickers can never both take the 4th place. An exempt START is a critical pick whose host would have been
# refused by the normal rules (over rr/LOAD-HOLD, inside its start gap, or over the hold with its charges); it is counted and logged
# at the pick, one line to rr/crit-pace.log (SLOTPICK_CRITPACE_LOG overrides). A critical pick the normal rules allow anyway uses
# no place and writes no line. Its pick line is written to the ledger as always (with its CHARGE line when charge by kind is on),
# so it still counts against every later pick. The 5th inside the window, and every critical pick while the file is missing,
# unreadable, malformed or past, get the normal rules exactly as before (an unlocked first look at the count skips the early lock);
# a non-critical pick reads none of this. Undo: rm rr/CRIT-PACE-TRIAL (or let its epoch pass).
# In plain English: for 4 hours, up to 4 urgent rows per 10 minutes may start on a busy host where others would wait.
LHN=$LH; CPX=; CPLK=; _cplw=; CPN=0; declare -A CPWHY
CPS=${SLOTPICK_CRITPACE_STATE:-$(dirname "$LED")/slotpick-crit-pace}; CPL=${SLOTPICK_CRITPACE_LOG:-$(dirname "$0")/crit-pace.log}
cp_count() { CPN=$(awk -v t=$(( EPOCHSECONDS - 600 )) '$1 ~ /^[0-9]+$/ && $1 > t {n++} END {print n + 0}' "$CPS" 2>/dev/null); [[ "${CPN:-}" =~ ^[0-9]+$ ]] || CPN=0
  [ -e "$CPS" ] && ! [ -r "$CPS" ] && CPN=4; return 0; }   # a state file that exists but cannot be read: no place left (fail closed)
if [ -n "${OCRIT:-}" ] && { [ -z "$CWME" ] || [ -z "$CWBP" ]; }; then _cpw=; _cpe=   # CRIT-WINDOW BURST: a burst caller keeps rr/LOAD-HOLD
  read -r _cpw _cpe _ <<< "$(awk 'NF && $1 !~ /^#/ {print $1, $2; exit}' "${SLOTPICK_CRITPACE_FILE:-$(dirname "$0")/CRIT-PACE-TRIAL}" 2>/dev/null)"
  if [ "${_cpw:-}" = until ] && [[ "${_cpe:-}" =~ ^[0-9]{1,11}$ ]] && [ $(( 10#$_cpe )) -gt "$EPOCHSECONDS" ]; then
    cp_count; if [ "$CPN" -lt 4 ]; then exec 9>>"$LED.lock"
      if _sptf main -w "${SLOTPICK_LOCK_WAIT:-90}" 9; then CPLK=1; cp_count; [ "$CPN" -lt 4 ] && CPX=1
      else _cplw=0; fi; fi; fi; fi   # lock busy: the lock line below tries once more without waiting, then answers HOLD as before
[ -n "$CPX" ] && awk -v l="$LH" 'BEGIN {exit !(l < 100)}' && LH=100   # the critical hold for this pick (restored after the load hold)
LO=; for h in "${!L5[@]}"; do { [ -z "$LO" ] || awk -v a="${L5[$h]}" -v b="${L5[$LO]}" 'BEGIN {exit !(a < b)}'; } && LO=$h; done
OVER=; KEEP=; for h in "${!L5[@]}"; do if awk -v a="${L5[$h]}" -v t="$LH" 'BEGIN {exit !(a > t)}'; then OVER="$OVER $h"; else KEEP=1; fi; done
LOADS=; for h in worker_a worker_b; do LOADS="$LOADS $h=${L5[$h]:-?}"; done
if [ -n "$OVER" ]; then
  if [ -z "$KEEP" ] && [ "${SLOTPICK_HOLD_FALLBACK:-0}" = 1 ]; then
    # L6/XO (a): after slotdefault's 30-min HOLD wait a held row must never vanish: pick as before the hold (ties to the lower host)
    say "HOLD-FALLBACK: LOAD-HOLD $LH: load5${LOADS}; every read host is over; SLOTPICK_HOLD_FALLBACK=1 -> picking anyway (the mover places it later)"
  elif [ -z "$KEEP" ]; then say "HOLD: LOAD-HOLD $LH: load5${LOADS}; every read host is over: no start anywhere (exit 4; retry next round)"
    # review HIGH: only a caller that handles HOLD gets the word (slotdefault.sh, slot-mover.py: SLOTPICK_HOLD_OK=1); a direct caller
    # (pp-loop2.sh, wcmd lines: L6_SLOT=$(slotpick)) gets EMPTY stdout + exit 4 = "no pick, retry", never a slot named HOLD
    [ -n "$ORD" ] && { exec 9>>"$LED.lock"; _sptf load -w "${SLOTPICK_LOCK_WAIT:-90}" 9 && { cw_lk; ord_upsert; }; }
    _sptw=LOAD-HOLD; alog "HOLD:$_sptw"; [ "${SLOTPICK_HOLD_OK:-0}" = 1 ] && echo HOLD; exit 4
  else for x in "${L[@]}"; do hx=$(host_of "$x"); [[ " $OVER " == *" $hx "* ]] && unset "N[$x]"; done
    say "LOAD-HOLD $LH: load5${LOADS}; over:${OVER}"; fi; fi
# L6 13 Dec (XO, observer YES, Captain 'Yes, build it'; 4-h trial): an exempt critical pick had the hold 100 above; from here it
# compares the normal hold again, so the PACE loop can record what the pick is exempt from (CPWHY) instead of refusing the host.
[ -n "$CPX" ] && LH=$LHN
# L6 5 Dec 22:2xZ (STAGED, measurement A/B: check-tests-lane rows peak 51-59 min after their pick, which the 300 s charge never sees;
# the hosts that went over tonight ran 8 at once). rr/TL-CAP holds N (first number; absent, 0 or unreadable = off, which is today).
# A check-tests-lane-class launch (SLOTPICK_KIND=tests-lane, or a hint naming check-tests-lane or an l<N>tl<PR> tag) is not started
# on a host that already has N such rows resident (row scripts under ~/review_lane/detached from the last 300 min with no
# DETACHED-END). A host whose count cannot be read counts as full (fail closed). Every other kind is unaffected.
TLCAP=$(awk 'NF && $1 !~ /^#/ {print $1; exit}' "$(dirname "$0")/TL-CAP" 2>/dev/null); [[ "${TLCAP:-}" =~ ^[0-9]+$ ]] || TLCAP=0
TLKIND=; [ "${SLOTPICK_KIND:-}" = tests-lane ] && TLKIND=1
[[ " ${SLOTPICK_TAGHINT:-} " =~ check-tests-lane|[[:space:]]l[0-9]tl[0-9]{4,6}[a-z]?[[:space:]] ]] && TLKIND=1
# L6 9 Dec 06:3xZ (observer order via XO): a tests-lane row whose scope plan runs no crate (nltl npick hint "<tag> tlscope=none #PR",
# /tmp/lane_six/nltl.inc) is not a whole-suite row: it is not capped. An explicit SLOTPICK_KIND=tests-lane still is.
[[ " ${SLOTPICK_TAGHINT:-} " =~ [[:space:]]tlscope=none[[:space:]] ]] && [ "${SLOTPICK_KIND:-}" != tests-lane ] && TLKIND=
if [ "$TLCAP" -gt 0 ] && [ -n "$TLKIND" ]; then TLOVER=; TLKEEP=
  for h in worker_a worker_b; do hs=0; for x in "${L[@]}"; do [ -n "${N[$x]:-}" ] && [ "$(host_of "$x")" = "$h" ] && { hs=1; break; }; done; [ $hs = 1 ] || continue
    if [ -z "${TLC[$h]:-}" ] || [ "${TLC[$h]}" -ge "$TLCAP" ]; then TLOVER="$TLOVER $h(${TLC[$h]:-unread}/$TLCAP)"
      for x in "${L[@]}"; do [ "$(host_of "$x")" = "$h" ] && unset "N[$x]"; done; else TLKEEP=1; fi; done
  if [ -n "$TLOVER" ] && [ -z "$TLKEEP" ]; then say "HOLD: TL-CAP:$TLOVER: every host already runs its check-tests-lane rows; no start (exit 4; retry next round)"
    [ -n "$ORD" ] && { exec 9>>"$LED.lock"; _sptf tl -w "${SLOTPICK_LOCK_WAIT:-90}" 9 && { cw_lk; ord_upsert; }; }
    _sptw=TL-CAP; alog "HOLD:$_sptw"; [ "${SLOTPICK_HOLD_OK:-0}" = 1 ] && echo HOLD; exit 4
  elif [ -n "$TLOVER" ]; then say "TL-CAP:$TLOVER: no more check-tests-lane rows there"; fi; fi
# Build-train session 10 Dec (performance only; the decisions are unchanged): host_of's answer for every default slot and
# this call's candidates, worked out ONCE here, before the lock, by host_of itself in one subshell. The PACE loop and the
# scoring below look a slot up in this map (hof) instead of starting a process per ledger line and per slot. A slot not in
# the map, and every 3[a-x] (whose host_of refuses on stderr), still goes through host_of, so every answer and every
# stderr line is as before.
declare -A _HM _PR _LG; while read -r _hk _hh; do _HM[$_hk]=$_hh; done < <(for _hk in b c d e f g h i j k l m n o p q r s t u v w x y z a 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g 1b 1c 1d 1e "${L[@]}"; do case $_hk in 3[a-x]) continue;; esac; printf '%s ' "$_hk"; host_of "$_hk"; done)
hof() { if [[ "$1" =~ ^[a-z0-9]{1,2}$ ]] && [ -n "${_HM[$1]+set}" ]; then _hv=${_HM[$1]}; else _hv=$(host_of "$1"); fi; return 0; }
# L6 14 Dec (observer YES 13:52 AEDT, optimiser spec): SCHED-HOLD, a load band and a burst gap for SCHEDULED rows. Inert unless
# rr/SCHED-HOLD exists beside this script: absent, this block makes one file test, and no answer, exit code, stderr byte, ledger
# line or file differs. Its first non-comment word: "live" holds; "record" never holds and logs one "SCHED-HOLD record: would hold
# <hint> (<reason>)" line (say: stderr and ledger) where live would hold; anything else is treated as absent, with one warning line
# (scheduled rows only). A SCHEDULED row (sched_class) has a tag that starts "cr" and contains "sched" (crsched-..., crschedi-...,
# crschedgg2d4f-...) or starts "gatedcrsched" (the tag is the hint's first word, or its second after a "queue-X-<kind>.sh" word).
# v2: a tag starting "crapisched" is NOT scheduled: lc/api-one.sh already paces the API suites, and a held crapisched* row would
# keep api-one's admission for up to 2 h.
# Never scheduled: a PR row (a "#<digits>" in the hint), or a row whose PR number (a bare 4-6 digit word, or a 4-6 digit run in
# the tag before its first "-") or tag prefix (a non-numeric first field, "tag:" optional) is listed in rr/crit-prs.txt: release
# evidence is never held (a crit-prs.txt that exists but cannot be read holds nothing). SLOTPICK_CRIT=1 does NOT exempt
# (observer 14 Dec 12:42 AEDT: a launcher could set it on its own scheduled row). Live, under the ledger lock (fd 9), before the
# waiter upsert (sched_gate):
#  band: a scheduled row is offered only the hosts whose load5 (the L5 read LOAD-HOLD uses) is under SLOTPICK_SCHED_LOAD (55); an
#   unread load counts as over. Once its first ask (<first> of its rr/slotpick-first-ask.tsv entry) is SLOTPICK_SCHED_DEADLINE_S
#   (7200) old, neither the band nor the burst gap holds it (v2): it is treated exactly as an unscheduled row (no hold, no
#   record line, but it still writes the SCHED-START marker (v2b, observer 14:27 AEDT: a late heavy start still spaces the rows behind it); its first-ask entry is still deleted at its pick, as ord_drop does).
#  burst: at most ONE scheduled start per SLOTPICK_SCHED_GAP_S (300) across both hosts, read from the ledger's "# <t> SCHED-START
#   <slot> <hint>" lines (written, record or live, after the unchanged pick line of each scheduled pick, before or past its deadline).
# A held row gets the LOAD-HOLD answer (exit 4; stdout HOLD for SLOTPICK_HOLD_OK=1). It is taken OFF the waiter list, so a held
# scheduled head never makes every other row WAIT, and its first-ask entry is kept with <last> stamped now, so the deadline and
# the aging (ord_fa_take) still count from its first ask; a pick deletes the entry. LOAD-HOLD, TL-CAP (both above), the start
# gap, the pick charge and the ordered gate (below) apply exactly as before, deadline or not. The environment may only make the
# three numbers stricter (lower load, longer deadline, longer gap), and the switch, crit-prs.txt and first-ask paths have no
# override, so a launcher cannot loosen its own hold. Undo: rm rr/SCHED-HOLD.
# In plain English: scheduled suites start only on a quiet host, at most one every 5 minutes, and after 2 hours of waiting they
# start like any other row.
SHM=; SHS=; SHK=; SHP=
sched_class() { local w p h=" $1 " f=$2 s
  read -r w p _ <<< "$1"; case $w in queue-X-*.sh) w=${p:-};; esac
  case $w in crapisched*) return 1;; gatedcrsched*|cr*sched*) ;; *) return 1;; esac   # v2: crapisched* is not scheduled (above)
  [[ "$h" =~ \#[0-9]+ ]] && return 1
  [ -e "$f" ] || return 0
  [ -r "$f" ] || return 1
  s=${w%%-*}; p=$( { grep -oE '[0-9]+' <<< "$s"; tr ' ' '\n' <<< "$1"; } | grep -xE '[0-9]{4,6}' | tr '\n' ' ')
  _sc_w=$w _sc_p=" $p " awk 'BEGIN {w = ENVIRON["_sc_w"]; p = ENVIRON["_sc_p"]} NF && $1 !~ /^#/ {e = $1; sub(/^tag:/, "", e); if (e == "") next
    if (e ~ /^[0-9]+$/) {if (index(p, " " e " ") > 0) f = 1} else if (index(w, e) == 1) f = 1} END {exit !f}' "$f" 2>/dev/null && return 1
  return 0; }
if [ -e "$(dirname "$0")/SCHED-HOLD" ]; then
  SHK=${SLOTPICK_TAGHINT:-}; SHK=${SHK//[$'\t\n']/ }
  if sched_class "$SHK" "$(dirname "$0")/crit-prs.txt"; then
    _shw=$(awk 'NF && $1 !~ /^#/ {print $1; exit}' "$(dirname "$0")/SCHED-HOLD" 2>/dev/null)
    case "$_shw" in live|record) SHM=$_shw; SHS=1;; *) say "WARN: rr/SCHED-HOLD says '${_shw:0:20}', not live or record: treated as absent";; esac
  fi
  SHL=55; [[ "${SLOTPICK_SCHED_LOAD:-}" =~ ^[0-9]{1,4}(\.[0-9]+)?$ ]] && awk -v a="$SLOTPICK_SCHED_LOAD" 'BEGIN {exit !(a < 55)}' && SHL=$SLOTPICK_SCHED_LOAD
  SHD=7200; [[ "${SLOTPICK_SCHED_DEADLINE_S:-}" =~ ^[0-9]{1,9}$ ]] && [ $(( 10#$SLOTPICK_SCHED_DEADLINE_S )) -gt 7200 ] && SHD=$(( 10#$SLOTPICK_SCHED_DEADLINE_S ))
  SHG=300; [[ "${SLOTPICK_SCHED_GAP_S:-}" =~ ^[0-9]{1,9}$ ]] && [ $(( 10#$SLOTPICK_SCHED_GAP_S )) -gt 300 ] && SHG=$(( 10#$SLOTPICK_SCHED_GAP_S ))
  SHFA=$(dirname "$0")/slotpick-first-ask.tsv
fi
sched_gate() { local t=$EPOCHSECONDS fa h hs x over= keep= lo= lsp why= txt
  fa=$( [ -r "$SHFA" ] && _sp_k=$SHK awk -F'\t' -v t="$t" 'BEGIN {k = ENVIRON["_sp_k"]} $1 == k && $2 ~ /^[0-9]+$/ && $2 <= t {print $2; exit}' "$SHFA"); [[ "${fa:-}" =~ ^[0-9]+$ ]] || fa=$t
  [ $(( t - fa )) -ge "$SHD" ] && { SHP=1; return 0; }   # v2: past the deadline, no band, no burst, no record line (above)
  if [ $(( t - fa )) -lt "$SHD" ]; then
    for h in worker_a worker_b; do hs=0; for x in "${L[@]}"; do [ -n "${N[$x]:-}" ] && hof "$x" && [ "$_hv" = "$h" ] && { hs=1; break; }; done; [ $hs = 1 ] || continue
      if [ -n "${L5[$h]:-}" ] && awk -v a="${L5[$h]}" -v b="$SHL" 'BEGIN {exit !(a < b)}'; then keep=1
      else over="$over $h(${L5[$h]:-unread})"
        [ -n "${L5[$h]:-}" ] && { [ -z "$lo" ] || awk -v a="${L5[$h]}" -v b="$lo" 'BEGIN {exit !(a < b)}'; } && lo=${L5[$h]}; fi; done
    if [ -n "$over" ] && [ -z "$keep" ]; then why=band
      if [ -z "$lo" ]; then txt="load5 unread"; elif awk -v a="$lo" -v b="$SHL" 'BEGIN {exit !(a > b)}'; then txt="load5 $lo > $SHL"; else txt="load5 $lo >= $SHL"; fi
    elif [ -n "$over" ] && [ "$SHM" = live ]; then
      for x in "${L[@]}"; do hof "$x"; [[ "$over" == *" $_hv("* ]] && unset "N[$x]"; done
      say "SCHED-HOLD $SHL: scheduled row $SHK: over:$over: those hosts are not candidates"; fi; fi
  if [ -z "$why" ]; then lsp=$(awk '$1 == "#" && $3 == "SCHED-START" && $2 ~ /^[0-9]+$/ && $2 + 0 > m {m = $2 + 0} END {print m + 0}' "$LED" 2>/dev/null)
    [[ "${lsp:-}" =~ ^[0-9]+$ ]] || lsp=0
    [ "$lsp" -gt 0 ] && [ $(( t - lsp )) -lt "$SHG" ] && { why=burst; txt="last scheduled start $(( t - lsp ))s ago < $SHG"; }; fi
  [ -n "$why" ] || return 0
  [ "$SHM" = record ] && { say "SCHED-HOLD record: would hold $SHK ($txt)"; return 0; }
  [ -n "$ORD" ] && [ -r "$OWF" ] && _sp_me=$OID awk -F'\t' 'BEGIN {me = ENVIRON["_sp_me"]} $1 != me' "$OWF" > "$OWF.tmp.$$" && mv "$OWF.tmp.$$" "$OWF"
  { [ -r "$SHFA" ] && _sp_k=$SHK awk -F'\t' -v t="$t" 'BEGIN {k = ENVIRON["_sp_k"]} $1 != k && $3 ~ /^[0-9]+$/ && t - $3 < 86400' "$SHFA"; printf '%s\t%s\t%s\n' "$SHK" "$fa" "$t"; } > "$SHFA.tmp.$$" && mv "$SHFA.tmp.$$" "$SHFA"
  say "HOLD: SCHED-HOLD: $SHK ($txt): no start (exit 4; retry next round)"
  _sptw=SCHED-HOLD; alog "HOLD:$_sptw"; [ "${SLOTPICK_HOLD_OK:-0}" = 1 ] && echo HOLD; exit 4; }
# L6 9 Dec 11:5xZ (observer YES via XO, part (b) of the ledger-lock convoy fix): on a lock timeout never pick unlocked: HOLD,
# exit 4, no pick, no ledger write. The reason (with the caller's hint, for -54's head-timeout count) goes to stderr and to the
# side file $LED.lockbusy, not the ledger: nothing is written to the ledger without its lock.
# L6 13 Dec (XO, observer YES, Captain 'Yes, build it'; 4-h trial): a critical pick in the CRIT pacing trial already holds the lock
# (CPLK, taken before the load hold); if that early take timed out, this one tries once without waiting (_cplw=0).
[ -n "$CPLK" ] || { exec 9>>"$LED.lock"; _sptf main -w "${_cplw:-${SLOTPICK_LOCK_WAIT:-90}}" 9; } || { _lbh=${SLOTPICK_TAGHINT:-nohint}; _lbh=${_lbh//[$'\t\n']/ }
  _lbm="HOLD: lock busy ${SLOTPICK_LOCK_WAIT:-90} s; no pick, no ledger write (exit 4; retry next round): $_lbh"
  echo "slotpick: $_lbm" >&2; echo "# $(date +%s) $_lbm" >> "$LED.lockbusy" 2>/dev/null
  _sptw=LOCKBUSY; alog "HOLD:$_sptw"; [ "${SLOTPICK_HOLD_OK:-0}" = 1 ] && echo HOLD; exit 4; }
[ -n "$SHS" ] && sched_gate   # L6 14 Dec SCHED-HOLD (above): under the ledger lock, before the waiter upsert
cw_lk   # CRIT-WINDOW BURST (above): session lines and the locked recount, under the ledger lock, before the waiter upsert
[ -n "$ORD" ] && ord_upsert
# L9 4 Dec (XO order; L6's measurement: worker_b admitted 4 rows in 58 s at 23:11Z and worker_a 10 in 65 s at 23:16Z, each
# on a dip of the lagging 5-min load just under the hold, ledger rr/slotpick-recent.txt). PACE, read UNDER the ledger lock so
# concurrent pickers see each other's picks: (1) a host that started a row in the last SLOTPICK_HOST_GAP_S (120) s is not a
# candidate; (2) each pick on a host in the last SLOTPICK_CHARGE_S (300 s, the 5-min load's lag) adds SLOTPICK_PICK_CHARGE (10)
# to the load the hold compares. No candidate left = the same HOLD as every host over the hold (exit 4, or HOLD with
# SLOTPICK_HOLD_OK=1: slotdefault waits 60 s and re-picks; the row never vanishes); SLOTPICK_HOLD_FALLBACK=1 picks anyway, as for
# the load hold. The pick time is re-read here (the host reads above can take minutes), so the ledger records when it was made.
now=$(date +%s)
PGAP=${SLOTPICK_HOST_GAP_S:-120}; PCHS=${SLOTPICK_CHARGE_S:-300}; PCHG=${SLOTPICK_PICK_CHARGE:-3}
# XO 3 Dec 23:3xZ (L6 MED: an idle host refilled at most 30 rows/h): below load5 SLOTPICK_GAP_FLOOR_LOAD (48, half the cores) the gap is
# SLOTPICK_HOST_GAP_LOW_S (20) s; the per-pick charge still applies (it caps an idle host near nine starts per 300 s).
PFLOOR=${SLOTPICK_GAP_FLOOR_LOAD:-48}; PGAPLO=${SLOTPICK_HOST_GAP_LOW_S:-10}
[[ "$PFLOOR" =~ ^[0-9]+(\.[0-9]+)?$ ]] || PFLOOR=48; [[ "$PGAPLO" =~ ^[0-9]+$ ]] || PGAPLO=10
[[ "$PGAP" =~ ^[0-9]+$ ]] || PGAP=120; [[ "$PCHS" =~ ^[0-9]+$ ]] || PCHS=300; [[ "$PCHG" =~ ^[0-9]+(\.[0-9]+)?$ ]] || PCHG=3
# v3 6 Dec (operator's order on the train's speed and cost; the observer's recommendation of 11:48; L6 measurement B,
# /var/tmp/lane_six/CHARGE-BY-KIND.md): the flat charge of 10 per pick is 3 to 10 times what most row kinds add in their first 10
# minutes, and it cannot see a full test-suite row at all (that is rr/TL-CAP's job). At 01:02Z it gave 2 picks against 37 PACE
# holds in a minute with 107 launchers waiting and both hosts at load5 45. rr/PICK-CHARGE-BY-KIND (ABSENT = the flat charge for
# every pick, exactly as before) holds lines "<charge> <ERE on the launch's tag hint>", first match wins, no match = the flat
# charge; and one optional line "revert-over <load5>". With the file present each pick writes "# <t> CHARGE <slot> <charge>"
# before its ledger line, and a host's effective load is load5 + the SUM of the charges of its picks in the last
# SLOTPICK_CHARGE_S. A pick with no CHARGE line (an older picker copy) counts at the flat charge. The gap, the load hold,
# TL-CAP, the ordered picker and the governor are untouched. Automatic revert: when any read host's load5 is over revert-over,
# the file is set aside (PICK-CHARGE-BY-KIND.reverted-<UTC>), one CHARGE-REVERT line is logged, and the flat charge applies
# again from this pick on. Undo by hand: rm the file.
# v3 6 Dec (operator's order; found right after the charge by kind went on, 03:15Z): above the floor the start gap is what
# limits starts, not the charge: 120 s per host means the whole fleet starts at most one row a minute while both hosts are
# over load5 48, against about 1.25 rows a minute asked for. The gap was added on 4 Dec to stop a burst on a dip of the
# lagging 5-minute load; the charge does that job and now charges each row kind what it was measured to add.
# rr/PICK-GAP (ABSENT = the 120 s gap, exactly as before): a line "gap <seconds>" sets the gap above the floor (accepted
# only from the low-load gap up to the default, else ignored), an optional line "above <load5>" (a host over that load keeps
# the default gap) and an optional line "revert-over <load5>". When any read
# host's load5 is over revert-over the file is set aside (PICK-GAP.reverted-<UTC>), one GAP-REVERT line is logged and this
# pick already uses the default gap. The gap under the floor, the charge, the load hold and TL-CAP are untouched. Undo: rm.
PGF="$(dirname "$0")/PICK-GAP"
if [ -r "$PGF" ]; then
  pgv=$(awk '$1 == "gap" && $2 ~ /^[0-9]+$/ {print $2; exit}' "$PGF" 2>/dev/null); pgr=$(awk '$1 == "revert-over" && $2 ~ /^[0-9]+(\.[0-9]+)?$/ {print $2; exit}' "$PGF" 2>/dev/null)
  pgc=$(awk '$1 == "above" && $2 ~ /^[0-9]+(\.[0-9]+)?$/ {print $2; exit}' "$PGF" 2>/dev/null)
  if [ -n "$pgv" ] && [ "$pgv" -ge "$PGAPLO" ] && [ "$pgv" -lt "$PGAP" ]; then pgo=
    if [ -n "$pgr" ]; then for h in worker_a worker_b; do
      if [ -n "${L5[$h]:-}" ] && awk -v a="${L5[$h]}" -v r="$pgr" 'BEGIN {exit !(a > r)}'; then
        mv "$PGF" "$PGF.reverted-$(date -u +%Y%m%dT%H%M%SZ)" 2>/dev/null && say "GAP-REVERT: $h load5 ${L5[$h]} is over revert-over $pgr: rr/PICK-GAP set aside; the start gap is ${PGAP}s again"
        pgo=1; break; fi; done; fi
    # L6 review (MED): the middle gap applies per host only while that host's load5 is at or under "above <load5>" (when the
    # line is given); over it the host keeps the default gap, so the faster gap adds nothing near the hold.
    [ -z "$pgo" ] && { PGAPMID=$pgv; PGAPCEIL=${pgc:-}; }
  fi
fi
# L6 20 Dec (STAGED, not installed; two starts per host per gap): rr/PICK-GAP-N (ABSENT, unreadable or not one digit 1 to 4 =
# 1, exactly as before) holds one number N. A host is held for the start gap only once it has N starts inside the gap (today
# one). So with N=2 a host with a free slot can take a second start inside the gap. The load hold with the pick charge,
# TL-CAP, the critical pace, the burst and the ordered picker are untouched: each extra start still adds its charge.
# Undo: rm rr/PICK-GAP-N
PGN=1; _pgn=; { read -r _pgn _ < "$(dirname "$0")/PICK-GAP-N"; } 2>/dev/null; [[ "${_pgn:-}" =~ ^[1-4]$ ]] && PGN=$_pgn; PGNT=; [ $PGN -gt 1 ] && PGNT=" (PICK-GAP-N $PGN)"
CBK="$(dirname "$0")/PICK-CHARGE-BY-KIND"; MYCHG=$PCHG; CBKON=; CBKREV=; CBKHIT=
if [ -r "$CBK" ]; then CBKON=1
  while read -r kc kre; do kre=${kre%%[[:space:]]#*}; kre=${kre%"${kre##*[![:space:]]}"}   # a comment starts at whitespace + "#": a regex may name "#85810" (L6 review M1)
    case "$kc" in ''|\#*) continue;; revert-over) [[ "$kre" =~ ^[0-9]+(\.[0-9]+)?$ ]] && CBKREV=$kre; continue;; esac
    [[ "$kc" =~ ^[0-9]+(\.[0-9]+)?$ ]] && [ -n "$kre" ] || continue
    [ -z "$CBKHIT" ] && [[ " ${SLOTPICK_TAGHINT:-} ${SLOTPICK_KIND:+kind:$SLOTPICK_KIND} " =~ $kre ]] && { MYCHG=$kc; CBKHIT=1; }   # a launcher's SLOTPICK_KIND (L6: tests-lane for gate()/rawgate() rows) is matched as "kind:<value>"
  done < "$CBK"
  if [ -n "$CBKREV" ]; then for h in worker_a worker_b; do
    if [ -n "${L5[$h]:-}" ] && awk -v a="${L5[$h]}" -v r="$CBKREV" 'BEGIN {exit !(a > r)}'; then
      mv "$CBK" "$CBK.reverted-$(date -u +%Y%m%dT%H%M%SZ)" 2>/dev/null && say "CHARGE-REVERT: $h load5 ${L5[$h]} is over revert-over $CBKREV: rr/PICK-CHARGE-BY-KIND set aside; the flat charge $PCHG applies again"
      CBKON=; MYCHG=$PCHG; break; fi; done; fi
fi
# L9 4 Dec (XO, release 34: #85563's rows sat ~12 min in "HOLD: PACE"): a launch whose tag hint (SLOTPICK_TAGHINT, from
# slotdefault.sh) names a PR in rr/PRIO-PRS.txt (first field, digits not part of a longer number; 40-hex shas ignored) skips
# the start gap and the pick charge. LOAD-HOLD above still applies. The pick is still written to the ledger (others see it).
PPRIO=; if [ -n "${SLOTPICK_TAGHINT:-}" ]; then phint=" $(tr ' ' '\n' <<< "$SLOTPICK_TAGHINT" | grep -vE '^[0-9a-f]{40}$' | tr '\n' ' ') "
  # one awk, one read of the file: the FIRST entry in file order found in $phint between non-digits (was one grep per entry)
  # Locale (observer ruling 10 Dec): equal to the old grep loop in C.UTF-8 and C, the train's locale (every caller runs LANG=C.UTF-8);
  # under en_US.UTF-8 a non-ASCII digit-like character beside a PR number (e.g. U+0660) can differ. Hints are ASCII. No LC_ALL pin.
  PPRIO=$(_sp_phint=$phint awk 'BEGIN {h = ENVIRON["_sp_phint"]} NF && $1 !~ /^#/ && $1 ~ /^[0-9]+$/ && h ~ ("[^0-9]" $1 "([^0-9]|$)") {print $1; exit}' "${SLOTPICK_PRIO_FILE:-$(dirname "$0")/PRIO-PRS.txt}" 2>/dev/null); fi
# L6 5 Dec 20:4xZ (XO GO; picker design: in 7.4 min PRIO took 17 of 17 picks and its ledger lines pushed both hosts' charge over the
# hold, 853 HOLDs for everyone else): the bypass is REMOVED. A PRIO-PRS launch pays the start gap and the pick charge like every pick;
# PRIO-PRS stays for train2 merge order and becomes class 1 in the ordered picker. The match is kept only to log it.
[ -n "$PPRIO" ] && say "PACE-PRIO: the launch names PRIO-PRS #$PPRIO: gap and charge apply as for every pick (bypass removed 5 Dec)"
# L6 23 Dec FILL-FREE (herd cut above): with rr/FILL-FREE present, a host with a FREE candidate slot (count 0 on the host read and
# no ledger pick of it in the last 90 s) whose 5-minute load was read and is under the brake in that file is not held by PACE (the
# start gap, PICK-GAP-N and the pick charge); LOAD-HOLD, TL-CAP, SCHED-HOLD and the memory brake are unchanged. FFTOT, the free
# slots left after PACE, lets ranks 1..FFTOT pick (ord_may_pick) and is written to rr/.slotpick-free for the herd cut.
FILLON=; declare -A FFREE; FFTOT=0; FFRP=" "
if [ -n "${FILLB:-}" ]; then FILLON=1
  FFRP=" $(awk -v t=$(( $(date +%s) - 90 )) '$1 == "#" && $3 == "UNPICK" {w[$4 " " $5] = 1; next} $1 !~ /^#/ && $2 ~ /^[0-9]+$/ && $2 > t {p[++n] = $1 " " $2} END {for (i = 1; i <= n; i++) if (!(p[i] in w)) {split(p[i], a, " "); printf "%s ", a[1]}}' "$LED" 2>/dev/null)"   # L6 23 Dec: a withdrawn (UNPICK) pick leaves its slot free
  for x in "${L[@]}"; do [ "${N[$x]:-x}" = 0 ] || continue; [[ "$FFRP" == *" $x "* ]] && continue; hof "$x"; FFREE[$_hv]=$(( ${FFREE[$_hv]:-0} + 1 )); done; fi
PACE=; PKEEP=; PWIN=$(( PGAP > PCHS ? PGAP : PCHS ))
for h in worker_a worker_b; do
  hs=0; for x in "${L[@]}"; do [ -n "${N[$x]:-}" ] && hof "$x" && [ "$_hv" = "$h" ] && { hs=1; break; }; done; [ $hs = 1 ] || continue
  hg=$PGAP; [ -n "${L5[$h]:-}" ] && awk -v a="${L5[$h]}" -v f="$PFLOOR" 'BEGIN {exit !(a < f)}' && [ "$PGAPLO" -lt "$PGAP" ] && hg=$PGAPLO   # never above the main gap (0 = off)
  if [ -n "${PGAPMID:-}" ] && [ "$hg" = "$PGAP" ] && [ -n "${L5[$h]:-}" ]; then   # v3 rr/PICK-GAP: the middle gap, only for a host whose load was READ (an unread host keeps the default: L6 review) and is at or under the ceiling line when one is given
    if [ -z "${PGAPCEIL:-}" ] || awk -v a="${L5[$h]}" -v c="$PGAPCEIL" 'BEGIN {exit !(a <= c)}'; then hg=$PGAPMID; fi; fi
  rg=0; rc=0; cs=0; pcv=(); while read -r x t c; do hof "$x"; [ "$_hv" = "$h" ] || continue; [ "$t" -gt $((now - hg)) ] && rg=$((rg + 1)); [ "$t" -gt $((now - PCHS)) ] && { rc=$((rc + 1)); pcv+=("$c"); }; done \
    < <(awk -v t=$((now - PWIN)) -v d="$PCHG" '$1 == "#" && $3 == "UNPICK" {w[$4 " " $5] = 1; next} $1 == "#" && $3 == "CHARGE" {ch[$4 " " $2] = $5; next} $1 !~ /^#/ && $2 ~ /^[0-9]+$/ && $2 > t {k = $1 " " $2; p[++n] = k; o[n] = $1 " " $2 " " ((k in ch) ? ch[k] : d)} END {for (i = 1; i <= n; i++) if (!(p[i] in w)) print o[i]}' "$LED" 2>/dev/null)   # L6 23 Dec: a withdrawn (UNPICK) pick is not a start (count fix; gap, PICK-GAP-N, charge unchanged)
  [ $rc -gt 0 ] && cs=$(awk 'BEGIN {cs = 0; for (i = 1; i < ARGC; i++) cs = sprintf("%.2f", cs + ARGV[i]); print cs}' "${pcv[@]}")   # the running sum, rounded at each step
  why=; [ $rg -ge $PGN ] && why="$rg start(s) in the last ${hg}s$PGNT"; cwgap=$why   # v3: the gap part alone (a burst is exempt from it only)
  if [ -n "${L5[$h]:-}" ]; then
    if [ -n "$CBKON" ]; then eff=$(awk -v a="${L5[$h]}" -v s="$cs" 'BEGIN {printf "%.2f", a + s}'); cht="$rc pick(s) charged $cs by kind"
    else eff=$(awk -v a="${L5[$h]}" -v n=$rc -v c="$PCHG" 'BEGIN {printf "%.2f", a + n * c}'); cht="$rc pick(s) x $PCHG"; fi
    awk -v e="$eff" -v t="$LH" 'BEGIN {exit !(e > t)}' && why="${why:+$why; }load5 ${L5[$h]} + $cht = $eff over hold $LH"; fi
  # L6 13 Dec (XO, observer YES, Captain 'Yes, build it'; 4-h trial): an exempt critical pick ignores the gap and the charge sum;
  # the reason the normal rules would refuse the host is kept (CPWHY) to count and log the start if this host is picked.
  [ -n "$CPX" ] && [ -n "$why" ] && { CPWHY[$h]=$why; why=; }
  [ -n "$CWX" ] && [ -n "$cwgap" ] && { CWEX[$h]=$cwgap; why=${why#"$cwgap"}; why=${why#; }; }   # CRIT-WINDOW BURST v3: exempt from the start gap only; the pick charge (load limit) stays
  if [ -n "$FILLON" ] && [ -n "$why" ] && [ "${FFREE[$h]:-0}" -gt 0 ] && [ -n "${L5[$h]:-}" ] && awk -v a="${L5[$h]}" -v b="$FILLB" 'BEGIN {exit !(a < b)}'; then
    say "FILL: $h has ${FFREE[$h]} free slot(s), load5 ${L5[$h]} under the brake $FILLB: PACE not applied (would have been: $why)"; why=; fi   # L6 23 Dec FILL-FREE
  if [ -n "$why" ]; then PACE="$PACE $h($why)"; else PKEEP=1; fi
done
if [ -n "$PACE" ]; then
  if [ -z "$PKEEP" ] && [ "${SLOTPICK_HOLD_FALLBACK:-0}" = 1 ]; then say "PACE-FALLBACK:$PACE; SLOTPICK_HOLD_FALLBACK=1 -> picking anyway"
  elif [ -z "$PKEEP" ]; then OFAST=; [ -n "$ORD" ] && ord_is_head && OFAST=1
    say "HOLD: PACE:$PACE: no start anywhere (exit 4; retry next round)$([ -n "$OFAST" ] && echo "; HEAD-FASTPOLL: $OID is the head (class $OMEC), re-poll in 5 s")"; _sptw=PACE; alog "HOLD:$_sptw"; ord_holdout; exit 4
  else for x in "${L[@]}"; do hof "$x"; hx=$_hv; [[ "$PACE" == *" $hx("* ]] && unset "N[$x]"; done; say "PACE:$PACE"; fi; fi
if [ -n "$FILLON" ]; then for x in "${L[@]}"; do [ "${N[$x]:-x}" = 0 ] || continue; [[ "$FFRP" == *" $x "* ]] && continue; FFTOT=$(( FFTOT + 1 )); done
  echo "$(date +%s) $FFTOT" > "$(dirname "$0")/.slotpick-free.tmp.$$" 2>/dev/null && mv "$(dirname "$0")/.slotpick-free.tmp.$$" "$(dirname "$0")/.slotpick-free" 2>/dev/null; fi   # L6 23 Dec FILL-FREE: free slots after PACE
if [ -n "$ORD" ] && ! ord_may_pick; then ord_wait; alog WAIT:; [ "${SLOTPICK_HOLD_OK:-0}" = 1 ] && echo HOLD; exit 4; fi
# v3 6 Dec (observer 13:30 and 14:19; XO): the score below is queue minutes; load only breaks ties, so a host at load5 68 won
# a class-1 lab build over one at 54 and both lab builds shared a host (98 of 96). rr/PICK-LOAD-WEIGHT (ABSENT = off, exactly
# as before) holds one number, <points>. For a HEAVY pick (SLOTPICK_HEAVY=1) or a full test-suite row (TLKIND), when BOTH hosts
# still have a candidate slot and their 5-minute loads differ by more than <points>, the busier host's slots are not
# candidates. Light picks and one-host picks are untouched; unions already choose the least-loaded host (upick). Undo: rm.
LWF="$(dirname "$0")/PICK-LOAD-WEIGHT"
lwre=; [ -r "$LWF" ] && lwre=$(awk '$1 ~ /^[0-9]+(\.[0-9]+)?$/ {print $2; exit}' "$LWF" 2>/dev/null)   # optional 2nd field: an ERE on the tag hint that also counts as heavy (L6: the lab .deb rows, "gs13lab")
if [ -r "$LWF" ] && { [ $LIGHTPICK = 0 ] || [ -n "$TLKIND" ] || { [ -n "$lwre" ] && [[ " ${SLOTPICK_TAGHINT:-} " =~ $lwre ]]; }; }; then lwp=$(awk '$1 ~ /^[0-9]+(\.[0-9]+)?$/ {print $1; exit}' "$LWF" 2>/dev/null)
  if [ -n "$lwp" ] && [ -n "${L5[worker_a]:-}" ] && [ -n "${L5[worker_b]:-}" ]; then lw1=0; lw2=0
    for x in "${L[@]}"; do [ -n "${N[$x]:-}" ] || continue; hof "$x"; case "$_hv" in worker_a) lw1=1;; worker_b) lw2=1;; esac; done
    if [ $lw1 = 1 ] && [ $lw2 = 1 ]; then lwb=$(awk -v a="${L5[worker_a]}" -v b="${L5[worker_b]}" -v p="$lwp" 'BEGIN {if (a - b > p) print "worker_a"; else if (b - a > p) print "worker_b"}')
      if [ -n "$lwb" ]; then for x in "${L[@]}"; do hof "$x"; [ "$_hv" = "$lwb" ] && unset "N[$x]"; done
        say "LOAD-WEIGHT: heavy pick: $lwb is more than $lwp over the other host (load5${LOADS}): its slots are not candidates"; fi; fi; fi; fi
# L6 20 Dec (XO + observer YES 12:28, optimiser trial: rows with first call sat behind long holders on deep slots): DEPTH CAP.
# rr/SLOTPICK-MAX-QUEUED (ABSENT = no cap, exactly as before) holds one line "max <n>" (n a whole number, 1 or more). Present and
# valid, a slot is a candidate only while fewer than n rows are queued there: its holder is not counted, and a pick made there in
# the last 90 s counts as a row bound to it, as in the score (queued = max(queue + recent picks - 1, 0)). When the cap leaves no
# candidate, the answer is WAIT (exit 4; HOLD for SLOTPICK_HOLD_OK=1 callers, as the ordered picker's WAIT) and the caller's
# waiter line is kept (no ord_drop), so it keeps its place in class order and the head binds when a slot turns over. Rows already
# bound are never moved. A malformed file is ignored (one say line per call; no cap). The v3 engine path (rr/SCHED-V3-ON, absent
# today) answers before this point and does not apply the cap. The optimiser writes the file; its brake (train-chargewin-brake)
# removes it. Undo: rm rr/SLOTPICK-MAX-QUEUED.
MQF="$(dirname "$0")/SLOTPICK-MAX-QUEUED"; MQ=; mqskip=
if [ -e "$MQF" ]; then MQ=$(awk 'NF == 2 && $1 == "max" && $2 ~ /^[0-9]+$/ {print $2 + 0; exit}' "$MQF" 2>/dev/null)
  if [ -z "$MQ" ] || [ "$MQ" -lt 1 ]; then say "DEPTH-CAP: rr/SLOTPICK-MAX-QUEUED has no valid \"max <n>\" line (n 1 or more): no cap"; MQ=; fi; fi
best=; bestn=; lightempty=
# L6 23 Dec (observer ruling via the XO; optimiser's replay): EXPECTED-LEFT TIE-BREAK. When BUSY slots tie on score, the row
# joins the one whose current job (plus anything queued there) is expected to end first, read from rr/slot-expected-left.tsv
# (slot-expected-left-build.py: per row stem and holder age, the median time left) through slotpick-tiebreak.py and the DB's
# running/queued rows. Before, a tie went to the first letter in the list (l m n o t u ...), whatever ran there: rows waited
# 15-48 min behind fresh long jobs while other slots freed in minutes. Only WHICH busy queue a row joins changes: no score,
# threshold, PACE, LOAD-HOLD, stale skip, DEPTH CAP or free-slot pick changes (a free slot still scores lower and wins).
# Table missing, unreadable or older than 30 min (SLOTPICK_TB_MAXAGE_S) -> list order, as before. Off: SLOTPICK_TIEBREAK=list
# or the file rr/SLOTPICK-TIEBREAK-OFF. A pick the tie-break changed says one "TIEBREAK:" ledger line.
declare -A TBEL; _tbd=; lbest=; bestq=0; TBSRC=
tb_load() { _tbd=1; [ "${SLOTPICK_TIEBREAK:-expected}" = list ] && { TBSRC=off-env; return; }
  [ -e "$(dirname "$0")/SLOTPICK-TIEBREAK-OFF" ] && { TBSRC=off-file; return; }
  local x v; while read -r x v; do [ "$x" = "*" ] && x=dflt; [[ "$x" =~ ^([a-z0-9]{1,2}|dflt)$ && "$v" =~ ^[0-9]+$ ]] && TBEL[$x]=$v; done < <(timeout 10 python3 -I \
    "${SLOTPICK_TB_HELPER:-$(dirname "$0")/slotpick-tiebreak.py}" "${SLOTPICK_TB_TABLE:-$(dirname "$0")/slot-expected-left.tsv}" \
    "${SLOTPICK_TB_DB:-/home/reviewer/train-v3/state.db}" "${SLOTPICK_TB_MAXAGE_S:-1800}" 2>/dev/null </dev/null)
  [ -n "${TBEL[*]:-}" ] && TBSRC=table || TBSRC=list-fallback; }
tb_el() { echo "${TBEL[$1]:-${TBEL[dflt]:-}}"; }   # a busy slot with no DB row: a job of unknown kind at age 0 ("*")
tb_better() { [ -n "$_tbd" ] || tb_load; [ "$TBSRC" = table ] || return 1; local a b; a=$(tb_el "$1"); b=$(tb_el "$2")
  [ -n "$a" ] && [ -n "$b" ] && [ "$a" -lt "$b" ]; }
# Build-train session 10 Dec (performance only): the ledger is read ONCE for the 90 s pick count of every candidate (prc, at
# the first read the scoring makes, under the lock, as before; '$1 == x && $2 > t' per slot, the same comparison), the host
# is a map lookup and the load comparison with LO is made once per host (lgt); before, each score() call read the whole
# ledger and started five more processes.
# L6 23 Dec (optimiser's rank fault A, XO): a pick whose launch was then refused (DUP-NOT-LAUNCHED, HEAD-MOVED, SLOT-EXCLUSIVE,
# fold refusal) is withdrawn by slotdefault.sh with a "# <now> UNPICK <slot> <pick-epoch> <why>" line; it no longer charges
# its slot for 90 s (a refused pick made a free slot score like a busy one, so the busy slot won the tie).
prc() { _prd=1; local k v; while read -r k v; do _PR[$k]=$v; done < <(awk -v t=$((now - 90)) -v s="${L[*]}" 'BEGIN {n = split(s, xs, " ")} $1 == "#" && $3 == "UNPICK" && $5 ~ /^[0-9]+$/ && $5 + 0 > t {u[$4]++; next} $2 > t {for (i = 1; i <= n; i++) if ($1 == xs[i]) c[i]++} END {for (i = 1; i <= n; i++) {v = c[i] - u[xs[i]]; print xs[i], (v > 0 ? v : 0)}}' "$LED" 2>/dev/null); }
lgt() { [ -n "${_LG[$1]:-}" ] || { awk -v a="${L5[$1]}" -v b="${L5[$LO]}" 'BEGIN {exit !(a > b)}' && _LG[$1]=1 || _LG[$1]=0; }; [ "${_LG[$1]}" = 1 ]; }
score() { local x=$1 r cm; [ -n "${_prd:-}" ] || prc; r=${_PR[$x]:-0}
  hof "$x"; cm=$CM; { [ "$_hv" = worker_b ] || [ "$_hv" = worker_c ]; } && cm=$CM2
  n=$(( (N[$x] + r) * JM )); [ "${W[$x]:-0}" -ge 1000 ] || n=$(( n + cm )); Q=$(( N[$x] + r ))
  [ "$I3PREF" = 1 ] && [ "$_hv" = worker_c ] && n=$(( n - 1 ))
  [ "${SLOTPICK_DB:-1}" = 1 ] && [ -n "${HOT[$_hv]:-}" ] && n=$(( n + ${SLOTPICK_HOT_MIN:-600} ));
  hx=$_hv; [ -n "$LO" ] && [ -n "${L5[$hx]:-}" ] && lgt "$hx" && n=$(( n + 1 )); }
# L9 2 Dec 23:5xZ (XO, observer: DB rows piled on worker_a's disk PG while worker_c sat empty): a DB row (SLOTPICK_DB, default 1)
# prefers worker_c while fewer than its cap of worker_c slots are busy (holder/waiter or picked in the last 90 s): an worker_c
# slot scores 1 lower, so it wins every tie (an empty slot beats an empty slot elsewhere) but never beats a less-loaded slot.
# Cap: rr/SLOTPICK-I3-DBCAP (L6 sizes it from the RAM PG data), else SLOTPICK_I3_DBCAP, else 12.
I3CAP=$(tr -dc 0-9 2>/dev/null < "$(dirname "$0")/SLOTPICK-I3-DBCAP"); I3CAP=${I3CAP:-${SLOTPICK_I3_DBCAP:-12}}; [[ "$I3CAP" =~ ^[0-9]+$ ]] || I3CAP=12
i3busy=0; for x in "${L[@]}"; do hof "$x"; [ "$_hv" = worker_c ] && [ -n "${N[$x]:-}" ] || continue
  [ -n "${_prd:-}" ] || prc; r=${_PR[$x]:-0}; [ $(( N[$x] + r )) -gt 0 ] && i3busy=$((i3busy + 1)); done
I3PREF=0; [ "${SLOTPICK_DB:-1}" = 1 ] && [ "$i3busy" -lt "$I3CAP" ] && I3PREF=1
# L9 2 Dec (XO, observer 07:25: union rows sat behind 92- and 319-min holders): a slot whose HOLDER's since_utc is older than
# SLOTPICK_STALE_MIN (45) min is not a candidate while any readable slot is not stale (if every slot is stale, all count).
SM=${SLOTPICK_STALE_MIN:-45}; [[ "$SM" =~ ^[0-9]+$ ]] || SM=45; stale() { [ "${A[$1]:--1}" -gt "$SM" ] 2>/dev/null; }
fresh=0; for x in "${L[@]}"; do [ -n "${N[$x]:-}" ] && ! stale "$x" && { fresh=1; break; }; done
skipst() { [ $fresh = 1 ] && stale "$1"; }
st=; for x in "${L[@]}"; do [ -n "${N[$x]:-}" ] && skipst "$x" && st="$st $x(${A[$x]}m)"; done; [ -n "$st" ] && say "skipping slots held over ${SM} min:$st"
# a light pick: is any non-HEAVY candidate empty (no holder, no waiter, no recent pick)? then HEAVY slots are not candidates
# XO GO (review MED 2): for a DB row, an empty light slot on a HOT host does not count, so it never knocks the cool heavy slots out
if [ $LIGHTPICK = 1 ]; then for x in "${L[@]}"; do [ -n "${N[$x]:-}" ] || continue; skipst "$x" && continue; is_heavy "$x" && continue
  [ "${SLOTPICK_DB:-1}" = 1 ] && hof "$x" && [ -n "${HOT[$_hv]:-}" ] && continue; score "$x"; [ "$Q" = 0 ] && { lightempty=1; break; }; done; fi
for x in "${L[@]}"; do
  [ -n "${N[$x]:-}" ] || continue
  skipst "$x" && continue
  [ -n "$lightempty" ] && is_heavy "$x" && continue
  score "$x"
  if [ -n "$MQ" ] && [ $(( Q > 0 ? Q - 1 : 0 )) -ge "$MQ" ]; then mqskip="$mqskip $x($(( Q > 0 ? Q - 1 : 0 )))"; continue; fi   # DEPTH CAP (above)
  [ $LIGHTPICK = 0 ] && is_heavy_ok "$x" && n=$(( n + 1 ))
  if [ -z "$best" ] || [ "$n" -lt "$bestn" ]; then best=$x; bestn=$n; lbest=$x; bestq=$Q
  elif [ "$n" = "$bestn" ] && [ "$Q" -gt 0 ] && [ "$bestq" -gt 0 ] && tb_better "$x" "$best"; then best=$x; bestq=$Q; fi   # busy tie: expected-left (above)
done
[ -n "$best" ] && [ -n "$lbest" ] && [ "$best" != "$lbest" ] && say "TIEBREAK: $best (expected left $(tb_el "$best")s) over list-order $lbest ($(tb_el "$lbest")s), score $bestn, $TBSRC"
# L6 23 Dec (optimiser via the XO): STALENESS SIGNAL. When the tie-break is on and rr/slot-expected-left.tsv is missing or older
# than SLOTPICK_TB_MAXAGE_S (built= header, else mtime), the picker is on list order without saying so: write ONE ledger line
# "# <epoch> TIEBREAK-STALE fallback=list", at most once per 10 min (no such line in the ledger in the last 600 s), for the
# watchdog and the scorecard. No line when the tie-break is switched off on purpose. Nothing else changes.
if [ "${SLOTPICK_TIEBREAK:-expected}" != list ] && [ ! -e "$(dirname "$0")/SLOTPICK-TIEBREAK-OFF" ]; then
  _tbf=${SLOTPICK_TB_TABLE:-$(dirname "$0")/slot-expected-left.tsv}; _tbb=
  [ -r "$_tbf" ] && { _tbb=$(head -n 1 "$_tbf" 2>/dev/null | grep -o 'built=[0-9]*' | cut -d= -f2); [ -n "$_tbb" ] || _tbb=$(stat -c %Y "$_tbf" 2>/dev/null); }
  if [ -z "$_tbb" ] || [ $(( $(date +%s) - _tbb )) -gt "${SLOTPICK_TB_MAXAGE_S:-1800}" ]; then
    awk -v t=$(( $(date +%s) - 600 )) '$1 == "#" && $3 == "TIEBREAK-STALE" && $2 > t {f = 1} END {exit !f}' "$LED" 2>/dev/null \
      || echo "# $(date +%s) TIEBREAK-STALE fallback=list" >> "$LED" 2>/dev/null; fi; fi
[ -n "$lightempty" ] && say "light pick: a light slot is empty, so heavy slots (${HEAVY[*]}) were not candidates"
if [ -z "$best" ] && [ -n "$mqskip" ]; then   # DEPTH CAP (above): every readable candidate is at the cap
  # L6 20 Dec (optimiser via XO, log only, no behaviour change): one "WAIT: CAP" line naming the head's kind (heavy = not a light
  # pick) and every read slot still under the cap that this call could not take (left out by the stale, light-pick or load-weight
  # rules; "-" when none), so the optimiser can tell a cap wait from a filter wait.
  _mqr=; for x in "${L[@]}"; do [ -n "${N[$x]:-}" ] || continue; _mqq=$(( N[$x] + ${_PR[$x]:-0} )); _mqq=$(( _mqq > 0 ? _mqq - 1 : 0 ))
    [ "$_mqq" -lt "$MQ" ] && _mqr="${_mqr:+$_mqr,}$x"; done
  say "WAIT: CAP head=$([ "$LIGHTPICK" = 1 ] && echo light || echo heavy) room=${_mqr:--}"
  say "WAIT: DEPTH-CAP max $MQ: every candidate slot has $MQ or more rows queued (slot(queued):$mqskip); you are ${OID:-${SLOTPICK_TAGHINT:-nohint}}${ORD:+ (class ${OMEC:-?}), kept in the picker} (exit 4; retry next round)"
  alog WAIT:; [ "${SLOTPICK_HOLD_OK:-0}" = 1 ] && echo HOLD; exit 4; fi
[ -n "$mqskip" ] && say "DEPTH-CAP max $MQ: not candidates, slot(queued):$mqskip"
if [ -z "$best" ]; then say "WARN: could not read any queue for: ${L[*]}; printing NO slot (no fixed-letter fallback, XO 2 Dec)"; alog WARN:; exit 3; fi
[ -n "$CBKON" ] && echo "# $now CHARGE $best $MYCHG" >> "$LED"   # v3 6 Dec: this pick's charge by kind, read back by the PACE sum above
echo "$best $now" >> "$LED"
# L6 14 Dec SCHED-HOLD (above): a scheduled pick, record or live, leaves its burst marker (a "#" line: PACE, the trim and the
# watchdog read the pick line above unchanged) and deletes its first-ask entry (ord_drop does the same under the ordered picker).
# v2b: a pick past the deadline (SHP) is not held, but it still writes the marker (a late heavy start is still a heavy start); it still deletes the entry.
[ -n "$SHS" ] && { echo "# $now SCHED-START $best $SHK" >> "$LED"
  [ -r "$SHFA" ] && _sp_k=$SHK awk -F'\t' 'BEGIN {k = ENVIRON["_sp_k"]} $1 != k' "$SHFA" > "$SHFA.tmp.$$" && mv "$SHFA.tmp.$$" "$SHFA"; }
[ -n "$ORD" ] && ord_drop
[ -n "$ORD" ] && [ -n "$OCRON" ] && ord_lc_write   # L6 13 Dec critical-row start order: was this start critical (still under the ledger lock, fd 9)
# CRIT-WINDOW BURST (above): every pick by a burst caller (CWX) is a burst start: one "S" line in the state file (still under the
# ledger lock), one BURST-PICK line in the log (exempt=none when the normal rules allowed the host anyway), one say line.
if [ -n "$CWX" ]; then hof "$best"; _cwh=${SLOTPICK_TAGHINT:-nohint}; _cwh=${_cwh//[$'\t\n']/ }
  echo "S $EPOCHSECONDS $best $_cwh" >> "$CWS" 2>/dev/null; cw_count; CWBS=1
  echo "$(cw_iso "$EPOCHSECONDS") BURST-PICK pr=$CWPR $_cwh slot=$best host=$_hv load5=${L5[$_hv]:-?} n=$CWN of $CWMAX in ${CWWIN}s exempt=${CWEX[$_hv]:-none}" >> "$CWL" 2>/dev/null
  say "CRIT-WINDOW-BURST: $best on $_hv (load5 ${L5[$_hv]:-?}, hold $LH), exempt from: ${CWEX[$_hv]:-nothing needed}; $CWN of $CWMAX in ${CWWIN}s (rr/CRIT-WINDOW-BURST pr=$CWPR)"; fi
# L6 13 Dec (XO, observer YES, Captain 'Yes, build it'; 4-h trial): CRIT pacing trial (above). An exempt start takes one place in
# the 600 s window (state file, still under the ledger lock) and writes one line to rr/crit-pace.log:
# "<UTC ISO> CRIT-PACE-EXEMPT <hint> host=<host> load5=<load5> n10=<exempt starts in the window, this one included>".
if [ -n "$CPX" ]; then hof "$best"; if [ -n "${CPWHY[$_hv]:-}" ]; then cp_count; CPN=$(( CPN + 1 ))
    { awk -v t=$(( EPOCHSECONDS - 600 )) '$1 ~ /^[0-9]+$/ && $1 > t' "$CPS" 2>/dev/null; echo "$EPOCHSECONDS"; } > "$CPS.tmp.$$" && mv "$CPS.tmp.$$" "$CPS"
    _cph=${SLOTPICK_TAGHINT:-nohint}; _cph=${_cph//[$'\t\n']/ }
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) CRIT-PACE-EXEMPT $_cph host=$_hv load5=${L5[$_hv]:-?} n10=$CPN" >> "$CPL" 2>/dev/null
    say "CRIT-PACE-EXEMPT: $best on $_hv, exempt from: ${CPWHY[$_hv]}; $CPN of 4 in 600 s (4-h trial, rr/CRIT-PACE-TRIAL)"; fi; fi
# L6 7 Dec post-cut ledger fix (XO + observer): trim by AGE, not line count. A 600-line tail let WAIT/PACE chatter
# (~2 lines/s) push pick and CHARGE lines out of the PACE window (PWIN 300 s), so a host's charge sum could read short.
# Keep every line (pick, CHARGE or "#" chatter: field 2 is the epoch in each) newer than SLOTPICK_LEDGER_KEEP_S (1800 s,
# 6x PWIN); a 20000-line backstop bounds the file if the clock or a writer misbehaves. A line with no epoch is kept.
LKEEP=${SLOTPICK_LEDGER_KEEP_S:-1800}; [[ "$LKEEP" =~ ^[0-9]+$ ]] && [ "$LKEEP" -ge "$PWIN" ] || LKEEP=1800
awk -v t=$((now - LKEEP)) '$2 !~ /^[0-9]+$/ || $2 > t' "$LED" 2>/dev/null | tail -n 20000 > "$LED.tmp" && mv "$LED.tmp" "$LED"
summary=""; for x in "${L[@]}"; do summary+="$x=${N[$x]:-?}/${W[$x]:-?} "; done
for h in "${!HOT[@]}"; do [ "${SLOTPICK_DB:-1}" = 1 ] && say "HOT host $h (${HOT[$h]}): DB rows +${SLOTPICK_HOT_MIN:-600} min there"; done
say "$best (score ${bestn} min) [load5${LOADS} hold $LH] of queue/deps ${summary% }$([ "$I3PREF" = 1 ] && echo " [worker_c DB preference: $i3busy/$I3CAP busy]")"
_cwa=; if [ -n "${OCRITR:-}" ]; then _cwa="CRIT RFIX"; elif [ -n "${OCRIT:-}" ]; then _cwa=CRIT; fi; [ -n "$CWBS" ] && _cwa="${_cwa:+$_cwa }BURST"   # CRIT-WINDOW BURST: a burst pick line carries BURST last ("<hint> [CRIT [RFIX ]]BURST <slot>")
if [ -n "$_cwa" ]; then alog "$best" "$_cwa"; else alog "$best"; fi   # L6 13 Dec: a critical pick line carries CRIT (alog, above); optimiser 14 Dec: a red-fix pick CRIT RFIX
echo "$best"
