# build-train

The build train is the merge queue and pre-merge test system for the product repo (GitHub `ExampleOrg/sample_project`,
product name ExampleOrg). This repo holds its code, its history and its documents.

Written 9 Dec 2026. Every statement here was read from a file in this repo, or from the running units on the fleet
box that day. The state of the pacing files on 9 Dec is from `rr/CHANGES.md` and from the coordinating session's read
of the live files. Where something could not be checked it says "not verified".

**Read `docs/STATE-2026-12-12.md` first.** Since 12 Dec 2026 the train runs on one host (`worker_b`), GitHub CI is
off and the train posts main's required checks, both merge loops merge automatically with no union check, each ready
change head gets one test row and one gate row, and clippy, the slow gates, the feature variants and the citation
checks run twice a day and before a release cut, not per change. Where this file disagrees with that one, that one
is current.

## Contents

1. What this repo is, and is not
2. The train in one page
3. The hosts and the fleet box
4. Repo map
5. What runs as a service
6. The files that switch behaviour
7. The status page and the alerts
8. Reading the state store and the decision log
9. Changing something safely
10. Running the tests
11. Documents index
12. Built, not installed, and known gaps
13. Where to start for common tasks
14. Glossary

## 1. What this repo is, and is not

It is:

- **The v3 code** (`train/`): the event log and state store, the watchdog and status page, the reaper, the scheduler
  engine and its rules, the rule watches, the measure tools, the unit files and the tests. The services on the fleet
  box run this code from the installed checkout, `/example/review/src/build-train`, branch `main`.
- **The history of the live scripts** (`live/`): lanes 6 and 9 keep their train scripts in folders under `/var/tmp`
  and `/tmp` and edit them in place. A recorder copies those folders here every 10 minutes and commits.
  `git log -- live/` shows every in-place edit.
- **The documents** (`docs/`): the plan, the runbook, the scheduler design and each rule's design and evidence.

It is not:

- **The source of the live lane scripts.** Nothing in `live/` is edited here. The live folders are the source and
  `live/` is their history (`docs/RUNBOOK.md`, "Version control").
- **The product.** The gates a row runs (`scripts/check-tests-lane.sh` and the rest) live in the product repo.
- **A complete copy of the live state.** The recorder skips secrets, binaries, logs and files over 1 MB
  (`live/SKIPPED.txt`). It copies only the top level of `rr/`, and only names on its list (`train/bin/snapshot.py`,
  `EXT_OK` and `CONTROL_NAMES`). So the switch files of 12 Dec 2026, `rr/moved-to-cut.txt`, the folder `rr/lintcut/`
  and lane 6's change log `rr/CHANGES` are not copied. Section 12, "Known gaps", lists them.

The installed checkout is never edited by hand. Work happens in a side worktree and reaches `main` as section 9
describes.

## 2. The train in one page

A lane pushes a commit to an open change (a pull request). The train tests that commit as **slot rows** on the build
host (one since 12 Dec 2026: `worker_b`), a **signer** judges the results once a round, and **merge loops** merge what
the signer signed. Since 12 Dec 2026 the slow checks run twice a day at both branch tips and before a release cut,
not per change, and a cut is refused while one of them is red or missing (`docs/STATE-2026-12-12.md`, section 6).

```
  a lane pushes a commit to a change on GitHub (ExampleOrg/sample_project)
        |
        v
  CHECK ARM (lane 6: live/arm_worker, /tmp/lane_six/arm-*.sh)
        runs the cheap gates at that commit. One arm at a time per host, behind an arm lock.
        |
        v
  LAUNCHERS
        auto-one (lane 6: rr/auto-one.sh, a sweep every 300 s): one test row, l6one<PR>, per ready head
        autocover loop (lane 6: rr/autocover-loop.sh): one gate row per head, cover<PR>one
        lane launchers (lane 6: /tmp/lane_six/postcut-rows-*.sh and others): rows a lane or the XO asks for
        every row passes the head guard and the strip-at-cut filter (rr/headgate.sh, rr/moved-to-cut.txt)
        |
        |   every launcher asks: "may this row start now, and on which slot?"
        v
  PICKER  rr/slotpick.sh (lane 6's file)
        while rr/SCHED-V3-ON exists its hand-over lines pass the question to
        the v3 ENGINE  ~/train-v3/sched/pick.py  (a pinned copy of train/sched/pick.py)
        answer: a slot, or HOLD (ask again later)
        |
        v
  SLOT ROW on worker_b (32 slots; worker_a stopped since 12 Dec 2026)
        log on the host: ~/review_lane/detached/<tag>.log and <tag>.raw
        |
        v
  SIGNER (lane 9: /var/tmp/lane-nine/autosign-l9.py, run by autosign-timer.sh, a round about every 10 minutes)
        signs a change's head when every needed check is green at that head, and queues it
        |
        v
  MERGE QUEUES  rr/automerge-queue.txt (main)   rr/automerge-queue-int.txt (integration)
        |
        v
  MERGE LOOPS (no union check since 12 Dec 2026): signer recheck, merge-tree build, migration order, then merge
        main: rr/automerge-loop2.sh (unit train-merge-main; posts the 3 required checks with train/bin/ci-status-post.py)
        integration: /var/tmp/lane-nine/amrun.sh (started by the signer timer; exits when its queue is empty)

  TWICE A DAY (00:00 and 12:00 UTC, l6-sched-wholesuite.timer) and BEFORE A CUT (rr/lintcut/)
        the whole suite, clippy, the moved gates, the feature variants, check-anchors, at main's and integration's tips

  Beside all of it, from this repo:
    train-evlog        reads rows, changes, queues, signer rounds every minute  ->  ~/train-v3/state.db
    train-watchdog     reads the store and the live files every minute          ->  ~/train-v3/STATUS.md (reports only)
    train-reaper       ends rows whose commit was replaced, or whose change merged or closed
    train-sched-guard  sets the engine aside if it stalls or a host passes its cores
    rule watches       take one pacing rule back if it passes its bar
    train-drift.timer  copies the live scripts into live/ every 10 minutes
    train-handoff-copy.timer  brings new hand-over files from the two remote lane machines every 3 minutes, add only
    xo-model-guard.timer      puts the XO back on its own model after a safeguard drop: clear, set the model, restart
    train-fill-check.timer    are the lanes and the slots full, every 10 minutes  ->  ~/train-v3/fill.tsv
    train-held-line.timer     held or unsigned changes that wait for nothing, each said once to lane 6 and the XO, every 10 minutes
```

| Question | Answer | Owner |
|---|---|---|
| Who launches a row? | The check arm, auto-one (one test row per ready head), the autocover loop (one gate row per head), a lane launcher, and the twice-daily timer | Lane 6 |
| Who picks a slot? | The picker `rr/slotpick.sh`. While `rr/SCHED-V3-ON` exists the v3 engine decides; otherwise the bash picker does. On 12 Dec 2026 the bash picker decides | Lane 6 owns the picker file. The build-train session owns the engine and the `SCHED-V3-*` files |
| Who judges? | The signer, once a round, from each row's steps at the change's current head | Lane 9 |
| Who merges? | The merge loops, automatically: the main merge loop and the integration merge runner, on the signer's recheck at the exact head. No union check runs first. Nobody merges by hand (`docs/STATE-2026-12-12.md`, section 4) | Lane 6 (main loop), lane 9 (integration runner) |
| Who watches? | The watchdog (status page and alerts). It never acts | The build-train session |
| Who ends a row early? | The reaper, and a lane's own stop of its row | The build-train session (reaper) |
| Who names the minute for a live change? | The XO, the orchestrating session | The XO |
| Who reads a script change before use? | The observer session | The observer |
| Who optimises the train, and who manages it? | The build-train session optimises the train: it builds, measures and tests changes. The observer session manages its operations and decides when and in what order a change goes live (the operator, 9 Dec 2026) | The build-train session; the observer |

How a change gets through (`docs/skill-drafts/V3Train.md`):

1. The lane pushes. A draft head gets one quick row. For a ready head the arm runs the cheap gates at that commit,
   auto-one places one test row (`l6one<PR>`) and the cover loop places one gate row (`cover<PR>one`).
2. The signer signs a head when every check it needs per change is green at that head, and puts the change in its
   branch's merge queue. Checks that moved to the cut, and reds the base branch also has, are not needed.
3. The merge loop rechecks the signer, builds the merge tree, checks migration order and merges. For main it posts
   the three required checks first.
4. The checks that left the per-change rows run twice a day at both branch tips and before a release cut.

What holds a change: the hold LABEL on the pull request, and the whole-queue files `rr/HOLD-ALL`, `rr/HOLD-MAIN` and
`rr/HOLD-INTEGRATION`. A file named `rr/HOLD-<PR>.txt` holds nothing: no merge or signing script reads it.

Hold labels do not all mean the same thing (read 10 Dec 2026). The merge paths for main (`automerge.sh`, called by the main
merge loop, and `automerge-l9.sh`) refuse ANY label whose name contains "hold". Auto-arm (`rr/autoarm/autoarm.sh`) skips only
the EXACT label `hold`, so a change labelled `hold` gets no rows. The integration merge bar (`merge_bar.py`) and `docs-sign.sh`
use exact lists (`hold`, `train-hold`, ...). So:
- `hold`: no rows and no merge.
- `merge-only-hold` (created 10 Dec on the XO's order, for the train's own script PRs change-revision-e9a1cde76 and change-revision-a45a2ef11): its rows run and
  its merge is refused. It is released by the observer's YES on its evidence (its rows ran through the change), then the XO's minute: its owner removes the label and the main merge loop merges it at its turn. Never a hand `gh pr merge` (10 Dec: a hand merge on main stopped main's loop with FOREIGN-TIP).
- `train-hold`: set by the signer on a change queued behind others; the merge loop lifts it at its turn.

## 3. The hosts and the fleet box

| Machine | What it is | Notes |
|---|---|---|
| `worker_a` | AWS build host, c7i.24xlarge: 96 cores, 185 GB, 7,935 GiB root disk | STOPPED since 02:26:56Z on 12 Dec 2026 on the operator's order (in `rr/SLOTPICK-AVOID`; flag `/var/tmp/lane-nine/HOST-STOPPED-worker_a`). Not terminated. Do not start it |
| `worker_b` | The same size | The only host since 12 Dec 2026. 32 picker slots (`I2`; `2h`-`2o` added 12 Dec), all 32 in the picker's lists since 08:06:18Z on 12 Dec |
| `worker_c` | Terminated on 2 Dec 2026 on the operator's order | Never started. The picker, `bh.sh` and `interim-stop.sh` all refuse its name |
| Fleet box | Runs every control script as the user `developer` | The docs call it node_c (`train/services/OBSERVER-RUNBOOK.md`) |

A host is reached only through `bash /var/tmp/lane-fleet/bh.sh <host> run '<command>'`, which uses the shared build ssh
agent. A host is stopped, never terminated (`docs/RUNBOOK.md`, "Stopping a build host").

Live folders on the fleet box:

| Folder | Owner | Holds |
|---|---|---|
| `/var/tmp/example-lane/rr/` (written `rr/`) | Lane 6 | Launchers, autocover, auto-one, the picker and its hand-over lines, pacing, class and switch files, the cut and scheduled-run scripts (`rr/lintcut/`), the change log (`rr/CHANGES` on 12 Dec 2026; `rr/CHANGES.md` until 11 Dec) |
| `/var/tmp/example-lane/arm_worker/` | Lane 6 | The check arm's host scripts |
| `/var/tmp/lane-nine/` | Lane 9 | The signer `autosign-l9.py`, the integration merge runner, the ruling files, the lane's change log `CHANGES.md` |
| `/var/tmp/lane-fleet/` | Lane 9 | The host access helper `bh.sh`, `interim-start.sh`, `interim-stop.sh`, the build ssh agent's files |
| `/tmp/lane_six/` | Lane 6 | Working scripts (arms, row launchers, placers) |
| `~/.config/systemd/user/` | Each unit's owner | Unit files |
| `~/train-v3/` | The build-train session | v3's state: `state.db`, `events/`, `STATUS.md`, `ALERTS.jsonl`, `sched/pick.py` (the pinned engine), `sched-decisions.jsonl`, `REAPER-MODE`, `REAPER-NEVER`, `load-spikes.log` |
| `/example/review/src/build-train` | The build-train session | The installed checkout, branch `main`. The units run from it. Never edit it |

On each build host: `~/review_lane/detached/` holds the row logs, and `~/train-v3/rowscan.py` is the read-only
scanner the event log copies over and runs each minute.

## 4. Repo map

Top level:

| Path | What it is |
|---|---|
| `README.md` | This file |
| `CLAUDE.md` | The rules every agent session in this repo follows, and the skills index |
| `.claude/skills/` | Agent skills: operate, scheduler, diagnose, optimise, set up |
| `docs/` | Plan, runbook, scheduler design, rule designs, measurements (section 11) |
| `live/` | The live scripts as recorded from the fleet box. History only: not edited here |
| `train/` | v3's own code |
| `.gitignore` | Names `__pycache__/`, `*.pyc`, `*.snap-tmp` and `live/SKIPPED.txt` |

`live/` (one folder per source in `train/bin/snapshot.py`):

| Path | Copied from |
|---|---|
| `live/rr/` | `/var/tmp/example-lane/rr` |
| `live/arm_worker/` | `/var/tmp/example-lane/arm_worker` |
| `live/lane-nine/` | `/var/tmp/lane-nine` (and its `ca2`, `tipcheck` and `offload` folders) |
| `live/lane-fleet/` | `/var/tmp/lane-fleet` |
| `live/lane_six/` | `/tmp/lane_six` |
| `live/units/` | `~/.config/systemd/user` (unit files named `train-*`, `l6-*`, `l9-*`, `l8-*`) |
| `live/build-train-gen1/` | `/var/tmp/build-train` (the first-generation train's scripts) |
| `live/checkpoint-a/`, `live/checkpoint-b/` | The lanes' WIP checkpoint scripts (`/var/tmp/poc-l6-ckpt-tools`, `/var/tmp/poc-l1-ckpt.sh`) |
| `live/host-<host>/` | The train scripts kept on the hosts themselves (`worker_b`, `node_a`, `node_b-2`; `node_b-1` until it was shut down on 25 Dec 2026): `train/bin/host-mirror.sh` copies the folders in `train/bin/host-mirror.conf` to `/var/tmp/bt-host-mirror/` once an hour, read-only, and the recorder takes them from there (14 Dec 2026) |
| `live/SKIPPED.txt` | What the recorder saw and did not copy, with the reason. Rewritten each pass. `.gitignore` names it, yet a copy is tracked and was last committed on 8 Dec 2026 |

`train/`:

| Path | What it is |
|---|---|
| `train/bin/` | The services and the tools a person runs |
| `train/github-full-run/` | Full runs of the product on GitHub: the start-and-read tool `fullrun.py` and what the runner executes (`docs/FULL-RUNS.md`) |
| `train/bin/measure/` | Read-only measure tools, one question each (62 files; `docs/MEASURE-TOOLS.md`) |
| `train/host/` | Scripts that run ON a build host |
| `train/lib/` | Shared code: paths, the store, the collectors |
| `train/patches/` | Proposed changes to lane-owned live files, each with a README, a diff and tests |
| `train/sched/` | The scheduler engine, its rule tools, its installer and the rule watches |
| `train/sched/charges/` | The charge file's versions, its watch and the watch's wrapper and tests |
| `train/sched/tests/` | The engine's tests: unit, end-to-end, mutants, differential |
| `train/services/` | Lane 6's loop units and their installer, taken over from the product repo |
| `train/tests/` | Tests for the services and tools in `train/bin` and `train/lib` |
| `train/units/` | v3's own unit files |

Important files:

| File | What it does |
|---|---|
| `train/bin/evlog.py` | Event log and state store. Every 60 s runs each collector. Reads only |
| `train/bin/watchdog.py` | The watchdog. Every 60 s runs each rule, writes `STATUS.md` and `ALERTS.jsonl`. Never acts |
| `train/bin/reaper.py` | Ends rows nobody can use. Mode from `~/train-v3/REAPER-MODE` |
| `train/bin/sched_guard.py` | Sets `rr/SCHED-V3-ON` aside when the engine stalls or a host passes its cores |
| `train/bin/snapshot.py`, `drift.sh` | The recorder: copies the live folders into `live/`, commits, pushes |
| `train/bin/host-mirror.sh`, `host-mirror.conf` | The host mirror: the host-side train scripts, copied to the fleet box once an hour for the recorder |
| `train/bin/v3ctl.py` | Read-only views over the store: `reaper-list`, `gate`, `admission`, `slots`, `shadow`, `shadowdiff`, `shadowcost`, `place`, `head`, `wholecrate` |
| `train/bin/report.py`, `census.py`, `window.py`, `callers.py` | Reports: the white paper's tables, where row time goes, before and after one change, who calls the picker |
| `train/bin/live.py` | The build servers' live page: both hosts, the queue and the open changes, as text or as `~/train-v3/live.html` (unit `train-live-page`; `docs/LIVE-PAGE.md`) |
| `train/bin/live_serve.py` | Serves that one page, and nothing else, at `https://service.invalid/reference` for a browser on the office network or the VPN (unit `train-live-serve`) |
| `train/bin/install-v3.sh` | Installs v3's own unit files. `--enable <name>`, `--status` |
| `train/bin/ci-status-post.py` | Posts main's three required checks for one change, or refuses. The main merge loop runs it while GitHub CI is off |
| `train/bin/measure/train-scorecard.py` | The hourly whole-train scorecard: merges per hour, build-hours per merge, each merged change's journey, rows, ready changes, switches |
| `train/bin/cutover.sh`, `cutover-at.sh` | Move one loop from a hand-started process to its unit (`docs/CUTOVER.md`) |
| `train/bin/measure/load-sampler.sh` | Every 30 s reads each host's load, threads by program and by slot. Appends to `~/train-v3/load-spikes.log` |
| `train/host/rowscan.py` | Runs on a build host: reads the row logs, prints one JSON line per changed row |
| `train/host/armleft.sh` | Runs on a build host: lists or ends leftover processes of finished check arms |
| `train/host/sshd-maxstartups.sh` | Runs on a build host: the ssh server's connection limit (`apply`, `status`, `undo`) |
| `train/host/build-2604/` | `launch.sh` (starts nothing without `--go`), `bring.sh` and `setup.sh`: the Ubuntu 26.04 build machine (`docs/BUILD-2604.md`) |
| `train/lib/trainlib.py` | Paths, the store's schema, `db()`, `emit()`, `kv_get()`, `kv_set()`, `ssh_host()` |
| `train/lib/collect_*.py` | Collectors: admission, controls, loops, merge, queues, signer, unions |
| `train/lib/schedstate.py` | Which engine decides, and the stall and overload tests the guard and the watchdog share |
| `train/lib/envdeny.py` | Judges a host's environment report against the signer's deny list (alert `ROW-ENV`) |
| `train/sched/pick.py` | The engine. An exact port of the bash picker plus the `SCHED-V3-*` rules |
| `train/sched/slotpick.sh` | A shim with the picker's name that runs the engine. Used by the tests |
| `train/sched/install-engine.sh` | Installs the pinned engine. `--check`, `--install`, `--rollback`, `--switch-on`, `--switch-off`, `--swap-equal` |
| `train/sched/head.sh`, `floor.sh`, `place.sh`, `next.sh`, `caphead.sh`, `shadow.sh` | One tool per rule file: `observe`, `on`, `off`, `status`. Each change writes a CHANGES line |
| `train/sched/floor-watch.py`, `caphead-watch.py`, `next-watch.py`, `watch-run.sh` | The rule watches and their restarting wrapper |
| `train/sched/handover.diff` | The hand-over lines added to lane 6's picker |
| `train/sched/README.md` | The engine's design, the contract it keeps and what the parity claim rests on |
| `train/services/install.sh` | Lane 6's loop units: install, `--check`, `--guard`, `--enable`, `--rollback` |
| `train/services/one-copy.sh` | The one-copy lock every loop unit runs under |
| `train/services/OBSERVER-RUNBOOK.md` | The observer's commands for the queue, rows and loops (written 4 Dec 2026, some of it out of date) |

## 5. What runs as a service

All are systemd user units of `developer` on the fleet box, with linger on so they start at boot.

### v3's own units (`train/units/`, installed by `train/bin/install-v3.sh`)

State read on 9 Dec 2026 with `bash train/bin/install-v3.sh --status`.

| Unit | Runs | What it does | State on 9 Dec 2026 | See it |
|---|---|---|---|---|
| `train-evlog.service` | `train/bin/evlog.py` | Rows, changes, merge logs, signer rounds, queues, holds, unions, loops and admission into the store, every minute | active, enabled | `systemctl --user status train-evlog --no-pager` |
| `train-watchdog.service` | `train/bin/watchdog.py` | The alert rules, `STATUS.md`, `ALERTS.jsonl`, every minute. Never acts | active, enabled | `systemctl --user status train-watchdog --no-pager` |
| `train-reaper.service` | `train/bin/reaper.py` | Ends rows at a replaced head or of a merged or closed change, by its mode | active, enabled | `systemctl --user status train-reaper --no-pager` |
| `train-sched-guard.service` | `train/bin/sched_guard.py` | Sets the engine aside on a stall or an overload. Does nothing while `rr/SCHED-V3-ON` is absent | active, enabled | `systemctl --user status train-sched-guard --no-pager` |
| `train-drift.timer` and `train-drift.service` | `train/bin/drift.sh` | Every 10 minutes: copy the live scripts into `live/`, commit, push; once an hour first mirror the host-side scripts (`host-mirror.sh`) | timer active, enabled | `systemctl --user list-timers train-drift.timer --no-pager` |
| `train-handoff-copy.timer` and `train-handoff-copy.service` | `train/bin/handoff_copy.py` | Every 3 minutes: bring new hand-over files from the two remote lane machines, add only, and list what is newer there and did not come (`COPY-DIFFERS.txt`); off with `~/train-v3/HANDOFF-COPY-OFF` |
| `xo-model-guard.timer` and `xo-model-guard.service` | `train/bin/xo_model_guard.py` | Every minute: when the safeguards moved the XO to another model, clear its session, set the model back, restart it; off with `~/train-v3/XO-MODEL-GUARD-OFF`. OFF since 27 Dec 2026 19:47 AEDT, see `docs/RUNBOOK.md` |
| `train-fill-check.timer` and `train-fill-check.service` | `train/bin/measure/fill_check.py --sample` | Every 10 minutes: one reading of idle lanes, busy slots and the age of the lanes' job list; tells the Captain when lanes stood idle for two hours |
| `train-held-line.timer` and `train-held-line.service` | `train/bin/measure/held_line.py --write` | Every 10 minutes: held or unsigned changes whose reason is over, one page to lane 6 and the XO, each once per head. It changes no hold, label or row |
| `train-pairwatch.timer` and `train-pairwatch.service` | `train/bin/pairwatch.py tick` | Every 5 minutes: the post-merge pair-break watcher (the Captain, 18 Dec 2026 12:45 AEDT). After a main merge that shares a Rust file with an earlier merge since its PR's base, it runs both sides' test files on main's tip in one ordinary row on worker_b (L6's row launcher, normal priority, one row at a time, at most 16 a day) and writes `~/train-v3/pairwatch/results.log`. Record and report only: it never gates, holds or re-queues a merge. Off: `~/train-v3/PAIRWATCH-OFF` |
| `train-optional-run.timer` and `train-optional-run.service` | `train/bin/optional_run.py tick` | Every 3 minutes: look for free places; all tests of sampleci-mcp and sampleci-agent on the newest main, at most about once an hour, stopped when a change needs the place (the operator, 26 Dec 2026). On only while `~/train-v3/OPTIONAL-RUN-ON` exists |
| `train-optional-looks.timer` and `train-optional-looks.service` | `train/bin/optional_looks.py tick` | Every 3 minutes: two looks at open changes that no landing waits for (A334, 28 Dec 2026): the nine word tests of the chat, one row at main's tip in free places; and new package files missing in the package list (no row). On only while `~/train-v3/OPTIONAL-LOOKS-ON` exists |
| `train-charge-watch.service` | `train/sched/charges/charge-watch-run.sh` | Takes `rr/PICK-CHARGE-BY-KIND` out on its bar. Waits armed while the file is absent | active, enabled | `systemctl --user status train-charge-watch --no-pager` |
| `train-floor-watch.service` | `train/sched/watch-run.sh SCHED-V3-FLOOR floor-watch.py` | Puts `rr/SCHED-V3-FLOOR` back to observe on its pulls | active, enabled | `systemctl --user status train-floor-watch --no-pager` |
| `train-caphead-watch.service` | `train/sched/watch-run.sh SCHED-V3-CAPHEAD caphead-watch.py` | Puts `rr/SCHED-V3-CAPHEAD` back to observe on its pulls | unit file not installed | `bash train/bin/install-v3.sh --status` |
| `train-next-watch.service` | `train/sched/watch-run.sh SCHED-V3-NEXT next-watch.py` | Steps `rr/SCHED-V3-NEXT` down to two rows, then back to observe | unit file not installed | `bash train/bin/install-v3.sh --status` |

One command for all of them: `bash train/bin/install-v3.sh --status`. It prints active and enabled for each unit,
whether each installed file matches the repo, and whether linger is on.

Install or update: `bash train/bin/install-v3.sh` copies the unit files and starts nothing. `--enable <name>` copies,
then enables and starts ONE unit. Undo one: `systemctl --user disable --now <unit>`.

Each service's journal: `journalctl --user -u <unit> -n 50 --no-pager`.

### The loops (the train itself; `train/services/`)

Lane 6 and lane 9 own these scripts. The unit files and their installer were taken over from the product repo. A
loop is moved from a hand-started process to its unit one at a time (`docs/CUTOVER.md`).

| Loop | Script | What it does | Runs on 9 Dec 2026 as |
|---|---|---|---|
| merge-main | `rr/automerge-loop2.sh` | Merges signed changes into main, posting the three required checks first | unit `train-merge-main`, active on 12 Dec 2026 |
| guest-intake | `rr/guest-intake-loop.sh` | Takes in changes from outside authors | unit `train-guest-intake`, active |
| autocover | `rr/autocover-loop.sh` | Launches the gate row a change head still needs, and starts auto-one's sweep (one test row per ready head) every 300 s | unit `train-autocover`, enabled since 17 Dec 2026 |
| slot-mover | `rr/slot-mover.py` | Moves waiting rows to empty build slots | transient unit `l6-slot-mover`, active |
| rampg-avoid-sync | `rr/rampg-avoid-sync.sh` | Copies each host's "database memory is tight" flag to the picker | unit `train-rampg-avoid-sync`, enabled since 17 Dec 2026 |
| headcache | `/tmp/lane_six/headcache-writer.sh` | Writes every open PR's head commit to `rr/pr-heads.tsv` once a minute | unit `train-headcache`, enabled since 17 Dec 2026 |
| signer | `/var/tmp/lane-nine/autosign-timer.sh` | Every 10 minutes signs changes that passed every check, and starts the integration merge runner when its queue has a line | a bare process, running on 12 Dec 2026; not a unit |
| merge-int | `/var/tmp/lane-nine/amrun.sh` | Merges signed changes into the integration branch, then exits when the queue is empty | a bare process started by the signer timer |
| union-prune | `/var/tmp/lane-nine` `union-prune-loop.sh` | Kept the merged-result checks in step with the branch tips | stopped at 08:29:05Z on 12 Dec 2026 and archived in `rr/retired/`: no union check runs |
| build-agent | `ssh-agent` on `/run/user/1000/nostromo-build.agent` | Holds the key every loop uses to reach the hosts | unit `train-build-agent` shows `failed`. `docs/CUTOVER.md` (log, 6 Dec) explains this: the hand-started agent already answers on the socket and the unit's start check refuses |

See every loop, its unit, restarts, lock holder and any copy outside the unit:

```
bash train/services/install.sh --check
systemctl --user list-units 'train-*' --no-pager
```

The status page's "Loops" section says the same in one place. A loop that stops on purpose (exit 2 tree difference,
6 move lost, 7 foreign commit on main) does not restart: a person reads why first.

Also live and not in `train/`, all lane 6's: `train-autoarm.timer` (an auto-arm pass every 5 minutes; no unit file
in this repo yet), `l6-sched-wholesuite.timer` (00:00 and 12:00 UTC: the whole suite, lint, the moved gates and the
feature variants at both branch tips), `l6-sched-grade.timer` (every 10 minutes: grades those rows), and one
transient unit per arm (`l6-arm-*`, `l6-aa-*`) and per row launcher (`l6-rows-*`). On 12 Dec 2026 `l6-yield-governor`,
`l6-tlcap-guard2`, `l6-waiter-guard` and `train-charge-watch` are inactive; `yield-governor.sh`, `rr/TL-CAP` and the
charge file were retired at 08:17:24Z.

## 6. The files that switch behaviour

Every file below is read at each ask or each round. None needs a restart. Each change gets a backup beside the file
and a line in lane 6's change log (section 9). "The tool" means the script writes the file and the CHANGES line for you.

### Who decides

| File | What it does | How to undo |
|---|---|---|
| `rr/SCHED-V3-ON` | Present: the v3 engine decides row starts. It holds the pinned engine's sha256. Created only by `bash train/sched/install-engine.sh --switch-on '<reason>'` | `rm rr/SCHED-V3-ON`, or `bash train/sched/install-engine.sh --switch-off`. The next ask is answered by the bash picker. Nothing restarts |
| `rr/SCHED-V3-ON.tripped-<UTC>` | The flag as set aside by the engine's own fault path or by the guard. The reason is in `rr/sched-v3-fallback.log` | Read the reason first. Then `mv rr/SCHED-V3-ON.tripped-<UTC> rr/SCHED-V3-ON` |
| `rr/SCHED-V3-SHADOW` | Present, and the engine not deciding: one picker call in N (the first line) is also put to the engine, which writes nothing. Pairs go to `~/train-v3/sched-shadow.jsonl` | `bash train/sched/shadow.sh off '<why>'` |
| `~/train-v3/SCHED-GUARD-OFF` | Present: `train-sched-guard` reports and never sets the engine aside. `--switch-on` and `--swap-equal` refuse while it exists. Absent on 12 Dec 2026 | Remove the file |
| `rr/PICKER-ORDERED` | Present: the ordered picker is on (classes and the waiter list). Retired at 08:17:24Z on 12 Dec 2026 | Lane 6's file: restore it from `rr/retired/guards-20261212T081724Z` |

### The engine's own rules (`rr/SCHED-V3-*`; each is read by the pinned engine only)

| File | What it does | How to undo |
|---|---|---|
| `rr/SCHED-V3-HEAD` | The asking-head rule. `mode on`: a better-ranked waiter that has not asked for `asking` seconds (119 on 7 Dec 2026), or is a whole-suite row while every host is at the cap, no longer stops the rows behind it. `mode observe`: records only | `bash train/sched/head.sh off '<why>'`, or remove the file |
| `rr/SCHED-V3-FLOOR` | The class floor. `mode on`: one start in three goes to the oldest asking row that has waited over two hours, never while a class 0 or 1 row waits | `bash train/sched/floor.sh observe '<why>'`. The watch `train-floor-watch` does the same on its pulls |
| `rr/SCHED-V3-PLACE` | The load-aware host choice. `mode observe`: records where it would have sent each start. `mode on`: it chooses the host. The engine sets the file aside itself when a host's 5-minute load passes `revert-over` (default 92). Out since 00:19:30Z on 9 Dec 2026: the engine set its own file aside then, and it is left out on the observer's word. Measured and not taken: acting, it would have held 27% of starts over a day and 61% in the refill hour of 8 Dec. The file and `place.sh` remain for a later re-measure | `bash train/sched/place.sh off '<why>'`, or remove the file |
| `rr/SCHED-V3-NEXT` | The fast poll for the rows next to start. `mode on`: the first `rows` asking waiters (default 4) are answered `HOLD-FASTPOLL` when their launcher asks for it. It never changes who may start | `bash train/sched/next.sh observe '<why>'` |
| `rr/SCHED-V3-CAPHEAD` | The confined head. `mode on`: an ordinary row may start on a host at its whole-suite cap that the head cannot use. Only with the asking-head rule on | `bash train/sched/caphead.sh observe '<why>'` |
| `rr/SCHED-V3-READ` | `mode lean`: the engine's host read no longer lists each slot's build folder (`docs/HOST-READ.md`) | Remove the file |

### Pacing limits (read by both pickers)

| File | What it does | How to undo |
|---|---|---|
| `rr/LOAD-HOLD` | No start on a host whose 5-minute load, plus the charges of rows started in the last 300 s, is over this. 90 on 12 Dec 2026 | Copy the backup back |
| `rr/TL-CAP` | At most this many whole-suite rows (`check-tests-lane.sh`) a host. Retired at 08:17:24Z on 12 Dec 2026: no cap file exists | Restore it from `rr/retired/guards-20261212T081724Z` |
| `rr/PICK-CHARGE-BY-KIND` | Present: a start reserves its kind's points against the hold for 300 s. Absent: every start reserves a flat 10. Lines are `<points> <pattern>`. Absent on 12 Dec 2026 (the flat 10 applies); its leftovers were archived at 08:17:24Z | Restore it from `rr/retired/guards-20261212T081724Z` |
| `rr/PICK-GAP` | Lines `gap <seconds>` and `above <load>`: a shorter start gap for a host between a 5-minute load of 48 and `above`. A `revert-over` line would set the ENGINE aside under v3, so the file carries none. `--switch-on` refuses while this file exists. On 12 Dec 2026: `gap 20` (since 05:45:34Z on 10 Dec), `above 80` | Remove the file |
| `rr/PICK-LOAD-WEIGHT` | The load weight for a heavy pick (`docs/SCHEDULER.md`). Retired at 08:17:24Z on 12 Dec 2026 | Restore it from `rr/retired/guards-20261212T081724Z` |
| `rr/SLOTPICK-AVOID` | One host name a line: a host named takes no row of any class. Written by `interim-stop.sh` when a host is stopping. On 12 Dec 2026: `worker_c`, `worker_a` | Remove the host's line |
| `rr/SLOTPICK-AVOID-DB`, `rr/SLOTPICK-AVOID-DB.d/*` | More avoided hosts, read unless the caller sets `SLOTPICK_DB=0`. Retired at 08:17:24Z on 12 Dec 2026 | Restore them from `rr/retired/guards-20261212T081724Z` |
| `rr/SLOT-EXCLUSIVE` | Slot names (first word of each line): those slots are offered to no caller of the picker. Retired at 08:17:24Z on 12 Dec 2026 | Restore it from `rr/retired/guards-20261212T081724Z` |
| `rr/SLOTPICK-PAUSE` | Present: every ask is answered `PAUSED` (exit 3). The picker's message is `PAUSED: disk (<the file's text>)` | Remove the file. Who writes it is not verified |

Built in, with no file: the start gap is 120 s after a start on a host at a 5-minute load of 48 or more, and 20 s
below that. A charge lasts 300 s.

**Who sets these.** Pacing limits (the load hold, the whole-suite cap, the charges, the start gap) are set from throughput
measurements by the observer session with the build-train session. Each change has a backup, a CHANGES line, a
stated brake and a before-and-after. This is the operator's order of
10:37 AEDT on 9 Dec 2026, to decide pacing from throughput ("Disregard what i have said previously"); until then
the hold of 90 and a cap of 5 were his own rulings. The values in the table change:
the file is the source, and lane 6's change log says who changed it, why, and what the brake is. A brake is the condition
on which the change is taken back, written before the change is made (for the charge change of 23:38:07Z on 8 Dec,
"the backup goes back on the first run over 96 of 60 s or more"; it went back on it at 23:45:35Z). For the before-and-after:
`python3 train/bin/window.py <UTC switch time, YYYY-MM-DDTHH:MM:SS> [minutes=30]`.

### Classes

| File | What it does | How to undo |
|---|---|---|
| `rr/class-release.txt` | Class 1. A number line (`16064`) matches a row whose hint carries `change-revision-d95d63f84`. A tag line (`tag:l5tls16064`) matches a row whose tag starts with that text | Remove the line. The XO owns the class files |
| `rr/class-members.txt` | Class 2, same line forms. The signer reads this file and the release file too, number lines only, and judges those changes first | Remove the line |
| `rr/class-onething.txt` | Class 3, same line forms | Remove the line |
| `rr/class-ready-prs.json` | Class 4: changes ready by the picker's own test, when the file is under 30 minutes old | Written by a script: not edited by hand |

Class 0 is a union row (its hint starts `queue-X-l9union.sh`). Class 5 is everything else. Lower starts first.

### Switches added on 12 Dec 2026

State at 11:45Z on 12 Dec 2026. What each one changes, in full: `docs/STATE-2026-12-12.md`, sections 4 to 11.

| File | What it does | How to undo |
|---|---|---|
| `rr/CI-OFF` (present) | The merge scripts skip the GitHub CI grade; the main merge loop posts the three required checks; the integration merge bar accepts 0 GitHub checks | Remove the file |
| `rr/CLIPPY-AT-CUT` (present) | The signer does not need a clippy step on a change head, and every row drops its `T:*clippy*` steps. Lint runs twice a day and before a cut | Remove the file |
| `rr/COVER-ONE-ROW` (present) | Autocover launches one gate row per head, `cover<PR>one`, with every gate not yet launched and not green at that head | Remove the file |
| `rr/GATES34-SCHEDULED` (present) | The gates in `G34_DB` and `G34_ND` (`rr/lintcut/gates34-sched.sh`) are not run per change | Remove the file |
| `rr/GATESC-SCHEDULED` (present) | Feature variants and the API-only build are not run per change unless the signer says KEEP | Remove the file |
| `rr/UNION-STEPS-OFF` (present, main only) | Main's union rows are not built | Remove the file |
| `rr/UNION-SKIP-OFF`, `rr/UNION-SKIP-INT-OFF` (absent) | Present: the union check runs again before a merge into main, or into integration | Absent is the live state: no union check |
| `rr/AUTO-ONE-OFF` (absent) | Present: auto-one stops placing the one test row per ready head | Absent is the live state |
| `rr/SAMPLE_STORAGE-SHARE-OFF` (present since 25 Dec 2026, the observer) | Present: the storage test step builds with its own features (A269 off; retired) | Present is the live state; do not remove it |
| `rr/API-ONE-BUILD-OFF` (absent) | Present: each sample_project-api test step builds with exactly the features it names (A270 off) | Absent is the live state |
| `rr/STRIP-AT-CUT-OFF` (absent) | Present: rows keep the steps that `rr/moved-to-cut.txt` names | Absent is the live state |
| `rr/DRAFT-ONE-OFF` (absent) | Present: a draft may get more than its one quick row | Absent is the live state |
| `rr/KEPT-WT-OFF` (absent) | Present: the kept-worktree trial on slot `n` ends at the next launch | Absent is the live state |
| `rr/moved-to-cut.txt` | The checks every row strips: one rule a line, with `keep-if-edits`, `keep-if-gated` and `when:<switch>` columns | Remove the rule's line |
| `rr/CUT3-KEEP.txt` | Changes that keep the three zero-leak gates per change | Remove the line |
| `rr/headgate-allow.txt` | Row tags the head guard and the strip filter let through, for one row each | Remove the line when the row ends |
| `rr/OVER-BUDGET-ALLOW` | A higher launch budget for one change | Remove the line |
| `rr/anchors-baseline.txt` | The commits doc citations last held at; the cut's `fix-anchors.py --since` reads it | Written at each cut |
| `rr/PRIO-PRS.txt` | Changes whose queued rows the slot mover re-picks with their own tag hint. Empty since 08:17:24Z on 12 Dec 2026 | |
| `rr/class-release.txt` | (see Classes) Lane 9 is the only writer. Since 08:12:35Z on 12 Dec 2026 it no longer orders the signer's round | Lane 9 removes the line |

### Tests, the reaper and merges

| File | What it does | How to undo |
|---|---|---|
| `rr/WHOLECRATE-WHEN-READY` | `on`: autocover holds a change's whole-suite gate until the signer's last round says that run is the only thing the change still lacks. `record`: records what it would do. Absent: launches as before | Change the word, or remove the file (`docs/TEST-SCOPE-B.md`) |
| `~/train-v3/REAPER-MODE` | `dry` (also when absent): decide and record, end nothing. `queued`: cancel queued rows only. `all`: also stop started rows. Live stage: `all` since 6 Dec 2026 | `echo dry > ~/train-v3/REAPER-MODE` |
| `~/train-v3/REAPER-OFF` | Present: the reaper does nothing at all | Remove the file |
| `~/train-v3/REAPER-NEVER` | Rows the reaper must leave, whatever their commit. One rule a line: `tag:<regex>`, `sha:<hex prefix>`, `pr:<number>`. `#` starts a comment | Remove the line when the row ends |
| `rr/HOLD-ALL`, `rr/HOLD-MAIN`, `rr/HOLD-INTEGRATION` | Stop merges for every queue, main, or the integration branch | Remove the file when its reason ends |
| `/var/tmp/lane-nine/AMRUN-STOPPED` | Merges into the integration branch are blocked until a person reads it | Lane 9 or the XO removes it, not you |

State at 11:45Z on 12 Dec 2026, from the status page, the live files and lane 6's change log:

- The bash picker decides. `rr/SCHED-V3-ON` is absent: the guard set it aside at 10:48:33Z on 9 Dec 2026
  (`rr/SCHED-V3-ON.tripped-20261209T104833Z-guard`; `worker_a` was at a 5-minute load of 98). With the flag gone the
  `SCHED-V3-*` rule files do nothing.
- `rr/LOAD-HOLD` is 90. `rr/PICK-GAP` is `gap 20`, `above 80`. Every start reserves a flat 10.
- `rr/TL-CAP`, `rr/PICKER-ORDERED`, `rr/PICK-LOAD-WEIGHT`, `rr/SLOTPICK-AVOID-DB`, `rr/SLOT-EXCLUSIVE` and the
  `rr/PICK-CHARGE-BY-KIND` leftovers were retired at 08:17:24Z on 12 Dec 2026 and are archived in
  `rr/retired/guards-20261212T081724Z`.
- `~/train-v3/SCHED-GUARD-OFF` is absent.
- `~/train-v3/REAPER-MODE` is `all`.

These values change. Read the status page and the files for today's state.

## 7. The status page and the alerts

**Read `~/train-v3/STATUS.md` first, always.** The watchdog rewrites it every minute. If the time on its second line
is over 3 minutes old, the watchdog itself is down. For a person, not for the train: the build servers' live page at
`https://service.invalid/reference` (both hosts, the queue, the open changes by kind and by where each stands; units
`train-live-page` and `train-live-serve`; `docs/LIVE-PAGE.md`).

The page, in order: which engine decides and the pacing in force; open alerts; the loops; the build hosts; the merge
queues; the holds; the full test runs on GitHub; the last 5 merges into main; GitHub quota; the last 10 alert and
clear lines.

Alerts have three levels: **page** (a person is needed now), **warn**, **info**. Each one is raised once, repeated on
the page while it holds, and cleared with how long it stood. They also go to `~/train-v3/ALERTS.jsonl` and to the
event log as `watchdog.alert` and `watchdog.clear`. All open alerts: the `kv` key `watchdog.open` in the store.

The watchdog never acts. Every alert, what it means and what to do: `.claude/skills/build-train-operate/SKILL.md`.

## 8. Reading the state store and the decision log

### The store: `~/train-v3/state.db` (SQLite, WAL mode)

Written by `train-evlog` (rows, changes, queues, unions, hosts, loops) and, for events and `kv` only, by the reaper
and the watchdog. Open it read-only. Opening it for writing by hand changes what the services read.

| Table or view | Holds |
|---|---|
| `rows` | One line per slot row: `tag`, `host`, `slot`, `sha8`, `sha`, `stem`, `kind`, `pr`, the launch, queue, start and end times, `state` (`queued`, `running`, `ended`, `notrun`), `rc`, `notrun`, `steps`, `secs`, the load at start and end |
| `row_results` (view) | `rows` plus `result`: `green`, `red-step`, `red-wrapper`, `stopped`. **Read results here, not from `rows.rc`** |
| `row_attempts`, `change_launches` (views) | Which attempt a row is, and launches per change |
| `changes`, `head_moves` | Open changes from GitHub, and each head move with the time it was seen |
| `queue`, `unions` | Both merge queues, and each union status |
| `hosts`, `loops` | The last reading of each host, and each loop's state |
| `events` | Every event (a mirror of `~/train-v3/events/YYYY-MM-DD.jsonl`) |
| `kv` | Small state: heartbeats, `watchdog.open`, `drift.last_commit_t` and the like |
| `row_cpu`, `row_cpu_last` | CPU seconds per running row, for the hung-row rule and the census |

`rows.steps` is a JSON list of `[rc, "T:<step>"]`. **A row is red when any step's rc is not 0, even if the row's own
rc is 0.** The launch wrapper can print `REMOTE-RUN END rc=0` over a failed step. An end code of 143, 137 or 130 with
no failed step is a stop, not a result.

A read-only look, from the installed checkout or any worktree (composed from `train/lib/trainlib.py` and tested on an
empty copy of the schema):

```
cd /example/review/src/build-train && python3 -B - <<'PY'
import sys
sys.path.insert(0, "train/lib")
import trainlib as T
c = T.db(readonly=True)
for r in c.execute("SELECT tag, host, state, wrapper_rc, steps_red, result, steps FROM row_results "
                   "WHERE pr = ? ORDER BY started_at", (16064,)):
    print(dict(r))
PY
```

The ready-made views are in `docs/RUNBOOK.md`, "Views": `python3 train/bin/v3ctl.py reaper-list 6`, `gate 2`,
`admission 2`, `place 1 80 85`, `head 1`, `wholecrate`; `python3 train/bin/census.py 24`;
`python3 train/bin/report.py --since 24`.

### The decision log: `~/train-v3/sched-decisions.jsonl`

One JSON line per ask the engine answered. Fields: `t` (epoch), `hint` (the launcher's hint: script, change number,
tag), `kind`, `class`, `out` (the slot, `HOLD`, `HOLD-FASTPOLL` or `PAUSED`), `rc` (0 a start or nothing to pick, 3
no slot or paused, 4 held), `host`, `slot`, `reason`, `loads` (5-minute load per host), `charged` (points reserved
per host), `waiters_ahead`, `waiters_behind`, `pace` (what held which host), `ms` (how long the decision took), and
one object per rule that is present: `head`, `floor`, `place`, `caphead`, `next`.

The last 2,000 answers by reason (composed for this README and tested on a sample file):

```
tail -n 2000 ~/train-v3/sched-decisions.jsonl | python3 -c '
import sys, json, collections
c = collections.Counter()
for line in sys.stdin:
    try: r = json.loads(line)
    except ValueError: continue
    why = (r.get("reason") or "").split("(")[0].strip()[:40]
    c[(r.get("rc"), why or ("start on %s" % r.get("host")))] += 1
for k, n in c.most_common(12): print(n, k)'
```

The tools that read it properly are in `train/bin/measure/`: `open_time.py <from UTC YYYY-MM-DDTHH:MM:SS> [<to>]`
(what holds a start, second by second), `turns_whatif.py` (which limit refused each host), `head_confined.py`,
`place_bands.py`. All are read-only.

Beside it: `rr/slotpick-waiters.tsv` is the waiter list (one line per waiting launcher: id, class, enqueue time, last
seen, pid, last log time, hint, tab-separated) and `rr/slotpick-recent.txt` is the picker's ledger (start lines
`<slot> <epoch>` and comment lines for holds, charges and floor marks; it keeps 30 minutes).

## 9. Changing something safely

These are standing rules. They apply to every person and every agent.

1. **Never edit the installed checkout** `/example/review/src/build-train`. Work in a worktree on a side branch.
   Reach main with:
   ```
   git fetch
   git merge origin/main
   git push origin <branch>:main
   git -C /example/review/src/build-train pull --rebase
   ```
   After changing v3 code a service loads it only on `systemctl --user restart <unit>`. The engine is different: the
   picker runs the pinned copy, so a commit changes nothing live until `install-engine.sh` is run.
2. **One live change at a time, at a minute the XO names.**
3. **A backup beside the file and a line in the change log** (lane 6: `rr/CHANGES`; the signer lane:
   `/var/tmp/lane-nine/CHANGES.md`): what was done, on whose word, the sha256 before and after, the backup's name, the
   undo. Then read the file back.
4. **A change to a train script is read by the observer session before use.** The exception is a change that cuts
   PR hours (the operator, 08:03:35Z on 12 Dec 2026): install it with a syntax check, one smoke read, a `.bak` and a
   change-log line, and the observer reviews it afterwards. The exception does not cover the sign bar itself, cuts,
   prod, machines, secrets, sudo, GitHub settings or deletion.
5. **A whole-file swap is rebuilt on the file that is live at the swap minute**, and the live-against-new diff is
   read before the swap. A copy staged earlier may sit on an old base.
6. **Restart v3 services one at a time, five seconds apart**, reading each one's first journal lines. Two restarted
   in one command raced on the store on 8 Dec 2026.
7. **A trial of an uninstalled branch runs against a COPY of the state**, never the live one. A dry flag is about
   what a program does to the train. It is not a promise that it writes nothing (`docs/RUNBOOK.md`, "Running a train
   program by hand"):
   ```
   cp -a ~/train-v3/state.db /tmp/<scratch>/state.db
   TRAIN_V3_STATE=/tmp/<scratch> python3 <branch>/train/bin/<program>.py --once --dry-run
   ```
8. **Secrets come only from AWS SSM under `/nottracked/`.** Never print one, put one on a command line or write one
   to a file in this repo.
9. **AWS is read-only for agents.** A host is stopped, never terminated. worker_c is never started.
10. **Pacing limits are set from throughput measurements** by the observer session with the build-train session:
    the load hold, the whole-suite cap, the charges and the start gap. Each change has a backup, a CHANGES line, a
    stated brake and a before-and-after (the operator's order of 10:37 AEDT on 9 Dec 2026).
11. **The operator's order of 9 Dec 2026: [private quotation omitted].** Nothing an agent does may pause, hold or slow changes on its own judgement.
12. **Lane-owned files stay with their lane.** A change to lane 6's or lane 9's live file is proposed as a patch
    (`train/patches/<name>/` with a README, a diff and a test) through the XO.

## 10. Running the tests

The suites are slow and some start many processes. Run one at a time on the fleet box. Every test builds its state in
a temporary folder; none writes a live file. These are the commands from `docs/RUNBOOK.md`, "Tests". The case counts
are that document's and were not re-run for this README.

Services and tools:

```
python3 train/tests/test_reaper.py            # 64 rule cases
python3 train/tests/test_watchdog.py          # 65 cases
python3 train/tests/test_hungrow.py           # 6 cases: a row's CPU time from the host; the hung-row rule
python3 train/tests/test_envdeny.py           # 14 cases: gate-weakening variables in a build host's environment
python3 train/tests/test_collectors.py        # 19 cases
python3 train/tests/test_sched_guard.py       # 62 cases: who decides, stall, overload, the guard's trip
python3 train/tests/test_wholecrate_due.py    # 12 cases: is a commit due its one whole-crate run
python3 train/tests/test_onehost_demand.py    # 12 cases: the one-host test's demand line
bash train/services/test-services.sh          # lane 6's unit and one-copy tests
```

Also present and not in the runbook's list (counts not verified): `train/tests/test_shadow_condition.py`,
`train/tests/test_wholecrate_report.py`, `train/tests/test_wc_unlisted_sample.py`.

The engine:

```
python3 train/sched/tests/test_decide.py      # the engine's decision function
python3 train/sched/tests/test_floor.py       # 21 cases: the class floor
python3 train/sched/tests/floor-mutants.py    # 34 planted faults, each must be caught
bash train/sched/tests/floor-e2e.sh           # 12 cases through the real shim and hand-over lines
bash train/sched/tests/floor-watch-test.sh    # 8 cases: the floor watch's three pulls
python3 train/sched/tests/test_place.py       # 38 cases: the load-aware host choice
bash train/sched/tests/place-e2e.sh           # 8 cases through the hand-over lines with the rule file
python3 train/sched/tests/place-mutants.py    # 25 planted faults in the placement rule
python3 train/sched/tests/switch-on-test.py   # 10 cases: when --switch-on creates the flag and when it refuses
bash train/sched/tests/shadow-trim.sh         # the shadow against the picker's ledger cut
bash train/sched/tests/handover-test.sh       # 49 cases: the hand-over lines, fail-safe, overload rule, shadow
bash train/sched/tests/callers-test.sh        # 17 forms: every way the live scripts call the picker
python3 train/bin/callers.py                  # the census of the picker's callers; re-run before any switch-on
python3 train/sched/tests/diff-test.py --n 200 --seed <n> --bash <picker file>   # bash picker against the engine
MUT_PAR=1 bash train/sched/tests/mutation-check.sh   # 30 deliberate faults in the engine
bash train/sched/charges/test-charge-tripwire-v4.sh  # 25 cases: the charge watch's bar on runs of readings
bash train/sched/charges/test-charge-watch-run.sh    # 5 cases: the charge watch's restarting wrapper
```

Also present, with counts from each rule's document: `test_head.py`, `head-mutants.py` (22 of 22) and `head-e2e.sh`
(`docs/HEAD-RULE.md`); `test_caphead.py` (21), `caphead-mutants.py` (22 of 22), `caphead-e2e.sh` (9) and
`caphead-watch-test.sh` (`docs/CAPHEAD-RULE.md`); `test_next.py` (18), `next-mutants.py` (24 of 24), `next-e2e.sh`
(14) and `next-watch-test.sh` (13) (`docs/NEXT-RULE.md`); `test_read.py`, `read-mutants.py` (20 of 20),
`swap-equal-test.py` and `swap-race-test.py` (`docs/HOST-READ.md`); `watch-run-test.sh` and `rule-switch-test.py`
(counts not verified). The parity gate and the rest are in `train/sched/README.md`, "Running the tests":
`bash tests/run-parity.sh` (five suites by three pickers, about 6 minutes), `python3 tests/live-replay.py --n 200`,
`bash tests/gap-boundary.sh`, `bash tests/timing.sh`, run from `train/sched/`.

Patches and lane 6's own picker suites:

```
bash train/patches/headcheck/test-headcheck.sh
bash train/patches/main-batch-trial/test-main-batch-paths.sh <script dir>   # fails until lane 9's fixes land
# lane 6's picker suites, against any picker file:
#   bash rr/test-slotpick.sh <DIR holding slotpick.sh and slotdefault.sh>
#   bash rr/test-slotpick-ordered.sh <FILE>; bash rr/test-slotpick-ordered2.sh <FILE>
```

## 11. Documents index

| File | What it is |
|---|---|
| `docs/SETUP-FROM-SCRATCH.md` | Setting up a new build train from nothing (with the skill `build-train-setup`) |
| `docs/STATE-2026-12-12.md` | **Current state since 12 Dec 2026**: one host, CI off and the status poster, automatic merges with no union check, what runs per PR and what runs twice a day and at the cut, citations at the cut, the launcher, the signer's credits and waivers, the kept-worktree trial, the switch files, the measured results, the approval route for a PR-hour cut |
| `docs/MEASURE-TOOLS.md` | The read-only measure tools: the hourly scorecard, the profile, the red split and the pacing tools |
| `docs/RUNBOOK.md` | What runs, where to look, how to switch each part off, the views and the tests |
| `docs/DISK-JANITOR.md` | The disk janitor (`train/bin/disk_janitor.py`, built 12 Dec 2026, not installed): the one cleaner of a build host's disk, what it deletes and never deletes, the budget, the dry list, install and stop |
| `docs/FULL-RUNS.md` | The daily full runs of main and integration on GitHub: schedule, process from a red to its fix, the open reds |
| `docs/BUILD-2604.md` | The Ubuntu 26.04 build machine: state, how to bring it up, the rules until the swap |
| `docs/PLAN.md` | The v3 plan of 6 Dec 2026: the order, the constraints, the work packages, the operator's rulings, the night of 6 to 7 Dec |
| `docs/SCHEDULER.md` | The engine: design, proof before switch-on, switching on and off, and a dated log of each pacing step |
| `docs/CUTOVER.md` | Moving each loop from a hand-started process to its unit: the steps, the order, the rollback |
| `docs/HEAD-RULE.md` | The asking-head rule (`rr/SCHED-V3-HEAD`): design, measurements, first night live |
| `docs/FLOOR-RULE.md` | The class floor (`rr/SCHED-V3-FLOOR`): design, the replay's numbers, tests, the watch |
| `docs/NEXT-RULE.md` | The fast poll for the rows next to start (`rr/SCHED-V3-NEXT`) |
| `docs/CAPHEAD-RULE.md` | The confined head (`rr/SCHED-V3-CAPHEAD`) |
| `docs/HOST-READ.md` | What a decision costs, the lean host read (`rr/SCHED-V3-READ`) and the engine swap while deciding |
| `docs/CALLERS.md` | Every way the live scripts call the picker. Re-made by `train/bin/callers.py` |
| `docs/CENSUS.md` | What the train's row time is spent on. The rule that no change is proposed without its measured size |
| `docs/TEST-SELECTION.md` | Three options for what a per-change test run of the big crate should be (for the operator) |
| `docs/TEST-SCOPE-B.md` | The chosen option: one whole-crate run per change (`rr/WHOLECRATE-WHEN-READY`) |
| `docs/RESULT-REUSE.md` | "Re-test only what changed": the size of it, measured before the design |
| `docs/RESULTS-2026-12-07.md` | The first white paper's figures against 24 hours of the event store |
| `docs/BAND-TABLE-2026-12-08.md` | The placement rule in observe: the band table, the peaks, what the queue is made of |
| `docs/BATCHING-TRIAL.md` | Why batching main's combined check was not switched on (6 Dec 2026). **Standing condition:** Do not create rr/MAIN-BATCH-ON (union-chain.sh:79-80 turns on main batching) until main's batch path order-checks each later batch member's new migrations against main's tip plus the earlier members (int has batch-migration-check.sh; main's PASS-BATCH path does not yet). XO 10 Dec, after L9 found main had no migration-order check. The single-merge check is in rr/automerge.sh (mainmig, revision-2a4a016e7). |
| `docs/WHITEPAPER-CONS-MAP.md` | The first white paper's 50 cons mapped to v3 |
| `docs/handover/` | Lane 6's guest-intake cut-over notes, a rollback line and a read-back script |
| `docs/skill-drafts/` | Two drafts for other repos: `V3Train.md` (the product repo's BuildTrain skill) and `observer-train-check.md` (the harness `/observer` skill). Their `STATE:` lines date from 7 Dec 2026 |
| `docs/whitepaper-2026-12-06/` | The first white paper (markdown and PDF) with its figures, research notes and tools |
| `docs/whitepaper-2026-12-28/agentic-git-and-cicd.md` | The second research paper (28 Dec 2026; markdown, PDF and two figures): how git and CI/CD change under agent-paced coding, the published evidence of 2026, this train's measured state and where its time goes now |
| `docs/whitepaper-2026-12-28/IMPLEMENTATION-PLAN.md` | The plan from that paper (PROPOSED, nothing installed): six throughput packages T1 to T6 with their measures and drop lines, and seven steps P1 to P7 that separate the train's core, site profile, project adapter and operating model for a second project |
| `train/sched/README.md` | The engine's design and what the parity claim rests on |
| `train/services/OBSERVER-RUNBOOK.md` | The observer's commands for loops, waiting rows, priority and holds |
| `train/patches/*/README.md` | One per proposed change to a lane-owned file |

Several rule documents open with a "State" line written the day the rule was built. Where a later section of the same
document, or `rr/CHANGES.md`, says otherwise, the later one is right.

## 12. Built, not installed, and known gaps

Checked on 9 Dec 2026 (00:55Z) with `git cherry main <branch>`. Nothing in the first table is live.

Side branches not on main:

| Branch | What it adds |
|---|---|
| `start-load1` | The 1-minute start rule, `rr/SCHED-V3-LOAD1`. Built on 9 Dec 2026, not in the pinned engine, and the rule file does not exist. With the rule on, a host takes a start when its 1-minute load plus the charges of its recent starts is at or under the hold; the 5-minute load over the hold still shuts a host. Design: `docs/LOAD1-RULE.md` (on that branch) |
| `place-redirect` | Placement `mode redirect`: the picker decides and a start is only moved to a lighter host. Parked |

No longer in this table: `wd-placements`, `db-open-race`, `e2e-engine`, `wd-tl-hold`, `sampler-unit` and `place-table`
are on main (`revision-912739086`). The watchdog rules among them are
live since 00:06:08Z on 9 Dec 2026, with two fixes live since 00:15:14Z (main `revision-2748e61df`): `ROW-NOT-LAUNCHED`,
`PLACEMENTS-UNREAD`, `UNION-NOT-LAUNCHED`, `REFUSED-SAME-REASON` and the `DISK` alert by time left. What each means:
`.claude/skills/build-train-operate/SKILL.md`.

On main, and not installed or not switched on:

| Piece | State on 9 Dec 2026 |
|---|---|
| The confined-head watch as a unit (branch `caphead-unit`) | The commit is on main by patch id. The unit file `train-caphead-watch.service` was copied into the units folder on 9 Dec 2026 (00:51Z) and is disabled and not started. `rr/SCHED-V3-CAPHEAD` has no recorded creation |
| The next-rows rule (branch `sched-next`) | The rule is in the engine on main and in the pinned engine (swap of 06:20:30Z on 8 Dec). The unit file `train-next-watch.service` was copied into the units folder on 9 Dec 2026 (00:51Z) and is disabled and not started. `rr/SCHED-V3-NEXT` has no recorded creation. The rule does nothing until lane 6's launchers ask for the fast-poll answer |
| The one-host demand line (branch `onehost-demand`) | Both commits are on main by patch id (`train/bin/v3ctl.py`, `train/tests/test_onehost_demand.py`) |

The load sampler is the unit `train-load-sampler` since 00:51:04Z on 9 Dec 2026 (`bash train/bin/install-v3.sh --enable
train-load-sampler`; before that it ran only when a session started it by hand). It writes a line for each build host
every 30 s to `~/train-v3/load-spikes.log`; the charge watch and the rule watches read that log. If the log has no
recent line: `systemctl --user status train-load-sampler`.

### Known gaps

Found on 9 and 12 Dec 2026; the recorder's coverage was fixed on 13 and 14 Dec.

| Gap | Where | What it means |
|---|---|---|
| The recorder's coverage (found 12 Dec 2026; **fixed** 13 and 14 Dec) | `train/bin/snapshot.py` `SOURCES`, `train/bin/host-mirror.conf` | 13 Dec: the switch files, `rr/lintcut/`, `rr/autoarm/`, `rr/lane_six-durable/` and `rr/CHANGES`. 14 Dec: lane 9's tip check (`/var/tmp/lane-nine/tipcheck/`), the lanes' checkpoint scripts, and the scripts kept on the hosts (`worker_b`: the slot locks, lane 6's tools and RAM PostgreSQL guard, the docs-gate executors, the CodeQL bundles with their waiver baselines; `node_a`: the tip check's copies; `node_b-1`: the nightly full-surface unit and its installed script). `train/bin/measure/script_coverage.py --hosts` checks every script the units, processes and crontabs name on the fleet box and each host, and the optimiser runs it every pass. Not copied, by design: generated row scripts, the product's own scripts in a worktree, cargo build output, temp files, the lanes' scratch work (`/var/tmp/l<N>-*`), staging areas (a staged change is versioned in `train/patches/` when proposed) and files the secret scan refuses (two on 14 Dec, both checked false matches with values masked: `/tmp/lane_six/l7s3-deliver.sh`, a
`$`-expansion after `aws_secret_access_key=`; `/var/tmp/lane-nine/ca2/test-train-verdict.sh`, redaction-test fixtures) |
| `charge-at-v4.sh` pins an old engine | `train/sched/charges/charge-at-v4.sh`: `ENG=revision-bed9f7bf0` (line 11), and it aborts unless the pinned engine and `rr/SCHED-V3-ON` both name it (lines 17 and 18). The pinned engine since 06:20:30Z on 8 Dec is `revision-3df6e8065` | The script cannot put the charge file in as written. The charge file changes of 8 Dec were made by hand with a backup and a CHANGES line |
| `train-autoarm.timer` has no unit file here | Lane 6's, started on 9 Dec 2026 | It is not in `train/services/`, so `train/services/install.sh` does not install it |
| Some load is charged to no row (observer, 13 Dec 2026) | The shared RAM PostgreSQL on `worker_b` (`127.0.0.12`) that every API suite's 80 lanes use, and those suites' nextest test processes | Row CPU and the scorecard's core-hours and build-hours per merge undercount the real cost; at the 12:00Z fire of 13 Dec the rows recorded 30 core-hours while load5 sat near 100 |
| SIGNER GENERIC-PASS GAP (found 2026-12-16 by L9; recorded here on the observer's delegated ruling, 16 Dec ~20:15 AEDT) | The signer's generic `<stem>: PASS` / `VERDICT=PASS` credit route | It credits ANY gate, including a gate in rr/security-gates.txt or the v2 exact map, without that gate's pinned command or env deny list (a PASS line with SAMPLECI_SYSTEMD255_CACHE named in the row header grades 'ok' on a copy). Audit 2026-12-16, read-only, live gate_evidence on a signer copy: 36 open heads plus all 560 PRs merged since 2026-12-14T00:02Z, 735 gate blocks. 8 security-gate credits by the generic route (change-revision-027ad43ef, change-revision-48286c814, change-revision-d73195f88 x2, change-revision-03adbdc78, change-revision-34831f84c, change-revision-82bd4b3f5 x2), all 8 strict-PASS on re-check, so the gap is LATENT and no merge rested on it. Limit: rows whose logs had rotated off the hosts were not seen. Closed by the post-43 signer change, item (b) (L9). |

## 13. Where to start for common tasks

| Task | Start here |
|---|---|
| Day-to-day: read the page, answer an alert, restart a service, keep a row through a head move, make a live change, stop a host | `.claude/skills/build-train-operate/SKILL.md` |
| Why a row has not started; a pacing limit; adding a rule; swapping the engine; falling back to the bash picker | `.claude/skills/build-train-scheduler/SKILL.md` |
| Something looks wrong: a ready change not merging, empty hosts, a host over its cores, disk falling, long signer rounds, a row that ended early, a red that may be load | `.claude/skills/build-train-diagnose/SKILL.md` |
| Speed the train up or cut its cost; the hourly cost check | `.claude/skills/build-train-optimise/SKILL.md` and `docs/MEASURE-TOOLS.md` (the scorecard) |
| How the train runs today | `docs/STATE-2026-12-12.md` |
| Set a new train up from nothing | `docs/SETUP-FROM-SCRATCH.md` and `.claude/skills/build-train-setup/SKILL.md` |
| The rules for any agent session here | `CLAUDE.md` |
| Why the train is built this way | `docs/PLAN.md`, then `docs/whitepaper-2026-12-06/build-train-white-paper.md` |
| Move a loop to its unit | `docs/CUTOVER.md` |

## 14. Glossary

| Word | Meaning |
|---|---|
| Change | A pull request on the product repo |
| Head | The newest commit of a change. The signer reads only rows at the current head. Also: the first waiter in the picker's ordered list |
| Row | One test run of one commit on one slot of a build host. It has a tag (its name), a log, and steps |
| Step | One gate script inside a row. The row's result is its worst step |
| Slot | A named seat on a build host (a letter or a short code such as `k` or `2c`). One row runs in a slot at a time; others queue behind it |
| Arm | The check arm: the run of the cheap gates for a change's head, before any cover row. One arm at a time per host |
| Cover | The gate row the autocover loop launches for a head: since 12 Dec 2026 one row, `cover<PR>one`, with every gate the head still needs |
| auto-one | Lane 6's launcher that places one test row, `l6one<PR>`, per ready head |
| Moved check | A check that no longer runs per change: it runs twice a day at both branch tips and before a release cut (`rr/moved-to-cut.txt`) |
| Gate | One check a change must pass, as a script in the product repo. A gate row runs gates |
| Union | The merged-result check: the tree a merge would produce is built and checked before the merge. Not run since 12 Dec 2026 |
| Whole-suite row | A row that runs `scripts/check-tests-lane.sh` over the big crate (also "whole-crate" and "full test-suite row"). About 105 to 115 minutes. Since 12 Dec 2026 only the twice-daily and pre-cut rows run it |
| Signer round | One pass of the signer over every open change. An unchanged round takes five to nine minutes; the limit is 25 |
| Class | A row's place in the picker's order: 0 union, 1 release, 2 members, 3 one-thing, 4 ready, 5 the rest. Lower starts first |
| Launcher | The script that asks the picker for a slot and then queues the row. It asks again every 30 or 60 s while held |
| Picker | `rr/slotpick.sh`: answers a launcher with a slot or a hold |
| Engine | `train/sched/pick.py`: the picker's decision as tested Python. Decides while `rr/SCHED-V3-ON` exists |
| Pinned engine | `~/train-v3/sched/pick.py`: the copy the picker runs. Changed only by `install-engine.sh` |
| Hand-over lines | The lines in lane 6's picker that pass an ask to the engine and fall back to bash on any fault |
| Charge | The points one start reserves against the load hold for 300 s |
| Load hold | The 5-minute load above which a host takes no start (`rr/LOAD-HOLD`, 90 on 12 Dec 2026, on 96 cores) |
| Ledger | `rr/slotpick-recent.txt`: the picker's memory of recent starts and holds |
| Waiter | A launcher waiting in the ordered list, one line in `rr/slotpick-waiters.tsv` |
| Shadow | The engine asked beside the bash picker, deciding only, to compare answers |
| Observe | A rule's mode in which it records what it would do and changes no answer |
| Watch | A small service that takes one rule back to observe, or one file out, when its bar is passed |
| NOT-RUN | The stamp on a row that was cancelled or stopped. Void, never red |
| XO | The orchestrating session. It names the minute for every live change |
| Observer | The session that manages the train's operations: it reads a script change before it is used, and decides when and in what order a change goes live |
| Lane | One worker session with its own area: lane 6 the launchers and picker, lane 9 the signer and merges |
