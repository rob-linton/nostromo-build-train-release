# A330: the proof row of a finished head starts by itself (DRAFT, not installed)

**PARKED on 28 December 2026, 22:00 AEDT, never installed.** By hand a head had its row a median of 3 minutes later than the starter would have placed it, and more than a third
of its 238 starts were heads that nobody ran. The count: `compare.py` (it reads the dry run's scratch folder); the table: `/var/tmp/bt-narrow-stage/a330-compare.tsv`. It is looked at again when nights without an
optimiser session leave heads waiting over 30 minutes. Nothing below is live.

**Why.** 26 to 27 Dec 2026, 24 hours: 676 finished heads waited a median of 10 minutes from the bundle to their first row, 84 of them over
30 minutes, 216 head-hours together, with slots free. Lane 6 (27 Dec, 21:18 AEDT): it takes three to five minutes of its turn to read a page,
name the steps and write the row, one after another. The figure is a floor: heads that never got a row are not in it.

**What.** A lane puts `<name>.bundle.steps` beside its bundle. `row_starter.py` starts the row once `.READY` is there. The form of the file and all
rules stand at the top of the program. Example:

```
head 2a35c9cdc2db7490bd588998ab001fdb3cb0f595
step crate:vectordrop-api:-:test:pr_2026_12_27_wire_key_first_tests
step fmt:vectordrop-api
```

**The observer's four conditions (27 Dec 2026, 21:18 AEDT) and where they are kept**

| Condition | In the draft |
|---|---|
| 1. Steps from the train's own list and the id, nothing else; no text of a lane is run | Five forms, a strict pattern for each, and each name looked up in the head. The launcher gets separate arguments, no shell. Tests: `test_a_command_in_a_step_...`, `test_a_name_that_is_not_in_the_head_...`, `test_a_file_with_anything_else_...` |
| 2. Only starts proof rows; nothing build-wide; within lane 6's free slots | No whole-crate form (`all:`), no lint, never sample_project-api as a whole. The launcher asks lane 6's picker. 8 slots stay free, 3 starts a pass |
| 3. A head that waits for a reader or a word is started all the same | It reads no hold and no reading |
| 4. One off file, one line per start, the same figure before and after | `rr/ROW-STARTER-OFF`, lane 6's; `log` in `~/train-v3/row-starter/`; before = the figures above, after = the same count (`handover_wait.py`) a day later |

**Not in it, on purpose.** Red sides stay
with lane 6: their expected number of failures is not a step of the list.

**What it covers.** Of the 1,247 step files lane 6 wrote for hand rows in the same 24 hours, 674 (54 %) hold only steps of these five forms; of 6,084
steps, 5,064. Most of the rest are clippy steps (none belongs in a row for one change since the observer's rule of 27 Dec, 15:52), then the chat and web app steps.

**The observer read it whole (27 Dec, 21:23 AEDT, at 7f72b4816ce9): yes to the design, not yet to an install. Its five points**

| Point | State |
|---|---|
| 1. A refusal and a failed launch are seen by the lane | Built: `<name>.bundle.steps.REFUSED` beside the bundle, one line; the copy job brings it to the lanes' machines (a new file name, no rule changed). Lane 6's ten-minute line lists them: OPEN, a change of `held_line.py` (A327) after that one is live |
| 2. `rr/start-proof-row.sh` is read by the observer with this draft | OPEN, lane 6 writes it: arguments as an array, no eval, no string built into a command; refuses an id that is not 40 hex characters and a bundle outside the handoff folder |
| 3. The disk cleaner does not take the look into `rr/launch` for a second cleaner | OPEN, one line from lane 6 |
| 4. One dry day first, after the package of 28 December | Built: `--dry` keeps its own folder and log (`~/train-v3/row-starter-dry/`), starts nothing, puts nothing beside a bundle. Its WOULD-START lines then go beside the rows lane 6 placed for the same ids: same steps or not, how many minutes earlier. **28 Dec 2026, 01:37 AEDT: the observer's yes to begin the dry day at once**, as the optimiser's own process in a scratch folder. It lists nothing under `rr/` (an empty folder stands in) and ends with the session. No lane writes a steps file yet, so the dry day derives one from the lane's ROW page, or from the test files the head changes: it proves the hours, and the steps only as well as that derivation. His word on a real start comes after tonight AND the package of the 28th are compared with lane 6's rows |
| 5. One of the train's services, in `docs/STATE`; who empties its store | The two unit files lie here, the service with `--dry`. The program empties `objects.git` itself once it is 7 days old. The lines in STATE, README and RUNBOOK, and the watchdog's heartbeat, go in with the install |

**Stopping the row of a replaced head:** not in this program and not built (the observer, 27 Dec, 21:23): a mark can be taken back, and with 27 of 64 slots busy such
a row took no slot from anybody. If two flow reviews running show rows waiting while rows of replaced heads run, the figure goes to the observer.

**The line to the lanes, when it is live:** write the `.steps` file before the `.READY`; the change's own row at lane 6 is unchanged; see `.REFUSED` beside your bundle.

**Test:** `python3 -B -m unittest test_row_starter` in this folder: 17 of 17 on 27 Dec, 21:24 AEDT, on a made-up repository; not run against the live folder.
**Undo:** the off file; then the timer.
