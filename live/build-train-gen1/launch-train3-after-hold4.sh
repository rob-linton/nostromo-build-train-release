#!/usr/bin/env bash
# Train 3 launcher (owner L6, XO GO 2026-09-25): run the train from #8194's runner with the two L2 holds, but only
# after L1's G-0 stack hold (pending mark "l1-g0-stack-hold4") has taken the lock — never by overwriting a live
# pending mark (that would steal its priority). Waits while /var/tmp/build-train/pending names a LIVE process.
set -u
PENDING=/var/tmp/build-train/pending
LOG=/var/tmp/build-train/driver-train3-$(date +%Y%m%d-%H%M%S).log
RUNNER=/var/tmp/wt-train-hold/scripts/build_train.py
echo "launcher: waiting for any live pending mark to clear ($(cat "$PENDING" 2>/dev/null)) $(date -Is)" >> "$LOG"
deadline=$(( $(date +%s) + 6*3600 ))
while :; do
  pid=""; read -r pid _ < "$PENDING" 2>/dev/null
  case $pid in ''|*[!0-9]*) break ;; esac
  [ -d "/proc/$pid" ] || break
  [ "$(date +%s)" -lt "$deadline" ] || { echo "launcher: gave up after 6h, mark still live: $(cat "$PENDING")" >> "$LOG"; exit 3; }
  sleep 20
done
echo "launcher: pending clear ($(cat "$PENDING" 2>/dev/null)); starting train 3 $(date -Is)" >> "$LOG"
cd /home/reviewer/src/sample_project6 || exit 9
BUILD_TRAIN_CLONE=/home/reviewer/src/sample_project6 nice -n 10 python3 "$RUNNER" run \
  --hold PR/ice-l2-c052-allowlist-seal --hold PR/ice-l2-c092-copy-column-governance >> "$LOG" 2>&1
echo "launcher: runner exited rc=$? $(date -Is)" >> "$LOG"
