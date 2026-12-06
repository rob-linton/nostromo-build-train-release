# Patch: the start gap above the load floor, and a load weight for heavy picks

Made against the live picker with the charge-by-kind code (sha256 1d6b2d33be77). Two control files, both ABSENT =
today's behaviour; the picker's own 74 tests and the 11 charge tests pass unchanged, plus 16 new cases (101 PASS).
Version 3 (after two lane 6 reviews, no HIGH; an unread host keeps the 120 s gap): patched `slotpick.sh` sha256 5d64a1c282f7; 102 PASS.

## 1. `rr/PICK-LOAD-WEIGHT` (switch on first)

The score is queue minutes and load only breaks ties, so on 6 Dec a class-1 lab build landed on worker_b at load5 68
with worker_a at 54 and both lab builds shared a host, which read 98 of 96. With the file (`<points> [regex]`, proposed `10 gs13lab`; the optional regex on the tag hint also counts a row as heavy: the lab .deb builds are not marked heavy by their launcher):
for a heavy pick (`SLOTPICK_HEAVY=1`) or a full test-suite row, when both hosts still have a candidate slot and their
5-minute loads differ by more than that many points, the busier host's slots are not candidates. Light picks and
one-host picks are untouched. Undo: rm.

## 2. `rr/PICK-GAP` (switch on after lane 6's launch-kind fix and the load weight)

With the charge by kind on (03:15Z, 6 Dec) every pacing hold read "1 start(s) in the last 120s" on both hosts: above
load5 48 the gap is 120 s per host, so the fleet starts at most one row a minute, against about 1.25 a minute asked
for (1,801 rows in 24 h) and 116 to 145 launchers waiting. The gap was added on 4 Dec against a burst on a dip of
the lagging 5-minute load; the charge does that job. With the file (`gap 45`, `above 80`, `revert-over 90`): a host whose load5 is from 48 to 80 has a 45 s gap (ceiling
about 2.7 starts a minute for the fleet); over 80 it keeps the 120 s gap, so the faster gap adds nothing near the hold;
a value under the low-load gap or over the default is ignored; when a read host's load5 passes revert-over the file
sets itself aside and that pick already uses 120 s. Revert-over is 90 (the load hold), not 96, on lane 6's review: the
ordered picker's own guard removes `rr/PICKER-ORDERED` at 96 and must not be the first to trip. Undo: rm.
Arms never call the picker (they take their own per-host locks), so the picker sees their load only through load5.

## Order and conditions (observer's facts of 14:19, XO's slots)

1. Lane 6's launch-kind fix first: until then gate rows carrying the full suite start outside the limit of five, and
   a shorter gap would start them faster.
2. Install this `slotpick.sh` with neither file (no behaviour change).
3. `PICK-LOAD-WEIGHT`, then its own window.
4. `PICK-GAP`, then its window. Pass bar for that window: starts per minute up, timed-test reds per hundred rows not
   up (lane 1 counted 9 timing reds of 62 reds in 24 h), no host over 96.

History to weigh: on 5 Dec 19:00Z the low-load gap's floor was raised from 48 to 60 and worker_a reached load 112
in about ten minutes; that was with the flat charge, no limit on full test-suite rows and about 750 rows released at
once. It shows what an uncapped burst did, not that 45 s above the floor is unsafe; the limit of five, the per-kind
charge, the hold at 90 and the self-revert at 96 are the caps now.
