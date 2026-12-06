# Archived train overview

This historical description was superseded. Private assistant instructions are omitted.

## The one page

`~/train-v3/STATUS.md` on the fleet box, rewritten every minute by a watchdog that only reports. Read it before asking
anyone what the train is doing. It says, in this order: which scheduler decides row starts and which pacing settings
are in force; open alerts (page = a person is needed now, warn, info); every background loop, up or down and since
when; both build hosts (load, rows running, disk); launches waiting before any row exists on a host, by class, with
the longest wait; both merge queues; holds; GitHub's two daily full test runs; the last merges. If the time at its top
is more than 3 minutes old the watchdog itself is down: tell the XO.

History is in `~/train-v3/state.db` and `~/train-v3/events/YYYY-MM-DD.jsonl`. Views (read-only), from
`/example/review/src/build-train`: `python3 train/bin/v3ctl.py admission 2` (who waits and for how long, listed
against real), `gate 2` (would one host have carried it), `reaper-list 6`, `shadow 2`, `place 1 80 85`;
`python3 train/bin/census.py 24` (where row time goes, by kind of row); `python3 train/bin/report.py --since 24`.

## How a change gets through

1. You push. The arm runs the cheap gates at that commit.
2. When the arm at your current head is done, the cover loop launches one row per gate the arm could not run.
3. The signer (every 10 minutes) signs a head when every needed check is green at that head, and puts the change in its
   branch's merge queue.
4. The merge loop checks the merged result (the union check: compile only, the change's own effect) and merges.

What holds a change: the hold LABEL on the pull request, and the whole-queue files `rr/HOLD-ALL`, `rr/HOLD-MAIN`,
`rr/HOLD-INTEGRATION`. **A file named `rr/HOLD-<PR>.txt` holds nothing**: no merge or signing script reads it (the
status page says so and raises HOLD-FILE-HOLDS-NOTHING when one exists without the label).

## What ends a row, and what its result is

- The reaper ends a row when its change merged or closed, or when its commit was the change's head and no longer is
  (3 minutes' grace). It never ends a union, proof, cut, sync, solo or sim row, a protected row, a head pinned in a
  merge queue, or another open change's head. A row it stops is stamped `NOT-RUN stopped-superseded`: void, not red.
  If you force-push back to an old head, rows stopped at that head must be run again.
- A row's result is its worst step, not the wrapper's last line (`REMOTE-RUN END rc=0` can follow a failed step).
- Push when the change is ready, not to see what happens: every push ends the rows of the commit before it. The status
  page lists changes with more than 40 row launches (CHANGE-OVER-BUDGET).

## Tests: what runs for a change

- Per change, only what the change touches. The whole suite runs on GitHub twice a day on main and on the chat branch,
  and on the train only before a release cut (operator, 6 December). The watchdog pages when a daily run is red
  (FULL-RUN-RED, with the merges since the last green run) and warns when none has run for 14 hours.
- The long row is `scripts/check-tests-lane.sh` with `sample_project-api` in scope: about 105 to 115 minutes, most of it
  running the crate's 1,400 test programs, not compiling them. Other crates take 25 to 45 minutes.
- STATE: from the switch `rr/WHOLECRATE-WHEN-READY` (`docs/TEST-SCOPE-B.md` in the build-train repo; `record` first, then
  `on` once the record has covered a full day of real commits): that long row is launched once per commit, when the
  commit is otherwise ready to sign, by the cover loop. Do not launch it by hand at a commit that is not ready; for
  early crate-wide evidence launch a row that names the test programs you care about (`cargo test --test <name>`). The
  only exception is a row the XO names in `rr/CHANGES.md`.
  - "Ready" is the signer's word, not a second rule: each signer round writes the commits that wait only for that run
    to `/var/tmp/lane-nine/wholecrate-ready.json`; `rr/wholecrate-due.py <PR> <head40>` answers from it (exit 0 due, 1 not
    due, 2 could not look) and asks the signer one fresh question before it ever says due. So a commit becomes due up
    to one signer round (about 10 minutes, at worst 45) after its last other row goes green. That wait is by design.
  - Why your commit has no whole-crate row yet: run `python3 /var/tmp/example-lane/rr/wholecrate-due.py <PR> <head40>`
    and read the `why=` text (it changes nothing without `--record`). The usual answers: another row is still running;
    a row is red; the arm has not run; the change is a draft, held or in conflict.
  - A whole-crate row that was stopped or lost is launched again once, by itself, when lane 6 voids it
    (`void-row.sh`); a second loss needs a row the XO names.
  - The fleet's view: `python3 train/bin/v3ctl.py wholecrate` (commits that became due, what happened to each after,
    failed looks, what the questions cost). The status page shows the switch and the list's age; the watchdog warns
    (WHOLECRATE-LIST-STALE) when the list is over an hour old.
- A red on a host whose 5-minute load was above 85 is re-run before it is believed.

## Which row starts next, and where

`rr/slotpick.sh` is asked by every launcher. Rows are ranked by class (0 merged-result check, 1 release, 2 release
members, 3 one-thing, 4 ready changes, 5 the rest), then by how long they have waited. What can refuse a start: a
pause file, the load hold (`rr/LOAD-HOLD`, 90), the pace (a start gap per host and a charge per recent start), the cap
on full test-suite rows per host (`rr/TL-CAP`, 5), and not being first in the ordered list.

- Who decides. `rr/SCHED-V3-ON` present: the v3 engine (`~/train-v3/sched/pick.py`, a pinned copy of
  `train/sched/pick.py` in the build-train repo) answers; absent: the bash picker answers. The first line of the status
  page says which. **To go back to the bash picker: `rm rr/SCHED-V3-ON`.** Nothing restarts. The engine also steps
  aside by itself on any fault (`rr/sched-v3-fallback.log` says why) and a guard does it when no row has started for 10
  minutes with room on a host or a host is above its 96 cores.
- STATE (7 Dec, 01:45 AEDT): the bash picker decides. The engine has been compared with it in shadow since 6 Dec
  23:25 AEDT. It is NOT switched on, and must not be with the picker file of 6 Dec 23:10 AEDT: that file's hand-over
  lines accept the engine's slot only from a call's arguments, and the launchers give none. Lane 6 installs the fixed
  lines after the release 37 cut; `bash train/sched/install-engine.sh --switch-on` refuses until then.
- If you write a new launcher: call the picker the way `rr/slotdefault.sh` or `lp.sh` does, and tell the build-train
  session, which keeps the list of call forms (`docs/CALLERS.md`) that the engine is tested against. A call form that
  is not on that list is not covered.
- `rr/SCHED-V3-SHADOW`: the bash picker decides, and a share of calls is also put to the engine, which writes nothing;
  the pair is logged and compared.
- STATE: `rr/SCHED-V3-PLACE`: the load-aware host choice (`mode observe` records what it would do; `mode on` sends a
  start to the host with the lower projected load and waits for a lighter host that is only inside its 15 s spacing).
  The engine sets the file aside itself when a host's 5-minute load passes 92.
- STATE: `rr/SCHED-V3-HEAD`: a waiter that is not asking, or a full test-suite row while every host is at the cap, no
  longer stops the waiters behind it (built, not live).
- Do not change `rr/slotpick.sh`, a pacing file or a flag file yourself. Each has an owner (lane 6 for the picker and
  launchers, lane 9 for the signer and the merged-result check, the build-train session for `SCHED-V3-*`), each live
  change needs the XO's minute, and each writes a line in `rr/CHANGES.md` with its undo.

## Where the train's code is

- `ExampleOrg/build-train` (checkout `/example/review/src/build-train`): `train/` is v3's own code, deployed from that
  checkout; `live/` is the history of the scripts that run under `/var/tmp`, copied in every 10 minutes with their
  hashes (`git log -- live/` shows every in-place edit); `docs/` holds the plan, the runbook, the scheduler and
  cut-over documents and the first white paper with its data.
- The loops run as user units named `train-<loop>` or `l6-<loop>`; `bash train/services/install.sh --check` prints,
  per loop, its unit, restarts, lock holder and any copy running outside the unit. A loop that stops on purpose (a
  tree difference, a move lost, a foreign commit on main) does not restart: a person reads why first.
