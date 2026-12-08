#!/bin/bash
# L9 read-only CLEAN read of a NEW integration-based branch (no PR yet). Usage: newbranch-check.sh <local-clone> <head40> <tag>
export GIT_OPTIONAL_LOCKS=0
cd "${L9_REPO:-/home/reviewer/src/sample_project}" || exit 2
# mtc <A> <B>: merge-tree with ITS OWN rc (never through a pipe). Sets MT_OUT MT_RC MT_TREE MT_MARK MT_CLASS.
# CLEAN only on rc 0 AND 0 conflict-marker files in the result tree; rc 1 = CONFLICT; any other rc = ERROR.
mtc(){ MT_OUT=$(git merge-tree --write-tree --name-only "$1" "$2" 2>&1); MT_RC=$?; MT_TREE=$(sed -n 1p <<<"$MT_OUT"); MT_MARK=-
  if [ "$MT_RC" -le 1 ] && git cat-file -e "$MT_TREE^{tree}" 2>/dev/null; then
    MT_MARK=$(git grep -lE '^(<<<<<<<|>>>>>>>) ' "$MT_TREE" -- 2>/dev/null | wc -l); fi
  case "$MT_RC" in 0) if [ "$MT_MARK" = 0 ]; then MT_CLASS=CLEAN; else MT_CLASS=CONFLICT-MARKERS; fi;; 1) MT_CLASS=CONFLICT;; *) MT_CLASS=ERROR;; esac; }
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
  mtc "$P1" "$P2"; AT=$MT_TREE
  echo " merge ${MC:0:8} = ${P1:0:8} + ${P2:0:8}; auto rc=$MT_RC $MT_CLASS markers=$MT_MARK tree $AT; merge tree $(git rev-parse "$MC^{tree}")"
  sed -n '2,/^$/p' <<<"$MT_OUT" | grep -v '^$' | sed 's/^/   CONFLICT /'
  [ -n "$(git grep -lE '^(<<<<<<<|>>>>>>>) ' "$MC" -- 2>/dev/null)" ] && echo "   MARKERS IN MERGE COMMIT ${MC:0:8}: NOT-CLEAN"
  echo "   merge vs auto: $(git diff --shortstat "$AT" "$MC")"
  git diff --name-only "$AT" "$MC" | sed 's/^/   differs: /' | head -n 10
done
mtc "$IT" "$H"; T=$MT_TREE; HT=$(git rev-parse "$H^{tree}")
echo " merge-tree onto integration tip: rc=$MT_RC $MT_CLASS markers=$MT_MARK tree $T vs head tree $HT"
[ "$MT_CLASS" = CLEAN ] || sed -n '2,/^$/p' <<<"$MT_OUT" | grep -v '^$' | sed 's/^/   CONFLICT /'
if [ "$MT_CLASS" != CLEAN ]; then echo " TIP-VERDICT: NOT-CLEAN ($MT_CLASS rc=$MT_RC markers=$MT_MARK)"
elif [ "$T" = "$HT" ]; then echo " TIP-VERDICT: CLEAN TREE-EQ"; else echo " TIP-VERDICT: CLEAN TREE-DIFF"; fi
echo " head vs integration tip: $(git diff --shortstat "$IT" "$H")"
echo " AI trailers: $(git log --no-merges --format=%B "$IT..$H" | grep -ciE 'co-authored-by: claude|generated with \[claude')"
