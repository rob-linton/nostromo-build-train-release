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
headnow() { ${COVERSPLIT_HEAD_CMD:-git -C /home/reviewer/src/sample_project6 ls-remote origin refs/pull/$P/head} 2>/dev/null | cut -c1-40; }
moved() { local h; h=$(headnow); [ ${#h} = 40 ] && [ "$h" != "$H" ] && { MOVEDTO=$h; return 0; }; return 1; }
hm_exit() { echo "COVERSPLIT #$P ${H:0:8} HEAD-MOVED to ${MOVEDTO:0:8}: $1; gates not queued:${2:- none}"; exit 5; }
left="$GL"
for g in $GL; do
  left=${left#"$g"}; left=${left# }
  moved && hm_exit "before $g" " $g $left"
  k=$(printf '%s' "$g" | md5sum | cut -c1-4)
  case "$g" in *check-integration-targets-compile*|*check-consumer-workspaces-compile*|*check-bin-target-tests*) db=0;; *) db=1;; esac
  # L6 3 Dec (XO GO 22:2xZ): gaterow's TL-NOFIX refusal (head lacks the tests-lane fix; nothing launched) is passed through as
  # its own token, so autocover does not read it as a slotpick HOLD and retry it for ever (#85063/#85347/#85353, ~570 passes each).
  t=$(mktemp); ( unset L6_SLOT; SLOTPICK_DB=$db exec bash queue-X-gaterow.sh "$H" "${TP}g$k" "$g" ) > "$t" 2>&1 & c=$!
  n=0; while kill -0 $c 2>/dev/null; do
    sleep "${COVERSPLIT_TICK_S:-5}" & wait $!; n=$((n + ${COVERSPLIT_TICK_S:-5}))
    kill -0 $c 2>/dev/null || break; [ $n -ge "${COVERSPLIT_HEAD_POLL_S:-60}" ] || continue; n=0
    if moved && [ "$(ps --ppid $c -o comm= | tr '\n' ' ')" = "sleep " ]; then
      kill -TERM $c; wait $c 2>/dev/null; rm -f "$t"; hm_exit "stopped ${TP}g$k in its slot wait (never launched)" " $g $left"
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
