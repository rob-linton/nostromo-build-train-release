#!/bin/bash
# L9 10 Dec (XO 17:3xZ): list migrations with a FUTURE stamp (> date -u now) on int, main and every open PR head. Read-only (dryG).
set -u
G=/var/tmp/lane-nine/dryG.git; NOW=$(date -u +%Y%m%d%H%M%S); echo "now=$NOW"
git --git-dir=$G fetch -q origin +refs/heads/integration/ExampleOrg-agents:refs/l9s/int +refs/heads/main:refs/l9s/main </dev/null 2>/dev/null
fut() { git --git-dir=$G ls-tree --name-only "$1:backend/migrations" 2>/dev/null | grep -oE '^[0-9]{14}' | awk -v n="$NOW" '$1>n'; }
for r in refs/l9s/int refs/l9s/main; do f=$(fut $r | tr '\n' ' '); echo "${r##*/}: future=[${f}]"; done
gh pr list -R ExampleOrg/sample_project --state open --limit 400 --json number,headRefOid -q '.[] | "\(.number) \(.headRefOid)"' </dev/null > /tmp/l9fm.$$ || { echo COULD-NOT-LOOK gh; exit 2; }
miss=""; while read -r p h; do git --git-dir=$G cat-file -e $h 2>/dev/null || miss="$miss +refs/pull/$p/head:refs/l9chk/$p"; done < /tmp/l9fm.$$
[ -n "$miss" ] && git --git-dir=$G fetch -q origin $miss 2>/dev/null </dev/null
n=0; u=0; while read -r p h; do git --git-dir=$G cat-file -e $h 2>/dev/null || { u=$((u+1)); echo "UNREAD #$p"; continue; }
  f=$(fut $h | tr '\n' ' '); [ -n "$f" ] && { echo "FUTURE #$p ${h:0:8}: $f"; n=$((n+1)); }; done < /tmp/l9fm.$$
echo "heads=$(grep -c '' /tmp/l9fm.$$) future_heads=$n unread=$u"; rm -f /tmp/l9fm.$$
