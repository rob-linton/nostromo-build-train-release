# The class floor: a row that has waited two hours gets one start in three

Design and evidence, 8 Dec 2026 (AEDT), for the observer's read. **State: ON since 01:59:30Z on 8 Dec
(`rr/SCHED-V3-FLOOR` `mode on`, sha256 revision-902263df7, built defaults; engine `train/sched/pick.py` revision-bed9f7bf0, installed
01:17:19Z; observe from 01:33:00Z). The watch `train/sched/floor-watch.py` runs beside it and takes it back to observe.
Undo: `bash train/sched/floor.sh observe '<why>'`.** Ruled by the observer
(delegated; 10:28 and 10:33 AEDT 8 Dec): the measure is a floor, not ageing; one start in three for rows waiting over
120 minutes; install by the engine's own sequence with no shortcut; "on" is its own word after the observe lines.

## Why

On 7 Dec (UTC) the picker served classes strictly in order and the class 2 stream never paused. Measured at 23:26Z: 28
class 5 rows waiting, none started in an hour and a half, the oldest 258 minutes, 23 past three hours; class 2's oldest
wait was 6 minutes; a class 3 row had waited 82. Launchers give up after 480 asks (about 272 minutes) and nothing
puts the row back: 539 dropped rows in three days. Lowering the pick charge (step A, `docs/SCHEDULER.md`) raised
starts for a quarter hour and started no class 5 row. This is starvation, not a priority order doing its job.

It is also only redistribution: demand is above capacity while the hosts sit at half load, so the floor moves waiting
from the lowest class to the tail of class 2. Throughput is the placement rule's subject, not this rule's.

## The rule

A rule of the v3 engine behind its own file, the same shape as the asking-head rule. With the file absent every answer
is today's (the differential against the bash picker is unchanged).

- `rr/SCHED-V3-FLOOR`, lines `<name> <value>`, `#` comments: `mode observe|on` (default observe: answer as today and
  record what the rule would do); `every N` (2 to 20, default 3); `over S` seconds (1800 to 14400, default 7200).
  Out-of-range values keep the default.
- **Due.** A floor start is due when at least N-1 ordinary starts have been recorded since the last floor start. The
  count is read from the picker's own ledger: a floor start writes one comment line, `# <epoch> FLOOR <row>`, AFTER its
  start line. The ledger keeps 30 minutes, so the count needs no new state file; the bash picker reads the mark as any
  comment (tested).
  It follows, and is intended: after a quiet spell longer than the ledger keeps, the count starts fresh, so the first
  floor start after a long idle comes at the Nth start and not sooner. And when starts have gone on for over 30
  minutes with no floor start (no row was past the time), the mark has aged out and the count is of the starts the
  ledger still holds: a row that then passes the time takes the next turn at once. Either way there is never more
  than one floor start for every N-1 ordinary starts.
- **The floor row.** The longest-waiting row of class 2 or lower priority that has waited over S seconds and is still
  asking (seen within the asking-head rule's window, 105 s when that rule's file is absent). A whole-crate row may be
  the floor row; if every host is at the cap for such rows (`rr/TL-CAP`) the turn passes to the next-oldest.
- **What it changes.** When a floor start is due and the caller is the floor row, the caller may start ahead of
  better-ranked waiters. Everything else applies to it as to a head: the pause, the load hold, the pace and gap, its
  own cap check. Ordinary heads are not blocked while a floor start is due; the turn stands until the floor row has
  started. A start made as the asking head, or by a floor row that is the head anyway, costs no floor turn.
- **Never.** No floor start while ANY class 0 or class 1 row is waiting, asking or not: a release row is never passed
  over. No floor start when any waiter's line cannot be read: missing data never lets a row jump.

- **Two lines, two meanings** (the observer's read, 8 Dec). `FLOOR-TURN: <row> ... takes the 1-in-N start` is said
  when the turn is OFFERED: after the pause, the load hold, the cap check and the pace have let this caller through,
  and before a slot is chosen. If no slot can then be given the caller does not start and the turn stands. The
  ledger's `# <epoch> FLOOR <row>` line is written only with a real start, straight after its start line. Count floor
  starts from the ledger line (or from decision lines with `rc 0` and `floor.would_go_on`), never from FLOOR-TURN.

Code: `floor_params`, `floor_due`, `floor_row` (pure) and twenty lines in `decide()`; each decision line carries
`floor: {mode, every, over, due, since, row, passed, would_go_on}`.

## The numbers, from the replay

`train/bin/measure/floor_replay.py` (read-only). Every start the engine really gave is kept as a start opportunity at
its real time; only WHICH waiting row takes it is re-decided. Limits: an opportunity is treated as usable by any row
(the whole-crate cap, pinned slots and which host had room are ignored), and arrivals are as they were. Compare each
line with [private quotation omitted], not with what really happened. Waits in minutes.

| window | rule | class 2 median | class 2 90% | class 2 worst | class 5 worst | class 5 unstarted over 3 h at the end |
|---|---|---|---|---|---|---|
| 16:56Z to 22:56Z (566 starts) | no floor | 1.9 | 4.5 | 7.3 | 256 | 13 |
| | 1 in 4, over 60 min | 17.7 | 26.9 | 35.0 | 111 | 0 |
| | 1 in 4, over 120 min | 2.8 | 18.9 | 22.3 | 151 | 0 |
| | **1 in 3, over 120 min** | 3.0 | 23.1 | 27.4 | 149 | 0 |
| 10:56Z to 22:56Z (1,091 starts) | no floor | 1.1 | 4.2 | 21.2 | 336 | 47 |
| | 1 in 4, over 60 min | 6.9 | 29.4 | 45.2 | 225 | 2 |
| | 1 in 4, over 120 min | 2.5 | 20.1 | 38.1 | 237 | 12 |
| | **1 in 3, over 120 min** | 3.4 | 28.6 | 48.3 | 215 | 0 |

The threshold matters more than N: at one hour the floor is always engaged and class 2's median rises to 7 to 18
minutes; at two hours it stays about 3 and only the tail grows. One in three is what leaves no row past three hours
on the harder stretch. Leaving whole-crate rows out of the floor took the worst class 5 wait to 692 minutes.

## Tests (all run on revision-bed9f7bf0)

- `tests/test_floor.py`, 21 tests: settings; the due count (the Nth start and not the one before; the mark resets it;
  only start lines count); the floor row (the boundary of the time, never while a class 0 or 1 row waits, a row not
  asking skipped for the next-oldest, a whole-crate row at a full cap skipped, missing data); and through `decide()`:
  absent and observe equal today's answer byte for byte; with no row past the time nothing changes; a head starts
  as today while a turn is due; the load hold and TL-CAP still apply to a floor start; an unordered picker never
  reads the file.
- `tests/floor-mutants.py`: 34 single-line faults planted in the rule, 34 caught.
- `tests/floor-e2e.sh`, 12 cases through the real shim, real files and ledger, the hand-over lines of the patched
  bash picker (deciding, and in shadow), and the bash picker alone with a floor mark in its ledger.
- The engine's other tests unchanged: decide, head, place, read pass; head 22 of 22, place 25 of 25, read 20 of 20
  planted faults (the head rule's fault script was updated for the one line both rules now share).
- The differential (`tests/diff-test.py`), seven runs on revision-bed9f7bf0, 23:56:33Z on 7 Dec to 00:45:59Z on 8 Dec, one at a
  time at low priority, every one `diverging=0` (1,800 scenarios in all; outputs kept in `~/train-v3/evidence-floor/`):
  against the live picker (revision-770b23885) with no rule file, seeds 41 (250) and 77 (300); with the floor file in observe
  on the engine side (250); with the head, placement and floor files all in observe (250); with ledger-trim cases
  weighted in and the floor at `every 2, over 1800` in observe (250); the engine deciding through the hand-over lines
  of the patched picker with the floor in observe (250); and the candidate against the installed engine revision-ceb73ec4c
  directly (250). The first is the one that licenses the swap: the engine goes in with no floor file.
- The install tool: `--swap-equal` (the tool's own path for replacing an engine while it decides) now carries a live
  `rr/SCHED-V3-READ` on both sides of its differential instead of refusing (commit on main revision-107d63e55; the observer read
  the diff); `tests/swap-equal-test.py` 18 cases.

## Switch, undo, watch

- Install (the observer's ruling of 11:12 AEDT 8 Dec, path A): `install-engine.sh --swap-equal` at the XO's minute.
  My first text said [private quotation omitted]; that was the sequence of the FIRST switch-on, when
  the bash picker decided. For an engine that is already deciding, shadow would mean two hours with the engine off, and
  the picker file lane 6 owns does not change. The swap step checks, itself, before changing anything: the flag names
  the engine being replaced; no fallback log, no tripped flag, the guard up; the candidate compiles and is committed;
  and its own 300-scenario differential between the two engine files under the live rule files on both sides finds no
  difference. Then flag off, install, flag on: the bash picker decides for about 8 seconds. After it, with NO floor
  file: the flag's hash, no fallback or tripped line, ten minutes of decisions read. Then `mode observe` and its lines
  read by the observer; then `mode on` on the observer's word at the XO's minute.
- Undo of the swap: `--switch-off` (about 3 seconds; the bash picker decides, and the engine's other rules stop with
  it); or, for a full return to revision-ceb73ec4c deciding, the same swap step run from a checkout of the old engine (its
  300-scenario differential, about 5 minutes, then about 8 seconds).
- The swap's read-back (a standing term of the observer and XO, 11:03 AEDT 8 Dec, for every whole-file swap into a live
  train path): the candidate is rebuilt on the file live AT the swap minute, and before the swap the diff of live
  against candidate is read back with its added and removed counts; any removed line is explained or the swap stops.
  First read, 00:02:50Z on 8 Dec: live `~/train-v3/sched/pick.py` is revision-ceb73ec4c (the hash `rr/SCHED-V3-ON` names);
  candidate revision-bed9f7bf0; **93 lines added, 3 removed**, in eight places. The three removed lines are each replaced by
  the same line with one addition: the wait test gains ` and not floor_on` (a floor row does not wait), and the two
  log lines (decision log, shadow log) gain `'floor': ...` beside `'head': ...`. Nothing else of the live file is
  changed or dropped. Repeated at the swap minute against whatever is live then.
- Undo: `rm rr/SCHED-V3-FLOOR`. The next decision is today's order.
- The watch that removes the file when it is on (to be written with the switch-on): a class 0 or 1 row waiting more
  than 10 minutes while floor starts are being made; class 2's oldest wait passing 60 minutes (the replay's worst
  was 48); the engine's flag going.
- What would stop it (the observer): a shadow difference that cannot be explained, or an observe hour in which it
  would have passed over a class 1 row.

## The swap, 8 Dec 2026

At the XO's minute 01:13:00Z. Read-back at 01:12:40Z: live revision-ceb73ec4c (the hash the flag named), candidate
revision-bed9f7bf0, 93 lines added and 3 removed, the three as explained above; the XO's own read of that diff was on file.
The tool's differential ran 01:13:00Z to 01:17:16Z: seed 1796692380, 300 scenarios, 300 equal, 0 diverging, with
`rr/SCHED-V3-HEAD` (`mode on`, `asking 119`) and `rr/SCHED-V3-READ` (`mode lean`) on both sides. Flag off 01:17:16Z, on
01:17:19Z: three seconds of the bash picker, no caller caught in the hand-over lines, no fallback line, no tripped
flag, the guard not restarted, the head file unchanged. PINNED names commit revision-8a0749ac0.

| read | decisions | waits | starts | other answers | floor records | median ms | 90% inside | slowest |
|---|---|---|---|---|---|---|---|---|
| 1 minute after (01:18:22Z) | 87 | 85 | 2 | 0 | 0 | 4,242 | 4,701 | 4,892 |
| 5 minutes after (01:22:22Z) | 431 | 425 | 6 | 0 | 0 | 4,196 | 4,788 | 6,042 |
| 10 minutes after (01:27:23Z) | 850 | 842 | 8 | 0 | 0 | 4,229 | 4,716 | 6,042 |
| the old engine, the hour before | 4,185 | | | | | 4,219 | 4,871 | 6,539 |

No watchdog rule error in the ten minutes. The floor file was not written: with it absent the new engine's decisions
carry no floor record, which is what the three reads show.

## Observe, 01:33:00Z to 01:59:30Z on 8 Dec

Written as `mode observe` at the XO's minute 01:33:00Z on the observer's word (file revision-b90a369e9). Read with
`train/bin/measure/floor_observe.py 2026-12-08T01:33:00` over the decision log and a 15-second recording of the waiter
file (`~/train-v3/floor-observe/waiters.jsonl`). The observer decided on the 20-minute read (to 01:53:03Z) and ran the
tool itself:

- 2,014 decisions; 804 reached the ordered stage, all carrying the floor record; 28 real starts (27 class 2, 1 class 0).
- Would-start lines: 7, all the gate row running `check-integration-targets-compile.sh` for change-revision-f83d84afd (class 5), after
  waits of 128 to 145 minutes; the engine really answered WAIT behind a class 2 head each time; a host was open on all.
- Would-start while a class 0 or 1 row waited: 0 of 7. The clause was seen live: a class 0 union row waited 01:45:13Z to
  01:46:35Z, and all 35 ordered decisions in that stretch name NOBODY ([private quotation omitted]).
- Share by replay, of all starts (ceiling 33%): the engine's own lines 3% (observe names only the oldest row); with the
  next-oldest rows taken from the waiter recording, an estimate, 24%.
- Decision time median 3,891 ms, 99% inside 4,598 (the old engine's hour before the swap: 4,219 and 5,653).
- The named row asked 19 times in twenty minutes; 11 ended at a pacing hold before the ordered stage. A gate row's
  launcher (`rr/slotdefault.sh`) waits 60 s between asks, 64 s with the reply; a lane row's about 30 s, 34 s with the
  reply. Give-up: 240 asks (about 4 h 16 min) against 480 (about 4 h 32 min).
- In observe "due" is true on every line (only a floor start resets the count), so would-start lines are not floor
  starts; hence the replay.

## On, 01:59:30Z on 8 Dec

The observer's ON at 12:53 AEDT; the XO's minute 01:59:30Z; through `train/sched/floor.sh on` (file revision-ebc92139f, read
by the observer). First real floor start 02:00:20Z: change-revision-f83d84afd's compile-check row after 154 minutes, on worker_b (loads
51.5 and 35.5), ahead of 23 better-ranked waiters; the class 2 head started six seconds later on the other host.

| read | decisions | starts | floor starts | share | class 5 over two hours | class 2 oldest |
|---|---|---|---|---|---|---|
| 5 minutes (02:04:33Z) | 505 | 8 | 2 | 25% | | 21 min |
| 10 minutes (02:09:31Z) | 1,061 | 15 | 4 | 27% | 8 (oldest 142 min) | 19 min |
| 15 minutes (02:14:31Z) | 1,631 | 22 | 5 | 23% | 7 (oldest 145 min) | 19 min |
| 30 minutes (02:29:33Z) | 3,422 | 43 | 11 | 26% | 3 (oldest 142 min) | 22 min |

The four: change-revision-f83d84afd (154 min), change-revision-123b04c0d's consumer-workspaces compile check (152), l2sg92x15541 (141), l2g96x15060 (144).
A floor turn is taken only when the next-oldest row itself asks while a host is open, so the third and fourth came one
and three ordinary starts after they were due.

The observer accepted the 30-minute read (13:31 AEDT 8 Dec) and the floor stays on: 11 floor starts of 43, every one a
class 5 row that had waited 141 to 154 minutes; the rows over two hours went from 18 near the mark at 01:43Z to 3. No
pull. Ordinary starts before each floor start: 1, 2, 3, 5, 5, 2, 3, 2, 3, 2, 3 (the rule's two, plus up to three while
the named row waited to ask at an open moment: a gate row asks every 64 s). The hand stopgap lines came out of
class-members at 03:11:50Z.

Two facts the first hours showed. Class 3 is in practice served by the floor too: class 2 is a steady stream that
never empties, so three classes behave as two (the observer, 14:27 AEDT: no hand line; revisit after the fast poll).
And no class 0 or 1 row asked in the first ninety minutes with the rule on, so pull A and the release clause have been
seen live only in observe (01:46Z).

## The watch (`train/sched/floor-watch.py`, the observer's three pulls)

Runs only while the file says `mode on`, every 15 s, under a wrapper that restarts it for as long as the file says on
(the observer's term: it must never end silently with the floor on). One pull is `floor.sh observe`, then it stops:

- A: a class 0 or 1 row has waited over 10 minutes, is asking, and a floor start was made in the last 10 minutes.
- B: a class 2 row's wait passes 60 minutes. Not counted: a row already over 60 minutes when the watch first sees it
  in class 2. The XO's hand stopgap lifted two-hour-old class 5 rows into class 2 with their old wait; counted, they
  would have pulled the floor in its first 15 seconds. Ruled by the observer, 12:47 AEDT 8 Dec. The stopgap adds no new
  lines now that the floor is on.
- C: the engine's flag is gone or a tripped or fallback file is there.

If this session is down the XO's safe step is `floor.sh observe`. Test: `train/sched/tests/floor-watch-test.sh`, eight
cases against a temporary folder.
