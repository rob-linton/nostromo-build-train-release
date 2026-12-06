# Build train v3: runbook

What runs, where to look, and how to switch each part off. Written 6 Dec 2026. The plan is `docs/PLAN.md`; the
service cut-over is `docs/CUTOVER.md`.

## The one page to read

`~/train-v3/STATUS.md` on the fleet box, rewritten every minute by the watchdog: open alerts, every loop (up or down,
unit or bare process, since when), both build hosts (load, rows running and waiting, disk), both merge queues, holds,
the last merges, GitHub quota. If its time is over 3 minutes old, the watchdog is down.

Alerts also append to `~/train-v3/ALERTS.jsonl` and to the event log as `watchdog.alert` / `watchdog.clear`.
The watchdog never acts.

## What v3 runs (systemd user units, enabled, linger on)

| Unit | What it does | Writes | Switch off |
|---|---|---|---|
| `train-evlog` | every minute: rows from both hosts, changes from GitHub, merge logs, signer rounds, queues, holds, unions, loops, admission | `~/train-v3/state.db`, `~/train-v3/events/YYYY-MM-DD.jsonl` | `systemctl --user disable --now train-evlog` |
| `train-watchdog` | every minute: the rules in `train/bin/watchdog.py`; alerts only | `STATUS.md`, `ALERTS.jsonl` | same, `train-watchdog` |
| `train-reaper` | every minute: finds rows at a replaced head or of a merged/closed change; ends them only in mode `queued` or `all` | events `reaper.*` | `touch ~/train-v3/REAPER-OFF`, or `echo dry > ~/train-v3/REAPER-MODE` |
| `train-drift.timer` | every 10 minutes: copies the live scripts into `live/`, secret scan, commit, push | this repo | same, `train-drift.timer` |

On each build host: `~/train-v3/rowscan.py` and its state file, run by the event log over ssh once a minute. It only
reads `~/review_lane/detached/*.log`. Remove with `rm -r ~/train-v3` on the host.

Install or update v3's units from the repo: `bash train/bin/install-v3.sh` (copies), `--enable <name>`, `--status`.
After changing v3 code: commit, push, `systemctl --user restart <unit>`.

## Views (read-only)

```
python3 train/bin/v3ctl.py reaper-list 6     # rows the reaper would end or has ended, with the evidence
python3 train/bin/v3ctl.py gate 2            # would one build host have carried the last 2 hours?
python3 train/bin/v3ctl.py admission 2       # picks against HOLD answers, launchers waiting before dispatch
python3 train/bin/report.py --since 24       # the white paper's tables from the store (merges, lead times, unions,
                                             # signer rounds, rows and slot-hours, what was tested, cost per merge)
```

## The reaper

Mode file `~/train-v3/REAPER-MODE`: `dry` (default when absent), `queued`, `all`. No restart is needed.
A row is ended only when its change merged or closed, or its commit was that change's head and no longer is; never a
union, proof, cut, sync, solo or sim row, a `pp-protect.txt` row, a head pinned in a merge queue, or another open
change's head. Three minutes' grace after a head move; a fresh `gh pr view` before each act; at most six acts a
round; any stale read means no action. It uses `rr/ec2-cancel-queued.sh` (queued) and `rr/ec2-stop-started.sh`
(started: TERM, 180 s grace, log stamped `NOT-RUN stopped-superseded`, which graders read as void, never red).
If a change is force-pushed back to an old head, rows the reaper stopped at that head must be re-run (lane 9).

## The loops (the train itself)

Each loop is moved to its unit `train-<loop>` by `train/bin/cutover.sh <loop>` (or `cutover-at.sh <HH:MM> <loop>`):
see `docs/CUTOVER.md` for the order, the gaps and the rollback. `train/services/install.sh --check` prints, per loop,
whether its unit is enabled and active, its restarts, the lock holder and any copy outside the unit.

A loop that stops on purpose (exit 2 tree difference, 6 move lost, 7 foreign commit on main) does not restart. The
watchdog raises LOOP-STOPPED-ON-PURPOSE; a person reads why before starting it again.

## Version control

`live/` is the history of the scripts as they run: every in-place edit is committed within 10 minutes with the files
and their sha256 in the message (`git log -- live/`). `live/SKIPPED.txt` lists what was not copied and why. Nothing in
`live/` is edited here yet. v3's own code is under `train/`, deployed from this checkout
(`/example/review/src/build-train`).

## Stopping a build host

Only when `v3ctl.py gate` says MET and the XO has been told the minute. Then, with the fleet's own tool:
`bash /var/tmp/lane-fleet/interim-stop.sh <worker_a|worker_b> --dry-run`, twice, minutes apart, both showing no live
row; then without `--dry-run`. It marks the host avoided, waits for its rows, and stops the instance. Never terminate.
On one host the watchdog's CAPACITY alert means: start the second host (the XO's action).

## Tests

```
python3 train/tests/test_reaper.py        # 59 rule cases
python3 train/tests/test_watchdog.py      # 54 cases
python3 train/tests/test_hungrow.py       # 6 cases (a row's CPU time from the host; the hung-row rule)
python3 train/tests/test_envdeny.py       # 14 cases (gate-weakening variables in a build host's environment)
python3 train/tests/test_collectors.py    # 14 cases
bash train/patches/headcheck/test-headcheck.sh
bash train/services/test-services.sh      # lane 6's unit and one-copy tests (taken over with the units)
```
