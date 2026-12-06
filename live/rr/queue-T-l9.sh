#!/bin/bash
# L9 3 Dec: own-test rows on a build host as named T: steps (cargo/test-lane via the slot's $TL and $A4).
# Usage: queue-T-l9.sh <tagstem> <sha40> <slot> "T:label|cmd" ...   (cmd may use $TL, $A4; it runs in backend/)
(
set -u; cd /var/tmp/example-lane/rr
TS=${1:?tagstem}; H=${2:?sha}; S=${3:?slot}; shift 3; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }; [ $# -ge 1 ] || { echo NEED-STEPS; exit 2; }
# XO 2 Dec (three hand-built rows never ran): steps come only from /var/tmp/lane-nine/row.sh, which checks, prints and dry-runs them
# and exports L9_ROWGEN = sha256 of exactly these steps. Anything else is refused before a slot is touched.
tok=$(printf '%s\n' "$@" | sha256sum | cut -c1-64); [ "${L9_ROWGEN:-}" = "$tok" ] || { echo "ERROR ROWGEN-REFUSE: launch rows only through /var/tmp/lane-nine/row.sh (no matching step token)"; exit 2; }
( . ./slot$S-q.sh; P="$P|^ *Running |^test result|panicked|error\[E|^warning: unused"
  steps=(); for s in "$@"; do steps+=("$(eval "echo \"$s\"")"); done
  q $TS-${H:0:8}-$S $H "${steps[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|^'"$TS"
)
