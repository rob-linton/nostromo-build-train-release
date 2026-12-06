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
echo "MIGRATION-ORDER BAD head ${H:0:8}: $(echo $bad) not above tip max $tipmax ($(git -C "$G" rev-parse --short=8 "$T")): the owner renumbers at restack"; exit 1
