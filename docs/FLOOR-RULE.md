# The class floor: a row that has waited two hours gets one start in three

Design and evidence, 8 Dec 2026 (AEDT), for the observer's read. **State: the engine that carries the rule is
INSTALLED and deciding since 01:17:19Z on 8 Dec (`train/sched/pick.py` sha256 revision-bed9f7bf0, swapped in from
revision-ceb73ec4c by `install-engine.sh --swap-equal`); the rule itself is OFF: `rr/SCHED-V3-FLOOR` does not exist, so the
start order is unchanged. Next: `mode observe` on the observer's word, then `mode on` on its word.** Ruled by the observer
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
