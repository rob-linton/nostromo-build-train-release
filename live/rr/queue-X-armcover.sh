#!/bin/bash
# queue-X-armcover.sh <PR> <head40> [tagprefix]: ONE combined cover row per Rust PR (XO 2 Dec 23:4xZ). It runs, serially in
# one slot row through queue-X-gaterow.sh, every gate this head's own arm left NOT-RUN or CB (armcover-list.py), so the signer
# can count each beside a green T:<gate> row. Nothing to cover = ARMCOVER-NONE, no launch. Slot: L6_SLOT or slotdefault.
set -u; cd /var/tmp/example-lane/rr
P=${1:?PR}; H=${2:?head40}; TP=${3:-cover${P#\#}}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
L=$(python3 armcover-list.py "$P" "$H") || { echo "ARMCOVER-REFUSED rc=$? (see stderr): no launch"; exit 2; }
[ -n "$L" ] || { echo "ARMCOVER-NONE #$P ${H:0:8}: the arm left nothing NOT-RUN or CB; no launch"; exit 0; }
echo "ARMCOVER-GATES #$P ${H:0:8}: $L"
exec bash queue-X-gaterow.sh "$H" "$TP" "$L"
