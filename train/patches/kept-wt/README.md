# Kept worktree (#85862): the first step, two slots

Merged in the product repo at 00:02:49Z on 7 Dec 2026 (0caf6dd8), off by default. Owner of the switch-on: the build-train
session; each step goes through the observer to the XO for its minute. Nothing here is installed.

## What the switch is (read from the merged diff, not from its description)

`BUILD_TRAIN_KEPT_WT=1` (only exactly "1") in the environment of the process that runs `scripts/build_train.py`. The
train's rows run that script from lane 6's clone (`rr/detached-rr.py` line 33, `/home/reviewer/src/sample_project6`), so
the clone must carry #85862 first; on 7 Dec 00:36Z it was on `PR/l6-bvm-tiers` at 859429211e, without it.

With the switch, a slot keeps ONE worktree per build target (`<own root>/remote-wt/kept-<hash of the target path>`).

## How a kept tree is brought to a new commit, and what survives

- If the tree exists, its built mark exists and NO fingerprint in the slot's target is newer than the mark:
  `git checkout -q --detach -f <sha>` then `git clean -q -ffdx`. The forced checkout rewrites every tracked file that
  differs from the new commit and discards local edits; the clean removes every untracked AND every ignored file,
  nested repositories included. The log line is `REMOTE-RUN KEPT reset <tree> (dirty or ignored before: N)`.
- Otherwise (no tree, no mark, or another writer built into the target since): the tree is removed and added fresh, as
  today. The log line is `REMOTE-RUN KEPT made <tree> (not reusable: <why>)`.
- A row runs under an exclusive lock on the tree; the lock is closed before the row's command starts, so a daemon the
  row leaves behind cannot hold it. At the end the row touches `<tree>.built`, beside the tree, where clean cannot reach.
- What survives a switch INSIDE the tree: tracked files whose content is the same at both commits, with their old
  modification times (that is the saving: cargo judges freshness by those times). Nothing untracked, nothing ignored.
  The product repo has no submodules and no content filters (checked on main at 0caf6dd8).
- What survives OUTSIDE the tree: the slot's build target (as today: targets are already per slot and kept between
  rows), the built mark and the lock file. The slot's databases, cargo's registry and caches are as today.
- The risk particular to a kept tree is therefore a FALSE GREEN from the build output: cargo reusing an artifact it
  should have rebuilt. The change's own rule guards the case of another writer. It cannot be shown from the diff that no
  other case exists, so the trial carries a one-off sample (the observer's): ten rows that went green on f or v are
  re-run once on an ordinary slot at the same commit; all must be green.

## The patch (lane 6 installs at the XO's minute)

One line added after line 2 of each file:

| file | before | after | lines added |
|---|---|---|---|
| `rr/slotf-q.sh` | 354fb737803c | 33eac7cca6cf | 1 |
| `rr/slotv-q.sh` | c0820a8c8ffc | 0c710a9d31f5 | 1 |

`slotf-q.sh.diff`, `slotv-q.sh.diff`: the differences; `slot?-q.sh.after`: the whole files as they would be. Undo: delete
the added line (the kept tree left on disk is ignored by a row without the switch). A row the mover relaunches on
another slot sources that slot's file, so the switch cannot travel.

## The measure (24 hours, from the store)

`python3 train/bin/v3ctl.py slots f,v 24`, the day before against the day after, and f and v against the other slots of
the same host on the same day, for rows with exactly the same step list: the pure compile row
(`check-integration-targets-compile` alone: 38 a day, median 984 s on 7 Dec), `check-bin-target-tests` alone (38 a day,
1,141 s), the four-step lane row (74 a day, 2,387 s), the full test-suite row for reference. Beside each: rows, reds per
100, and from the row logs `KEPT reset` (reused) against `KEPT made` (re-made).

## Off again (remove the two lines, the same hour)

- a row on f or v ends with the kept mode's own errors (exit 91, 94 or 95);
- a compile or link failure on f or v passes when re-run on another slot at the same commit;
- reds per 100 on the two slots run more than 5 above the host's other slots over at least 30 rows;
- any of the ten sampled greens is red on an ordinary slot.

## Order agreed (observer, 7 Dec 11:43 AEDT; ruling with the XO)

1. Lane 6's clone move from d94f6d42 to main 0caf6dd8 at the XO's minute (the observer read all 504 lines of the
   difference and gave its GO). It brings six commits; with the switch unset the one change for every row is #85742 (the
   launch's main shipped as the host's origin/main). It gets its own before and after.
2. At least a full day of rows on the moved clone with the switch off: the baseline for this trial.
3. The two slot lines at the XO's minute; 24 hours; the table by row kind; the ten-row sample.

## For the design list (observer, not today)

Rows run `scripts/build_train.py` from a lane's working tree (`rr/detached-rr.py` line 33), which is how the launch script
came to be 289 commits behind main. Rows should run a pinned copy: a named commit of the script, installed like the
scheduler engine (hash in a control file, a change line per swap), so that moving a lane's checkout never changes what
every row runs.

## Two steps, not one (found before the trial, 7 Dec 00:44Z; agreed by the observer 11:45 AEDT)

Today's baseline (the 24 hours to 00:44:28Z, saved at `~/train-v3/kept-wt/baseline-before-clone-move.json`): slots f and
v saw 4 rows of the pure compile kind, 6 of bin-target tests, 8 four-step lane rows and 12 full test-suite rows; 157
rows of every kind (median 435 s, 5.1 reds per 100), against 1,655 on the other slots (median 474 s, 3.0 per 100).
Two slots cannot support a by-kind figure in a day, and they already run 2.1 reds per 100 above the rest with no switch.

1. **Safety step: slots f and v, 24 hours.** Reported: the kept mode's own errors (exit 91, 94, 95); the ten-row sample
   (ten greens on f or v re-run once on ordinary slots at the same commit, all green); trees reused against re-made;
   reds per 100 read against the difference f and v already show (5.1 against 3.0), not against zero; and ONE pooled
   speed figure (every row on f and v), with the plain statement that by-kind figures there are too few to read.
2. **Measuring step, only on a clean safety table and its own minute: six slots on each host, two days**, against the
   other two thirds of the same host on the same days. That gives about 25 to 70 rows a day of each measured kind, so
   the by-kind table means something.
