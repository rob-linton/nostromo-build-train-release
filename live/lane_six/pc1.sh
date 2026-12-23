#!/bin/bash
# pc1.sh <PR|-> <head40> <bundle> <lease40|new> <base-branch> [new-branch]: pc-base + my own checks vs current main
cd /home/reviewer/src/sample_project6; P=$1 h=$2 B=$3 l=$4 bb=$5 nb=${6:-}
echo "#### $P ${h:0:8} bundle-sha=$(sha256sum $B | cut -c1-8)"
bash /tmp/lane_six/pc-base-lb.sh $P $h $B $l $bb $nb 2>&1 | tail -n 12 | cut -c1-200
m=$(git ls-remote origin refs/heads/main | cut -f1); git fetch -q --no-write-fetch-head origin $m:refs/l2sim/main-now
git cat-file -e $h^{commit} 2>/dev/null || { echo "NO-HEAD-OBJECT"; exit 2; }
b=$(git merge-base refs/l2sim/main-now $h); net=0
while IFS=$'\t' read -r st a z; do case $st in R*) o=$a; n=$z;; D*) continue;; *) o=$a; n=$a;; esac; y1=$(git show $h:"$n" | grep -o '—' | wc -l); y=$(git show $b:"$o" 2>/dev/null | grep -o '—' | wc -l); [ $y1 -gt $y ] && net=$((net+y1-y)); done < <(git diff -M --name-status $b $h)
echo "main=${m:0:8} base=${b:0:8} CONFLICT=$(git merge-tree --write-tree --name-only refs/l2sim/main-now $h | grep -c CONFLICT) em-net=$net files=$(git diff --name-only $b $h | wc -l) commits=$(git rev-list --count $b..$h)"
echo "crates: $(git diff --name-only $b $h | grep -oE '^(backend/crates|tools|keyservice/crates)/[^/]+' | sort -u | tr '\n' ' ')"
echo "nondocs: $(git diff --name-only $b $h | grep -vE '^(docs/|Documentation/|\.claude/)' | head -n 8 | tr '\n' ' ')"
echo "closing/attr: $(git log --format=%B $b..$h | grep -ciE '\b(close[sd]?|fix(e[sd])?|resolve[sd]?) #[0-9]+|must-fix #|co-authored')"
