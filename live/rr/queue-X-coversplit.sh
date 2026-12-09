#!/bin/bash
# queue-X-coversplit.sh <PR> <head40> "<gate tokens>" [tagprefix]: XO 3 Dec 02:3xZ (throughput: one serial cover row of 6 CB
# steps took ~1 h while hosts idled). ONE row PER gate, each through queue-X-gaterow.sh and its own slotpick, so they run in
# parallel. Same gates, same head: the bar is unchanged. Tag <tagprefix>g<4 hex of the gate token>-<h8>-<slot>. Compile and
# bin-target gates are non-DB: SLOTPICK_DB=0 (a DB avoid does not block them; they start no RAM PG run, so l6cap never applies).
set -u; cd "${COVERSPLIT_RR:-/var/tmp/example-lane/rr}"
P=${1:?PR}; H=${2:?head40}; GL=${3:?gates}; TP=${4:-cover${P#\#}}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
# L6 6 Dec (XO 03:2xZ: a stale coversplit held autocover's per-PR lock for 10 h while the PR's head moved, #85788): the PR head is
# read before each gate and every COVERSPLIT_HEAD_POLL_S (60) while a gate row waits for its slot. When it has moved, a row still
# in its slot wait (its only child is the 60 s HOLD sleep) is stopped, no later gate is queued, and the script exits 5 with
# HEAD-MOVED, so cover_finish returns and the per-PR lock is free for the new head's covers. A row that is launching (any other
# child) is never stopped; the next gate's check catches it. An unreadable head (ls-remote fails) counts as not moved.
# L6 9 Dec (XO (b) 16:16Z): headnow() reads the shared head cache rr/pr-heads.tsv (headcache-writer.sh, one gh pr list per 60 s)
# when its "# written <epoch>" line is at most COVERSPLIT_HEADCACHE_MAX_AGE_S (180) old and it names the PR; otherwise (no file,
# stale, bad header, PR not listed) it falls back to the ls-remote it always used. COVERSPLIT_HEAD_CMD (tests) still wins.
headnow() { [ -n "${COVERSPLIT_HEAD_CMD:-}" ] && { $COVERSPLIT_HEAD_CMD 2>/dev/null | cut -c1-40; return; }
  local f=${COVERSPLIT_HEADCACHE:-/var/tmp/example-lane/rr/pr-heads.tsv} w h
  if [ -r "$f" ]; then w=$(head -n 1 "$f" | awk '$1=="#" && $2=="written" {print $3}')
    if [[ "$w" =~ ^[0-9]+$ ]] && [ $(( $(date +%s) - w )) -le "${COVERSPLIT_HEADCACHE_MAX_AGE_S:-180}" ]; then
      h=$(awk -F'\t' -v p="${P#\#}" '$1==p {print $2; exit}' "$f"); [ ${#h} = 40 ] && { echo "$h"; return; }; fi; fi
  git -C /home/reviewer/src/sample_project6 ls-remote origin refs/pull/$P/head 2>/dev/null | cut -c1-40; }
moved() { local h; h=$(headnow); [ ${#h} = 40 ] && [ "$h" != "$H" ] && { MOVEDTO=$h; return 0; }; return 1; }
# L6 9 Dec (XO MAJOR 14:5xZ; release 39): a cover judged needed while the head was unsigned waited 1-3.4 h for a slot and started after
# the sign (#86105, #86149: the start voided the sign). signed() reads the signer's live-sign list; a head it names gets no further gate
# queued, and a row still in its slot wait is stopped (same rule as HEAD-MOVED below); exit 6 SIGNED-HEAD. A missing or stale list
# (older than COVERSPLIT_SIGNS_MAX_AGE_S, 600 s) is unknown: the cover goes ahead (XO: fail toward launching).
signed() { local f=${COVERSPLIT_SIGNS:-/var/tmp/lane-nine/live-signs.tsv} w; [ -r "$f" ] || return 1
  w=$(head -n 1 "$f" | awk '$1=="#" && $2=="written" {print $3}'); [[ "$w" =~ ^[0-9]+$ ]] || return 1
  [ $(( $(date +%s) - w )) -le "${COVERSPLIT_SIGNS_MAX_AGE_S:-600}" ] || return 1
  awk -F'\t' -v p="${P#\#}" -v h="$H" 'NR > 1 && $1 == p && $2 == h {f = 1} END {exit !f}' "$f"; }
sg_exit() { echo "COVERSPLIT #$P ${H:0:8} SIGNED-HEAD: $1; gates not queued:${2:- none}"; exit 6; }
hm_exit() { echo "COVERSPLIT #$P ${H:0:8} HEAD-MOVED to ${MOVEDTO:0:8}: $1; gates not queued:${2:- none}"; exit 5; }
left="$GL"
for g in $GL; do
  left=${left#"$g"}; left=${left# }
  moved && hm_exit "before $g" " $g $left"
  signed && sg_exit "before $g" " $g $left"
  k=$(printf '%s' "$g" | md5sum | cut -c1-4)
  case "$g" in *check-integration-targets-compile*|*check-consumer-workspaces-compile*|*check-bin-target-tests*) db=0;; *) db=1;; esac
  # L6 3 Dec (XO GO 22:2xZ): gaterow's TL-NOFIX refusal (head lacks the tests-lane fix; nothing launched) is passed through as
  # its own token, so autocover does not read it as a slotpick HOLD and retry it for ever (#85063/#85347/#85353, ~570 passes each).
  # L6 9 Dec (XO order 08:0xZ, Captain "narrow to the tests that changed"; observer standing form for tlg-step-v2.sh): a
  # tests-lane cover at an integration head runs SCOPED with the gate-row evidence (tlg-step-v2.sh, B = merge-base(head,
  # integration)) instead of the gate-row form, which on these heads diffs from main and so runs the whole integration delta's
  # crates. Same gate label (T:check-tests-lane), same tag, same GATEEV lines last; main heads are unchanged (scoped already).
  # The API crate inside the lane narrows by itself once a head carries the narrowed check-tests-lane.sh (its own script runs).
  tlg=0
  if [ "$g" = scripts/check-tests-lane.sh ] && [ "${COVERSPLIT_TLG_OFF:-0}" != 1 ]; then
    cb=$(${COVERSPLIT_BASE_CMD:-gh pr view "$P" -R ExampleOrg/sample_project --json baseRefName -q .baseRefName} 2>/dev/null)
    # integration-based = the PR's base is integration itself, or a branch stacked on it (merge-base with integration is
    # newer than with main); a main or main-stacked head keeps the gate-row form (scoped already).
    if [ -n "$cb" ] && [ "$cb" != main ]; then
      CG=${COVERSPLIT_GIT:-/home/reviewer/src/sample_project6}; IB=integration/ExampleOrg-agents
      timeout 120 git -C "$CG" fetch -q origin "+refs/heads/$IB:refs/remotes/origin/$IB" "+refs/heads/main:refs/remotes/origin/main" 2>/dev/null
      git -C "$CG" cat-file -e "$H^{commit}" 2>/dev/null || timeout 120 git -C "$CG" fetch -q origin "$H" 2>/dev/null
      cbm=$(git -C "$CG" merge-base "$H" "origin/$IB" 2>/dev/null); cmm=$(git -C "$CG" merge-base "$H" origin/main 2>/dev/null)
      . "${COVERSPLIT_TLG:-/var/tmp/example-lane/rr/tlg-step-v2.sh}"
      if [[ "$cbm" =~ ^[0-9a-f]{40}$ ]] && [[ "$cmm" =~ ^[0-9a-f]{40}$ ]] && [ "$cbm" != "$H" ] && [ "$cbm" != "$cmm" ] \
         && git -C "$CG" merge-base --is-ancestor "$cmm" "$cbm" 2>/dev/null && tst=$(tlg_step "$cbm" "${TP}g$k" "${H:0:8}"); then tlg=1
        echo "COVERSPLIT #$P ${H:0:8} $g: scoped tlg-v2 cover at an integration-based head (base $cb, B=${cbm:0:10})"
      else echo "COVERSPLIT #$P ${H:0:8} $g: tlg-v2 not built (base=$cb int-mb='${cbm:0:10}' main-mb='${cmm:0:10}'): gate-row form as before"; fi
    fi
  fi
  if [ $tlg = 1 ]; then
    t=$(mktemp); ( unset L6_SLOT; SLOTPICK_DB=1 SLOTPICK_KIND=tests-lane exec bash "${COVERSPLIT_TLROWS:-/var/tmp/example-lane/rr/queue-X-l1-rows-run.sh}" "${TP}g$k" "$H" "$tst" ) > "$t" 2>&1 & c=$!
  else
  t=$(mktemp); ( unset L6_SLOT; SLOTPICK_DB=$db exec bash queue-X-gaterow.sh "$H" "${TP}g$k" "$g" ) > "$t" 2>&1 & c=$!
  fi
  n=0; while kill -0 $c 2>/dev/null; do
    sleep "${COVERSPLIT_TICK_S:-5}" & wait $!; n=$((n + ${COVERSPLIT_TICK_S:-5}))
    kill -0 $c 2>/dev/null || break; [ $n -ge "${COVERSPLIT_HEAD_POLL_S:-60}" ] || continue; n=0
    if moved && [ "$(ps --ppid $c -o comm= | tr '\n' ' ')" = "sleep " ]; then
      kill -TERM $c; wait $c 2>/dev/null; rm -f "$t"; hm_exit "stopped ${TP}g$k in its slot wait (never launched)" " $g $left"
    fi
    if signed && [ "$(ps --ppid $c -o comm= | tr '\n' ' ')" = "sleep " ]; then
      kill -TERM $c; wait $c 2>/dev/null; rm -f "$t"; sg_exit "stopped ${TP}g$k in its slot wait (never launched)" " $g $left"
    fi
  done
  wait $c 2>/dev/null; a=$(cat "$t"); rm -f "$t"
  o=$(grep -E 'DETACHED-LAUNCH|Error|ERROR|^TL-NOFIX [0-9a-f]+: no gate left' <<< "$a" | tail -n 1)
  case "$o" in TL-NOFIX*) o="TL-NOFIX-NOT-LAUNCHED $g";; esac
  # L6 5 Dec (XO GO (a), observer 17:21): a slot HOLD that outlasted SLOTPICK_HOLD_WAIT_S (slotdefault: HELD-NOT-LAUNCHED,
  # exit 4) was dropped by the filter above and logged as a bare NO LAUNCH LINE (#85727 gst, 06:12Z). The token stays (autocover.sh
  # reads it) and slotpick's own HOLD reason follows it, hyphens blanked and "Error" lower-cased so it never reads as a launch
  # tag or an error to autocover's filter.
  if [ -z "$o" ] && grep -q '^HELD-NOT-LAUNCHED ' <<< "$a"; then
    r=$(grep -E '^slotpick: HOLD: ' <<< "$a" | tail -n 1 | sed 's/^slotpick: HOLD: //; s/Error/error/g' | tr -c 'A-Za-z0-9 ():;,.=_/+\n' ' ' | tr -s ' ' | cut -c1-160)
    o="NO LAUNCH LINE (HELD-NOT-LAUNCHED: ${r:-no slotpick reason})"
  fi
  echo "COVERSPLIT #$P ${H:0:8} $g db=$db -> ${o:-NO LAUNCH LINE}"
done
