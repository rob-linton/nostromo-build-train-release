#!/bin/bash
# L9: remove the class-release lines of 4 MERGED PRs (by hand as planned): 16357 (merged 16:21:37Z), tag:l4g12main (#86359,
# 17:03:54Z), 16361 (16:57:17Z), 16365 (17:47:41Z). At a signer gap, under the class lock. Exact-line patterns only.
set -u; B=/var/tmp/lane-nine/batch-gn; PAT='^(16357|16361|16365) |^tag:l4g12main '
( exec 9>$B/.class.lock; flock 9
for i in $(seq 1 300); do pgrep -f '^python3 .*autosign-l9.py --sign' >/dev/null || break; sleep 5; done
pgrep -f '^python3 .*autosign-l9.py --sign' >/dev/null && { echo "SIGNER STILL RUNNING: not written"; exit 3; }
cd /var/tmp/example-lane/rr; ts=$(date -u +%Y%m%dT%H%M%SZ); n0=$(grep -cE "$PAT" class-release.txt)
[ "$n0" = 4 ] || { echo "matching lines=$n0 (expected 4): not touched"; exit 4; }
cp -p class-release.txt class-release.txt.bak-merged4-$ts
grep -vE "$PAT" class-release.txt > class-release.txt.tmp-l9.$$ && chmod --reference=class-release.txt class-release.txt.tmp-l9.$$ && mv class-release.txt.tmp-l9.$$ class-release.txt
echo "- $(date -u +%FT%TZ) L9 class-release -16357 -tag:l4g12main -16361 -16365 (all 4 PRs MERGED; removed by hand as planned). $(wc -l < class-release.txt) lines; bak .bak-merged4-$ts" | tee -a /var/tmp/lane-nine/CHANGES.md
echo "$(date -u +%FT%TZ) L9 class-release -16357 -tag:l4g12main -16361 -16365 (PRs merged); bak class-release.txt.bak-merged4-$ts" >> /var/tmp/example-lane/rr/CHANGES
echo "left=$(grep -cE "$PAT" class-release.txt)" )
