#!/bin/bash
# i3-reavoid.sh (XO 03:1xZ): at 04:15Z put worker_c back in rr/SLOTPICK-AVOID and its 24 slots in rr/SLOT-EXCLUSIVE (same as interim-stop.sh step 1).
set -u; RR=${RR:-/var/tmp/example-lane/rr}; H=worker_c; TAGX=worker_c-stopping-captain-1600AEDT
SL='3a 3b 3c 3d 3e 3f 3g 3h 3i 3j 3k 3l 3m 3n 3o 3p 3q 3r 3s 3t 3u 3v 3w 3x'
grep -qx "$H" "$RR/SLOTPICK-AVOID" 2>/dev/null || { cp -p "$RR/SLOTPICK-AVOID" "$RR/SLOTPICK-AVOID.new" 2>/dev/null || : > "$RR/SLOTPICK-AVOID.new"; echo "$H" >> "$RR/SLOTPICK-AVOID.new"; mv "$RR/SLOTPICK-AVOID.new" "$RR/SLOTPICK-AVOID"; }
cp -p "$RR/SLOT-EXCLUSIVE" "$RR/SLOT-EXCLUSIVE.new" 2>/dev/null || : > "$RR/SLOT-EXCLUSIVE.new"
for s in $SL; do awk -v s="$s" '$1 == s {f=1} END {exit !f}' "$RR/SLOT-EXCLUSIVE.new" || echo "$s $TAGX" >> "$RR/SLOT-EXCLUSIVE.new"; done
mv "$RR/SLOT-EXCLUSIVE.new" "$RR/SLOT-EXCLUSIVE"
echo "AVOID: $(grep -cx "$H" "$RR/SLOTPICK-AVOID") EXCLUSIVE-3x: $(awk '$1 ~ /^3[a-x]$/' "$RR/SLOT-EXCLUSIVE" | wc -l) at $(date -u +%TZ)"
