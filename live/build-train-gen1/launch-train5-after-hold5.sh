#!/usr/bin/env bash
# Train 5 launcher (owner L6, XO ruling 2026-09-25): after L1's G-0 hold5 (pid 1343823, l1-g0-run5.sh) EXITS, reset the
# cursor 146 -> 66 (train 4 was inconclusive: lines 67-146 were never really consumed) and run the NEW runner
# (PR/build-train-doc-union c500eee74, #8225) with the two L2 holds. The pending mark is set by the runner itself, so it
# appears only after hold5 exits — never ahead of G-0. Never overwrites a live pending mark.
set -u
HOLD5=1343823
DIR=/var/tmp/build-train
LOG=$DIR/driver-train5-$(date +%Y%m%d-%H%M%S).log
RUNNER=/var/tmp/wt-train-docunion/scripts/build_train.py
say() { echo "launcher: $* $(date -Is)" >> "$LOG"; }
say "waiting for hold5 (pid $HOLD5) to exit"
deadline=$(( $(date +%s) + 8*3600 ))
while [ -d "/proc/$HOLD5" ]; do
  [ "$(date +%s)" -lt "$deadline" ] || { say "gave up after 8h: hold5 still running"; exit 3; }
  sleep 20
done
while :; do   # never cut in ahead of another live pending mark (e.g. a hold6)
  pid=""; read -r pid _ < "$DIR/pending" 2>/dev/null
  case $pid in ''|*[!0-9]*) break ;; esac
  [ -d "/proc/$pid" ] || break
  [ "$(date +%s)" -lt "$deadline" ] || { say "gave up: pending mark still live: $(cat "$DIR/pending")"; exit 3; }
  sleep 20
done
say "hold5 exited; pending clear"
[ "$(git -C /var/tmp/wt-train-docunion rev-parse --short=9 HEAD)" = "c500eee74" ] && [ -z "$(git -C /var/tmp/wt-train-docunion status --porcelain)" ] \
  || { say "runner checkout is not the clean c500eee74 — refusing"; exit 4; }
cur=$(cat "$DIR/consumed")
if [ "$cur" = "146" ]; then
  echo 66 > "$DIR/consumed.tmp.$$" && mv "$DIR/consumed.tmp.$$" "$DIR/consumed"
  say "cursor reset 146 -> 66 (XO ruling: train 4 was inconclusive)"
else
  say "cursor is $cur, not 146 — something consumed the queue since; NOT resetting, NOT running"; exit 5
fi
cd /home/reviewer/src/sample_project6 || exit 9
BUILD_TRAIN_CLONE=/home/reviewer/src/sample_project6 nice -n 10 python3 "$RUNNER" run \
  --hold PR/ice-l2-c052-allowlist-seal --hold PR/ice-l2-c092-copy-column-governance >> "$LOG" 2>&1
say "runner exited rc=$?"
