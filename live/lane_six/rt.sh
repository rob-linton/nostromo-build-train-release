#!/bin/bash
# rt.sh <src-stepfile> <old40> <new40> <oldstem> <newstem> : retarget a step file, drop T:chat-suite; prints the new path
set -euo pipefail; S=$1; O=$2; N=$3; os=$4; ns=$5; D=/tmp/lane_six/s-$ns-${N:0:8}.txt
grep -v '^T:chat-suite|' "$S" | sed -e "s/$O/$N/g" -e "s/${O:0:8}/${N:0:8}/g" -e "s/$os-/$ns-/g" > "$D"
[ "$(grep -c "${O:0:8}" "$D")" = 0 ] || { echo "OLD-SHA-LEFT $D"; exit 1; }
echo "$D $(grep -c . "$D")"
