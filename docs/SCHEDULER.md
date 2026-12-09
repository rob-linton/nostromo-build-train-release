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

## Found in the shadow, 6 Dec 13:32Z to 14:03Z: the picker's ledger is its memory, and it is cut by line count

Written 14:03Z. Verified from kept copies of the ledger (`~/train-v3/ledger-arch/`, one every 20 s since 13:46Z), the
shadow log and the event store.

**What was seen.** Four shadowed picks in 57 differed: each time the bash picker chose a slot on one host and the engine
a slot on the other. Zero differences in about 5,600 holds.

**Cause, shown.** The bash picker counts every start of the last 300 s against a host (the charge) by reading its
ledger, `rr/slotpick-recent.txt`. After it writes a pick it cuts the ledger to its last 600 lines
(`rr/slotpick.sh` line 380). The shadow engine runs after that cut. Tonight about 125 launches wait in the ordered
list and each logs a WAIT line a minute, so 600 lines cover 150 to 250 seconds. For the pick of 14:00:58Z the copy taken
just before holds 6 charged starts on worker_a (total 55, the picker's own figures: "39.82 + 6 pick(s) charged 55.00 =
94.82 over hold 90"); the copy just after the cut holds 3 (total 30). The bash picker saw worker_a over the hold and
went to worker_b; the engine, reading after the cut, saw 69.82 and took a slot on worker_a. The same was shown for
13:55:12Z (7 charged starts, 59, before; 4, 34, after) and on the picker's own line for 13:43:45Z; 13:32:23Z has no
ledger copy and is recorded as inferred. The differences follow a hold for charges alone, not the kind of caller: of
the 11 picks compared since the copies began, the 8 where the other host was held for the start gap all agreed (a gap
line is recent and never cut), and one of the four differences is an ordered-list pick.

**What it is not.** It is not a difference in the engine's rule when the engine decides: then it reads the ledger under
the lock before any cut, as the bash picker does, and cuts as it does (the differential runs ledgers of 590 to 640
lines and a "trim" focus; `tests/shadow-trim.sh` reproduces the shadow's case and its control).

**What it means.**
1. On a pick, the shadow cannot see what the bash picker saw whenever the ledger spans under 300 s. `v3ctl.py shadowdiff`
   classes a differing pick LEDGER-CUT only on the bash picker's own PACE line (the engine's host named as held for
   charged starts) with the ledger cut short, and RULE otherwise; `--record` leaves the former out of the shadow view's
   RULE count, each with its evidence. Exact fix: the picker hands the shadow the lines it cuts (two lines in lane 6's
   file; after the release 37 cut, with item 2).
2. **The live picker forgets starts early.** A start stops being charged when its line is cut, tonight after 150 to
   250 s, not 300. If the waiting list grew to about 300 launches, 600 lines would span under 120 s and the per-host
   start gap would begin to forget starts as well. Fix for lane 6's file: cut the ledger by age (keep everything
   younger than the longest window any rule reads), not by count. Not changed tonight (XO: no picker change during the
   cut).
3. **The placement rule reads the same ledger** for "starts in the last 300 s whose row is still running". With a short
   ledger its projected load misses rows older than the ledger's reach that the host's own load figure has not yet
   absorbed. The 1-minute load covers most of that gap; it is one more reason the rule goes on only after the cut, and
   a reason for the engine to keep its own record of starts (the "after parity" list) rather than a text file cut by
   line count.

## A second shadow-only difference: a same-second tie (found 6 Dec 16:59:10Z; written 17:07Z)

**Seen.** Launch `l3c15920 change-revision-8423b0f0b`: the bash picker started it (slot k) as the head of the list; the engine, in shadow,
answered WAIT behind `l3cl15849 change-revision-938ed991c` ([private quotation omitted]). Host readings identical.

**Cause, shown from the picker's own lines** (kept ledger copies): both launches were enqueued in the same second
(16:57:13Z), same class; the picker breaks such a tie by id, and `l3c15920` sorts first. Its WAIT lines name
`l3c15920` as head up to 16:59:09Z with `l3cl15849` second, and `l3cl15849` as head from 16:59:10Z. When the bash
picker picks, it drops the caller's line, so the shadow has to REBUILD that caller's enqueue time: the picker's `now`
(read at `rr/slotpick.sh` line 246) minus the head's wait (computed at its list update, line 237, a moment earlier).
When those two clock reads straddle a second the rebuilt time is one second late, and the caller loses the tie. The
same one-second jitter is visible in the picker's own lines (the logged waits put each launch at 16:57:13 or :14).
Reproduced through the engine's decision function: `tests/shadow-tie.py` (the true second starts; one second late
waits behind the other; deciding, the engine reads the caller's real line and starts it).

**What it is not.** Not a rule difference when the engine decides: it then reads the caller's own line, with its real
enqueue time, under the lock.

**What it needs.** The picker should hand the shadow the caller's exact enqueue time (or its list-update time); one
more value on the hand-over's export line, for lane 6's file after the cut, with the ledger hand-off. Until then
`v3ctl.py shadowdiff` classes such a difference ENQ-TIE only on the picker's own WAIT lines (this caller named as head
before the pick, the engine's head after it, same class, same enqueue second), and RULE otherwise.

**Ruling (the observer, delegated for the operator, 7 Dec 04:01 AEDT; the XO had accepted the explanation):** an ENQ-TIE
counts as explained for the parity record, is INFERRED (the two clock reads are not logged) and is said to be so
wherever it is quoted; it is shown in its own class and never recorded away (`--record-ties` is refused by the tool).
It does not count toward the switch-on condition either way: the two shadow hours before switch-on are read on a
shadow that is handed the real enqueue time, and there a difference of this shape is a RULE difference until proven
otherwise (the tool offers the class only for lines without `"enq_handed": true`).

**One install after the cut** (the observer's second ruling): the corrected hand-over lines, the cut ledger lines and
the caller's real enqueue time go into the live picker together, as one diff named by hash, read by lane 6 and by the
observer; the engine file that reads them is named by hash; the caller table, the hand-over test with its repeat rows
and the differential are re-run on that pair. Owed before switch-on, in order: that install; two clean shadow hours on
that pair (0 RULE differences, a hold at the load hold compared); the parity summary and both caller tables to the
observer; the XO's minute. Not built during the cut (the XO).

## A third shadow-only difference: a waiter that arrived later in the pick's own second (17:32:13Z; written 17:36Z)

Classed RULE by the tool and left so (it does not meet the ENQ-TIE test). The reading below is this session's inference.

Launch `l4fc15192 change-revision-e9b7a379a`: the bash picker started it (slot w); the engine in shadow said WAIT behind
`gated85446e change-revision-9ada16482` ("waiting 0s"). From the picker's own lines: `l4fc15192` had waited since about 17:27:40Z, lost
its place (its line was pruned and re-entered) and so carried the enqueue second of the pick itself; `gated85446e`
first appears in the ledger after the pick line, one second later, already as head, and the engine's "waiting 0s" puts
its enqueue time in the pick's second too. By id it sorts first. The shadow reads the waiter list after the bash picker
has finished and can drop only waiters enqueued in a LATER second; one that arrived later in the same second stays and
wins the tie. Not shown: the waiter list as it stood at the bash decision; nobody keeps it.

**For the one install after the cut (proposal, sent to the observer; not built):** the picker hands the shadow its two
inputs as it saw them, on a sampled call only: a copy of the waiter list taken under the lock right after its own list
update, and the ledger lines it is about to cut. The shadow then decides on exactly the bash picker's inputs, and the
three shadow-only causes found on 6 to 7 Dec (the ledger cut, the rebuilt enqueue time, the same-second arrival) are
closed by construction rather than classified after the fact.

**Ruling (the observer, delegated for the operator, 7 Dec 04:37 AEDT; recorded 17:36Z):** the seventh difference stays
RULE, unrecorded, with the explanation above marked inferred; no class is added for it ([private quotation omitted]). The hand-off proposal
is agreed for the one install after the cut and replaces the earlier one (enqueue time plus cut lines): one picker diff,
one engine file. Conditions on top of the earlier ones:
- the time the picker holds the ledger lock on a sampled call is measured before and after (the copy is made under it;
  every launcher waits on that lock); where the copies are written and how they are kept from growing is stated;
- the copy is taken only on a sampled call and only when the shadow flag exists; with no flag file the picker's path is
  unchanged, shown by lane 6's suites;
- the two clean shadow hours then mean 0 differences of ANY class on that pair; one that appears is real until shown
  otherwise and goes to the observer before any switch-on request.
Tonight's seven stay as counted: 5 ledger cut, 1 ENQ-TIE (inferred), 1 RULE (inferred, unrecorded).

## After the cut: the list for lane 6's picker and launchers (collected 17:50Z; none of it built during the cut)

1. **One install:** the corrected hand-over lines, and on a sampled call the picker's inputs as it saw them handed to the
   shadow (the waiter list copied under the lock, the ledger lines about to be cut). Conditions: the observer's, above.
2. **Cut the ledger by age, not by line count.** The picker's memory of starts is the ledger; at 600 lines it reached
   back 150 to 250 seconds on 6 Dec where the charge rule counts 300.
3. **The lost place** (the same fault seen twice, the observer's words): a launcher that goes quiet for over 120 s (the
   yield to the cover loop) has its line pruned and re-enters at the end of its class. Measured 6 to 7 Dec: 141 resets in
   15 minutes at 11:59Z; 83 in the hour to 17:49Z, every one with the same waiting process, median 129 s unseen. It
   costs those rows their turn, and because they re-enter together, many waiters then carry enqueue times within a
   second of each other, which is where the shadow's one-second limit produced 4 differing picks in one hour. Fixes on
   the table: retire the yield once the engine decides (`docs/HEAD-RULE.md`), and the remembered place (a pruned
   waiter that returns keeps its first enqueue time), an engine rule after parity.
4. Shadow count for the record, 17:49Z: 9 differing picks in 4.9 hours (5 ledger cut, recorded; 1 ENQ-TIE, inferred; 3
   left RULE, inferred, unrecorded); 0 differing holds in about 17,000.

### Lane 6's ledger fix, as sent 20:56Z on 7 Dec (item 2 of the list above; for after the cut)

One line of `rr/slotpick.sh` (380): keep every ledger line whose epoch is newer than now minus
`SLOTPICK_LEDGER_KEEP_S` (1,800 s, never below the pacing window), with a 20,000-line backstop, in place of the last
600 lines. Frozen by lane 6 at `/tmp/lane_six/ledger-fix/slotpick.sh.new`, sha256 000000000000 (from revision-171324feb).
- **Shadow:** the ledger-cut differences (5 of the 11 on 6 to 7 Dec) should go to zero; a difference of that shape
  after the fix is real. The same-second differences are untouched by it. With this fix the shadow no longer needs the
  cut ledger lines handed over: the hand-off for the one install is the waiter-list copy alone.
- **Live picker:** each start is charged for its full 300 s, so slightly more "over hold with charges" holds; expected,
  not a fault (this session's estimate: one or two more charged starts per host at the rates of 6 Dec; not measured).
- **Lock-hold time** (lane 6's measurement, instrumented copies, flock to exit, pick / pick / hold in ms): today's
  script at 600 lines 587 / 358 / 135; new at 3,600 lines 526 / 353 / 142; new at 20,000 lines 761 / 630 / 252.
- **Engine:** `pick.py` mirrors the 600-line cut when it decides and must take the same age rule (same validation,
  the no-epoch line kept, the backstop), with scenarios for ledgers older than the keep and over 20,000 lines. A new
  engine file, with the whole evidence, on the picker file as installed.
- Alone first or folded into the one install: the XO's call (asked by lane 6 and by this session).

### The ledger fix installed and measured (21:39:26Z on 6 Dec UTC, 08:39 AEDT 7 Dec)

`rr/slotpick.sh` revision-171324feb to 000000000000 by lane 6 at the XO's minute, alone. The half-hour either side
(`train/bin/measure/pace_reasons.py` over the 20-second ledger copies; lane 6's tests-lane placer started at 22:10:02Z,
outside both windows):

| | before, 21:09 to 21:39Z | after, 21:40 to 22:10Z |
|---|---|---|
| starts | 51 | 43 |
| HOLD: PACE, start gap only | 583 | 678 |
| HOLD: PACE with a charge clause | 100 | 192 |
| host refused for charges over the hold | 117 | 191 |
| TL-CAP refusals, load-hold lines | 0 | 0 |
| host 5-minute load, mean / max | 38.3 / 53.2 | 45.0 / 62.8 |
| shadow: calls compared / picks / different | 1,455 / 32 / 0 | 1,618 / 21 / 0 |

Lane 6's own count on the exact seconds agrees in direction (starts 53 then 42; gap holds 252 then 307; charge holds 65
then 94). Shown: a start is now charged for its whole 300 seconds, so charge refusals rose by about two thirds. Inferred,
not shown: that this is why starts were lower (one half-hour each side, load higher after, and the ten-minute counts
overlap: 14, 22, 17 before; 16, 11, 15 after). The ledger-cut difference in the shadow cannot occur on this picker.

## The one install (built 7 Dec on lane 6's 000000000000; INSTALLED 7 Dec 04:25Z: guard 04:25:00Z, engine revision-291d6e3dc 04:25:03Z, picker revision-770b23885 by lane 6 04:25:19Z)

Lane 6's ledger fix went live alone at 21:39:26Z on 6 Dec UTC (08:39 AEDT 7 Dec): `rr/slotpick.sh` revision-171324feb to
133563228112. The one install is built on that file, on branch `one-install`:

| Piece | File | Who installs |
|---|---|---|
| picker lines | `train/sched/slotpick.sh.install2-on-000000000000` (revision-770b23885; 21 lines differ from lane 6's file; the diff is `train/sched/handover.diff`) | lane 6, at the XO's minute |
| engine | `train/sched/pick.py` (revision-40bc164bf) | this session, `install-engine.sh --install`, the same minute |

**What the picker lines change (three things, nothing else):**
1. *Acceptance of the engine's answer* (only when `rr/SCHED-V3-ON` exists; it does not): the picker asks itself for
   this call's candidate list (`SLOTPICK_V3_LIST=1`, printed after the SLOT-EXCLUSIVE filter, before any host read) and
   accepts the engine's slot only if it is on that list. No pipe. This replaces the argument-only rule that is live
   and inert today.
2. *The waiter list as the picker saw it, for the shadow* (only on a sampled call, only with `rr/SCHED-V3-SHADOW`):
   inside the picker's own list update, the list before the update and the list as written are kept in memory with
   shell built-ins (`mapfile`, an array copy: no process is started under the lock), with the update's clock value.
   After the lock is released, the shadow trap writes them to `<waiter file>.v3pre.<pid>` and `.v3post.<pid>` and
   names them to the engine.
3. *Nothing on the path with no flag file:* a call that is not sampled runs none of these lines (shown by lane 6's
   four suites on the new file with no flag, and by handover-test P2 and P3).

**What the engine changes:** the age-based ledger cut (same validation of `SLOTPICK_LEDGER_KEEP_S`, the no-epoch line
kept, the 20,000-line backstop; a keep with a leading zero is read as the shell reads it); in shadow it runs its list
update on the handed list with the picker's own view of which waiters were alive and the picker's clock, so no enqueue
time is rebuilt (the cause of the same-second differences); the shadow line gains `enq_handed` and `upsert_same`; the
asking-head rule and the placement rule are in the file and off without their flag files.

**Where the copies go and how they are bounded.** Two files per sampled call in the picker's folder beside the waiter
list, each the size of the list (16 KB at 89 waiters on 7 Dec). The engine reads and removes both as its first act on
them; a shadow engine that never ran (killed by its 20 s timeout before that point, or a missing interpreter) leaves
its pair, and every later shadow run removes any pair older than 10 minutes. At one sampled call in two (about 50 a
minute) the folder holds a handful at a time. The engine accepts only paths of exactly that form beside the waiter
file; any other path in those variables is ignored (shadow-handed.py).

**Lock-hold time on a sampled call** (`tests/lockhold.sh`: both pickers given the same two clock probes, 100 calls a
side, alternating, an 89-line 16 KB waiter list, stub hosts): HOLD answers 19.3 ms before and 20.4 ms after; picks
72.1 ms before and 73.3 ms after. About 1 ms, inside the run-to-run spread (the 90th percentile of the HOLD answers
was lower after: 27.0 against 32.0). A first draft copied the two files with `cp` under the lock; that cost 3 to 8 ms
a pair on the loaded box and was replaced before any evidence run. For scale, lane 6 measured the live lock-hold at
135 ms (a hold) to 590 ms (a pick) with real host reads.

**Callers re-checked on the day** (`train/bin/callers.py`, 21:51Z): 28 call signatures against 26 on 6 Dec, no new
setting. The two new ones are lane 6's tests-lane placer (`/tmp/lane_six/tlplace/tlplace.sh:22`: outside the ordered list,
`SLOTPICK_KIND=tests-lane`) and a placer with a letter list (`/tmp/lane_six/placer-r37-crall.sh:38`); both are now rows of
`tests/callers-test.sh`.

**After it is in:** two shadow hours with 0 differences of any class on this pair; the parity summary and both caller
tables to the observer; the XO's minute for `install-engine.sh --switch-on`.

### For the next picker change (after tonight's switch-on; none of it built)

1. **The picker hands the class it computed to the shadow** (as the one install hands the waiter list): on 7 Dec
   01:30Z an edit of `class-members.txt` gave three differing holds, because the picker reads the class at the start of
   a call and the shadow at its end. Until then the rule is procedural (no control-file edit in a shadow window).
2. **`say` starts on a fresh line when the ledger does not end in a newline** (lane 6's line 111; the engine follows).
   Today a first line said onto an unterminated last line destroys the start that line carried, on the picker and
   (mirrored) on the engine. Measured 7 Dec: 0 unterminated copies and 0 merged lines in 2,323 twenty-second copies
   over 12.8 hours; every writer of the ledger ends its line. Observer: on lane 6's list for after switch-on.
3. **Rows run a pinned copy of `scripts/build_train.py`**, not a lane's working tree (`train/patches/kept-wt/README.md`).
4. **The host read lists every slot's build folder, sorted, on every call** (82,000 to 105,000 entries, 140 to 194 ms
   each on worker_a, about 3 to 6 cores a host): a cached or unsorted count; measured proposal to the observer first.
5. **`10#$LKEEP`** in the age cut's arithmetic (a keep such as 0900 stops it today; nobody sets the variable).
6. **The cap's count of test-suite rows on a host reads one too many when a row merely NAMES a script containing the
   words.** The host read counts detached row scripts whose text contains `check-tests-lane` (line 198), so a row
   carrying `scripts/check-tests-lane-readers.py` or the `+--self-test` form counts toward `rr/TL-CAP`. Seen 7 Dec
   05:04Z to 05:21Z: "worker_b(6/5)" with five real test-suite rows and `l3g92x15687e` (nine script gates, the readers
   check among them). The cap was not exceeded; it bites one row early while such a row runs. Fix: count the plain
   token only (`scripts/check-tests-lane.sh` followed by a space, a quote or `+--all`). The engine takes the same host
   read, so the two change together. The other way round, a row whose TAG looks like a test-suite row (`l3tl15687g`)
   but runs other gates is treated as one by the picker's hint test (capped and charged as one) and is not counted by
   the host: a naming matter for lane 6's launchers.

### Run sheet for the install and the switch-on (kept here so nothing is carried in memory)

1. Evidence run green on the pair to be installed (picker `slotpick.sh.install2-on-000000000000`, engine `pick.py`);
   its output, the 21-line picker difference, the engine summary, the difference in `install-engine.sh` (the PICK-GAP
   refusal) with its test case, and both caller tables (regenerated the same day) to the observer and lane 6 to read.
2. The XO's minute for the install, **in this order**:
   a. this session restarts its unit `train-sched-guard` (build-train main revision-225de623c: the guard sweeps waiter-list
      copies older than 10 minutes every round), with a CHANGES line; read back active;
   b. this session runs `install-engine.sh --install '<who, when>'` (the new engine; the old one kept as
      `pick.py.prev`); read back the pinned hash. The new engine with the OLD picker is the shadow of today, unchanged
      in what it compares (no copies are handed, so it takes the old path);
   c. only then lane 6 installs the picker file; read back its hash.
   The ENGINE GOES FIRST because the engine pinned today (revision-df0b4f376) does not know the waiter-list copies: the new
   picker with the old engine would write two files per sampled call that nothing reads or removes. Going back is the
   reverse order: the picker first, then `install-engine.sh --rollback`. The shadow flag stays as it is throughout.
   Read-backs (observer, 7 Dec): after (a) the guard's log shows a clean round or the new "swept" line; after (b) and
   (c) both hashes; and **ten minutes after the picker is installed, count the waiter-list copies in rr/**
   (`ls rr/slotpick-waiters.tsv.v3p* | wc -l`) and say the number: a handful, none older than 10 minutes, is right;
   hundreds means the shadow engine is not consuming them, and that is said BEFORE the two shadow hours are counted.
3. **Two shadow hours with no difference of any class on the new pair.** This session names the window to the XO the
   moment the install is in. **During the window no picker control file is edited** (`class-*.txt`, `PRIO-PRS.txt`,
   `PICK-*`, `LOAD-HOLD`, `TL-CAP`, `SLOTPICK-*`, `SLOT-EXCLUSIVE`): on 7 Dec 01:30Z an edit of `class-members.txt`
   produced three differing holds in the shadow, because the picker reads the class file at the start of a call and the
   shadow at its end. The XO holds lane 6 and itself to it (lane 6's re-placing of given-up rows writes
   `class-onething.txt`: finished before the window or paused during it). An edit inside the window restarts the two
   hours from that second.
4. The parity summary (`parity-summary.sh`) and both caller tables to the observer.
5. The XO's minute for `install-engine.sh --switch-on '<who, when>'`. It refuses while `rr/PICK-GAP` exists (the interim
   pacing file must be gone: under the engine its revert bar sets the engine aside), while the guard is not running,
   and while the shadow condition is not met.
6. After switch-on: the first hours under the guard; then `place.sh on` at the XO's bar; `head.sh observe`.

### What the shadow compares, and the switch-on's gate (found 7 Dec 05:49Z, 36 minutes before the window's end; written 06:04Z)

Two things about the shadow evidence that were not written down before, both verified by reading the code and running it.

**The gate judged the wrong rows.** `install-engine.sh --switch-on` refuses unless `v3ctl.py shadow 6` prints
`SWITCH-ON CONDITION (shadow part): MET`. Until build-train revision-26bdcea52 that line was judged over the whole six-hour view,
whatever had been installed inside it: differences made by the previous engine and picker files counted against the
new pair, the "2 h" test compared the view's span with its own length, and nothing asked for two hours on the files
actually installed. `switch-on-test.py` feeds the tool a stand-in line, so the real condition had no test. Now
`v3ctl.shadow_condition` (pure; `train/tests/test_shadow_condition.py`) counts from the first compared call, at or
after the pair's install second (the later of `PINNED`'s time and the live picker's change time), that carries the
picker's handed waiter list. It needs two hours since then and a compared call in the last five minutes; 300 calls; no
difference of ANY class; a pick, a union call and a TL-CAP refusal (a hold kind counts only when both sides name it on
one call); and a load hold, the one item the tool may waive (XO's ruling, 6 Dec, confirmed 7 Dec). Older differences
are printed and not judged. The observer read the diff before the minute.

**A shadow line is "same" on the exit code and the slot printed, nothing else** (`pick.py`, the shadow branch). The
reason text is not compared, and the bash reason in a log line is the newest hold line in the ledger's tail at or
after the call's clock, which can be another call's (hold lines do not name their caller): on the new pair the two
logged reasons differ on about one call in eight with the same answer. The reasons are compared byte for byte in the
differential (`tests/diff-test.py`, on identical state). For the shadow, `train/bin/measure/shadow_reasons.py` reads
the engine's reason on every compared hold against the lines the bash picker itself wrote in those seconds (the
20-second ledger copies and the live ledger). On the pair, 04:25:49Z to 06:00:18Z, 6,258 calls: every PACE text
(3,040) found within 2 s; every TL-CAP text (301) within 95 s (that line is written before the picker waits for the
lock); 2,310 WAIT lines, which name the caller, found exactly; 568 WAIT calls with no line to compare (one WAIT line
per caller per 60 s, and each of the 568 had one in the 60 s before); 39 picks on the same slot; nothing not found.
The picker hands its own host readings to the shadow engine (`SCHED_V3_HOSTREAD_*`), so both sides judge the same
readings. 23 calls on the pair carried no handed waiter list: full-suite rows whose launcher runs with the ordered
picker off (`SLOTPICK_ORDERED_FLAG=/nonexistent`), where no list exists.

For the next gate: run the gate's own command on live data the hour the bar is agreed, and test the real condition,
not a stand-in.

### The switch-on (7 Dec 2026, 06:32:13Z; 17:32 AEDT) and its first ten minutes (written 06:43Z)

`rr/SCHED-V3-ON` was written at **06:32:13Z** by `install-engine.sh --switch-on --shadow-not-met-ok` on the XO's GO
for 06:32:00Z (the tool re-read its gate after the minute, 13 s). Engine revision-291d6e3dc, picker revision-770b23885. Gate at
06:31:30Z: 8,111 calls on the installed pair over 2.10 h, 0 different of any class; the load-hold item alone missing,
waived by the XO for that item (load5 never reached the hold while a call was compared). The observer had read
revision-26bdcea52. The freeze on settings files ended at the flag's second; lane 6 edited `class-release.txt` and
`class-members.txt` at 06:32:45Z and `class-members.txt` again at 06:37:43Z, on the XO's order.

First ten minutes, 06:32:31Z to 06:42:25Z (the engine's own log, `~/train-v3/sched-decisions.jsonl`): 1,362 decisions;
1,350 holds (PACE 676, WAIT 674, TL-CAP 0), 12 picks (6 class 1, 3 class 2, 1 class 3, 2 full-suite rows; worker_b 9,
worker_a 3), no other exit code. No engine pick before lane 6's first edit. One pick line in the ledger at 06:32:25Z
is not in the engine's log: inferred to be an old-picker call already in flight at the flag's second. No step-aside:
no `.tripped` file, no `rr/sched-v3-fallback.log`, no SCHED-V3 line in the ledger; the guard was active and silent.

**Measured for the first time: a decision takes a median 9.3 s end to end** (8.2 to 11.2 s by minute, worst 23.6 s,
limit 300 s). It is the two host reads over ssh, made one after the other with the same helper command the bash
picker runs the same way (`slotpick.sh` lines 192 to 199; `pick.py` `read_host`); a sampled engine process has one
helper child at a time, about 5 s old on an engine about 10 s old. In shadow the engine showed 30 ms because the
picker hands it the readings. Not a regression, but with about 130 launchers asking, over a hundred ssh sessions are
open at any moment. A cut (one shared reading a few seconds old, or both hosts read at once) is a proposal to
measure and send through the observer; nothing is built.

Unchanged at parity, as expected: at 06:42Z 128 launches waited at the picker with worker_a at load 45 and worker_b
at 32 against a hold of 90. That is the pacing limit; the placement rule (`place.sh on`) is what addresses it.

Next, each at the XO's minute, one at a time: `head.sh observe`; one watchdog restart to load PACING-FILE-SET-ASIDE
(revision-09fa91417) and the give-up reader (revision-578302f65, revision-d28e6d9a5); `place.sh on` at the XO's bar.

### State of the scheduler at 09:23Z on 7 Dec 2026 (the first evening under the engine), and where each piece is written up

**State on 9 Dec 2026, where it differs from the table below** (from `rr/CHANGES.md`; the table is kept as it stood):

- The engine deciding is **revision-3df6e8065**, swapped in from revision-526638acb at 06:20:30Z on 8 Dec (the fourth swap). It
  carries the next-rows rule (`docs/NEXT-RULE.md`).
- `rr/SCHED-V3-NEXT` does not exist: the next-rows rule is not switched on, and its watch's unit is not installed.
- `rr/SCHED-V3-CAPHEAD` does not exist: the confined head is still off, and its watch's unit is not installed.
- The asking-head rule is on since 07:28:47Z on 7 Dec; the floor on since 01:59:30Z on 8 Dec; the lean read on; the
  placement rule in observe. Those rows stand.
- The charge table's values change and are not the revision-cf35434db file any more: the file itself and its CHANGES lines
  are the source. The watch withdrew a lowered file at 23:19:04Z on 8 Dec; the file went back in at 23:24:15Z and
  was changed at 23:38:07Z.

| piece | state | since | written up in |
|---|---|---|---|
| the v3 engine decides row starts | on; engine revision-526638acb (revision-bed9f7bf0 until the third swap, revision-ceb73ec4c until the second, revision-291d6e3dc until the first), picker revision-770b23885 | 06:32:13Z 7 Dec; swapped 08:48:39Z 7 Dec and 01:17:19Z and 04:16:08Z 8 Dec | this file; `docs/HOST-READ.md` (the swap); `docs/FLOOR-RULE.md` (the second) |
| the confined head, `rr/SCHED-V3-CAPHEAD` | built into the engine, file absent: off | engine in 04:16:08Z 8 Dec | `docs/CAPHEAD-RULE.md` |
| the class floor, `rr/SCHED-V3-FLOOR` | ON, built defaults (one start in three to the oldest row over two hours); its watch runs | observe 01:33:00Z, on 01:59:30Z 8 Dec | `docs/FLOOR-RULE.md` |
| the asking-head rule, `rr/SCHED-V3-HEAD` | on, `asking 119`; tripwire watched | observe 07:06:33Z, on 07:28:47Z | `docs/HEAD-RULE.md` (first night) |
| the lean host read, `rr/SCHED-V3-READ` | on, `mode lean` | 09:05:00Z | `docs/HOST-READ.md` |
| one whole-crate run per change at the ready commit, `rr/WHOLECRATE-WHEN-READY` | on for the cover loop and the placer; lane 6's gate-row guard recording (its file) | on 07:38:11Z | `docs/TEST-SCOPE-B.md` |
| the placement rule, `rr/SCHED-V3-PLACE` | observe, built target 80 (revision-53bbfe130); it set itself aside at 07:42:11Z on 7 Dec and at 00:39:29Z on 8 Dec (a host over 92) | back in observe 02:38:30Z 8 Dec | this file; `docs/HOST-READ.md` |
| the charge table, `rr/PICK-CHARGE-BY-KIND` | IN (revision-cf35434db, charges by row kind); watched by `charges/charge-tripwire-v4.py` under `charges/charge-watch-run.sh`, bar on runs of readings | in 22:56:00Z to 23:31:28Z 7 Dec; in again 02:56:00Z 8 Dec | this file ("Step A, second time") |
| watchdog rules PACING-FILE-SET-ASIDE and the give-up log reader | loaded | 07:00:00Z | `train/bin/watchdog.py` |

What the evening found that the plan did not have: a capped full-suite row at the head of the queue stops every start
(06:57Z to 07:06Z; the head rule's case); a rule that recognises rows by their hint cannot see a row whose launcher
states its kind another way; a switch read once per pass lets the running pass go on unasked; a flag swapped under
running callers can be set aside by a caller already past its test; the picker's own host read was about 70% of a
decision and a visible part of the load it read back; the load figure is mostly waiting threads, with CPU pressure at
0 to 4%; and, still open, lane launchers that fall silent for about 154 s on a five-minute cycle (seen from 09:04:41Z).
Each is in the document named above or in rr/CHANGES.md with its time.

Open, in order: lane 6's answer on the silent blocks, then a clean fifteen-minute pair for the read's effect on asking;
the loop hypothesis judged on the next busy stretch (`train/bin/measure/load_spikes.py`, `read_trial.py`); the
placement rule's next version; the shared host reading (step 2 of `docs/HOST-READ.md`); the engine carrying a
launcher's stated kind in the waiter line; the gate-row guard on by Tue 8 Dec 12:00 AEDT (lane 6's file, this session's
record tables); the kept-worktree baseline table at 00:53:39Z on 8 Dec.


### The placement rule in observe, by band of projected load (first read 7 Dec 2026, 09:31:00Z to 10:25:44Z; written 10:30Z)

The observer ruled (message received in this session before 10:25Z on 7 Dec): the placement rule does not go on
tonight; it stays in observe (since 09:31:00Z) and the choice of target is made from one table, by band of projected
load, of the calls on which the rule would start against the calls the picker did start, at targets 80, 85 and 90,
with the highest 1-minute load, CPU pressure and reds beside each band. A target above the rule's built default goes
to the Captain. The table is `train/bin/measure/place_bands.py [from [to]]` (read-only; commit 0140575).

First read, 0.9 h in observe, 7,921 decision lines carrying the rule, 224 launchers, 88 picker starts:

| band (lowest projected load among usable hosts) | calls | picker started | rule would start at 80 | at 85 | at 90 | top 1-min load | CPU pressure median / max | picker-started rows ended, red |
|---|---|---|---|---|---|---|---|---|
| 0-40 | 57 | 2 | 57 | 57 | 57 | 30.8 | 0.0 / 0.4% | 2, 0 |
| 40-50 | 356 | 7 | 322 | 322 | 322 | 40.5 | 0.2 / 0.4% | 7, 0 |
| 50-60 | 735 | 16 | 526 | 526 | 526 | 55.3 | 0.1 / 0.6% | 12, 0 |
| 60-70 | 1,713 | 29 | 1,490 | 1,521 | 1,530 | 63.9 | 0.1 / 0.4% | 24, 0 |
| 70-80 | 2,839 | 23 | 3 | 1,054 | 2,308 | 102.6 | 0.3 / 7.7% | 7, 0 |
| 80-90 | 1,858 | 9 | 0 | 0 | 0 | 102.6 | 0.6 / 8.3% | 5, 0 |
| 90+ | 363 | 2 | 0 | 0 | 0 | 102.5 | 3.4 / 8.3% | 0, 0 |

How to read it, and what it does not show:

- 34 of the picker's 88 starts (39%) were made when the lightest usable host was already projected at 70 or more; the
  rule at its built target of 80 would have started on 3 such calls. All of the samples with a 1-minute load over 96
  are in those bands.
- The three targets differ only in the 70-80 band.
- [private quotation omitted] is counted per call and one step at a time: a launcher that asks thirty times counts thirty times, and
  the load of a start the rule would have made is not carried into the next call. The counts are an upper bound on
  willingness, not a forecast of starts. The script recomputes "would" from each host's record on the line and leaves
  out one refinement of the rule (a busier host waits for a lighter host that is only inside its spacing); at target
  80 its count and the rule's own field agree to within 6 calls in every band.
- Reds: none among the 57 picker-started rows that had ended. Too few rows and too short a time to say anything about
  timed reds; most rows started in the 70+ bands were still running.

Next: the same table over a full day (due to the observer by 22:00Z on 7 Dec with what there is, and again with a
day's data), with the reds filled in as rows end; then the revised design (a revert bar that judges only the rule's
own admissions, or steps down to observe; CPU pressure as an input).

### What held starts on the evening of 7 Dec: the flat reservation and the gap, not load (10:36:05Z to 10:51:05Z; written 10:57Z)

The status page raised LAUNCHES-WAITING-AT-PICKER at 10:38Z: 97 launches waiting while both hosts sat under half the
load hold. From the engine's decision log for 10:36:05Z to 10:51:05Z: 119 launchers asking, 24 starts; when a host
refused, its 5-minute load was median 41.5 (worker_a) and 42.8 (worker_b) against the hold of 90, CPU pressure median
0.0% and 0.3%. Of 1,138 pacing refusals, worker_b refused in 73% on the points reserved for recent starts (a flat 10
points a start for 300 s: median 50 points on a real load of 43); worker_a refused by the 120 s start gap in 38% and on
reserved points in 36%.

`train/bin/measure/charge_whatif.py <from> <to> [file]` (commit revision-3dfa6a1c8; it matches launches with the engine's own
code) recomputes each refusal's reserved points at a charge-by-kind file and keeps the gap part as it was. With the
file set aside at 03:19:34Z: the window's 24 starts would be charged 8 at 5, 2 at 9 and 14 at 10 (unlisted lane names
and full-suite rows keep 10); some host would not have been refused in 177 of the 324 refusing seconds. For 10:06:05Z
to 10:36:05Z it is 127 of 805: worker_a was at a 5-minute load of 65 and the 120 s gap did 90% of the refusing. These
are one-step upper bounds, not forecasts (output kept in `~/train-v3/evidence-host-read/charge-whatif-1036-1051.txt`).

Proposed to the observer at 10:56Z, not decided: put `rr/PICK-CHARGE-BY-KIND` back byte for byte, at the XO's minute,
at least 15 minutes after lane 9's offload removals end. To weigh: with the engine deciding, one read of a 5-minute
load over the file's revert-over (96) takes the ENGINE off for good (the picker sets its flag aside) before the bash
picker sets the file aside; and in the hour before 03:19:34Z the 1-minute load was over the cores in 7.5% of
host-minutes, with an outside 8-core job, the old host read and the yield all still present. The placement rule
(which charges a row only while it runs) is the lasting answer and waits on the band table above.

### The charge file stays out: a burst under the flat charge, 11:00Z to 11:05Z on 7 Dec (written 11:09Z)

The proposal above was read by the observer at 10:57Z (no objection, with withdraw figures: a 5-minute load at or over
90, CPU pressure over 10% for five minutes, a timed red on a release row) and a minute was being set. Before it was
given, with the file still absent:

- worker_a's 1-minute load went 72.9 (11:00:22Z), 91.7, 106.0, 129.4 (11:02:06Z), 125.9, 114.4, 106.0, 91.8, 64.4
  (11:05:24Z). The 5-minute load as the engine read it peaked at 91.2 (11:03). CPU pressure (60 s) was 12.2%, 12.6%
  and 11.0% in three successive minutes. I/O pressure stayed at 2 to 4%.
- The scheduler had started only 4 rows on that host in the 12 minutes from 10:54Z. Thirteen rows were running, four
  of them whole-crate or full-suite (change-revision-b74c63466, change-revision-9d17a4518, change-revision-3c2058f24, the cover of change-revision-95d7424d2) and one a package build; busy
  threads at the peak were rust-lld 47, lto 32, rustc up to 32, postgres up to 76. Inferred: rows already running
  reached their link and test phases together.
- Lane 9's offload removal first touched worker_a at 11:01:42Z, after the climb began, paused itself at 11:02:33Z and
  made its first rm at 11:03:21Z (lane 9's times); it runs no python3 on the host. It did not start the burst.

So the observer's first withdraw figure would have fired within minutes of the file going in, and the file's own bar
(96, which with the engine deciding takes the ENGINE off) was 5 points away under the flat charge. This session
withdrew its request and the observer agreed (22:08 AEDT): the file stays out. Nothing was changed live. The scratch
apply script and tripwire were built and tested but not used; the tripwire does nothing while the file is absent.

What it settles: the hosts have room at the median (5-minute load about 42 with 119 launches waiting) and none at the
peaks (1.35 times the cores for three minutes), and the peaks come from where running rows are in their life, not
from recent starts. A smaller flat reservation does not fit that; a rule that charges a row while it runs does. This
burst is carried as a named case for the placement band table (`~/train-v3/marked-windows.json`): the case a target
of 80 to 85 has to survive.

### The named case read against the placement rule: it would not have prevented the burst (written 11:10:53Z on 7 Dec)

The observer asked what the placement rule would have done with the heavy rows that met on worker_a. From the observe
record the rule wrote at each start (built target 80; a row is charged a flat 10 while it runs):

| start | row | picker put it on | rule would have | projected load worker_a / worker_b |
|---|---|---|---|---|
| 09:39:30Z | change-revision-b74c63466 full-suite | worker_a | worker_a | 56.7 / 77.6 |
| 09:50:23Z | change-revision-95d7424d2 whole-crate cover | worker_a | held it | 85.5 / 80.0 |
| 09:52:57Z | change-revision-3c2058f24 package build | worker_a | either host | 65.1 / 65.7 |
| 09:55:02Z | change-revision-9d17a4518 full-suite | worker_a | held it | 86.5 / 106.0 |
| 10:37:13Z | change-revision-3c2058f24 full-suite | worker_a | worker_a | 60.7 / 77.3 |
| 10:39:30Z | change-071804852 full-suite | worker_b | worker_a | 68.6 / 87.4 |
| 10:40:08Z | change-071804852 whole-crate cover | worker_b | worker_a | 56.0 / 85.3 |
| 11:05:03Z | change-revision-115ed3172 full-suite | worker_a | worker_b | 84.9 / 60.0 |

- The fifth heavy row on worker_a would have gone there under the rule as well, and two minutes later the rule would
  have moved both of change-071804852's heavy rows onto the same host: seven heavy rows at the 11:02Z peak instead of five.
- The rule's one clear win is 11:05:03Z: the picker put a full-suite row on a host at a 5-minute load of 84.9 while
  the other stood at 50.
- Cause, inferred from the record: the rule projects from the load now plus a flat charge for recent starts. A
  full-suite row adds almost nothing at its start and peaks at its link and test phases 25 to 60 minutes later, so
  the host that looks lightest now is filled with rows that peak together. The rule does not count the heavy rows a
  host already carries.

For the revised rule (this week; nothing changed on 7 Dec): before any question of a target above 80, add the count of
whole-crate, full-suite and package rows running on each host as an input, and send a heavy row to the host with
fewer. The engine already counts full-suite rows per host for the cap of five. A higher target alone admits more of
the same case.

### Correction to the band table's reds (found 11:50Z on 7 Dec)

The first read above says no picker-started row had ended red. That was wrong: the table judged a row by its exit
code, and a row can end with exit code 0 and a red step (the event store's `rc` is the launcher's exit code; the
result is in `steps`). Fixed in commit revision-913c99d59, with the load report and the union table. Over the whole observe
period to 11:50:00Z (199 picker starts, 167 ended) the reds by band of lowest projected load are: 0-40, 0 of 3;
40-50, 1 of 8; 50-60, 4 of 33; 60-70, 4 of 58; 70-80, 3 of 48; 80-90, 4 of 13; 90+, 0 of 4. A red here is any failed
step; the sixteen have not yet been read for timing. In the burst on worker_a (the named case) two full-suite rows
ended red, change-revision-b74c63466 and change-revision-9d17a4518: each one test program failing in about 3 s with no timeout text, and change-revision-9d17a4518's program
was already red on another change before the burst.

### The reds since the rule went into observe, read for timing (09:31Z to 14:19Z on 7 Dec; written 14:20Z)

For the band table the observer asked that reds be read for timing, not just counted. Every row started since
09:31:00Z that had ended red by 14:19Z (31 of 364, by step result) was read on its host for any timeout, deadline or
kill text and for what failed (read-only; the raw result is in
`~/train-v3/evidence-host-read/red-rows-read-for-timing-20261207T1420Z.json`).

| what the red was | rows |
|---|---|
| the integration branch's known red (the agent-grant and chat-turns test programs, broken on the branch by change-revision-bbffd9b32) | 7 |
| a deliberate red reproduction (steps named "…-RED") | 2 |
| an ordinary failure: lint, a document or contract check, a test assertion | 22 |
| a timeout, a deadline or a killed process | 0 |

Four logs matched the timing search and were read by hand: two name the crate `hyper-timeout`, one a gate called
check-timeout-probe-safety (its red step was test-argv-secret-patterns), one prints test names containing "timeout"
(its red step was test-sampleci-console). None is a timing failure.

So in five hours that included a host at 1.35 times its cores for three minutes (11:02Z) and another over-cores
minute (12:03Z), no row failed for timing. That bounds what the current pacing protects against on this evidence: it
is not zero risk, it is no observed cost at peaks of that size and length.

### Charge by kind, in for 22 minutes 47 seconds and out on its tripwire (7 Dec, 17:20:00Z to 17:42:47Z; written 17:44:16Z)

The observer asked (04:03 AEDT 8 Dec) why 38 launches were held off two half-idle hosts and lifted its own hold on the
charge file for the quiet stretch before release 38's second full run. What was measured first:

- A pick counts for 300 s at a flat 10. The picker's own comment says what the 10 is: [private quotation omitted]. It is a rate cap, not a measured cost.
- Mean cores a row uses over its run (median; rows ended in 48 h): script gates 0.9 for 2.4 min; automatic covers of
  one gate 1.3 for 7.6 min (90th percentile 3.7); lane tests 1.4; other lane rows 1.6; feature-gated 2.1; merged-result
  3.2; clippy 4.0; whole-crate 4.2 for 100 min.
- Class 5 had started THREE rows since 06:32Z, against 137, 303 and 286 at classes 1, 2 and 3: under the ordered queue
  class 5 starts only when nothing better waits, and the pacing never lets the queue empty.

The step, at the XO's minute and on the observer's terms: rr/PICK-CHARGE-BY-KIND as approved on 6 Dec minus its line
"revert-over 96" (20 lines, sha256 revision-214d31cb6; without that line the file cannot set the engine aside), written
17:20:00Z after a 200-of-200 equal live replay; a tripwire of this session at a 5-minute load of 70 on either host,
CPU pressure over 10% for five minutes, or a red class 1 row; out at 18:15Z regardless.

| | the hour before | with the file in (22.8 min) |
|---|---|---|
| starts a minute | about 1.4 | 2.1 (48 starts) |
| class 5 starts | 3 in ten and a half hours | 12 on worker_b alone from 17:34Z |
| the class 3 queue | 6 waiting | empty by 17:35Z |
| charges written | all 10 | by 17:35Z: 8 at 4, 11 at 5, 2 at 9, 13 at 10 |

It came out at 17:42:47Z: worker_b's 5-minute load read 70.30. Its 1-minute load went 76.4 (17:40:45Z), 94.8, 102.3
(17:41:53Z, one sample over its cores), 93.6; CPU pressure (60 s) to 5.6%; worker_a stayed at 42. The engine stayed on
and no class 1 row went red. Raw output: `~/train-v3/evidence-host-read/charge-step-20261207T1720Z.out` and
`charge-tripwire-20261207T1720Z.out`.

Why, from the rows on worker_b at 17:42Z: about 58 cores in use, 31 by rows started before the file (two whole-crate
rows at 13.9 and 11.0) and 27 by rows started with it in. Two of the latter were not light: a cover of the
integration-targets COMPILE gate, charged 4, was using 10.1 cores, and a feature-gated row charged 9 was using 6.9.
Eleven starts had been made on that host between 17:30Z and 17:39Z while its 5-minute load read 37 to 45.

What it settles:

- This session's claim that the file [private quotation omitted] was wrong. [private quotation omitted] is right for a cover
  of a script check and wrong for a cover of a compile gate. A table of charges has to be built from measured cores by
  the gate a row runs, not by the row's name.
- The picker paces on the 5-minute load, which read 45 while the 1-minute load was already 76. Any faster pace in that
  lag overshoots; the lag, not the charge, is what a faster rule has to deal with.
- Class 5 moved as soon as the classes above it emptied. A floor for class 5 in the ordered queue (the observer's
  next question, to go to the Captain) may do most of what the file did without loosening the pace.

By the observer's term the file stays out until after the release 38 tag, and it does not come back in this form.

### The queue by class, and the order of work after the release 38 tag (written 18:38Z on 7 Dec; the observer's ruling of 05:36 AEDT 8 Dec)

Measured over the engine's first 12 hours (06:32Z to 18:35Z on 7 Dec), launches by the class the picker gave them:

| class | launched an hour | started an hour | never started | wait of those started: median, 90th |
|---|---|---|---|---|
| 0 merged-result | 3.9 | 2.6 | 16 | 0, 1 min |
| 1 release | 12.3 | 12.0 | 4 | 1, 4 min |
| 2 members | 26.1 | 25.7 | 5 | 2, 25 min |
| 3 one-thing | 28.5 | 26.7 | 21 | 27, 132 min |
| 5 everything else | 26.8 | 6.6 | 244 (117 asked 3.5 h or more) | 34, 228 min |

- About 98 rows are launched an hour and about 75 start. The gap of 23 an hour is what makes the queue; the ordered
  queue puts nearly all of it on class 5. Ordering chooses who waits and who is dropped; it does not shrink the gap.
- Classes 1 to 3 are hand-kept lists (rr/class-release.txt, class-members.txt, class-onething.txt: 16, 52 and 67 change
  numbers plus tag prefixes). Class 4, "a ready change updated in the last 36 hours", is in the picker and the engine
  and never applies: it reads rr/class-ready-prs.json (wanted under 30 minutes old), and no script on the fleet box or
  in this repo writes that file; only readers were found. So class 5 is every change nobody listed by hand: 112 of the
  182 open ready changes that target main or integration, and 24 of the 42 stack bottoms (98 of 196 stacked changes).
- The picker already ages a waiter: after SLOTPICK_AGE_UP_S (10,800 s) a waiter of class 4 or 5 ranks one class
  better. For class 5 that is class 4, which still ranks behind every class 3 row, so the rule changes nothing while
  class 3 is never empty. It is why the four-hour drop happens in spite of an ageing rule.

Order of work after the tag, each as text to the observer first (its ruling; nothing before run 2 has ended):

1. Fewer launches: a census per merged change of rows launched by kind and how many were needed to sign (the
   whole-workspace combined check, checks for changes that then merge on tree equality, rows re-run on an identical
   tree, rows launched for heads that move before they start), ranked by row-minutes.
2. The ready cache: a mechanism that reads a file nobody writes is a defect. Restoring it needs only the observer's read.
3. Ageing that reaches class 3, and a floor for class 5, each LOGGED without acting for one full day, so the Captain gets
   each class's wait with and without.
4. The pacer reading a faster load figure beside the 5-minute one.

## Step A: pick charges from measured cores (in 22:56:00Z to 23:31:28Z on 7 Dec; OUT, closed)

**State: OUT. The file (sha256 revision-cf35434db, 1,890 bytes; a copy is `train/sched/charges/`) went in at the XO's minute
on the observer's rulings of 09:41 and 10:13 AEDT 8 Dec, and this session's watch took it out at 23:31:28Z on the
observer's high bar (kept as `rr/PICK-CHARGE-BY-KIND.withdrawn-20261207T233128Z`). Not asked back on 8 Dec.**

Why, measured (`train/bin/measure/charge_whatif.py`, the engine's own refusal lines):

- Refusals by reason before the file: the start gap alone 67% in the last hour, 74% and 68% over six hours, 82% and
  74% over the day; the flat charge alone 25 to 32% in the last hour, 15 to 23% over the day. The 120 s gap begins
  at a 5-minute load of 48 (`SLOTPICK_GAP_FLOOR_LOAD`), and the hosts' 24-hour medians were 50.0 and 49.2: the picker
  holds both hosts at the load where its own gap lengthens.
- Cores a row uses (event store, 2,469 ended rows, mean over the run): no type's 90th percentile is above 5.7; light
  gate rows 0.4 to 2.4, test lanes 1.5 to 3.0, unions 4.0, clippy and compile lanes 4.5 to 5.1, whole-crate 4.7.
  The flat 10 over-charges every type.
- The placement rule in observe, with the flat charge inside its projection, would have refused 37% of the starts
  actually made: its projection cannot be judged until the charges are true.

The file: 4 points for the light gate rows, test lanes and seven light covers; 6 for unions; 7 for lane g3x; 10 for
whole-crate and full-suite rows, for every unlisted kind, and (the observer's amendment) for the kinds that compile in a
burst: gated rows, the clippy and compile lanes, the integration-targets compile cover. No revert-over line.

The watch that takes it out (`train/sched/charges/charge-tripwire-v3.py`, this session's, running): a 5-minute load
at or over 80; a 1-minute load over 96 on two samples 30 s apart; any single 1-minute reading at or over 110; CPU
pressure over 10% for five minutes; a class 1 row ending red (held, for a person to read first, for the tags
cut38-clippy-prod and n1capstone2). Pre-agreed by the observer short of removal: after two excursions over 96 of 30 s
or longer inside an hour, the light line goes from 4 to 6.

First half hour (22:56:00Z to 23:26Z; `train/bin/measure/stepa_report.py`):

| five-minute block | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| starts | 12 | 11 | 12 | 6 | 8 | 7 |

- First quarter hour: 139 starts an hour against 96 in the hour before, at 5-minute loads in the 30s. Then the extra
  work lifted the medians to 43.6 and 51.5, the gap returned (88% of refusals) and the rate fell back near 85 an
  hour, about the arrival rate. As expected: the charge helps in the dips, the gap at 48 sets the level.
- Class 2 backlog 11 to 6. Class 5: 28 waiting, none started (and none in the hour before); oldest 258 minutes. The
  ordered picker serves classes strictly in order and the class 2 stream never pauses.
- Load: no bar reached. worker_b's 1-minute load read 96.2 to 97.1 on six engine readings at 23:09 to 23:10Z, in two
  runs of at most 16 and 20 s (first reported, wrongly, as one run of 47 s). No excursion of 30 s.
- Rows ended 45; red by step 2, neither from load (an Azurite stand-in that refused its own options; one chat test).
- Once the charge was out of the way a further ceiling showed: only the head of the queue may start, each waiting
  launcher asks every 34 s, and a host takes one start per 20 s: about 150 starts an hour at most under a load of 48.

What it means: the charge was not what starves the lowest class. The gap's load level and strict class order are.
Next, through the observer: the placement rule at its built target (step B) with a what-if on these minutes, and
the ageing of long-waiting class 5 rows.

### Step A, second time: the charge file back in with a bar on runs (written 03:30Z on 8 Dec)

In at the XO's minute 02:56:00Z on 8 Dec, the same file (sha256 revision-cf35434db), on the observer's YES of 13:31 AEDT.
Its single-reading bar of 110, which took the file out on 7 Dec, is withdrawn: one sample was the wrong instrument.

The watch (`train/sched/charges/charge-tripwire-v4.py`, under the restarting wrapper `charge-watch-run.sh`; 25 and 5
test cases) takes the file out on: the 1-minute load over 96 on one host for 5 minutes running (the longest run of the
flat-charge night was 4 minutes; with the file in on 7 Dec, 118 s); a host over 96 in more than 12 of the last 240
host-minutes; the 5-minute load at or over 85 for 3 minutes running; CPU pressure over 10% for five minutes. Short of
removal, once: two runs over 96 of 30 s or more inside an hour move the light lines from 4 to 6. Red rows are not a
bar: a class 0 or 1 red while the file is in is read by a person the same hour.

| | the hour before | 15 minutes in | 30 minutes in | 60 minutes in |
|---|---|---|---|---|
| starts an hour | 79 | 123 | 107 | 133 |
| share of readings under 48, worker_a / worker_b | 21% / 63% | 100% / 36% | 90% / 26% | 94% / 55% |
| runs over 96 | | none | none | none |
| CPU pressure, highest | | 1.8% | 3.7% | 3.7% |

The hour splits at lane 6's launcher change (03:28:00Z, the fast poll): 109 starts an hour in the 32 minutes before
it, 159 in the 28 after. Most of that rise is worker_b's load falling from a median 53 to 42, not the fast poll: in
its first half hour the answer was given 4 times (each time the head asked again 9 or 10 s later; three of the four
then started), because only launchers started after the change ask for it. Class 2 went from 17 waiting to 3.

What then holds a start (`train/bin/measure/open_time.py`, every second in one state):

| | 02:26Z to 02:56Z | 02:56Z to 03:11Z | 02:56Z to 03:26Z |
|---|---|---|---|
| pacing: no host would take a start | 58% | 25% | 36% |
| a host open; the head last asked while pacing held it | 21% | 20% | 24% |
| a host open; the head has not asked since it became the head | 13% | 52% | 37% |
| a host open that the head, a whole-crate row, could not take | 6% | 0% | 0% |

The charge did what it was for. The limit moved to the head's launcher, which sleeps 30 or 60 s between asks: the
engine's HEAD-FASTPOLL answer exists and no live launcher asked for it (0 of the last 5,000 answers). Three changes
follow from the table, in this order: lane 6's launchers read the answer (a proposal in
`/var/tmp/train-v3-fastpoll-proposal-20261208/`); the same answer for the next asking rows (branch `sched-next`,
`rr/SCHED-V3-NEXT`); the confined head (branch `sched-caphead`, `rr/SCHED-V3-CAPHEAD`: 22% of the time from 00:00Z to
01:30Z, none since). Of the 55 starts in the half hour, 40 went to worker_a: 16 of the 17 made with both hosts open
(the picker choosing the emptier host) and 22 made while worker_b was shut by its 120-second gap at a load of 53.

The level itself (the long gap beginning at a built 48) is with the Captain as one question: a six-hour trial at 60.
`train/bin/measure/level_whatif.py` and the figures sent to the observer at 02:58Z on 8 Dec are its evidence; a
what-if cannot say what load the hosts would settle at.

### The trip, 23:31:28Z (written 23:55Z on 7 Dec)

- worker_a's 1-minute load, engine readings: 66 at 23:30:51Z, 96, 103 (23:31:12Z), 113 (23:31:27Z: the reading at or
  over 110 that fired the watch), peak 134.2 at 23:31:45Z, back under 96 at 23:33:15Z: 118 seconds over the cores.
  The 5-minute figure was 67 at the trip (bar 80). worker_b never passed 93.
- Cause, as far as it can be said: both the train's own load, which the file's extra starts had lifted from the high
  30s to 48 on the 5-minute figure, and work outside the picker. Busy threads on worker_a in processes under
  ~/offload (lane 9's offload route, used by lanes for their own builds, at nice 19) went 3, 28, 38 in the sampler's
  three lines across that minute. The picker had made 7 starts there in the seven minutes before. The shares cannot
  be separated: the sampler did not record nice then (it does from 23:52Z: `NICE n19=.. other=..`).
- Harm measured: of the 17 rows running on worker_a through it, none red so far (8 ended green by 23:53Z; four
  whole-crate covers still running when this was written).
- The file's 35 minutes: 64 starts (108 an hour; 96 in the hour before), 139 an hour in the first quarter and about 85
  after; no class 5 start; 53 rows ended, 3 red by step, none from load.
- A finding for what the hold and the bars read, not a change: on a host with offload work running the load average
  counts work that gives way to slot rows, so it overstates the harm; whether the load without nice-19 work or CPU
  pressure is the better figure is to be read from the next event's split.
- The placement rule's own record (`train/bin/measure/place_whatif.py`), with true charges in its projection
  (22:56:00Z to 23:31:28Z): it would have refused 22 of the 64 starts made (34%; at those the 1-minute load was 51 and
  the points reserved 30, projected 80) and had a host for the row in 64% of the 931 pacing refusals. At its built
  target of 80 the projection is reached at a load of about 50, because the reservations of recent starts are added:
  it would re-time starts more than add them.
