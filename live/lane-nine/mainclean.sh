#!/bin/bash
# L9 read-only CLEAN read of a main-based PR head. Usage: mainclean.sh <PR> <head40> <old-head-prefix>
export GIT_OPTIONAL_LOCKS=0
cd "${L9_REPO:-/home/reviewer/src/sample_project}" || exit 2
# mtc <A> <B>: merge-tree with ITS OWN rc (never through a pipe). Sets MT_OUT MT_RC MT_TREE MT_MARK MT_CLASS.
# CLEAN only on rc 0 AND 0 conflict-marker files in the result tree; rc 1 = CONFLICT; any other rc = ERROR.
mtc(){ MT_OUT=$(git merge-tree --write-tree --name-only "$1" "$2" 2>&1); MT_RC=$?; MT_TREE=$(sed -n 1p <<<"$MT_OUT"); MT_MARK=-
  if [ "$MT_RC" -le 1 ] && git cat-file -e "$MT_TREE^{tree}" 2>/dev/null; then
    MT_MARK=$(git grep -lE '^(<<<<<<<|>>>>>>>) ' "$MT_TREE" -- 2>/dev/null | wc -l); fi
  case "$MT_RC" in 0) if [ "$MT_MARK" = 0 ]; then MT_CLASS=CLEAN; else MT_CLASS=CONFLICT-MARKERS; fi;; 1) MT_CLASS=CONFLICT;; *) MT_CLASS=ERROR;; esac; }
P=$1
H=$2
O=$3
K=f9676c3ad23d13b2d238785defa916c549e44bf0
I=693725f2404f6b44e7b176a1da3b5f78df73b520
I0=ac36ae805bf30c25aaee84cbbf48cc17f47a35d7
git fetch -q origin main "pull/$P/head:refs/l9pre/$P-now"
M=$(git rev-parse origin/main)
G=$(git rev-parse "refs/l9pre/$P-now")
echo "== #$P main=$M"
echo " gh head $G (asked $H)"
if [ "$G" = "$H" ]; then echo " gh head EQUAL"; else echo " gh head DIFFERS"; fi
gh pr view "$P" --json baseRefName,mergeable,state -q '" base=" + .baseRefName + " " + .mergeable + " " + .state'
if git merge-base --is-ancestor "$M" "$H"; then echo " on main tip: yes"; else echo " on main tip: NO"; fi
echo " commits over main: $(git rev-list --count "$M..$H")  merges: $(git rev-list --merges --count "$M..$H")"
if git merge-base --is-ancestor "$K" "$H"; then echo " KEYSTONE IN HEAD"; else echo " keystone not in head"; fi
if git merge-base --is-ancestor "$I" "$H"; then echo " integration tip IN HEAD"; else echo " integration not in head"; fi
git log --format=%H "$I0..$K" > /tmp/l9-mc-k.txt
git log --format=%H "$M..$H" > /tmp/l9-mc-h.txt
echo " keystone-only commits shared: $(grep -cxFf /tmp/l9-mc-k.txt /tmp/l9-mc-h.txt)"
OF=$(git rev-parse --verify -q "$O^{commit}")
if [ -z "$OF" ]; then git fetch -q origin "$O" 2>/dev/null; OF=$(git rev-parse --verify -q "$O^{commit}"); fi
echo " old head $OF"
if [ -n "$OF" ]; then
  mtc "$M" "$OF"; T=$MT_TREE
  HT=$(git rev-parse "$H^{tree}")
  if [ "$MT_CLASS" != CLEAN ]; then echo " merge-tree(main, old) rc=$MT_RC $MT_CLASS markers=$MT_MARK: NOT-CLEAN"; sed -n '2,/^$/p' <<<"$MT_OUT" | grep -v '^$' | sed 's/^/   CONFLICT /'
  elif [ "$T" = "$HT" ]; then echo " merge-tree(main, old) rc=0 CLEAN $T == head tree: TREE-EQ"; else echo " merge-tree(main, old) rc=0 CLEAN $T != head tree $HT: TREE-DIFF"; fi
fi
git log --format='  %h %an | %s' "$M..$H" | cut -c1-120 | head -n 14
[ -n "$(git grep -lE '^(<<<<<<<|>>>>>>>) ' "$H" -- 2>/dev/null)" ] && echo " MARKERS IN HEAD TREE: NOT-CLEAN"
echo " AI trailers: $(git log --format=%B "$M..$H" | grep -ciE 'co-authored-by: claude|generated with \[claude')"
echo " diff vs main: $(git diff --shortstat "$M" "$H")"
