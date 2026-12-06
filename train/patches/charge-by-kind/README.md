# Patch: charge a start by its row kind (admission)

**What is wrong.** The slot picker adds a flat 10 load points for 300 s to a host for every start. Lane 6 measured
(`/var/tmp/lane_six/CHARGE-BY-KIND.md`) that most row kinds add between -2 and +4 in their first ten minutes; only full
test-suite rows add more, an hour later, which the flat charge never sees and `rr/TL-CAP` now bounds. Result on 6 Dec:
at 01:02Z the picker gave 2 picks against 37 pacing holds in a minute, with 107 launchers waiting and both hosts at a
5-minute load of about 45 of 96; at 01:15Z seven full test-suite rows were waiting, the longest 59 minutes. The
observer recommended the per-kind charge to the operator at 11:48 and handed it to this work at 12:17 under the
operator's order on the train's speed and cost.

**The patch** (`slotpick.sh`, made against live sha256 75d04a9a18e1; three hunks):
- reads `rr/PICK-CHARGE-BY-KIND` when it exists: `<charge> <regex on the tag hint>` lines, first match wins, no match =
  the flat charge; one optional `revert-over <load5>` line;
- with the file present, each pick writes `# <t> CHARGE <slot> <charge>` before its ledger line, and a host's effective
  load is load5 + the sum of the charges of its picks in the last 300 s (a pick with no CHARGE line counts flat);
- automatic revert: a read host over `revert-over` sets the file aside (`.reverted-<UTC>`), logs `CHARGE-REVERT`, and
  the same pick already uses the flat charge.

**Absent file = today's behaviour, byte for byte in what is decided**: the picker's own 74 tests pass unchanged on the
patched file, plus 9 new cases (83 PASS). The start gap, the load hold (90), TL-CAP (5), the ordered picker and the
yield governor are not touched. The hold line's text changes only while the file is present
(`+ N pick(s) charged S by kind` instead of `+ N pick(s) x 10`): any reporter that parses that text needs a look.

**Switch on:** install the patched `slotpick.sh` (no behaviour change), then copy `PICK-CHARGE-BY-KIND.proposed` to
`rr/PICK-CHARGE-BY-KIND`. **Undo:** `rm rr/PICK-CHARGE-BY-KIND`.

**What to watch** (the event log records all of it each minute: `admission.sample`, `host.sample`, `control.changed`):
picks per minute, pacing holds, launchers waiting, each host's load5, full test-suite rows waiting, timing reds.
Expected: more starts while load5 is under about 70; no change above the hold. `v3ctl.py admission 1` prints it.

**Risk.** More rows start together, so load can overshoot the hold more than today. The guard is the revert at 96
(the cores, lane 6's own trial rule) and the unchanged hold at 90. Lane 6's 24-hour analysis found host busyness did
not predict timing-test failures; that is one day's data.

## Review and sequencing (6 Dec)

Lane 6 reviewed it: no HIGH. M1 (a rule regex naming `#<PR>` was emptied by comment stripping) is fixed in the patch.
M2 (the TL-CAP trial's guard reverted by restoring an older `slotpick.sh`, which would have dropped this code): the
XO ruled that the guard reverts by `rm rr/TL-CAP` only; lane 6 swaps that guard in before installing this file.
Lane 6's launch-kind fix (`lp.sh`) exports `SLOTPICK_KIND=tests-lane` for its `gate()`/`rawgate()` full test-suite
rows; this patch matches it as `kind:tests-lane`. Rows launched by other paths (autocover, arms, other launchers) do
not set it and are classed by their hint.

Order agreed with the XO: launch-kind fix; step 1 (install this `slotpick.sh`, no file); step 2 (create
`rr/PICK-CHARGE-BY-KIND`) 10 minutes after step 1's read-back and only with both hosts at load5 85 or under.
The before-window is the 30 minutes before step 1 (1.17 picks a minute, about 115 launchers waiting, 7 full
test-suite cover launchers waiting, the longest 158 minutes, at 01:59Z).
