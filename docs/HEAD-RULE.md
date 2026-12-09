# The asking head: a waiter that cannot start does not stop the waiters behind it

**State on 9 Dec 2026: ON. `rr/SCHED-V3-HEAD` is `mode on`, `asking 119`, since 07:28:47Z on 7 Dec 2026 (observe from
07:06:33Z that day; `rr/CHANGES.md`). The pinned engine that reads it is revision-3df6e8065, since 06:20:30Z on 8 Dec. Undo:
`bash train/sched/head.sh off '<why>'`. What happened on the first night is in "First night live" below.** The
paragraph that follows is the state as first written, before the rule went on; it is kept for the record.

Design for the observer's read, 6 Dec 2026. **State on 7 Dec 2026: BUILT and in the engine installed at 04:25:03Z
(revision-291d6e3dc), OFF: `rr/SCHED-V3-HEAD` does not exist, and has never existed.** (`train/sched/pick.py` `head_params`,
`head_effective`; `train/sched/head.sh observe|on|off|status`; tests `test_head.py` 20, `head-mutants.py` 22 of 22 planted
faults caught, `head-e2e.sh`; the differential with the file in observe mode equals the bash picker.) It is a rule of
the v3 engine behind its own file, like the load-aware host choice; with the file absent every answer is the bash
picker's. Order after the engine's switch-on has settled: `head.sh observe` (it records what it would do and changes
no answer), then `on` at the XO's bar.

**Measured again on 7 Dec** (`train/bin/measure/head_held.py`, the 12 hours to 05:28Z, after the observer found an
11-minute case at 05:04Z): the head was a full test-suite row with every host at the cap in 40 of 720 minutes (5.6%),
in 10 episodes, the longest 12 and 11 minutes; row starts ran at 31.5 an hour in those minutes against 68.4 in the
others, and 68% of them had no start at all against 35%. So about 25 starts lost in 12 hours (some 3% of starts; an
upper bound, the hosts were busier in those minutes). Sharp when it happens (the last hour: 11 of 60 minutes, starts
at 5.5 an hour), small over the day: the pacing limit, not this, is the main brake.

## The measured loss

The ordered picker lets only the HEAD of its waiter list start a row (`rr/slotpick.sh` line 279: every other caller is
answered WAIT). The head is the best-ranked line in the list, whether or not that row can start.

- 6 Dec 11:49:41 to 11:51:40Z (picker's ledger): the head was `l1tl15926 change-revision-45d51a80e`, a full test-suite row, refused at the
  cap on such rows (`rr/TL-CAP` 5, both hosts 5 of 5). Nothing started for those two minutes with about 140 launches
  behind it. Lane 6's own window agrees (178 s, 168 WAIT lines, no ordered start).
- Event store, 12 hours to 11:53Z, 664 one-minute samples (a proxy: the store did not record who the head was): a full
  test-suite row was refused at the cap in 263 minutes; in 126 of them nothing started (47%, against 30% of all minutes).
- The same shape with a sleeping head: a launcher that yields to the cover loop (`lp.sh` pick(), line 9) stays listed for
  up to 120 s without asking, and while it is the head nothing behind it starts; then any caller prunes it and it comes
  back at the end of its class (lane 6's finding; 41 of 130 waiters had lost their place at 11:52Z).

- Shadow log, 6 Dec 12:25Z to 14:23Z (118 minutes, about half of all picker calls sampled; measured 14:23Z): 2,614 sampled
  calls were answered WAIT behind the head. In 542 of them (21%) the head was a full test-suite row by its hint, and in
  272 (10% of all WAIT answers; an undercount, since only sampled calls are seen) that head was itself being refused at
  the cap in the same or a neighbouring minute. The head was a full test-suite row in 38 of the 118 minutes. One row,
  `l4tl15880 change-revision-69b64532e`, was the head for 274 of the sampled WAIT answers. Observe mode will give the exact count of
  starts lost, since it sees every waiter's last-seen time and the cap state on each call.

## The rule

File `rr/SCHED-V3-HEAD` (absent = the bash picker's rule exactly). Lines `name value`, `#` comments: `mode observe|on`
(default observe), `asking <seconds>` (default 105; see "The figure for asking").

For the call of waiter B, the engine walks the list in rank order (class, then enqueue time, as today) and passes over a
better-ranked waiter A only when one of these is true:

1. **A is not asking**: the picker last saw A more than `asking` seconds ago (105 by default, set from measurement, below).
   A waiter that polls on time is never passed over for this reason.
2. **A cannot start for a reason of its own**: A is a full test-suite row and every host is at the cap for such rows.
   "A is a full test-suite row" is read from A's own line in the waiter file: its hint, put to the picker's own test
   for such a row (`rr/slotpick.sh` line 178, the same expression). No side file is written and the waiter file's format
   is not changed, so the bash picker can take over at any call and the rule can be observed in shadow, where the engine
   writes nothing. (As built, 7 Dec; the design first read by the observer had a side file. In the 2,956 shadowed calls to
   13:24Z, every caller that stated its kind as a full test-suite row also had the hint: 121 of 121.) [private quotation omitted] means both hosts were read by B's call and both counts are at or over `rr/TL-CAP`; a host that
   was not read, or a cap of 0, is not "at the cap".

B may go on to the pacing, hold and slot steps when every better-ranked waiter was passed over. Everything after that
is unchanged: B is still subject to the load hold, the pace, the cap and the slot scoring. A passed-over waiter keeps
its line and its enqueue time, so the moment it asks and can start it is the head again.

Not passed over, ever: a head held by something that applies to everyone (the pace, the load hold, a pause). Then
nobody could start and order must hold, as today.

Could not look: a waiter whose line cannot be read is never passed over and stays the head. A waiter whose kind was
given only in its caller's environment, with a hint that does not show it, is treated as able to start (not passed over
for reason 2). A host that was not read means nobody is passed over for reason 2. Missing data never lets a caller jump.

`mode observe`: the engine answers as the bash picker does and each log line carries what the rule would have done (the
head, the effective head, who was passed over and why, whether this call would have gone on, how many of its slots were
still candidates). A call reaches the head test only after the pause, the load hold, its own cap check and the pace, so
[private quotation omitted] already means pacing room existed. Every line also carries how many waiters were ahead of and
behind the caller, so a refused head with waiters behind it can be counted by its reason. That is how the gain is
measured on live calls before it is switched on.

## As built (7 Dec, 13:23Z; branch `head-rule`, not merged, not installed)

`train/sched/pick.py` on the branch (sha256 revision-36bdde6c7): `head_params`, `head_effective` (pure), the test at the
picker's line 279. Tests: `tests/test_head.py` 20 cases (each clause both ways, the boundary at 105 and 106 s, a grid of
more than 400 states in which observe never changes an answer and `on` starts a row exactly when observe said it
would); `tests/head-mutants.py` 22 planted faults, 22 caught; `tests/head-e2e.sh` 10 cases through the real interface,
the hand-over lines and shadow with observe. `tests/diff-test.py --head '<text>'` puts the file on the engine side.
The full parity evidence on this engine file (file absent; observe; both rule files in observe; lane 6's suites; the 30
planted parity faults) was started 13:23Z and is not finished.

## The figure for asking (measured, 6 Dec 11:59 to 12:14Z)

A 15-minute watch of the live waiter list at 2-second steps: 147 rows, 1,903 refreshes of rows that kept their place.
The gap between two refreshes of the same row: median 41 s, 90th percentile 71, 99th percentile 83, maximum 96; 2 gaps
were over 90 s, none over 100. By class the 99th percentile was 96 (class 1), 77 (2), 53 (3), 85 (5). So 90 would have
passed over a live waiter twice in 15 minutes; **105** is above every gap seen and still under the picker's own 120 s
prune. In the same 15 minutes 141 rows lost their enqueue time (the yield, below). A live waiter wrongly passed over
loses one start window, not its place.

## Every way the picker refuses a caller, and whose reason it is

Read from `rr/slotpick.sh` (revision-171324feb). "Own" means the reason belongs to this caller and need not apply to the
waiter behind it. The rule passes over a head only for the two marked **in the rule**; the others are listed so that
observe mode can count them before anyone widens it.

| Line | Answer | Reason | Whose |
|---|---|---|---|
| 43 | PAUSED, exit 3 | `rr/SLOTPICK-PAUSE` exists | everyone |
| 53 | nothing, exit 0 | every host this caller may use is in an avoid file (`SLOTPICK-AVOID`; `SLOTPICK-AVOID-DB` only for a row that needs the database) | own when it comes from the database flag or from the slots the caller offered; everyone when the hand file names every host |
| 58 | nothing, exit 0 | no known slot letter in the caller's arguments | own |
| 164 to 168 | HOLD, exit 4 | every host the caller offered is over the load hold | everyone when the caller offered both hosts (the usual case); own when it offered one |
| 183 to 185 | HOLD, exit 4 | the caller is a full test-suite row and every host is at `rr/TL-CAP` | own. **In the rule.** |
| 277 | HOLD, exit 4 | pace: every host the caller offered is inside its start gap or over the hold with its charges | everyone when both hosts were offered; own when one was |
| 279 | HOLD, exit 4 (logged WAIT) | the caller is not the head of the ordered list | this is the test the rule changes |
| 326 | nothing, exit 3 | no slot queue of the caller's could be read | everyone when no host can be read; own when only its slots cannot |
| (lane 6's launcher, not the picker) | no call at all | the launcher is yielding to the cover loop, or asleep between polls | own. **In the rule** (not asking). |

Observe mode logs, on every call where the head was refused and at least one waiter was behind it: the head, the reason
by the table's line, and how many were behind. The first hour of that says which own reasons actually block, with
counts, and whether a third clause is worth having. The rule is not widened before then.

## One 300-second cycle of the yield governor under this rule

`rr/yield-governor.sh` gives the cover loop a "cover window" for the first 120 s of every 300 s by the clock, during
which lane 6's launchers do not call the picker at all, then an "open window" of 180 s.

| Second of the cycle | Today (bash picker) | Under this rule, `asking 105` |
|---|---|---|
| 0 | cover window opens; launchers go quiet; their lines were last refreshed up to about 40 s before | the same |
| 0 to about 65 | a launcher's line is still the head; covers behind it are answered WAIT | the same (the head counts as asking until 105 s after its last refresh) |
| about 65 to 120 | still WAIT: the quiet head keeps its line until some caller prunes it at 120 s unseen | the quiet launchers are passed over; covers behind them may start (pace and cap still apply) |
| about 80 to 120 | first quiet lines reach 120 s unseen and are pruned by whoever calls next; covers then start | the same pruning; no effect on who may start |
| 120 | open window; launchers resume within 30 s and re-enter with a NEW enqueue time | the same (the lost place is requirement 1, not this rule) |
| 120 to 300 | launchers and covers compete by class and (reset) enqueue time | the same |

So under the rule covers gain about 15 to 55 seconds of each cover window that today is spent waiting for a quiet head
to be pruned. It does not stop the launchers losing their place.

**Recommendation for lane 6 and the XO, through the observer (theirs to decide):** once the engine decides, retire the
yield. Its purpose was to let waiting covers win a start; with an ordered list that purpose is served by class and
enqueue time, and the yield's side effects are the two losses measured tonight (141 rows lost their place in 15
minutes; a quiet head blocks the covers it was meant to help until it is pruned). If covers need a guaranteed share,
it belongs in the engine as an explicit rule that can be observed before it is switched on, not in launchers going
quiet. Until the engine decides, nothing changes.

## A mis-tagged row at the cap (lane 6's finding, 6 Dec)

The picker decides "this is a full test-suite row" from the launch's tag or hint (`rr/slotpick.sh` line 178), not from
what the row will run. In 12 hours, 14 of the 51 rows tagged `l<N>tl<PR>` that had a recorded step ran no test suite,
and were counted and held by the cap all the same. The head rule does not inherit that as a weakness: it passes over a
head exactly when the cap refuses that head, taking the kind from the head's own last call as the picker computed it.
A mis-tagged row the cap holds is passed over while it is held, which is right for the waiters behind it whatever the
tag's merits. Fixing the kind (the launcher states it from the gate list; `docs/SCHEDULER.md`, after parity) changes
who is held; this rule only stops the held one from blocking the rest.

## What it does not do

- It does not keep a pruned waiter's enqueue time (requirement 1, the remembered place: its own rule, after this one).
- It does not change the cap, the pace or the classes.
- It does not let a lower class start ahead of a higher class that is asking and able to start.

## Risks, and how each is tested

| Risk | Test (pure decision tests, then through the real interface, then the differential) |
|---|---|
| A slow but live head is jumped | head seen 100 s ago, `asking 105`: the waiter behind is answered WAIT; at 106 s it is passed over |
| A capped head blocks | a capped full test-suite head and a class-5 gate row behind it: the gate row starts; when a host drops under the cap the test-suite row is the head and starts next |
| A test-suite row behind a capped test-suite head | it is passed to the cap check and refused there like any head; in observe mode it is NOT counted as a start gained (the observer's case) |
| Two capped rows in a row | both are passed over in the same call; the third waiter starts (the observer's case) |
| A yielding head blocks | head last seen 110 s ago, not capped: passed over; when it asks again it is the head (the observer's case) |
| A head held for everyone is jumped | head held by the pace or the load hold: the waiter behind is answered WAIT (the control) |
| The jumper escapes the limits | the waiter that goes on is itself refused at the cap, the pace and the hold as any head is |
| Class order is lost | among asking, startable waiters the order is exactly today's |
| Missing data lets a caller jump | side file unreadable, or no kind on record for the head: WAIT, as today |
| Observe mode changes an answer | the differential with the file in observe mode: equal to the live picker in every scenario |
| The file absent is not parity | the full parity evidence re-run with the file absent |
| The rule's tests cannot fail | planted faults in each clause, each caught |

A seeded live check before switch-on: in observe mode for an hour, the count of calls the rule would have let through,
and for each such minute whether a slot and pacing room existed (so the count is starts gained, not calls).

## Size, as far as it is measured

Upper bound from the proxy: 126 of 664 minutes with a cap refusal and no start. What share of those minutes had pacing
room and a free slot is not known until observe mode records it; the gain is in starts per minute and waiting time, not
in slot-hours.

## First night live (7 Dec 2026): what observe found, and how it went on

**The case arrived for real.** At 06:57:20Z, 25 minutes after the scheduler's switch-on, starts stopped: two full
test-suite rows had just been given class 1 (`l4gtl15957` change-revision-3b4a92fd8, `l3tl15952` change-revision-940f505e1) while both hosts were at the cap
of 5 such rows. They were answered HOLD: TL-CAP and every other launch (141) WAIT. No start until 07:06:46Z, when lane 6
stopped the two launchers on the XO's order. The old picker has the same rule; the engine was not at fault.

**Observe (07:06:33Z) found two things before anything was switched on.**
1. *At the default 105 s the "not asking" clause passes live waiters when the picker is slow.* At 07:06:58Z a class-5 row
   would have gone ahead of 48 better-ranked waiters, each "last seen 112 s ago": decisions were taking 22 to 37 s (slow
   ssh host reads on loaded hosts), so every launcher was polling that slowly. The observer ruled the default out. At
   119 s the clause can pass a waiter only in the second before the picker prunes it at 120 s, so it is in effect off:
   in the next 20 minutes 282 "not asking" passes were logged at 105, every one aged 106 to 119 s, none over 119.
2. *The rule cannot see a full-suite row whose launcher states its kind without the words in its hint.* It recognises
   a capped row among the WAITERS by the picker's own text test on the hint (`check-tests-lane` or a tag `l<N>tl<PR>`).
   `l4gtl15957` told the picker its kind through `SLOTPICK_KIND=tests-lane`, which the picker honours for the caller and
   does not write into the waiter list: the rule took it for an ordinary head, it sat at the cap, nobody passed it (67
   of 67 lines [private quotation omitted]). Lane 6 re-placed both rows with the words in the hint (07:10:29Z) and re-places every
   unlaunched full-suite launcher of that family the same way. **Until the engine carries the stated kind in the waiter
   line (a new engine, a new shadow window), the rule is sound only for rows whose hint carries the words.**

**On at 07:28:47Z, `asking 119`**, on the XO's GO and the observer's ruling, on 999 observe lines: 591 stepped past the
one capped head with every host read at the cap; the row named next was class 2 in 589 (class 3 in 2, when class 2 had
emptied); in the 5 lines where that row was itself the caller, one waiter was ahead and one was passed. First step past
a capped head live: 07:30:46Z, a class-1 cover row of change-revision-3b4a92fd8 ahead of a full-suite cover row of change-revision-940f505e1. Tripwire (the
observer's): any waiter passed as "not asking" while that decision took over 20 s turns the rule off.

**For the next engine:** carry the caller's stated kind in the waiter line; and measure "not asking" in missed polls or
against the engine's own recent decision time, not in wall seconds (the observer's idea), so a slow picker cannot make
every waiter look asleep at once.

## The yield under the engine, measured (7 Dec 2026, read 09:24Z), and the proposal to retire it

**Proposal, lane 6's launcher behaviour, through the observer to the XO; nothing is changed by this text.**

**What it is** (read in the files): `/tmp/lane_six/lp.sh` line 9: a launcher sleeps 30 s and does not call the picker while
any `rr/launch/.autocover-wait-*` file under 20 minutes old exists. `rr/yield-governor.sh` (unit `l6-yield-governor`)
bounds that: for the first 120 s of every 300 s by the clock it leaves the wait files in place (launchers silent), for
the other 180 s it renames them away (launchers ask).

**The silent blocks seen after the lean flip were this, not the flip** (the governor's own log): no cover was waiting
from 08:45:03Z to 09:02:01Z; a cover for change-revision-67a768b0f began waiting at 09:01:44Z; the governor's cover window then opened at
09:05:02Z, 09:10:02Z, 09:15:03Z, 09:20:04Z. A launcher's last answer at 09:04:41Z and its next at 09:07:14Z is 30 s of
sleep, 120 s of window and one call: the 154 s gaps measured (248 of them in fifteen minutes).

**Measured, 16 minutes with no cover waiting (08:46Z to 09:02Z) against 18 minutes with the governor cycling (09:05Z to
09:23Z):**

| | no cover waiting | governor cycling |
|---|---|---|
| decisions a minute | 160 | 126 |
| starts | 19 (1.19 a minute) | 25 (1.39 a minute) |
| starts inside the first 120 s of each 300 s | 11 | 2, neither of them a cover row |
| a launcher's answers more than 120 s apart (pruned from the list, re-entered as new) | 1 | 267, by 87 launchers |
| longest stretch of WAIT answers before a start (pacing clear, the head not asking) | 39 s | 149 s |

**Over the whole evening under the engine (06:32Z to 09:24Z, 2.9 h, 177 starts; a cover was waiting at 167 of the
governor's last 177 windows):** 36 starts fell inside the cover windows (40% of the time) and 141 outside: 0.52 a
minute inside against 1.35 outside. Cover rows: 13 starts, 6 inside the windows and 7 outside; 9 of the 13 were class 1
(release covers, which the ordered list puts first anyway).

**Reading.** The window is meant to let a waiting cover start. Under the ordered list it mostly produces silence: the
quiet launchers stay at the head until some caller prunes them at 120 s unseen, so covers behind them are answered WAIT
for most of the window (the table in the section above), and the launchers then re-enter with a new enqueue time.
The cost is measured (starts at well under half the rate for 40% of the time; 87 launchers losing their place every
five minutes); the gain was 6 cover starts in 2.9 hours.

**What is proposed.** Retire the yield now that the engine decides, as its own step, at the XO's minute, by lane 6:
run the governor with a cover window of 0 s (`LPG_FRESH_S=0` in the unit's environment and a restart of
`l6-yield-governor`): the script then keeps every wait file renamed away at every tick and no launcher yields. **Not by
stopping the unit:** its stop handler restores every wait file, and without the governor every launcher yields for as
long as any cover waits (the starvation of 5 Dec that the governor was written to end). No picker, engine or launcher
file changes. Undo: remove the environment line and restart the unit.
**What the covers lose:** the 120 s in 300 in which launchers do not ask. What serves them instead: their class (the
ready-commit whole-crate rows are class 2 since 08:28:36Z; release covers class 1), their enqueue time within the
class, and the picker's ageing of a long wait. If the record after the change shows cover rows of class 5 waiting
materially longer, the remedy is a class line or an explicit share in the engine that can be observed first, not
launchers going quiet.
**Before-and-after to take** (fifteen minutes each side, the step at least 15 minutes clear of any other train change):
starts a minute and by kind (cover, lane); a launcher's answers more than 120 s apart; the longest WAIT stretch before
a start; cover rows' wait from first ask to start, by class; decisions a minute. If cover starts fall and nothing else
improves, it is undone and said so.

### The yield retired (7 Dec 2026, 10:06:05Z), and the first before-and-after

Lane 6 restarted `l6-yield-governor` with `LPG_FRESH_S=0` (a drop-in, `lpg-fresh-0.conf`) at 10:06:05Z on the XO's
minute, after the observer's read; the governor logged `START cover=0s open=180s tick=5s`. `yield_trial.py`, the 15
minutes before against the 15 after (`yield-trial-before-after.txt`):

| | before, 09:51:05Z to 10:06:05Z | after, 10:06:05Z to 10:21:05Z |
|---|---|---|
| kind of window | covers waiting, the yield active (3 cover windows opened with a cover waiting; a wait file in 29 of 73 ten-second samples) | covers waiting in 90 of 90 samples, a wait file in 0 of 90: nobody yielded |
| a launcher's answers over 120 s apart (pruned, re-entered as new) | 158, by 82 launchers | 0 |
| decisions a minute | 125 | 181 |
| starts | 25 (1.67 a minute) | 20 (1.33 a minute) |
| starts by kind | cover 4, full-suite 2, lane or gated 17, union 2 | cover 0, full-suite 1, lane or gated 18, union 1 |
| WAIT stretch before a start, s: median / longest | 25 / 67 | 26 / 34 |
| class-3 lane rows started, wait from first ask | 3 | 10, median 174 min, longest 223 |
| class-3 cover rows started, wait from first ask | 4, median 12 min | 0 |
| holds | WAIT 1,221, PACE 630 | PACE 1,434, WAIT 1,258 |
| worker_a 1-minute load, mean / highest | 39.9 / 66.9 | 62.2 / 100.8 (one sample over 96, 10:14:03Z: compiles in rows, CPU pressure 15.8%) |
| worker_b 1-minute load, mean / highest | 46.6 / 59.1 | 51.9 / 77.1 |

**What it shows.** The yield's cost is gone: no launcher lost its place, and long-waiting rows were served in order.
**What fell.** Cover starts, 4 to 0, and total starts, 25 to 20. The four covers before were class-3 covers 12 minutes
old starting ahead of class-3 lane rows three hours old: the yield served covers by resetting every lane launcher's
enqueue time each five minutes, not in its window (no cover started inside a cover window in any read). With it gone a
cover takes its turn by class and age; 38 of the 40 covers asking were class 5. Total starts fell with the hosts fuller
(pacing holds more than doubled), which is not attributed to the step and not proven unrelated.
**Open, the XO's and observer's to rule:** whether covers should wait behind long-waiting lane rows. The observable
remedies are a class line for the covers concerned or an explicit share in the engine. Re-read at 10:51Z, with one
fault condition: a cover of class 3 or better waiting longer than lane rows of its own class. Undo: lane 6 removes the
drop-in and restarts the unit.


### The yield retired: the 10:51Z re-read (three fifteen-minute windows from 10:06:05Z; written 10:57Z on 7 Dec)

Read at 10:51:11Z with `train/bin/measure/yield_trial.py` (output kept in
`~/train-v3/evidence-host-read/yield-trial-reread-1051-full.txt`).

| | 10:06:05Z to 10:21:05Z | 10:21:05Z to 10:36:05Z | 10:36:05Z to 10:51:05Z |
|---|---|---|---|
| decisions a minute | 181 | 180 | 177 |
| starts | 20 | 19 | 24 |
| cover starts | 0 | 2 | 0 |
| launchers pruned and re-entered | 0 | 0 | 1 |
| cover-wait files present (ten-second samples) | 0 of 90 | 0 of 89 | 0 of 89 |
| longest wait at the head before a start | 34 s | 48 s | 37 s |

Still asking at 10:51:05Z, minutes since first ask: cover class 3, 1 launcher, 16; cover class 5, 36 launchers, median
181, longest 258; lane or gated class 3, 20 launchers, median 15, longest 173; lane or gated class 5, 62 launchers,
median 94, longest 259.

- The fault condition agreed for this step (a cover of class 3 or better waiting longer than lane rows of its class)
  did not occur. The XO ruled at about 10:24Z that the yield stays retired.
- The 36 class-5 covers are the longest-waiting group. Lane 6 changed the cover loop at 10:42:54Z (rr/autocover.sh
  revision-7e223ca6c to revision-3b8ed18e4, reported by lane 6, hash checked here): a cover launched from then on carries "#<PR>" in its
  hint and takes its change's class. The covers already waiting were not re-placed and keep class 5; whether to
  re-place them is with the XO.
- To read beside the figures: lane 9's read-only offload walks overlapped the windows (worker_a to 10:10:08Z, worker_b
  10:10:09Z to 10:34:53Z; lane 9's times; no du or find among the busy programs in any sample), and the cover-class
  change falls inside the third window.

### Installed, idle, and its tripwire becomes a standing alarm (the observer's ruling, 07:49 AEDT 8 Dec; written 20:50Z on 7 Dec)

- Measured: four starts went past a capped head because of the rule, all between 07:30:46Z and 07:37:32Z on 7 Dec, in
  the incident it was built for. In the twelve hours from 08:48:57Z, 22 decisions passed over a head and none led to a
  start. The fall in full-suite cap refusals over the same day (489 before the rule, 348 in its first 80 minutes, 20 in
  the twelve hours after) is option B's effect: the cap is rarely reached now. An earlier line in
  `docs/RESULTS-2026-12-07.md` credited this rule with it and is corrected there.
- The rule stays on, idle: the incident it answers can recur.
- The observer's condition for it being on (no waiter passed as "not asking" during a decision of over 20 s) cannot be
  met while decisions take under 7 s, as they have since the lean read at 09:05Z. The twelve-hour watch that guarded
  it ended clean at 20:48:58Z and was restarted once by hand. It is to become a STANDING alarm inside the watchdog
  (an alert if a waiter is ever passed as "not asking" during a slow decision), not a timer restarted by hand. Until
  that watchdog change lands after the release 38 cut, the hand-started watch runs to about 08:49Z on 8 Dec.
- BUILT, NOT INSTALLED (branch `head-rule-standing-alarm`, written 21:09Z on 7 Dec): watchdog rule
  `HEAD-RULE-SLOW-DECISION`, a page. It is STANDING: it runs on every watchdog pass for as long as the watchdog
  runs, with nothing to restart. Each pass reads the last 3 MiB of `~/train-v3/sched-decisions.jsonl` (about 40
  minutes at the present rate; 0.01 s) and pages when, in the last 10 minutes, a decision with the rule `on` took over
  20 s and passed a waiter as "not asking". Same condition as the hand-started watch. Two differences, both on
  purpose: the watchdog does not turn the rule off (the page gives the one command, `head.sh off`), and a log it
  cannot read raises nothing rather than a guess. Checked against the real log: of 129 lines that passed a waiter as
  not asking (07:06:56Z to 09:56:45Z on 7 Dec), 95 were in observe mode (21 of them slow) and 34 with the rule on,
  none of those slow, so the alarm would not have fired on any real line; the same real slow line with its mode set to
  `on` fires it (a test). Ten planted faults, ten caught. It goes in at the watchdog restart after the release 38 cut;
  the hand-started watch is stopped in the same step.
- OWNER OF THE PAGE (the observer's ruling, 08:11 AEDT 8 Dec): on HEAD-RULE-SLOW-DECISION the build-train session runs
  `bash train/sched/head.sh off '<why>'` AT ONCE, without asking anyone, and tells the XO and the observer afterwards;
  when that session is down, the XO does. The page says so.
- The observer's two conditions, met on the branch (written 21:13Z on 7 Dec): (A) one test takes the reason from the
  engine's own `head_effective`, not a pasted line, so a wording change in the engine turns it red (two planted
  wording changes in `pick.py`, both caught); the rule's mode is read through the engine's own `head_params`. (B) with
  the rule `on` and the decision log unreadable, or not readable back the full ten minutes, the same rule raises the
  warning HEAD-RULE-ALARM-BLIND (never a page, never silence; nothing in observe mode or with the rule off). The
  tail read starts at 3 MiB (43 minutes when measured, 2,313 decisions at about 0.9 a second) and widens fourfold, to
  96 MiB at most, when it does not reach back ten minutes. Tests 76 of 76; ten more planted faults, nine caught, the
  tenth has no effect (a cut first line never parses).
- If the release 38 cut has not come when the hand-started watch ends (about 08:49Z on 8 Dec) it is restarted once
  more: the rule stays on, so there is no hour without an alarm.
- INSTALLED 22:31:45Z on 7 Dec (written 22:34Z), at the XO's minute after the release 38 claim merged (22:16:12Z), the
  last of four watchdog branches put in one at a time (stale-hold wording 22:24:31Z, dropped-rows line and warning
  22:27:00Z, a finished arm unit not counted as waiting 22:29:07Z; main revision-96fa1bea5). The installed watchdog change is line
  for line the diff the observer read (sha revision-5992cd20a). First passes: no rule error, no head-rule alert; importing
  the engine file takes 0.016 s once and starts nothing (0 child processes, 1 thread); a dry pass takes 0.8 to 1.0 s
  with all four branches against 0.6 to 0.7 s before. The hand-started watch was stopped in the same step. Tests 78.
