#!/usr/bin/env bash
# Stage-0 train (XO 2026-09-25): #8216 (PR/ice-l4-s0-prov-test-support @ 7ca3a6bd1, shared line 199) + #8223
# (PR/ice-l1-tck-fixture-addressing @ 8bd981e10, shared line 237, functional_evidence hold8). PRIVATE queue: the shared
# cursor and every other lane's lines are untouched. SHARED pending mark (lanes defer). Runner: merged main f4a4cee00
# (per-member cursor, K0 attribution, disk guard, compile-only grade). Results copied to the shared results dir.
set -u
K=/var/tmp/build-train-s0t; LOG=$K/driver.log
cd /home/reviewer/src/sample_project6 || exit 9
echo "s0t: start $(date -Is)" >> "$LOG"
BUILD_TRAIN_DIR=$K BUILD_TRAIN_PENDING=/var/tmp/build-train/pending BUILD_TRAIN_PRIORITY=/var/tmp/build-train/priority \
  BUILD_TRAIN_CLONE=/home/reviewer/src/sample_project6 nice -n 10 python3 $K/runner/build_train.py run >> "$LOG" 2>&1
rc=$?
for f in "$K"/results/train-*; do cp -n "$f" /var/tmp/build-train/results/ 2>/dev/null; done
echo "s0t: runner exited rc=$rc $(date -Is); results copied to /var/tmp/build-train/results/" >> "$LOG"
