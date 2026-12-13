#!/bin/bash
# lm-skipcheck.sh <RR> <PR> <h8> <label>: L9 13 Dec (optimiser PR-hour cut; #84993 8564ccda ran 3 green steps twice).
# The launch-time half of lm_autoone: launch-missing's background waiter (lm_bg) asks this when its slot is granted
# (slotdefault.sh L6_SKIPCHECK), because the label was chosen rounds earlier and auto-one may have placed it since.
# Exit 0 = SKIP (auto-one's PLACED marker for this head names T:<label>, or auto-one marked the head no-row); the reason
# is on stdout. Exit 1 = launch. Exit 2 = bad arguments (the caller launches: a broken check never blocks a row).
[ $# -eq 4 ] && [ -n "$1" ] && [[ "$2" =~ ^[0-9]+$ ]] && [[ "$3" =~ ^[0-9a-f]{8}$ ]] && [ -n "$4" ] || { echo "lm-skipcheck: usage <RR> <PR> <h8> <label>" >&2; exit 2; }
. "${LM_AUTOONE:-/var/tmp/lane-nine/lm-autoone.sh}"
lm_autoone "$1" "$2" "$3" "$4" && exit 0
exit 1
