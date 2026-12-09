#!/bin/bash
# tlcap-set.sh <N> <why>: rr/TL-CAP first line = N by temp+mv (same dir), backup, read back with slotpick's own awk, CHANGES line.
set -u; N=${1:?N}; WHY=${2:?why}; RR=${TC_RR:-/var/tmp/example-lane/rr}; F=$RR/TL-CAP
[[ "$N" =~ ^[0-9]+$ ]] || { echo ABORT-N; exit 2; }
old=$(awk 'NF && $1 !~ /^#/ {print $1; exit}' "$F" 2>/dev/null)
TS=$(date -u +%Y%m%dT%H%M%SZ); cp -p "$F" "$RR/TL-CAP.bak-l6-$TS" || exit 4
T=$(mktemp "$RR/.TL-CAP.XXXXXX") || exit 4
{ echo "$N"; echo "# TL-CAP N=$N since $(date -u +%FT%TZ) (L6: $WHY). Was $old. Previous note:"; grep '^#' "$F" | head -n 1 | sed 's/^# /#   /'; } > "$T"
chmod --reference="$F" "$T" && mv -f "$T" "$F" || { rm -f "$T"; echo ABORT-mv; exit 5; }
SW=$(date -u +%H:%M:%S.%3NZ); R=$(awk 'NF && $1 !~ /^#/ {print $1; exit}' "$F")
echo "TL-CAP $old -> $R at $SW backup=TL-CAP.bak-l6-$TS"
echo "$(date -u +%FT%TZ) L6 rr/TL-CAP $old -> $R at $SW ($WHY); backup TL-CAP.bak-l6-$TS" >> "$RR/CHANGES"
[ "$R" = "$N" ] || { echo "READBACK-MISMATCH want $N got $R"; exit 6; }
