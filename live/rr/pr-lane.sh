#!/bin/bash
# pr-lane.sh <branch>: which lane clone(s) on this box have the branch locally (read-only). Prints "L<n> <clone>" lines.
b=$1
for pair in "L1 sample_project" "L2 sample_project2" "L3 sample_project3" "L4 sample_project4" "L5 sample_project5" "L6 sample_project6"; do
  set -- $pair; c=/home/reviewer/src/$2
  [ -d "$c/.git" ] || [ -f "$c/.git" ] || continue
  git -C "$c" show-ref --verify -q "refs/heads/$b" 2>/dev/null && echo "$1 $c"
done
for c in /home/reviewer/src/ExampleOrg-deployment2; do [ -d "$c" ] && git -C "$c" show-ref --verify -q "refs/heads/$b" 2>/dev/null && echo "L8 $c"; done
exit 0
