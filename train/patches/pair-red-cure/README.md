# pair-red-cure: a pair-watch red is cured by its own tests, and by nothing else

**State: STAGED 25 Dec 2026, not installed.** The observer reads it, then lane 6 installs (the observer, 25 Dec 2026 01:16 AEDT).

## Why

On 25 Dec 2026 the status page held four PAIR-RED warnings whose causes had fixes on main. A warning became CURED only when later green rows had
run every *merge* of the red. The watch pairs each merge once, so in practice only a hand re-queue did that. Otherwise the warning left the
page after 12 hours, fixed or not. The old rule also cured on a green row that had not run the failed test: a row runs at most 40 test files,
and `pwds-91744d0b` left 11 of its 51 out.

## What changes

1. The RED line names its failed tests (`| failed a::b, c::d |`), read from the row's gate log with lane 6's read-only runner. When there is no
   list (a compile break, no answer, or a log cut short), the line says so and every file of the red step counts as failed.
2. The next pair row also runs the failed files of every open red, one step for each red and crate (`T:pw-again-<red>-<crate>`). No row is added for it.
   At most 40 such files a row, on top of the row's own 40. A red tried without a cure goes behind the others, so one large red cannot take
   the room for ever (the observer's third point; `test_one_red_does_not_starve_the_others`).
3. The watch writes the outcome to `results.log`: `CURED`, `STILL-RED`, `NOT-PROVED`, `GONE`. The page follows those lines.

The observer's three conditions:

| Condition | How | Fixture |
|---|---|---|
| Never cured by a row that did not run the failed tests | The step looks for each named test in its own output. Green without one, or with one ignored, ends 103: `NOT-PROVED`, still a warning. Only a later main counts | `test_3`, `test_the_step_itself`, `test_only_a_later_main_can_cure` |
| The CURED line names the row that proved it | `CURED <red> by <row> at <main>: ...` with the tests | `test_2` |
| Still red keeps a warning, with a fresh time | `STILL-RED` gives the alert a new id (`PAIR-RED <red> again in <row>`), so its age starts at that failure | `test_4` |

Unchanged: the row's own steps, what they must pass, the caps, the signer. A red repeat step is not part of the row's own RED or GREEN.

New: a warning no longer leaves the page after 12 hours. If the failed test's file has left main, no row can prove it: the page says so, and a person
closes it with `pairwatch.py close <red's tag> "<why>"`. If only the test was renamed or removed inside its file, each row says `NOT-PROVED`: the page then says how many
rows could not prove it, which was the last, and that a hand may be needed (`test_3`). A hand close reads `CLOSED by hand: <why>`, never CURED (`test_8`).

Reds written before the install keep the old rule and age out within 12 hours.

## Files

`pairwatch.py`, `watchdog.py` go to `train/bin/`; `test_pairwatch.py` to `train/tests/` (one line: no test may reach the build machine).
`test-pair-red.py` is the fixture: 13 cases; all but `test_old_lines_keep_the_old_rule` fail on the files live before (`python3 test-pair-red.py ../../bin`).
Checksums: `SHA256SUMS`. The two "before" sums are the files this was built on: if the live ones differ, rebuild first.

## Install and undo

Install at any time that `train-pairwatch.service` is not active; a pair row may be running (corrected 25 Dec 02:24 AEDT: one tick reads the ended row and starts the next, so
`running` is null only when no merge waits. Replayed on a copy of the live state with pwdz running: a row the old code launched is read right as green, red with names, red
without names, and stopped; a red is recorded with its files): copy the three files in a side worktree, run the fixture,
`test_pairwatch.py` and `test_watchdog.py`, push to main, pull the installed checkout, restart `train-watchdog`. The pair watch is a timer and needs no restart.
Undo: `git revert`, pull, restart `train-watchdog`. The old code ignores the new lines and the `open` list.
