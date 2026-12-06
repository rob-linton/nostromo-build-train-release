#!/usr/bin/env bash
# Train 5 relaunch (owner L6, XO ordering ruling 2026-09-25 ~07:07): the #8232 runner (PR/build-train-g0-priority
# 33a1e1eee), which yields to a live G-0 priority mark (hold7), keeping the L2 holds. Cursor already 66 (the stopped
# train never advanced it).
set -u
LOG=/var/tmp/build-train/driver-train5b-$(date +%Y%m%d-%H%M%S).log
cd /home/reviewer/src/sample_project6 || exit 9
echo "launcher: cursor=$(cat /var/tmp/build-train/consumed) priority='$(cat /var/tmp/build-train/priority 2>/dev/null)' $(date -Is)" >> "$LOG"
BUILD_TRAIN_CLONE=/home/reviewer/src/sample_project6 nice -n 10 python3 /var/tmp/wt-train-prio/scripts/build_train.py run \
  --hold PR/ice-l2-c052-allowlist-seal --hold PR/ice-l2-c092-copy-column-governance >> "$LOG" 2>&1
echo "launcher: runner exited rc=$? $(date -Is)" >> "$LOG"
