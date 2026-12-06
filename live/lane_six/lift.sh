#!/bin/bash
# lift.sh <PR> <after-PR> (L6 3 Dec, XO lift procedure + stale-clock rule): lift one held PR in the main queue.
#  1. gh pr edit --remove-label train-hold
#  2. qedit.py <queue> after <PR> <after-PR>   (place it behind the last in-flight PR)
#  3. drop "REFUSE #<PR> hold label" lines from union/chain-skip-main.txt
#  4. drop the PR's line from union/inorder-wait-main.txt (XO 3 Dec: a clock older than the lift times it out at once)
# Backs up every file it edits (.bak-lift<PR>). Prints one line per step; exits non-zero on the first failure.
set -u
# Fixture hooks: LIFT_Q (queue file), LIFT_U (union dir), LIFT_GH (command run instead of gh, e.g. "echo GH").
P=$1; A=$2; Q=${LIFT_Q:-/var/tmp/example-lane/rr/automerge-queue.txt}; U=${LIFT_U:-/var/tmp/lane-nine/union}
S=$U/chain-skip-main.txt; W=$U/inorder-wait-main.txt
grep -q "^$P " "$Q" || { echo "LIFT-FAIL #$P not in $Q"; exit 2; }
for f in "$Q" "$S" "$W"; do cp "$f" "$f.bak-lift$P" || { echo "LIFT-FAIL backup $f"; exit 3; }; done
( cd /home/reviewer/src/sample_project6 && ${LIFT_GH:-gh} pr edit "$P" --remove-label train-hold >/dev/null ) && echo "1 label removed #$P" || { echo "LIFT-FAIL label #$P"; exit 4; }
# L6 3 Dec 08:2xZ: A = "front" puts the PR at the head of the queue (nothing in flight to sit behind).
if [ "$A" = front ]; then python3 /var/tmp/lane-nine/qedit.py "$Q" front "$P" && echo "2 queue: #$P at front" || { echo "LIFT-FAIL qedit"; exit 5; }
else python3 /var/tmp/lane-nine/qedit.py "$Q" after "$P" "$A" && echo "2 queue: #$P after #$A" || { echo "LIFT-FAIL qedit"; exit 5; }; fi
# XO 3 Dec: grep rc 0 (lines kept) or 1 (no line kept) is a result; rc 2 (unreadable, missing, I/O) leaves the live
# file untouched and aborts, so a failed read never overwrites the skip or wait file with an empty or partial copy.
filt() { local f=$1 pat=$2 step=$3 rc; grep -v -- "$pat" "$f" > "$f.new"; rc=$?
  if [ $rc -gt 1 ]; then rm -f "$f.new"; echo "LIFT-FAIL step $step: grep rc=$rc on $f (left untouched)"; exit 6; fi
  mv "$f.new" "$f"; }
filt "$S" "REFUSE #$P hold label" 3; echo "3 skip lines left for #$P: $(grep -c "^$P " "$S")"
filt "$W" "^$P " 4; echo "4 inorder-wait lines left for #$P: $(grep -c "^$P " "$W")"
