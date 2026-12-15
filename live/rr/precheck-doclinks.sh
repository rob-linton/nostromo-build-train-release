#!/bin/bash
# precheck-doclinks.sh <pr:sha>...: XO ruling 21 Nov. For each pre-check member whose diff vs origin/main touches docs/ or
# Documentation/, run scripts/check-cluster-doc-links.py on a clean archive of main and of main+member (merge-tree), and
# print one line per member. A non-zero count above main's is reported to the member's owner. Read-only.
# L6 15 Dec (observer option (a)): no fetch of origin/main in sample_project6 (the #86792 fetch race stopped main for 23 min).
# main is read by `git ls-remote`; a commit missing here is fetched only into the private ref refs/l2sim/doclinks-main
# (members: refs/l2sim/doclinks-pr<N>), --no-write-fetch-head, so origin/* and FETCH_HEAD are never touched.
set -u; cd /home/reviewer/src/sample_project6 || exit 2
M=$(git ls-remote origin refs/heads/main | cut -f1)
[ ${#M} = 40 ] || { echo "COULD-NOT-LOOK ls-remote"; exit 2; }
if ! git cat-file -e "$M^{commit}" 2>/dev/null; then
  git fetch -q --no-write-fetch-head origin "+refs/heads/main:refs/l2sim/doclinks-main" || { echo "COULD-NOT-LOOK fetch"; exit 2; }
  git cat-file -e "$M^{commit}" 2>/dev/null || M=$(git rev-parse refs/l2sim/doclinks-main)   # main moved between the two reads
fi
count(){ local d; d=$(mktemp -d); git archive "$1" | tar -x -C "$d"; (cd "$d" && timeout 180 python3 -I scripts/check-cluster-doc-links.py 2>&1 | grep -oE '^[0-9]+ broken' | grep -oE '^[0-9]+'); rm -rf "$d"; }
mb=$(count $M); [ -n "$mb" ] || { echo "COULD-NOT-LOOK main"; exit 2; }
echo "DOCLINKS main ${M:0:8} broken=$mb"
for ps in "$@"; do pr=${ps%%:*}; s=${ps#*:}
  git cat-file -e "$s^{commit}" 2>/dev/null || git fetch -q --no-write-fetch-head origin "+refs/pull/$pr/head:refs/l2sim/doclinks-pr$pr" 2>/dev/null
  git cat-file -e "$s^{commit}" 2>/dev/null || { echo "DOCLINKS #$pr ${s:0:8} COULD-NOT-LOOK (head not fetched)"; continue; }
  if ! git diff --name-only "$M"..."$s" | grep -qE '^(docs|Documentation)/'; then echo "DOCLINKS #$pr ${s:0:8} skip (no docs)"; continue; fi
  t=$(git merge-tree --write-tree "$M" "$s" | head -n1) || { echo "DOCLINKS #$pr ${s:0:8} COULD-NOT-LOOK (conflicts with main)"; continue; }
  c=$(git commit-tree "$t" -p "$M" -p "$s" -m doclinks); n=$(count "$c")
  [ -n "$n" ] || { echo "DOCLINKS #$pr ${s:0:8} COULD-NOT-LOOK"; continue; }
  [ "$n" -gt "$mb" ] && v=RED || v=ok
  echo "DOCLINKS #$pr ${s:0:8} broken=$n (main $mb) $v"
done
