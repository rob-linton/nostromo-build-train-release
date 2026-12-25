#!/bin/bash
# L6 25 Dec: joincheck.sh <head> [main-ref]: does git's join with main bring exactly the change's own lines? (a squashed parent can double a block without a conflict)
S=/home/reviewer/src/sample_project6; H=$1; M=${2:-refs/l2sim/main-now}; cd $S; [ -n "${2:-}" ] || git fetch -q --no-write-fetch-head "$(git config --get-regexp 'remote\..*\.url' | awk 'NR==1{print $2}')" +refs/heads/main:$M
o=$(git merge-tree --write-tree $M $H); rc=$?; t=$(head -1 <<<"$o"); b=$(git merge-base $M $H)
echo "main=$(git rev-parse --short=8 $M) head=$(git rev-parse --short=8 $H) base=${b:0:8} rc=$rc"; [ $rc = 0 ] || { grep '^CONFLICT' <<<"$o"; exit 1; }
git grep -nE "^(<<<<<<< |>>>>>>> )" $H -- $(git diff --name-only $M $H | head -400) 2>/dev/null | head -3 | sed "s/^/MARKERS /"; git grep -qE "^(<<<<<<< |>>>>>>> )" $H -- $(git diff --name-only $M $H | head -400) 2>/dev/null && { echo "MARKERS: conflict markers in the head itself: do not push"; exit 1; }   # L6 25 Dec 21:52: my join of #89789 had them
# 1) added lines main->joined that exist more often in a file than in the head AND in main
git diff --name-only $M $t | while read -r f; do python3 -I - "$f" <(git show $M:"$f" 2>/dev/null) <(git show $H:"$f" 2>/dev/null) <(git show $t:"$f" 2>/dev/null) <<'P'
import sys,collections as c
f,m,h,t=sys.argv[1:]; r=lambda p:c.Counter(l for l in open(p,errors='replace').read().split('\n') if len(l.strip())>12)
M,H,T=r(m),r(h),r(t); x=[(l,T[l],M[l],H[l]) for l in T if T[l]>max(M[l],H[l])]
if x: print('DOUBLED',f,len(x),repr(x[0])[:160])
P
done
echo "own numstat base..head: $(git diff --shortstat $b $H)"; echo "joined numstat main..join: $(git diff --shortstat $M $t)"
