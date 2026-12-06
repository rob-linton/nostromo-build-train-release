#!/bin/bash
# queue-X-coversplit.sh <PR> <head40> "<gate tokens>" [tagprefix]: XO 3 Dec 02:3xZ (throughput: one serial cover row of 6 CB
# steps took ~1 h while hosts idled). ONE row PER gate, each through queue-X-gaterow.sh and its own slotpick, so they run in
# parallel. Same gates, same head: the bar is unchanged. Tag <tagprefix>g<4 hex of the gate token>-<h8>-<slot>. Compile and
# bin-target gates are non-DB: SLOTPICK_DB=0 (a DB avoid does not block them; they start no RAM PG run, so l6cap never applies).
set -u; cd /var/tmp/example-lane/rr
P=${1:?PR}; H=${2:?head40}; GL=${3:?gates}; TP=${4:-cover${P#\#}}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
for g in $GL; do
  k=$(printf '%s' "$g" | md5sum | cut -c1-4)
  case "$g" in *check-integration-targets-compile*|*check-consumer-workspaces-compile*|*check-bin-target-tests*) db=0;; *) db=1;; esac
  # L6 3 Dec (XO GO 22:2xZ): gaterow's TL-NOFIX refusal (head lacks the tests-lane fix; nothing launched) is passed through as
  # its own token, so autocover does not read it as a slotpick HOLD and retry it for ever (#85063/#85347/#85353, ~570 passes each).
  # v3 6 Dec (L6's placement): slotdefault re-reads #P's head after its wait for a slot (L6_HEADCHECK). A moved head prints
  # HEAD-MOVED-NOT-LAUNCHED and launches nothing; the token is passed on (autocover drops the held marker) and the loop stops,
  # because no gate of this head is wanted any more. COVERSPLIT_HEADCHECK=0 switches the check off.
  a=$( (unset L6_SLOT; [ "${COVERSPLIT_HEADCHECK:-1}" = 1 ] && [[ "${P#\#}" =~ ^[0-9]+$ ]] && export L6_HEADCHECK="${P#\#} $H"; SLOTPICK_DB=$db bash queue-X-gaterow.sh "$H" "${TP}g$k" "$g") 2>&1 )
  o=$(grep -E 'DETACHED-LAUNCH|Error|ERROR|^TL-NOFIX [0-9a-f]+: no gate left|^HEAD-MOVED-NOT-LAUNCHED ' <<< "$a" | tail -n 1)
  case "$o" in TL-NOFIX*) o="TL-NOFIX-NOT-LAUNCHED $g";; HEAD-MOVED-NOT-LAUNCHED*) echo "COVERSPLIT #$P ${H:0:8} $g db=$db -> $o"; break;; esac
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
