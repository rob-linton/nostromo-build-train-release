# A330: the proof row of a finished head starts by itself (DRAFT, not installed)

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

**Not in it, on purpose.** It stops no row of a replaced head (lane 6 asked for that; the observer's condition 2 says it cancels nothing). Red sides stay
with lane 6: their expected number of failures is not a step of the list.

**What it covers.** Of the 1,247 step files lane 6 wrote for hand rows in the same 24 hours, 674 (54 %) hold only steps of these five forms; of 6,084
steps, 5,064. Most of the rest are clippy steps (none belongs in a row for one change since the observer's rule of 27 Dec, 15:52), then the chat and web app steps.

**Still open before an install**
1. `rr/start-proof-row.sh`, lane 6's own: brings the bundle into its repository, calls `nxrow.py`, launches with its picker. It does not exist yet.
2. The timer, once a minute. 3. The observer's reading. Not before the package of 28 December is through.
4. A line for the lanes: the `.steps` file is written before the `.READY`.

**Test:** `python3 -B -m unittest test_row_starter` in this folder: 14 of 14 on 27 Dec, 21:21 AEDT, on a made-up repository; not run against the live folder.
**Undo:** the off file; then the timer.
