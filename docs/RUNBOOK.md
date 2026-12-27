# Build train v3: runbook

What runs, where to look, and how to switch each part off. Written 6 Dec 2026; the unit list, the scheduler section
and the tests were brought up to date on 9 Dec 2026, and the reaper, merging and "what runs per PR" sections on
12 Dec 2026 (11:45Z). The plan is `docs/PLAN.md`; the service cut-over is `docs/CUTOVER.md`; how the train runs now
is `docs/STATE-2026-12-12.md`.

## The one page to read

`~/train-v3/STATUS.md` on the fleet box, rewritten every minute by the watchdog: open alerts, every loop (up or down,
unit or bare process, since when), both build hosts (load, rows running and waiting, disk), both merge queues, holds,
the last merges, GitHub quota. If its time is over 3 minutes old, the watchdog is down.

Alerts also append to `~/train-v3/ALERTS.jsonl` and to the event log as `watchdog.alert` / `watchdog.clear`.
The watchdog never acts.

## What v3 runs (systemd user units, linger on)

The list is the one in `train/bin/install-v3.sh` (`FILES` and `NAMES`): nine names, ten unit files. The last column
is what `bash train/bin/install-v3.sh --status` printed on 9 Dec 2026.

| Unit | What it does | Writes | Switch off | On 9 Dec 2026 |
|---|---|---|---|---|
| `train-evlog` | every minute: rows from each build host that has no `HOST-STOPPED-<host>` marker, changes from GitHub, merge logs, signer rounds, queues, holds, unions, loops, admission | `~/train-v3/state.db`, `~/train-v3/events/YYYY-MM-DD.jsonl` | `systemctl --user disable --now train-evlog` | installed, enabled, active |
| `train-watchdog` | every minute: the rules in `train/bin/watchdog.py`; alerts only | `STATUS.md`, `ALERTS.jsonl` | same, `train-watchdog` | installed, enabled, active |
| `train-reaper` | every minute: finds rows at a replaced head or of a merged/closed change; ends them only in mode `queued` or `all` | events `reaper.*` | `touch ~/train-v3/REAPER-OFF`, or `echo dry > ~/train-v3/REAPER-MODE` | installed, enabled, active |
| `train-sched-guard` | every minute while `rr/SCHED-V3-ON` exists: sets the v3 engine aside if it stops starting rows or a host passes its cores | `rr/sched-v3-fallback.log`, event `sched.guard.tripped` | `touch ~/train-v3/SCHED-GUARD-OFF` | installed, enabled, active; `~/train-v3/SCHED-GUARD-OFF` is in since 23:01:17Z 8 Dec, so it reports and does not trip (temporary) |
| `train-drift.timer` (starts `train-drift.service`) | every 10 minutes: copies the live scripts into `live/`, secret scan, commit, push | this repo | same, `train-drift.timer` | both files installed; the timer enabled, active |
| `train-handoff-copy.timer` (starts `train-handoff-copy.service`) | (of the lanes' job lists only `LANE-LISTS-25DEC.md` goes out, whenever it is newer here: the operator's yes, 26 Dec 2026 18:56 AEDT, A311) every 3 minutes: brings new `/var/tmp/xo-handoff` files from 192.0.2.43 and 192.0.2.138 to the same folder here, then sends new small files here (last 3 hours, up to 5 MB, no pictures, logs, packages or anything that looks like a key) to both; adds only (the XO, 25 Dec 2026), except a lane's own notes (A290, the XO, 26 Dec 2026): a text file (md, txt, sh, py, tsv) whose path begins with a lane of that machine comes again when it is newer there, and one of l1 to l9 goes out again when it is newer here; the old copy is kept where it lay, in `/var/tmp/xo-handoff-old-copies-<date>/`. What is newer there and does not come is listed in `/var/tmp/xo-handoff/COPY-DIFFERS.txt`, written new every pass (A299; read the "1 file" lines). Log `~/train-v3/handoff-copy.log`, one line per file | this repo, `train/bin/handoff_copy.py` | `touch ~/train-v3/HANDOFF-COPY-OFF`, or `systemctl --user disable --now train-handoff-copy.timer` | both files installed; the timer enabled, active |
| `train-optional-run.timer` (starts `train-optional-run.service`) | every 3 minutes: looks for free places and runs all tests of sampleci-mcp and sampleci-agent on main in them (A300); stops its own row, and no other, with `rr/ec2-stop-started.sh`. Log `~/train-v3/optional-run/runs.log` | this repo, `train/bin/optional_run.py` | `rm ~/train-v3/OPTIONAL-RUN-ON`: nothing new starts and a running row is left to end |
| `train-optional-looks.timer` (starts `train-optional-looks.service`) | every 3 minutes: the word tests of open changes of the chat's English texts, one row at main's tip in free places, and new package files missing in the list (A334); stops its own row, and no other. Results `~/train-v3/optional-looks/results.log` | this repo, `train/bin/optional_looks.py` | remove `~/train-v3/OPTIONAL-LOOKS-ON` |
| `xo-model-guard.timer` (starts `xo-model-guard.service`) | every minute: when the session record of the XO holds a new `model_refusal_fallback` entry and its pane shows the lower model, ends the turn after 3 minutes, sends `/clear`, `/model <the first model>` and the restart text, each proven before the next; at most one in 30 minutes and four a day; waits while a person is at the pane; tells the Captain on the -ask channel when it restarted the XO, stopped, braked, or could not act for 15 minutes; the restart text also has the XO set every lane by the full model name (the Captain, 26 Dec 2026). By hand: `train/bin/xo_model_guard.py --dry-run` | `~/train-v3/xo-model-guard.log` | `touch ~/train-v3/XO-MODEL-GUARD-OFF` | **OFF since 27 Dec 2026 19:47:51 AEDT**: the operator's new procedure (27 Dec, 19:40 AEDT) is a check every 15 minutes, first set the model back, a compact and then a clear only when it drops again; the observer's session runs it (`bin/observer-xo-model-check.py` in the observer repo since 19:59, `/observer modelcheck`; its log `reports/orchestrator/observer-model-check/modelcheck.log` gets a line at every run, and the watchdog says when that log is old: `MODEL-CHECK-LATE` after 20 minutes, `MODEL-CHECK-STOPPED` after 45). This guard would clear at the first drop |
| `train-fill-check.timer` (starts `train-fill-check.service`) | every 10 minutes: one line on idle lanes, busy slots, the age of the lists file and the lanes the next-job timer gave up on; tells the Captain on the -ask channel when over 4 lanes stood idle for two hours, at most once in six hours (the Captain, 26 Dec 2026). The work it asks for: `.claude/commands/fill.md` | `~/train-v3/fill.tsv`; `fill_check.py --day` | `systemctl --user disable --now train-fill-check.timer` | installed, enabled, active |
| `train-held-line.timer` (starts `train-held-line.service`) | every 10 minutes: a hold whose conditions are met, a closing keyword, a red in a file main has changed since, a change that is already on main, a script without its line, a play that was passed: one page `opt-TO-L6-XO-ten-minute-line-*.md` in `/var/tmp/xo-handoff`, each case once per head after it stood ten minutes. A hold that names the operator is never said. It asks; it touches no hold, label, row or file of the train | its memory `~/.local/state/train-held-line/said.json`; `journalctl --user -u train-held-line` | `systemctl --user disable --now train-held-line.timer` | installed, enabled, active |
| `train-charge-watch` | under `train/sched/charges/charge-watch-run.sh`: takes `rr/PICK-CHARGE-BY-KIND` out on its bar; waits armed while the file is absent | one CHANGES line on a pull; `~/train-v3/charge-tripwire.beat`, `charge-runs.jsonl` | same, `train-charge-watch` | installed, enabled, active |
| `train-floor-watch` | under `train/sched/watch-run.sh`: puts `rr/SCHED-V3-FLOOR` back to observe on its pulls; waits armed while the rule is not on | one CHANGES line on a pull | same, `train-floor-watch` | installed, enabled, active |
| `train-caphead-watch` | under `train/sched/watch-run.sh`: puts `rr/SCHED-V3-CAPHEAD` back to observe on its pulls | one CHANGES line on a pull | same, `train-caphead-watch` | in the repo, NOT installed (the rule file does not exist) |
| `train-next-watch` | under `train/sched/watch-run.sh`: steps `rr/SCHED-V3-NEXT` down to two rows, then back to observe | one CHANGES line on a step or a pull | same, `train-next-watch` | in the repo, NOT installed (the rule file does not exist) |

On 12 Dec 2026 at 11:45Z: `train-evlog`, `train-watchdog`, `train-reaper`, `train-sched-guard` and
`train-floor-watch` are active; `train-charge-watch` is inactive (its file `rr/PICK-CHARGE-BY-KIND` is retired);
`~/train-v3/SCHED-GUARD-OFF` is absent.

On each build host: `~/train-v3/rowscan.py` and its state file, run by the event log over ssh once a minute. It only
reads `~/review_lane/detached/*.log`. Remove with `rm -r ~/train-v3` on the host.

Install or update v3's units from the repo: `bash train/bin/install-v3.sh` (copies), `--enable <name>`, `--status`.
After changing v3 code: commit, push, `systemctl --user restart <unit>`.

## Views (read-only)

```
python3 train/bin/v3ctl.py reaper-list 6     # rows the reaper would end or has ended, with the evidence
python3 train/bin/v3ctl.py gate 2            # would one build host have carried the last 2 hours?
python3 train/bin/v3ctl.py admission 2       # picks against HOLD answers, launchers waiting before dispatch
python3 train/bin/v3ctl.py shadow 6          # the shadow comparison and the switch-on condition; shadowdiff [--record]: each
                                             # differing pick read against the kept ledger copies (~/train-v3/ledger-arch)
python3 train/bin/v3ctl.py place 1 80 85     # the load-aware host rule in observe mode: what it would have started, by target
python3 train/bin/v3ctl.py head 1            # the asking-head rule in observe mode: launches it would have let through, by reason
python3 train/bin/census.py 24               # where row time goes, by the row's first step; CPU time by kind of row
python3 train/bin/callers.py                 # every live call of the slot picker, by call form (docs/CALLERS.md)
python3 train/bin/report.py --since 24       # the white paper's tables from the store (merges, lead times, unions,
                                             # signer rounds, rows and slot-hours, what was tested, cost per merge)
cd /tmp && python3 /example/review/src/build-train/train/bin/measure/train-scorecard.py 1
                                             # the hourly scorecard: merges per hour, build-hours per merge, each merged
                                             # change's journey, rows, ready changes, switches (docs/MEASURE-TOOLS.md)
```

## The reaper

Mode file `~/train-v3/REAPER-MODE`: `dry` (default when absent), `queued`, `all`. No restart is needed.
**Live stage: `all`, since 6 Dec 01:38Z** (`cat ~/train-v3/REAPER-MODE`; the CHANGES line "REAPER LIVE mode all").
A row is ended only when its change merged or closed, or its commit was that change's head and no longer is; never a
union, proof, cut, sync, solo or sim row, a `pp-protect.txt` row, a `~/train-v3/REAPER-NEVER` row, a head pinned in a
merge queue, or another open change's head. A fresh `gh pr view` before each act; at most six acts a round; any
stale read means no action.

- **A row at a replaced head of an open change is ended at once** (since 09:04:16Z on 12 Dec 2026, `reaper.py`
  revision-6b771af7c): no grace after the head move, and no exemption for a row near its end, because the signer reads only
  current-head rows.
- A row of a merged or closed change is ended after three minutes' grace.
- It uses `rr/ec2-cancel-queued.sh` (queued) and `rr/ec2-stop-started.sh` (started: TERM, 180 s grace, log stamped
  `NOT-RUN stopped-superseded`, which graders read as void, never red). When those find no process of the expected
  shape it uses `rr/reap-pgid.sh`, which ends the row's own process group and stamps the log the same way.
- If a change is force-pushed back to an old head, rows the reaper stopped at that head must be re-run (lane 9).

## The scheduler (which row starts, where, when)

Design and switch-on conditions: `docs/SCHEDULER.md`. The first lines of `STATUS.md` say which engine decides.

- **The bash picker decides row starts on 12 Dec 2026.** `rr/SCHED-V3-ON` is absent: the guard set the engine aside
  at 10:48:33Z on 9 Dec 2026 (`rr/SCHED-V3-ON.tripped-20261209T104833Z-guard`). The first line of `STATUS.md` says
  so. In force (read the file; 240 since 24 Dec 2026, on 96 processors): `rr/LOAD-HOLD`, `rr/PICK-GAP` `gap 20` `above 80`, a flat charge of 10. `rr/TL-CAP`,
  `rr/PICKER-ORDERED`, `rr/PICK-LOAD-WEIGHT`, `rr/SLOT-EXCLUSIVE` and `rr/SLOTPICK-AVOID-DB` were retired at
  08:17:24Z on 12 Dec 2026 (`rr/retired/guards-20261212T081724Z`).
- **The v3 engine decided row starts from 06:32:13Z on 7 Dec 2026 to 10:48:33Z on 9 Dec 2026** (`docs/SCHEDULER.md`, "The switch-on"). Every
  launcher still calls `rr/slotpick.sh` (bash, lane 6's file); while `rr/SCHED-V3-ON` exists its hand-over lines pass
  each call to the engine. The pinned engine on 9 Dec 2026 is revision-3df6e8065, swapped in at 06:20:30Z on 8 Dec
  (`install-engine.sh --swap-equal`: the way to replace an engine while it decides; `docs/HOST-READ.md`).
  (Until 7 Dec this line read "Today's picker is `rr/slotpick.sh`".) The v3 engine is `train/sched/pick.py`; the copy the picker
  runs is the pinned one, `~/train-v3/sched/pick.py` (`bash train/sched/install-engine.sh --check` shows its
  sha256, commit and whether the flags are on; `--install '<reason>'` installs the committed version, keeps the one it
  replaces as `pick.py.prev`, writes a CHANGES line and refuses while the engine is deciding; `--rollback '<reason>'`
  puts the previous one back).
- `rr/SCHED-V3-SHADOW` present, and `rr/SCHED-V3-ON` absent (while the engine decides the shadow file is not read):
  the bash picker decides; one call in N (the file's first line; 2 since 6 Dec 12:55Z,
  set with `bash train/sched/shadow.sh share <N> '<why>'`) is also decided by the engine without writing anything, and
  the pair is logged. After an engine swap the view prints the calls compared on the new file separately. `python3 train/bin/v3ctl.py shadow 3` prints the comparison and whether the
  switch-on condition is met. Remove the file to stop the shadow. The file's first line is the sample share N
  (one call in N; 1 = every call); `python3 train/bin/v3ctl.py shadowcost 10` prints what the shadow costs the fleet box.
- **Closed on 7 Dec 2026:** the fixed hand-over lines (`train/sched/handover.diff`) went live with lane 6's picker
  revision-770b23885 at 04:25:19Z on 7 Dec and the engine was switched on at 06:32:13Z (`docs/SCHEDULER.md`, "The one
  install" and "The switch-on"). The warning as it stood on 6 Dec, kept for the record: NOT TO BE SWITCHED ON with the
  picker file revision-171324feb (live since 6 Dec 12:10Z): its hand-over lines accept the
  engine's slot only from a call's arguments, and the launchers give none; the engine would be set aside at the first
  pick. Still in force before any
  switch-on: `python3 train/bin/callers.py` and `bash train/sched/tests/callers-test.sh <the live picker file>` must
  show every form accepted.
- `rr/SCHED-V3-ON` present (it holds the engine's sha256; created only by `bash train/sched/install-engine.sh --switch-on '<reason>'`): the engine decides. **To go back to the bash picker: `rm rr/SCHED-V3-ON`.** Nothing is
  restarted; the next call is answered by bash.
- The engine switches itself off (`SCHED-V3-ON.tripped-<UTC>`, reason in `rr/sched-v3-fallback.log`) on any fault, on a
  host passing a pacing file's bar, and through `train-sched-guard` when no row has started for 10 minutes with room on
  a host or a host is above its 96 cores. After a trip the train is on the bash picker; read the reason before putting
  the flag back (`mv rr/SCHED-V3-ON.tripped-... rr/SCHED-V3-ON`).
- Alerts: `SCHED-V3-STALL` (page), `SCHED-GUARD-DOWN` (page), `SCHED-V3-TRIPPED` (warn, one day), `SCHED-V3-SHADOW-DIFF`
  (info). Guard off switch: `touch ~/train-v3/SCHED-GUARD-OFF`.
- Each decision the engine makes is one JSON line in `~/train-v3/sched-decisions.jsonl`.

## The build hosts

- `train/host/rowscan.py`: the read-only row scanner the event log runs each minute.
- `train/bin/disk_janitor.py` (`docs/DISK-JANITOR.md`): the disk janitor, built 12 Dec 2026 and not installed. Dry list: `python3 train/bin/disk_janitor.py --dry --host worker_b --verbose`; off: `touch ~/train-v3/DISK-JANITOR-OFF`; tests: `python3 train/tests/test_disk_janitor.py` and `python3 train/tests/disk-janitor-mutants.py`.
- `train/host/armleft.sh list|end`: leftover processes of finished check arms, ended by process group, never in a
  worktree with a running arm (13 ended on 6 Dec; the cause was fixed by lane 6's runner revision-95cc1d5d8).
- `train/host/sshd-maxstartups.sh apply|status|undo`: the ssh server's connection limit (raised to 200:30:400 on both
  hosts on 6 Dec; `status` prints connections dropped in the last hour).

## Since 12 Dec 2026: one host, CI off, automatic merges, slow checks at the cut

Current state and the reasons are in `docs/STATE-2026-12-12.md`. The operating facts, with each switch:

- **One host.** `worker_a` is stopped (`/var/tmp/lane-nine/HOST-STOPPED-worker_a`) and `worker_b` is the only host. Do
  not start `worker_a`; terminating it is the operator's call.
- **Merges are automatic. Never merge by hand.**
  - main: the unit `train-merge-main` runs `rr/automerge-loop2.sh`. Stop: `systemctl --user stop train-merge-main`,
    or `rr/HOLD-MAIN`.
  - integration: the signer timer starts `/var/tmp/lane-nine/amrun.sh` when `rr/automerge-queue-int.txt` has a line; it
    exits when the queue is empty. Stop: `rr/HOLD-INTEGRATION`. An exit 2 leaves `/var/tmp/lane-nine/AMRUN-STOPPED`,
    which lane 9 or the XO removes.
- **GitHub CI is off** (`rr/CI-OFF`). The main loop posts the three required checks with
  `python3 train/bin/ci-status-post.py <PR> --post`, which refuses without SIGN 0 or a green train step at that exact
  sha. Every post is logged in `~/train-v3/ci-status-posts.jsonl`. Remove `rr/CI-OFF` to bring the CI grade back.
- **No union check before a merge.** Bring it back with `touch rr/UNION-SKIP-OFF` (main) or
  `touch rr/UNION-SKIP-INT-OFF` (integration), and restart the chain from `rr/retired/`.
- **One test row and one gate row per ready head.** `rr/auto-one.sh` places `l6one<PR>` (a sweep every 300 s, at most
  4 placements; off: `touch rr/AUTO-ONE-OFF`). Autocover places `cover<PR>one` (`rr/COVER-ONE-ROW`; remove the file
  for one row per gate). A draft gets one quick row (off: `touch rr/DRAFT-ONE-OFF`).
- **Checks moved off the per-PR rows**: clippy (`rr/CLIPPY-AT-CUT`), the gates in `G34_DB` and `G34_ND`
  (`rr/GATES34-SCHEDULED`), the feature variants and the API-only build (`rr/GATESC-SCHEDULED`), `check-anchors` and
  `regenerate.sh --check`. Every row strips the steps `rr/moved-to-cut.txt` names (off: put `rr/STRIP-AT-CUT-OFF`
  back). Remove a switch file to bring its checks back per PR.
- **Where the moved checks run**: `l6-sched-wholesuite.timer` at 00:00 and 12:00 UTC, at main's and integration's
  tips, graded every 10 minutes by `l6-sched-grade.timer`; and the pre-cut set (`rr/lintcut/precut-tags.sh`), graded
  by `rr/lintcut/precut-grade.sh`, which refuses the cut on any red, missing or not-run row.
- **A PR that needs a moved check** (it edits the check's own files, or the signer keeps it per PR) still runs it. If
  the strip removed it, lane 6 adds the row's tag to `rr/headgate-allow.txt` and removes the line when the row ends.
- **Before a cut**: run `fix-anchors.py --since=<rr/anchors-baseline.txt> --apply`, open it as its own docs PR, let
  the train merge it, then choose the cut sha, then start the pre-cut rows.
- **The kept-worktree trial** is on for slot `n` (`BUILD_TRAIN_KEPT_WT=1` in `rr/slotn-q.sh`). Off:
  `touch rr/KEPT-WT-OFF`.

## The loops (the train itself)

Each loop is moved to its unit `train-<loop>` by `train/bin/cutover.sh <loop>` (or `cutover-at.sh <HH:MM> <loop>`):
see `docs/CUTOVER.md` for the order, the gaps and the rollback. `train/services/install.sh --check` prints, per loop,
whether its unit is enabled and active, its restarts, the lock holder and any copy outside the unit.

A loop that stops on purpose (exit 2 tree difference, 6 move lost, 7 foreign commit on main) does not restart. The
watchdog raises LOOP-STOPPED-ON-PURPOSE; a person reads why before starting it again.

### After a fleet-box reboot

Enabled `train-*` units and timers come back by themselves. Since 17 Dec 2026 that includes autocover, rampg-avoid-sync and the PR
head cache (`train-headcache`, which starts after `l6-lane_six-restore` has refilled `/tmp/lane_six`). **Proven by the crash of 24 Dec 2026**
(boot 01:02:11Z): the main merge loop, signer, autocover, rampg-avoid-sync, headcache and guest-intake were all up from 01:04Z.
Units started with `systemd-run` (most `l6-*` and `l8-*` watchers) are transient and stay gone.

Why: on 17 Dec the Proxmox host powered the box off at 08:11:23Z and it booted at 09:59Z. Those three loops were transient then, so
nothing launched until they were restarted by hand at 10:07Z.

0. **After a crash (not a clean reboot), look for zero-byte git files first.** On 24 Dec 2026 the crash left 2 empty refs
   (`refs/l6/base-18855`, `refs/l6/pr88855`) and 17 empty loose objects in `/example/review/src/sample_project6`. Every fetch in that clone
   then failed (`fatal: bad object refs/l6/...`), so the main loop refused every change with `sim: FETCH-FAIL` and the tip check of
   main could not look. No merge between 00:56:34Z and 01:15:49Z, with 14 signed changes queued, and no alert named it: every loop read UP.
   Look: `find <clone>/.git/refs <clone>/.git/objects -type f -size 0`, in each clone a loop fetches in. Repair (the clone's owner or
   the XO): move those files aside to `/var/tmp/git-crash-<date>/`, never delete them, then `git fetch --dry-run origin main` must exit 0.
   **The load brake `l6-load-brake` is a transient unit and does not come back**: while `rr/LOAD-HOLD` is over 56, have lane 6 start it again.
   **Timers**: `systemctl --user list-timers --all` must show a next run for every `train-` and `l6-` timer; a dash means nothing starts it.
   On 24 Dec the draft filler stood still from the reboot (01:04Z) to 09:03Z: an empty `OnUnitInactiveSec=` in a drop-in clears every
   trigger, `OnBootSec` too, so set that again in the same drop-in.
1. Read `~/train-v3/STATUS.md` for LOOP-DOWN and STALE alerts, and run `bash train/services/install.sh --check`: autocover,
   rampg-avoid-sync, headcache, merge-main, guest-intake and signer must read `enabled active` with no copy outside the unit.
2. List what else ran before the reboot: `journalctl --user -b -1 | grep 'Stopped ' | grep -E 'l6-|l8-|l9-|train-'`, against
   `systemctl --user list-units --state=running`.
3. A transient unit is restarted with its exact command from the last boot's journal (`journalctl --user -b -1 -u <unit> | grep Started`)
   and the same unit name, so a second copy cannot start. Not a one-off watcher or a pending live change without its owner's word.
   On 17 Dec those were `l6-pg2-raise-i2` (withdrawn by the observer), `l6-lh-watch2` (the LOAD-HOLD 64 brake, not needed at 56) and
   L8's `l8-*` units.
4. Wait until each alert shows CLEAR, then run the scorecard.

**If a unit has to be rolled back:** `bash train/bin/cutover.sh --rollback <loop>`, then
`systemd-run --user --unit=<unit> /usr/bin/bash -c '<command>'` with the old command:

- `l6-headcache`: `HEADCACHE_OUT=/var/tmp/example-lane/rr/pr-heads.tsv bash /tmp/lane_six/headcache-writer.sh >> /tmp/lane_six/headcache-writer.log 2>&1`
- `l6-autocover`: `cd /var/tmp/example-lane/rr && bash autocover-loop.sh >> /var/tmp/example-lane/rr/autocover-loop.log 2>&1`
- `l6-rampg-avoid-sync`: `cd /var/tmp/example-lane/rr && RAMPG_SYNC_HOSTS=worker_b bash rampg-avoid-sync.sh >> /var/tmp/example-lane/rr/rampg-avoid-sync.log 2>&1`

**Before stopping or restarting `train-autocover`** read `systemd-cgls --user-unit train-autocover`. Go on only when it holds
`one-copy.sh`, `flock`, `autocover-loop.sh` and one `sleep`. autocover starts work with `setsid` (the cover finish, the auto-one sweep);
that work stays in the unit, and a stop kills it (`KillMode=mixed`), which can lose a row a change is waiting for.

### Before `install.sh`

Run `bash train/services/install.sh --check` as its own command and read all of it. Install only if the units marked DIFFERS or
not-installed are exactly the ones you mean to change. If another differs, bring the repo copy up to the live file first (the observer,
17 Dec 2026). That day an install put back an old `train-signer.service` for 13 seconds, because a live edit had never reached the repo.

## Version control

`live/` is the history of the scripts as they run: every in-place edit is committed within 10 minutes with the files
and their sha256 in the message (`git log -- live/`). `live/SKIPPED.txt` lists what was not copied and why. Nothing in
`live/` is edited here yet. v3's own code is under `train/`, deployed from this checkout
(`/example/review/src/build-train`).

The scripts kept on the hosts (`worker_b`, `node_a`, `node_b`) are mirrored to `/var/tmp/bt-host-mirror/` once an hour by
`train/bin/host-mirror.sh` (read-only on each host; the folders are in `train/bin/host-mirror.conf`) and recorded in
`live/host-<host>/`. To check that every script the train runs is recorded: `python3 train/bin/measure/script_coverage.py
--hosts` (exit 1 on any MISSING or DIFFERS). A new place a lane keeps a train script goes into `snapshot.py` `SOURCES` or
`host-mirror.conf` in the same change (14 Dec 2026).

## Stopping a build host

(`worker_a` was stopped this way at 02:26:56Z on 12 Dec 2026, on the operator's order.)

Only when `v3ctl.py gate` says MET and the XO has been told the minute. Then, with the fleet's own tool:
`bash /var/tmp/lane-fleet/interim-stop.sh <worker_a|worker_b> --dry-run`, twice, minutes apart, both showing no live
row; then without `--dry-run`. It marks the host avoided, waits for its rows, and stops the instance. Never terminate.
Since 12 Dec 2026 `worker_b` is the only host and `worker_a` is stopped for good on the operator's order: a CAPACITY
alert goes to the XO and the operator, and no agent starts a host.

## Running a train program by hand: its dry mode still writes

A dry flag on a train program is about what it DOES to the train (end a row, rename a file, restart a unit). It is not
a promise that it writes nothing. Twice a hand run "to look" changed what the page reads:

- 7 Dec 2026: a `watchdog.py --dry` pass rewrote `~/train-v3/label-times.json`.
- 8 Dec 2026: a branch's `reaper.py --once --dry-run` wrote its heartbeat, the mode "dry", its last-round line and a
  new key into `~/train-v3/state.db`. No row was touched and the live service wrote its own status back 25 s later,
  but for that time the store said the reaper was in dry mode.

The rule: a trial of an uninstalled branch runs against a COPY of the state, never the live one.

```
cp -a ~/train-v3/state.db /tmp/<scratch>/state.db        # and any other file the program reads from the state folder
TRAIN_V3_STATE=/tmp/<scratch> python3 <branch>/train/bin/<program>.py --once --dry-run
```

Before running any train program by hand, with or without a dry flag, read what it writes: `grep -n "kv_set\|emit(\|open(.*'w'\|os.rename\|os.replace" <program>`. Read-only views are listed under "Views" above; everything
under `train/bin/measure/` only reads. The picker's rule tools (`head.sh`, `place.sh`, `floor.sh`, `next.sh`) write a
live rule file and a CHANGES line on every form except `status`; their tests point `*_RR` at a temporary folder.

## Re-running a step under an existing name

The signer takes the newest run of a step NAME and does not compare commands. On 15 Dec 2026 lane 6 re-ran
T:sampleci-ner-sidecar-named at change-revision-a442b85ed by hand with a bare `cargo test`: no gliner-onnx feature, 0 gliner tests. It ended
rc 0 and the change merged two minutes later, with the red it replaced never really re-tested.

The rule (the observer, 16 Dec 2026, 10:33 AEDT): a re-run under an existing step name uses the generator's own line
(`rr/named-cover.py <PR> <head> <base sha>`, or the step as it stands in the red row's script), compared with `diff`
before launch. If the command has to differ, the step gets a different name. Grade the result by test name, not rc.

## Tests

```
python3 train/tests/test_onehost_demand.py  # 12 cases: the one-host test's demand line (could one machine carry the work?)
python3 train/sched/tests/test_floor.py     # 21 cases: the class floor (rr/SCHED-V3-FLOOR); floor-mutants.py 34 faults; floor-e2e.sh 12 cases
bash train/sched/tests/floor-watch-test.sh  # 8 cases: the floor watch's three pulls, against a temporary folder
bash train/sched/charges/test-charge-tripwire-v4.sh   # 25 cases: the charge watch's bar on runs of readings
bash train/sched/charges/test-charge-watch-run.sh     # 5 cases: the charge watch's restarting wrapper
bash train/tests/test-load-sampler.sh                 # 8 cases: the load sampler as a service (fake host helper)
python3 train/tests/test_reaper.py        # 64 rule cases
python3 train/tests/test_watchdog.py      # 65 cases
python3 train/tests/test_hungrow.py       # 6 cases (a row's CPU time from the host; the hung-row rule)
python3 train/tests/test_envdeny.py       # 14 cases (gate-weakening variables in a build host's environment)
python3 train/tests/test_collectors.py    # 14 cases
python3 train/tests/test_sched_guard.py   # 62 cases (who decides, stall, overload, the guard's trip, the watchdog's rules)
python3 train/tests/test_wholecrate_due.py  # 12 cases (is a commit due its one whole-crate run; never due on a failed look)
python3 train/sched/tests/test_place.py   # 38 cases: the load-aware host choice (rr/SCHED-V3-PLACE), observe says what on does
bash train/sched/tests/place-e2e.sh       # 8 cases through the picker's hand-over lines with the rule file
# the asking-head rule (rr/SCHED-V3-HEAD, docs/HEAD-RULE.md)
python3 train/sched/tests/test_head.py    # 20 cases
python3 train/sched/tests/head-mutants.py # 22 planted faults, each must be caught
bash train/sched/tests/head-e2e.sh        # 10 cases through the real interface
# the confined head (rr/SCHED-V3-CAPHEAD, docs/CAPHEAD-RULE.md)
python3 train/sched/tests/test_caphead.py     # 21 cases
python3 train/sched/tests/caphead-mutants.py  # 22 one-line mutants, each must be caught
bash train/sched/tests/caphead-e2e.sh         # 9 cases on the stub fixture (engine, hand-over lines, shadow)
bash train/sched/tests/caphead-watch-test.sh  # the confined-head watch's pulls and non-pulls
# the rows next to start (rr/SCHED-V3-NEXT, docs/NEXT-RULE.md)
python3 train/sched/tests/test_next.py        # 18 cases
python3 train/sched/tests/next-mutants.py     # 24 one-line mutants, each must be caught
bash train/sched/tests/next-e2e.sh            # 14 cases on the stub fixture
bash train/sched/tests/next-watch-test.sh     # 13 cases: the next-rows watch's step down
# the host read and its lean form (rr/SCHED-V3-READ, docs/HOST-READ.md)
python3 train/sched/tests/test_read.py        # 11 tests
python3 train/sched/tests/read-mutants.py     # 20 one-place faults, each must be caught
# replacing the engine while it decides (install-engine.sh --swap-equal; docs/HOST-READ.md, docs/FLOOR-RULE.md)
python3 train/sched/tests/swap-equal-test.py  # 18 cases: when it swaps and when it refuses, in a throwaway folder
python3 train/sched/tests/swap-race-test.py [runs] [--no-window]   # callers keep asking through the real hand-over lines during a swap
# the rule tools and the watch wrapper
python3 train/sched/tests/rule-switch-test.py # place.sh and head.sh in a throwaway folder: what each writes, when each refuses
bash train/sched/tests/watch-run-test.sh      # the rule-watch wrapper with fake watches
python3 train/sched/tests/switch-on-test.py   # 10 cases: when install-engine.sh --switch-on creates the flag and when it refuses
bash train/sched/tests/shadow-trim.sh      # the shadow against the picker's ledger cut (case A red until the picker hands over the cut lines; case C: the engine deciding)
python3 train/sched/tests/place-mutants.py  # 25 planted faults in the placement rule, each must be caught
python3 train/sched/tests/test_decide.py  # the engine's decision function
bash train/sched/tests/handover-test.sh   # 49 cases: the hand-over lines (handover.diff: the FIXED lines, not yet live), fail-safe, overload rule, shadow, a caller that gives up, callers with no slot letters
bash train/sched/tests/callers-test.sh    # 17 forms: every way the live scripts call the picker (docs/CALLERS.md), the engine deciding through the hand-over lines; give slotpick.sh.handover-on-revision-5e8767c58 to see today's live file (12 set aside)
python3 train/bin/callers.py              # the census of the picker's callers; re-run before any switch-on (launchers are generated daily)
python3 train/sched/tests/diff-test.py --n 200 --seed <n> --bash <picker file>   # bash picker against the engine on random scenarios (about 1.2 s each; one run at a time on the fleet box)
#   --via-handover <picker with hand-over lines>: the engine reached through the real hand-over lines, as it would be live
#   --placer: every call in the placers' form (the ordered flag pointed at a missing file); --place/--head '<text>': a rule file on the engine side
MUT_PAR=1 bash train/sched/tests/mutation-check.sh   # 30 deliberate faults in the engine; each must be caught by the differential
# lane 6's picker suites, against any picker file (a wrong argument form hangs or fails every arm):
#   bash rr/test-slotpick.sh <DIR holding slotpick.sh and slotdefault.sh>
#   bash rr/test-slotpick-ordered.sh <FILE>; bash rr/test-slotpick-ordered2.sh <FILE>
#   bash /var/tmp/lane_six/stage-union0/test-slotpick-union0.sh <FILE>
bash train/patches/main-batch-trial/test-main-batch-paths.sh <script dir>   # the batching trial's arms (fails until lane 9's fixes land)
bash train/patches/headcheck/test-headcheck.sh
bash train/services/test-services.sh      # lane 6's unit and one-copy tests (taken over with the units)
```
