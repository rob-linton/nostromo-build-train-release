#!/bin/bash
# cutover-at.sh <HH:MM utc> <loop> [cutover.sh args...]: wait for the minute, wait further while any guarded live file changed
# in the last 600 s (lane 9's own gap rule: a live change needs 10 quiet minutes on each side), then run cutover.sh once and
# write the start and done lines to rr/CHANGES.md. Output goes to ~/train-v3/cutover/<loop>.run.log as well as stdout.
set -u
AT=${1:?HH:MM}; L=${2:?loop}; shift 2
HERE=$(cd "$(dirname "$0")" && pwd); RR=/var/tmp/example-lane/rr; S9=/var/tmp/lane-nine; ST=${TRAIN_V3_STATE:-$HOME/train-v3}/cutover
mkdir -p "$ST"; LOG="$ST/$L.run.log"; say() { echo "$(date -u +%TZ) $*" | tee -a "$LOG"; }
target=$(date -u -d "today $AT" +%s) || exit 2
say "cutover-at: $L waits for $AT UTC"
while [ "$(date +%s)" -lt "$target" ]; do sleep 15; done
quiet() { local newest; newest=$(stat -c %Z "$S9"/*.sh "$S9/autosign-l9.py" "$RR"/automerge*.sh "$RR/slotpick.sh" "$RR/slotdefault.sh" 2>/dev/null | sort -n | tail -n 1); [ $(( $(date +%s) - ${newest:-0} )) -ge 600 ]; }
for i in $(seq 1 120); do quiet && break; [ "$i" = 1 ] && say "a guarded live file changed in the last 600 s: waiting for 10 quiet minutes (up to 30 min)"; sleep 15; done
quiet || { say "CUTOVER-NOT-STARTED $L: no 10 quiet minutes within 30 min of $AT; nothing was touched"; exit 3; }
echo "$(date -u +%FT%TZ) v3 (session -54, operator's order 6 Dec; XO agreed the plan 01:00Z) SERVICE CUT-OVER $L START: the hand-started copy is stopped between rounds and unit train-$L is enabled (install.sh --enable); rollback $ST/$L.rollback; plan /home/reviewer/src/build-train/docs/CUTOVER.md" >> "$RR/CHANGES.md"
bash "$HERE/cutover.sh" "$L" "$@" 2>&1 | tee -a "$LOG"; rc=${PIPESTATUS[0]}
if [ "$rc" = 0 ]; then res="DONE: $(tail -n 1 "$LOG" | cut -c1-160)"; else res="STOPPED rc=$rc: $(grep -E 'CUTOVER-STOP|READBACK FAIL' "$LOG" | tail -n 1 | cut -c1-200)"; fi
echo "$(date -u +%FT%TZ) v3 SERVICE CUT-OVER $L $res" >> "$RR/CHANGES.md"
say "cutover-at: $L finished rc=$rc"; exit "$rc"
