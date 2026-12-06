# Patch: the signer's launch-missing step stops waiting on a held picker

Finding (6 Dec): `autosign-timer.sh` runs `launch-missing.sh 8` inside each cycle. Each launch waits in the slot picker's
HOLD loop until its `timeout 180` kills it and prints `LAUNCH ... : no output`. Of the last 400 LAUNCH lines in
`autosign-timer.log`, 233 were "no output": about 11.6 hours of signer-cycle time. The event log measures the signer's
median round at 821 s and its median cycle (start to start) at 2,233 s over 37 rounds; the difference is this step.

`launch-missing.sh`, version 2 (made against live sha256 31a1e23d96b0), one hunk:
- the row launcher gets `SLOTPICK_HOLD_WAIT_S=${LM_HOLD_WAIT_S:-45}` and `SLOTPICK_HOLD_SLEEP_S=${LM_HOLD_SLEEP_S:-15}`:
  two tries 15 s apart, instead of three tries over 180 s cut by the timeout;
- `HELD-NOT-LAUNCHED` is read: one line `HELD #PR h8 label: ...`, it counts toward the cap, and the loop goes on to the
  next label. Version 1 stopped at the first held label; that would have let a held low-class label block a later label
  of a class the ordered picker starts first, and cut the tries per hour (observer's question, 6 Dec 13:48).

Tries per hour, all labels held: today about 8 labels x 3 tries per 37-minute cycle = 39 an hour; version 2 about
8 x 2 per 16-to-19-minute cycle = 50 to 60 an hour. Worst case added to a cycle: about 3 minutes instead of 24.
Under the ordered picker a one-shot waiter is the head only when its class is the lowest waiting, which is the same
before and after: neither today's 180 s nor the patch keeps a waiter's place between rounds.

Nothing about what is launched, for whom, or the once-per-(PR, head, label) rule changes.

Tests: `bash test-launch-missing-hold.sh` (8 cases, lane 9's own scaffold) and lane 9's
`test-launch-missing-author.sh <patched file>` still passes.

## Version 3 (6 Dec, after version 2 went live at 03:29Z)

Version 2 worked: the signer's cycle fell from about 46 minutes to about 20 (rounds 153 and 154: 1,190 s and 1,252 s
ready to ready; lane 9). It also exposed a starvation that existed before: held labels counted toward the cap of 8,
so the same front 8 (#84946 x2, #84954, #84984, #84987 x3, #85036) were held every round, rounds 153 and 154
launched nothing, and no later label was ever tried (XO: MAJOR).

`launch-missing.sh` version 3 (made against live sha256 56807edc3614; patched: see the sha in the last line of this section):
- only a real launch costs a cap slot (XO's order);
- a separate limit `LM_MAX_TRIES` (default 2 x the cap = 16, on lane 9's review: the signer's cycle is the chain's clock) bounds how many labels are tried in a round, so a round
  with everything held still ends in a few minutes;
- the list starts at a different label each round (rotated by the round number times the tries limit), so labels
  behind a held front are reached in a later round. Rotation never drops or repeats a label.

Tests: `bash test-launch-missing-hold.sh` (13 cases, including the XO's two: 8 held + 1 launchable gives 1 launch;
9 launchable stops at 8) and lane 9's `test-launch-missing-author.sh` pass on it. Control: the live version 2 fails
the four new cases. The version 2 files are kept in `v2/`.
Final patched sha256: 276d857fde51 (tries default 16).
