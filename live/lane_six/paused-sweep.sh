#!/bin/bash
# paused-sweep.sh (L6 7 Dec, XO plan for the yield retirement step): with LPG_FRESH_S=0 the governor's phase
# (t % (0+O)) is never < 0, so resume() never runs and its LPG_DROP_MIN drop of old .autocover-paused-* never happens.
# This does that drop by hand: remove rr/launch/.autocover-paused-* older than 20 min (mtime; mv keeps it), the same rule as
# yield-governor.sh resume(). Fresh ones are left alone. Default is a dry list; SWEEP=1 removes.
set -u
D=${LPG_DIR:-/var/tmp/example-lane/rr/launch}; M=${SWEEP_MIN:-20}
L=$(find "$D" -maxdepth 1 -name '.autocover-paused-*' -mmin +"$M" 2>/dev/null | sort)
echo "$(date -u +%TZ) paused older than ${M} min: $(grep -c . <<< "$L") (all paused: $(find "$D" -maxdepth 1 -name '.autocover-paused-*' | wc -l))"
[ -n "$L" ] && while read -r f; do echo "  $(date -u -r "$f" +%TZ) ${f##*/}"; done <<< "$L"
[ "${SWEEP:-0}" = 1 ] || { echo "DRY (SWEEP=1 removes)"; exit 0; }
n=0; [ -n "$L" ] && while read -r f; do rm -f "$f" && n=$((n+1)); done <<< "$L"
echo "$(date -u +%TZ) SWEPT $n"
