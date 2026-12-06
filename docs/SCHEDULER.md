# The v3 scheduling engine (plan section 11, WP10)

Ordered by the operator on 6 Dec 2026 ([private quotation omitted]), for 06:00 AEDT Mon 7 Dec. This page is the design,
the conditions for switching it on, and how it is switched off.

## What it is

The picker answers one question for every launch script: may this row start now, and on which slot of which build host.
Today that is `rr/slotpick.sh`, 332 lines of bash edited in place by several lanes. v3 moves the decision into
`train/sched/pick.py` (Python, standard library only, in this repo):

- **inputs**: the caller's arguments and environment, the control files in `rr/`, each host's slot state and load, the
  ledger and the waiter list, all read under the same lock the bash picker uses;
- **a pure decision function**: state in, decision out, unit-tested;
- **effects**: the same ledger lines, waiter file, output, messages and exit codes as the bash picker, so no caller and no
  reader of those files changes; plus one JSON line per decision in `~/train-v3/sched-decisions.jsonl`.

Not replaced: the signer, the merge step, the union check, the launch scripts (they stay the callers), the row format, the
stop and cancel tools. Batching is the union chain's and stays off by the XO's ruling.

## What carries over unchanged (the bar)

The engine changes who computes the answer, not the answer. The load hold (`rr/LOAD-HOLD`), the per-kind charges
(`rr/PICK-CHARGE-BY-KIND`), the start gap (`rr/PICK-GAP`), the load weight (`rr/PICK-LOAD-WEIGHT`), the limit on full
test-suite rows (`rr/TL-CAP`), the ordered waiter classes (union first, then release, members, one-thing, ready, the
rest) and their ageing are read from the same files with the same meaning, including their self-revert rules. The switch
is made with all of those exactly as they stand that minute.

## Proof before switch-on

1. **Lane 6's five picker suites** pass on the engine with no test changed: `test-slotpick.sh`, `-ordered`, `-ordered2`,
   `-avoidd`, `-union0` (the union-first version is the reference).
2. **Differential test**: several hundred randomised scenarios run through the bash picker and the engine on identical
   inputs with the same clock; output, exit code, new ledger lines and waiter file compared. No unexplained difference.
3. **Shadow on the live train** (`rr/SCHED-V3-SHADOW`): for one call in five the bash picker, after it has answered,
   also asks the engine in decide-only mode (no writes, and on the bash picker's own host readings: no second ssh) and
   the pair is logged to `~/train-v3/sched-shadow.jsonl`.
   Condition to switch on: at least **two hours and 300 compared calls**, covering picks and holds, unions, full-suite
   rows, a refusal at TL-CAP, a hold at the load hold (the two answers that protect the timed tests) and at least one
   start on each host, with **every difference explained**. Since the engine decides on the bash picker's own
   host readings, the only timing artefact left is a waiter that came or went between the two reads of the waiter list;
   it is accepted only when the log line shows it. Any difference in rule (class,
   charge, cap, slot choice on equal readings) blocks the switch until fixed. `v3ctl.py shadow` prints the summary; it
   goes to the XO before the switch.
   **The load-hold item (XO's ruling, 6 Dec, received between 09:38Z and 09:40Z).** Live traffic gave 4 load holds in 12 hours (22,882 PACE holds and
   2,469 TL-CAP refusals in the same time), so a 2-hour shadow at one call in five is unlikely to compare one. The item
   counts as met by the differential when a 250-scenario seed's summary shows more than zero scenarios ending in a load
   hold, all equal against the live picker, together with the four deliberate faults in that rule being caught
   (hold-not-over, eff-over-hold, load-weight, hot-iowait). Every other item stays as written and is met by live
   traffic. `--shadow-not-met-ok` is used only when the load-hold item is the single item missing, and the CHANGES line
   names that, the seed, the count and the four faults. A live load hold during the shadow is compared like any other
   call; a difference there is a RULE difference and blocks. No load hold is ever forced on a live host.
4. **The XO's slot**: not before the change-revision-41dbb0f68 sync has signed and merged; a quiet minute; the XO told the second.

## Switching on, and off

- On: `bash train/sched/install-engine.sh --switch-on '<who gave the GO, when>'`. It writes the pinned engine's sha256
  into `rr/SCHED-V3-ON` and refuses unless the pinned copy is the committed one, the hand-over lines are live, the guard
  is running and the shadow condition is MET. A bare `touch` does not switch it on: the hand-over lines refuse a flag that
  does not name the installed engine.
- Off, by hand: remove `rr/SCHED-V3-ON`. The next call is answered by the bash picker. Nothing is restarted.
- Off, by itself, on an engine fault: the hand-over lines run the engine with a time limit; on any exit code the bash
  picker could not itself return (a crash, a timeout, a missing file) they set the flag aside
  (`SCHED-V3-ON.tripped-<UTC>`), log one line, and answer that same call with the bash picker.
- Off, by itself, on overload (an engine that starts too much while returning ordinary answers). Two layers, in this
  order. First, in the same call: when the engine, deciding live, reads a host over a pacing file's revert-over
  (`PICK-GAP` 90, `PICK-CHARGE-BY-KIND` 96), it does not touch that file; it gives up (exit 111), the hand-over lines
  set the ENGINE's flag aside, and the bash picker answers that call and applies its own revert rule as it does today.
  So the engine is removed before any bar file changes, and what happens to the bar files afterwards is exactly today's
  behaviour. Second, independent of the engine's own reading: `train-sched-guard` sets the flag aside when a host read
  in the last 3 minutes has a 5-minute load above its 96 cores on two rounds a minute apart.
- Off, by itself, on a stall: `train-sched-guard` (running now; it does nothing while the flag is absent) sets the flag
  aside when the engine has been deciding for 10 minutes, no row has started for 10 minutes, at least 5 launches are
  waiting and a host read in the last 3 minutes has at least 20 points of room under the load hold, seen on two rounds
  a minute apart. Off switch for the guard: `touch ~/train-v3/SCHED-GUARD-OFF`.
- Who knows at 03:00: the status page (`~/train-v3/STATUS.md`) says in its first lines which engine decides. The
  watchdog pages `SCHED-V3-STALL` after 5 minutes without a start (with the one command to set it aside by hand),
  pages `SCHED-GUARD-DOWN` if the engine is on without its guard, and shows `SCHED-V3-TRIPPED` for a day after any
  automatic switch-off, with the reason and the command to switch on again. After a trip nothing is broken: the train is
  on the bash picker, as it is today.

## After parity (each a config line, off until trialled, one at a time with its own window)

- **Admit to a target load** instead of reserving a fixed 5 to 10 points per start for five minutes. On 6 Dec, after
  three pacing steps on the bash picker (charge by kind, start gap, lane-row line: starts from 0.47 to 1.67 a minute), the
  two hosts still averaged 46 and 56 of 96 cores in use while 140 launches from 108 open changes waited, because most
  rows cost 1 to 4 points. This is the change that uses the idle half; same pass bar as the pacing steps (no host over
  96, timed reds per 100 rows not up, starts per minute up).
- **Host-state cache**: one host reading shared by every caller for a few seconds, instead of a new ssh connection per
  poll (about 330 logins a minute across the two hosts on 6 Dec, which the hosts' ssh servers were dropping).
- **Head re-check at dispatch**: refuse a launch whose change has a newer head (from the event store), so a row is never
  started on a replaced commit.
- **Kind stated by the launcher from the gate list the row will run, for the charge AND for the cap on full test-suite
  rows**, retiring the name list in the charge table and the tag rule at `rr/slotpick.sh` line 178. Measured 6 Dec, 12
  hours: 14 of 51 rows tagged `l<N>tl<PR>` with a recorded step ran no test suite and were counted and held by the cap
  all the same (lane 6's finding). The launcher side is lane 6's: it already states the kind when the gate list holds
  the test suite; the missing half is stating "not a test suite" for a row whose tag says otherwise.
- **The asking head** (`docs/HEAD-RULE.md`, read by the observer): a head that is not asking, or is a full test-suite row
  at the cap, does not stop the waiters behind it. Behind `rr/SCHED-V3-HEAD`. Built after the parity switch-on; whichever
  of this and the load-aware host choice has green evidence first goes first.
- **The remembered place**: a row that the picker pruned and that asks again within a bounded time keeps its enqueue
  time (measured 6 Dec: 141 rows lost their place in 15 minutes to the launchers' yield). After the two above.
- **Host list from config**, so one-server running is a config change.

## Input from the overload of 6 Dec 09:58Z (for the work after parity)

At 09:58Z worker_b reached a 5-minute load of 96.7 (1-minute 110) with 19 rows running while worker_a sat at about 46
with 6. The picker's own rules set aside `rr/PICK-GAP` (09:58:01Z) and `rr/PICK-CHARGE-BY-KIND` (09:58:57Z).

Why worker_b filled, reconstructed from the event store (the bash picker keeps no decision log, so this is a
reconstruction from each row's host and queue time, not the picker's own lines): of the 38 rows that started on
worker_b between 09:00Z and 09:58Z, 30 were picked within 45 seconds of a start on worker_a. A host inside its start gap
is not a candidate, so for those 30 picks worker_a's lower load could not count: the gap timer chose the host. In no
case was worker_a's charged load over the hold. Starts were about even (55 on worker_a, 40 on worker_b), but worker_a's
rows were short (median life 2.4 minutes, 36 of 50 under 5) and worker_b's were not (15 of 40 still running at 09:58Z),
and a start's charge expires after 300 seconds, so the long rows on worker_b were seen only through its 5-minute load.

What the engine should do differently, each behind its own switch and window:

1. Choose the host by projected load (5-minute load, plus the charges of rows started in the last few minutes, plus a
   weight for each row still running by kind), not by which host's gap happens to be open. A host in its gap should
   delay the start, not send a heavy row to the busier host.
2. Keep a row's charge while the row runs (or until its measured load has shown in the 5-minute figure), not for a
   fixed 300 seconds.
3. Look at the 1-minute load as well: it was at 96 from 09:44Z, fourteen minutes before the 5-minute bar tripped.
4. Log every decision with the slots offered and why each host was or was not a candidate
   (`~/train-v3/sched-decisions.jsonl` already does this once the engine decides), so the next such question is answered
   from the picker's own record.
