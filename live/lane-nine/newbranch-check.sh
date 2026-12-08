#!/bin/bash
# L9 read-only CLEAN read of a NEW integration-based branch (no PR yet). Usage: newbranch-check.sh <local-clone> <head40> <tag>
export GIT_OPTIONAL_LOCKS=0
cd /home/reviewer/src/sample_project || exit 2
W=$1
H=$2
TAG=$3
K=f9676c3ad23d13b2d238785defa916c549e44bf0
I=693725f2404f6b44e7b176a1da3b5f78df73b520
I0=ac36ae805bf30c25aaee84cbbf48cc17f47a35d7
git fetch -q "$W" "$H:refs/l9pre/$TAG-${H:0:8}"
git fetch -q origin integration/ExampleOrg-agents
IT=$(git rev-parse origin/integration/ExampleOrg-agents)
echo "== $TAG head $H; origin integration tip $IT"
for c in c6c772b5f7239da0228bc9760bbed185eee92381 52a4fe4172a7fa7e1678f81d72c699c1e6437d48 "$I" "$IT"; do
  if git merge-base --is-ancestor "$c" "$H"; then echo " ${c:0:8} in head"; else echo " ${c:0:8} NOT in head"; fi
done
if git merge-base --is-ancestor "$K" "$H"; then echo " KEYSTONE IN HEAD"; else echo " keystone not in head"; fi
git log --format=%H "$I0..$K" > /tmp/l9-nb-k.txt
git log --format=%H "$IT..$H" > /tmp/l9-nb-h.txt
echo " keystone-only commits shared: $(grep -cxFf /tmp/l9-nb-k.txt /tmp/l9-nb-h.txt)"
echo " commits over integration tip: $(git rev-list --count "$IT..$H")  merges: $(git rev-list --merges --count "$IT..$H")"
git log --format='  %h %p | %an | %s' "$IT..$H" | cut -c1-150
for MC in $(git rev-list --merges "$IT..$H"); do
  P1=$(git rev-parse "$MC^1"); P2=$(git rev-parse "$MC^2")
  AT=$(git merge-tree --write-tree --name-only "$P1" "$P2" | head -n 1); MRC=$?
  echo " merge ${MC:0:8} = ${P1:0:8} + ${P2:0:8}; auto tree $AT; merge tree $(git rev-parse "$MC^{tree}")"
  git merge-tree --write-tree --name-only "$P1" "$P2" | sed -n '2,/^$/p' | grep -v '^$' | sed 's/^/   CONFLICT /'
  echo "   merge vs auto: $(git diff --shortstat "$AT" "$MC")"
  git diff --name-only "$AT" "$MC" | sed 's/^/   differs: /' | head -n 10
done
T=$(git merge-tree --write-tree "$IT" "$H" | head -n 1)
echo " merge-tree onto integration tip: $T vs head tree $(git rev-parse "$H^{tree}")"
echo " head vs integration tip: $(git diff --shortstat "$IT" "$H")"
echo " AI trailers: $(git log --no-merges --format=%B "$IT..$H" | grep -ciE 'co-authored-by: claude|generated with \[claude')"
