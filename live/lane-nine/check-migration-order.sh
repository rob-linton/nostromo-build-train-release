#!/bin/bash
# check-migration-order.sh <head40> [tip-ref] (XO 3 Dec landing rule): every NEW migration version the head adds under
# backend/migrations/ (vs the merge-base with the integration tip) must sort ABOVE the tip's highest version.
# Prints MIGRATION-ORDER OK|NONE|BAD ...; exit 0 OK/NONE, 1 BAD, 2 cannot look.
set -u; H=${1:?head40}; G=${MO_GIT:-/home/reviewer/src/sample_project6}; T=${2:-origin/integration/ExampleOrg-agents}
git -C "$G" cat-file -e "$H^{commit}" 2>/dev/null || { echo "MIGRATION-ORDER COULD-NOT-LOOK head ${H:0:8} not in $G"; exit 2; }
mb=$(git -C "$G" merge-base "$T" "$H") || { echo "MIGRATION-ORDER COULD-NOT-LOOK no merge-base"; exit 2; }
ver() { sed -nE 's#^backend/migrations/([0-9]{8,})_.*#\1#p'; }
# XO 3 Dec (review LOW): a git error never reads as a pass: each git read is checked on its own, then parsed.
tl=$(git -C "$G" ls-tree -r --name-only "$T" -- backend/migrations 2>/dev/null) || { echo "MIGRATION-ORDER COULD-NOT-LOOK cannot list migrations at $T"; exit 2; }
tipmax=$(printf '%s\n' "$tl" | ver | sort -n | tail -n 1)
dl=$(git -C "$G" diff --diff-filter=A --name-only "$mb" "$H" -- backend/migrations 2>/dev/null) || { echo "MIGRATION-ORDER COULD-NOT-LOOK cannot diff ${mb:0:8}..${H:0:8}"; exit 2; }
new=$(printf '%s\n' "$dl" | ver | sort -n)
[ -n "$new" ] || { echo "MIGRATION-ORDER NONE head ${H:0:8} adds no migration (tip max ${tipmax:-none})"; exit 0; }
bad=$(for v in $new; do [ "$v" -gt "${tipmax:-0}" ] || echo "$v"; done)
[ -z "$bad" ] && { echo "MIGRATION-ORDER OK head ${H:0:8} new $(echo $new) > tip max $tipmax"; exit 0; }
# WINDOW-EXEMPT (XO minute 12 Dec ~20:4xZ, observer direction; L9): ONLY #86058 (the window) and ONLY at a head pinned in
# $MO_WINDOW_EXEMPT ("16058 <head40> [blob40 ...]"). Each BAD stamp passes only when every file with that stamp is
# byte-identical (same blob) to the file on $MO_INT_REF, or its head blob is pinned on that line (an XO-named allowlist).
# Any other BAD still refuses; anything unreadable refuses (fail closed). Logged MIGRATION-ORDER WINDOW-EXEMPT.
WX=${MO_WINDOW_EXEMPT:-/var/tmp/lane-nine/window-exempt.txt}; I=${MO_INT_REF:-origin/integration/ExampleOrg-agents}
wl=$(grep -E "^16058 $H( |$)" "$WX" 2>/dev/null | head -n 1)
if [ -n "$wl" ]; then
  allow=" $(echo "$wl" | cut -d' ' -f3-) "; ml=$(git -C "$G" ls-tree --name-only "$H" backend/migrations/ 2>/dev/null) || ml=""
  nonx=""; why=""
  for v in $bad; do
    fs=$(printf '%s\n' "$ml" | grep -E "^backend/migrations/${v}_" || true)
    [ -n "$fs" ] || { nonx="$nonx $v"; why="$why $v:no-file"; continue; }
    for f in $fs; do
      hb=$(git -C "$G" rev-parse -q --verify "$H:$f" 2>/dev/null) || hb=""; ib=$(git -C "$G" rev-parse -q --verify "$I:$f" 2>/dev/null) || ib=""
      if [ -n "$hb" ] && [ "$hb" = "$ib" ]; then :; elif [ -n "$hb" ] && [[ "$allow" == *" $hb "* ]]; then why="$why $v:pinned-${hb:0:8}"
      else nonx="$nonx $v"; why="$why $v:differs(${hb:0:8}/${ib:0:8})"; break; fi
    done
  done
  if [ -z "$nonx" ]; then echo "MIGRATION-ORDER WINDOW-EXEMPT head ${H:0:8} (#86058): $(echo $bad) below tip max $tipmax, each byte-identical on $(git -C "$G" rev-parse --short=8 "$I" 2>/dev/null || echo "$I")${why:+ or pinned:$why}"; exit 0; fi
  echo "MIGRATION-ORDER WINDOW-EXEMPT-REFUSED head ${H:0:8} (#86058): not exempt:$nonx ($why )" >&2
fi
echo "MIGRATION-ORDER BAD head ${H:0:8}: $(echo $bad) not above tip max $tipmax ($(git -C "$G" rev-parse --short=8 "$T")): the owner renumbers at restack"; exit 1
