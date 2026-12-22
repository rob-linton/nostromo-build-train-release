# Measuring tools (read-only)

Written on 8 and 9 Dec 2026 and first handed to the observer in `/var/tmp/train-v3-tools/`. They live in `train/bin/measure/`.
Every script here only reads: the v3 store
(`~/train-v3/state.db`, opened read-only), the engine's decision record (`~/train-v3/sched-decisions.jsonl`), the load
sampler's log (`~/train-v3/load-spikes.log`) and the picker's files under `/var/tmp/example-lane/rr`. Run each with
`python3 -B train/bin/measure/<name>` from the checkout.

## The hourly scorecard: `train-scorecard.py`

One read-only pass over the whole train, stage by stage, scored against the goal: the most PRs merged, as fast as
possible, for the fewest build-train hours per PR. Added 12 Dec 2026. Run it each hour and before and after any
change meant to cut PR hours:

```
cd /tmp && python3 /example/review/src/build-train/train/bin/measure/train-scorecard.py 1
```

The argument is the window in hours (default 1). Run it from `/tmp`, not from a checkout. It reads the store
(`~/train-v3/state.db`, read-only), GitHub through `gh` (merged and open PRs of `ExampleOrg/sample_project`, each merged PR's
timeline and head commit), the signer's timer log (`/var/tmp/lane-nine/autosign-timer.log`), the signer's receipts
(`/var/tmp/example-lane/gated-ok/<head40>`), the `rr` switch files and the process list. It writes nothing.

| Section | What it reports |
|---|---|
| `1 MERGES` | PRs merged in the window, on `main` and on integration, and the rate per hour; build-hours used by rows launched in the window; build-hours per merge |
| `2 JOURNEY` | For the last 12 merged PRs, minutes per stage: ready or last push to the first row launch, waiting for a slot, first start to last row end, last end to signed, signed to merged, and the total. `?` means the stage has no record |
| `LAUNCH SPREAD` (under 2) | Over merged heads with two or more rows in the last 8 h: the median minutes from the first row launch to the last, from the first launch to the last end, and the longest single row. The spread should be near the longest row; a larger one is serial placement |
| `3 ROWS` | Rows launched in the window by kind; rows per head, the largest count, and heads with more than 2 rows; rows and hours by PR state (ready, draft, replaced head, closed or merged, no PR); moved checks that still ran per PR (`MOVED` in the script; `check-share-cap-guard` is not one: it stays per PR, observer 15 Dec 2026) |
| `4 READY` | Ready PRs of all open ones, how many are on `main` or integration and how many stacked, and those with no row at the current head. Then, from the signer's last finished round, per branch: signed of judged, signed but conflicting, and the six commonest refusal reasons Since 20 Dec 2026 the signer line also gives "waiting on the L9 review ALONE (V only)": refused PRs whose only refusal kind is V. That is the review queue; a V beside rows not yet green is not (the observer: flag over 5, or one over 30 min). |
| `LAUNCHER GAP` (under 4) | Ready PRs the signer refuses only for rows that never ran, with nothing running or queued for them and no launch waiting in `rr/slotpick-waiters.tsv` (14 Dec: a launch held by the picker before it queues is not a gap). 17 Dec: every reason must be a T:, G:, R: or C: row that never ran; a V: (review verdict), B: (merge bar), A: (arm) or a gate waiting on uncommitted evidence disqualifies it. Before that, 8 of 8 relays on 16 and 17 Dec were not missing rows; on the corrected rule, 16 Dec 00:00Z to 17 Dec 02:27Z held 9 gaps of 10 min or more (367 min, 249 of them change-revision-374e7c8b9): a launcher gap, by PR number |
| `5 MACHINE` | The build machine (`TRAIN_HOST`, default `worker_b`; `TRAIN_CORES` unset = the host's own count, which rowscan reports and evlog keeps in kv `host.cores.<host>` (48 when none is kept; 21 Dec 2026); `TRAIN_SLOTS` unset = read live from `rr/SLOTS-RETIRED` (32 less the retired names; 16, then 24, then 20 on 15 Dec 2026; 96 cores and 32 slots before the halving)): rows running now and queued, and the wait for a slot. From the store's `host.sample` events over the window: rows running (average, least, most) as a share of the slots, load as a share of the cores, with the previous window beside it, and the share of the window with under a quarter of the slots busy. Disk free with the share used, its change in GB an hour and the hours left to 50% used (the operator, 13 Dec 2026: [private quotation omitted]; the janitor cleans idle warm targets over it; `TRAIN_DISK_GB` is the disk size, default 8520 for worker_b; the old line was the observer's 800 GB of 12 Dec). Machine time in the window: row-hours of the slot-hours and CPU core-hours of the core-hours (`row_cpu`, `row_cpu_last`), split by purpose: ready PR, ready PR since merged at this head (a row at the head that merged in the window was the merge's evidence, not waste; 13 Dec 2026), draft PR, replaced head, merged or closed PR at another head, scheduled or cut run (`cr*`, `gatedcr*`), no PR. Section 3 counts a row at a merged head as `ready` the same way. `IDLE WHILE PRs WAIT` prints when under half the slots are busy on average while the launcher gap is not empty Known gap (observer, 13 Dec 2026): the shared RAM PostgreSQL (`127.0.0.12`) and the API suites' nextest test processes are load no row is charged for; at the 12:00Z fire of 13 Dec the rows recorded 30 core-hours while load5 sat near 100, so core-hours (and build-hours per merge) are a floor, not the whole cost. `PRE-PUSH rows` (13 Dec 2026): pre-push proof rows in the window (no PR, at a commit that is no PR's head, not a scheduled `cr*` row) per hour, and apart from them the train's own evidence rows (a tag stem listed in `rr/train-evidence-tags.txt`, kept by lane 6), so neither grows unseen. Baseline 13 Dec: 5.0 row-h/h before the XO's push-first ruling, 2.1 after. |
| `6 SWITCHES` | Which switch files are present in `rr/`, and whether the main merge loop, the integration merge runner and the signer timer are up, and whether the integration stop marker exists |
| `7 OUTSIDE AUTHORS` | Each ready PR of an outside author (`rr/GUESTS`, robots): the age of its head, whether the arm that runs its standard checks is running, ran, or left only a marker (`guest-state/armed-<PR>-<h8>` with no `ARM <PR> head=` line in `arm_worker/run-<PR>-par.log`), rows at the head and the signer's verdict. `STRANDED` marks a head over 15 minutes old with no arm run and none running. The guest caps are on the first line |
| `8 WATCHDOG` | The watchdog's own alerts in the window by kind and the ones still standing (`watchdog.alert` with no later `watchdog.clear`), with the message; failed train units. Read this first: it already watches for a waiting guest, a stale hold, a row that did not launch, a hung row, a silent loop and a filling disk |
| `9 HOLDS` | Hold labels on ready PRs, hold files in `rr/`, live lines in `rr/hold-int.txt`, and PRs that are signed at their current head and still held; then the merge loops' `REFUSE` lines in the window by reason, for `main` and integration |
| `10 SCHEDULED RUN` | Rows of the twice-daily run in the last 13 h (`crsched*`, `crapisched*`, `crlint*`, `gatedcrsched*`) per commit: running, ended green, ended red with the red steps, moved or not run; and (since 16 Dec 2026) the node_d warm loop, which runs the whole suite now: per branch, its newest finished pass and the pass running (only the newest `.res.part` of either branch is running; an older one is shown STOPPED, since a pass does not resume after a reboot or restart), each with its step count and red labels, read from `rr/lintcut/state/node_d/` (`NODE_D_OUT`), and whether `fsched-sync.timer` is up. No rows means no check moved off per PR has run |
| `11 SUPPLY` | Drafts by time since last activity; ready PRs stacked on another PR and conflicting. `ROW FAULTS`: rows that ended with an error and no step, rows cancelled or moved before starting, rows the strip emptied, launch-budget stops, and a green step run twice at one head. `SIGNER`: rounds in the window, their length and the idle time between them |
| `STEP FAILURES` (section 11, 20 Dec 2026) | Ended rows in the window with a failed STEP (rc not 0 or 143, name not ending in RED), per 100 ended rows, with the first five. A row's own end code is not read: rows end rc 0 with failed steps inside (the observer, 20 Dec). Baseline: 11.7 per 100 in the six hours before the 20 Dec resize, 9.2 after. |

Reading it:

- Build-hours per merge is the cost figure. Merges per hour is the speed figure. Quote both with the run's time.
- A journey minus sign means the row was launched before the PR was marked ready or before its last push.
- `int merge idle, queue empty` is normal: the signer round restarts the runner. `DOWN WITH A QUEUE` is a fault.
- The list of moved checks in section 3 is the script's own pattern (`MOVED`), not `rr/moved-to-cut.txt`: update the
  pattern when a check moves.

## The other tools

| Script | Call | What it prints |
|---|---|---|
| `clippy_p_rows.py` | `clippy_p_rows.py [hours]` (default 1) | The per-changed-crate clippy rows (the observer's 21 Dec 2026 03:52 AEDT return of `-p` clippy until 44 FINAL): rows ended in the window with a `T:clippy-*` step (never `clippy-workspace`), each row's run time, and the median of the clippy-only rows against the 10-minute drop term. A mixed row is listed, not counted. Test: `train/tests/test_clippy_p_rows.py`. |
| `kind_admit_replay.py` | `kind_admit_replay.py FROM TO [--heavy-max N] [--extra-slots K [--gate-g G]] [--rows]` (UTC); `--self-test` | Admit-by-step-kind on worker_b, OBSERVED only (the observer, 22 Dec 2026 18:29 AEDT; L8's memory split in `/var/tmp/l8-mem`): replays the 32 slots in 10 s steps with heavy rows (clippy, about 16 G; API builds and checks, about 11 G) capped at N running, light rows free to pass, against the same replay with no cap. Prints the observer's three numbers: rows held and how long, the lowest memory headroom (avail_eff from `~/train-v3/mem-samples.log`) the rule would have produced, and light rows that could have used a freed slot; `--rows` lists each row's verdict. First read, 22 Dec 00:00-07:30Z: heavy rows are 46% of rows, a median 14 heavy rows run at once; a cap of 2 holds 315 rows a median 13 h, a cap of 14 holds 170 rows a median 18 min and lifts the lowest headroom only from -8 to 5 G (the peak is the link, a short phase); 18 or more holds little and lifts nothing. `--extra-slots K` observes the Captain's idea of 22 Dec 2026 19:1x AEDT (no resize, his ruling 19:12 AEDT): K light-only slots that start a waiting light row only while headroom stays at or above G (default 30 G, the 20 G floor plus 10). First read, 22 Dec 00:00-08:00Z, K=4: 39 rows started a median 6.9 min sooner (389 row-min), and the lowest headroom stayed at the recorded -8 G. Writes nothing. |
| `fill_read.py` | `fill_read.py [minutes]` (default 10) | The reading: slots and rows per host, 5-minute loads, whole-suite rows, free disk, picker asks, starts and holds by reason in the window, rows waiting and the oldest wait. Its whole-suite count can read one under the picker's own; use `head_read.py` for the picker's count. |
| `head_read.py` | `head_read.py` | The queue head and the picker's own answers about the whole-suite cap (`rr/TL-CAP`; retired on 12 Dec 2026, archived in `rr/retired/guards-20261212T081724Z`). |
| `starts_since.py` | `starts_since.py 2026-12-08T23:42:30Z` | Every row start since that time: host, class, whole-suite or not, loads and charges at the start. |
| `reds_through.py` | `reds_through.py <from UTC> <to UTC>` | Every row running at some moment in the window, judged by STEP results: green, red, stopped (a deliberate stop is NOT-RUN, never red), running. Checked against a known red (cover15020-revision-0f3fb8d46-t, 8 Dec 23:01Z) and known greens. A cause is not read: read the row's verdict lines in `~/review_lane/detached/<tag>.raw` on its host. |
| `place_last.py` | `place_last.py 500 2026-12-08T23:00:00Z` | Each start since a time: where it went, what the host-choice rule in observe would have done, whether the other host was admissible. |
| `load_vs_busy.py` | `load_vs_busy.py [hours]` | Load against CPU busy by load band, from the sampler's lines (niced work left out). |
| `hold1_whatif.py` | `hold1_whatif.py <since UTC>` | What-if: the start decision reading the 1-minute load, the 5-minute load as a ceiling. |
| `stall_replay.py` | `stall_replay.py [days]` | Every stretch of 5 minutes or more with no row start, with launcher units beside rows at the picker. |
| `dup_checks.py` | `dup_checks.py [days]` | Checks a change pays for twice (per head and in the union): CPU share, per-head reds, union reds after a per-head green. |

| `profile.py` | `profile.py [hours] [steps.tsv]` | Where machine time goes (12 Dec 2026): row-hours by row type, rows per PR head, re-runs of steps already green at that head, rows launched for a PR's old head, red rows, slot use; with a steps file from `step-scope-remote.sh`, cargo build time by step type (lint, named, wide, gate) and dependency rebuilds. |
| `step-scope-remote.sh` | run on the host through lane 6's read-only runner, base64-piped: `L6CMD="echo $(base64 -w0 train/bin/measure/step-scope-remote.sh) \| base64 -d \| nice -n 19 bash" bash /var/tmp/example-lane/rr/rcmd-l6.sh <live-tag> > steps.tsv` | Per step of every row log from the last 26 h: tag, label, tests passed, failed, filtered, cargo build seconds, crates compiled (the log's repeated lines removed). |
| `red-steps-remote.sh` and `red-split.py` | the same way, then `red-split.py red-steps.tsv` | Red rows split into real, inherited (the failure also fails at the base branch's tip, or on 3 or more PRs of that base), mixed and PR-less; the inherited signatures to give one owner each; real reds re-run at the same commit. Method in `docs/STATE-2026-12-12.md`, section 14. |
Times are UTC. A load run over 96 is reported by the charge watch (`journalctl --user -u train-charge-watch`), and the
sampler line of that minute (`~/train-v3/load-spikes.log`) gives niced against other threads and CPU busy: quote both
before naming a cause.

| `poll_latency.py` | `poll_latency.py <from UTC> <to UTC> [--answers PATH] [--db PATH]` | From `rr/slotpick-answers.log` (since 14 Dec 2026; the engine's decision log is silent since 9 Dec): picks per minute (and how many CRIT), the answers by word, the gaps between picks, and the share of that time before any allowed row asked against refusals (`HOLD:`: pace, start gap, load hold). Cross-checks picks against the store's row starts (rows started without the picker show as a difference). `WAIT-UNLOCKED` is the herd's ordering answer, not a limit. Run this BEFORE blaming the hold or the charges for idle machines. Test: `train/tests/test_poll_latency.py`. |
| `start_load_replay.py` | `start_load_replay.py <from UTC> [mem.txt]` | Before any pacing change (charge, start gap, load hold): do rows started at load5 80-90 run slower or go red more often than the same kind and step set started under 80? Bands, matched groups, high-load reds beside their step set's red share, and worker_b MemAvailable from sysstat (how to make mem.txt is in the script). The observer's bar, 13 Dec 2026: p90 within 10%, reds and signal kills no higher. First run 13 Dec 11:29Z: matched 1.21x slower, no trial; charge and gap kept. |
| `start_waits.py` | `[SW_NOW=<epoch>] start_waits.py <minutes back> [--append FILE]` | Each row's start wait, first slot ask to pick (`rr/slotpick-answers.log`), by kind: RFIX (red-fix start order, 14 Dec), NCRIT (the narrow order, off since 14 Dec), CRIT (flagged, arrival order), main-PR, hand (PR-less l6 rows), int-PR, other; an `ordinary` line (all but NCRIT and RFIX) is the bar for the Captain's 25% revert clause. `SW_NOW` ends the window at a past time, for a baseline hour (14 Dec). Made 13 Dec 2026 for the Captain's decision on a critical-row start order; the optimiser appends hourly to `/var/tmp/bt-crit-waits/waits.tsv`. |
| `script_coverage.py` | `script_coverage.py [--hosts] [--json]` | Is every script the train runs in this repo? The scripts named by the user units, the running processes and the crontab, on the fleet box and (`--hosts`) on each host in `train/bin/host-mirror.conf`, each judged RECORDED, LAG (the next recorder pass takes it), DIFFERS, MISSING, STAGED, LANE or ELSEWHERE (generated, product, temp, another repo). Exit 1 on MISSING or DIFFERS. Made 14 Dec 2026 on the Captain's order; the optimiser runs it every pass. |
| `sched_cap_replay.py` | `sched_cap_replay.py <from> [<to>] [--caps 8,12] [--waitn 10,0]` | What if the scheduled rows had yielded to PR rows? Replays one window's slot grants on worker_b (the real capacity curve, each row's real slot time) in ask order (`fifo`, the model check: it should match `real`), with at most K scheduled rows at once (`cap K`), and with scheduled rows starting only when no other row has waited N min (`waitN N`); prints PR waits and the scheduled run's estimated finish. A replay, not a promise: it ignores which slot a row must use, so read the deltas against `fifo`, and trust them only where `fifo` matches `real`. Two models: `S` (the start-cadence model: the real start instants given out in another order; PACE and the load hold stay as they were) and the capacity model (the real number of busy slots). The `S` model gives the class-1 picks (CRIT, NCRIT, RFIX) their real place and the picker's alternation after one. 14 Dec: 00Z fits (p90 72.5 against 70.4); 12Z p90 53.8 against 65.6 (-18%). Made 14 Dec 2026 for the XO. |
| `prepush_rows.py` | `prepush_rows.py <from UTC> <to UTC>` | Pre-push proof rows: hand rows with no PR at a commit that is no PR's head, per hour: rows, commits, row-hours, green and red. For the XO's ruling of 13 Dec 2026 (lanes push first; the PR rows are the proof). Baseline 06:47-12:33Z 13 Dec: 109 rows, 82 commits, 30.5 row-h = 5.3 row-h an hour, 39 red. |
| `fold_compare.py` | `fold_compare.py <pre-fold nextest log> <post-fold nextest log>` | The same tests' durations before and after the sample_project-api test fold: matched by stem and test, ratio by duration band, a fit (intercept = spawn cost, slope = contention), by run position and by fold group. First read 13 Dec 2026: 2.16x, proportional, no group-size correlation (interim: load). |
| `askwait.py` | `askwait.py <from epoch> <to epoch>` | worker_b rows started in the window: the wait from the row's FIRST picker ask (its stem's earliest line in rr/slotpick-answers.log, within 6 h before placement) to its start, median, p90 and max, and each class-1 (RFIX) row's wait. state.db's queued_at is the placement, which misses the picker wait; a placement cap moves wait from one to the other, so this is the comparable figure (20 Dec 2026). |
| `load1_raw_whatif.py` | `load1_raw_whatif.py <from UTC> <to UTC> [windows...]` (`120`, or `L50:120` for a short window only at or under a 1-minute load of 50; `LIVECHG=1` charges every start by the live file) | What the 1-minute start rule would have answered, from the raw record (decisions, charge file, sampler; since 20 Dec a missing rr/PICK-CHARGE-BY-KIND means the flat charge, and it finds 0 decisions while the bash picker decides, because only the v3 engine writes ~/train-v3/sched-decisions.jsonl), with a self-check against the record's own charge figures and, for each run over 96, how many of the starts before it the rule would have refused. |
| `next_read.py` | `next_read.py <from UTC> [to UTC]` | The next-rows rule minute by minute: asks, starts, "ask again in 5 s" answers, the rule's record, decision time against the watch's bars, and how long after a start the next row with a clear path asked. |
| `lock_occupancy.py` | `lock_occupancy.py [seconds]` | How busy the picker's lock is, from the kernel's lock table (it takes no lock): the share of the time held, each hold's length, and whether anyone waited. 9 Dec 2026: held 5.3% of the time, a median 46 ms a hold; a decision's 3.9 s is the host reads, outside the lock. |
| `load1_whatif.py` | `load1_whatif.py <since UTC> [until] [--window S ...]` | The same question as `load1_raw_whatif.py`, from the 1-minute rule's own observe record once it exists. |

### Green to merged: `g2m/` (lane 1, S8.9, 14 Dec 2026)

`train/bin/measure/g2m/` measures how long a merged PR waited after its last green row. Run each script from a folder that holds its
inputs; `README.txt` lists each input and the command that makes it.

- `g2m.py`: for each merged head, the last rc-0 row end on `worker_b` before the merge. It prints green to merge, first row to last
  green, and first row to merge, each as median, count under 60 min, and N.
- `g2m_mark.py`: marks the outliers.
  - STACKED: the base is another PR's branch.
  - HELD: a hold label was on during the wait, from GitHub label events.
  - HELD-FILE: an integration hold file overlapped the wait. Only the overlap is subtracted, and a merge with 60 min or more left stays a
    train delay (NET-Nm-TRAIN).
  - The hold periods are typed in by hand from lane 9's `CHANGES.md` and `~/train-v3/ALERTS.jsonl` (ids `HOLD-FILE HOLD-INTEGRATION`
    and `HOLD-FILE HOLD-MAIN`). Add new periods before a re-run.
- `m2.py`: a GitHub-only cross-check (open to merge, ready to merge).
- Limits: rows are read from `worker_b` only, and the first row's log birth time stands in for the push.
- STACKED is read from the base the PR has NOW. A PR that GitHub re-pointed at main or integration when its base PR merged
  (`automatic_base_change_succeeded`) reads as not stacked, so its time stacked counts as train delay. Until the script reads that
  event, check each train delay's timeline by hand.
- 14 Dec 00:00-22:00Z: train-only median 3 min. The script's one train delay, change-revision-81fe85cfb (174 min), was stacked on change-revision-82bd4b3f5 until
  20:46:33Z, and it merged 10 min 23 s after that (lane 9's timeline, about 6 min of it a re-arm). So there were no train delays
  over 60 min.

## Which to run first

- Each hour, and before and after a change meant to cut PR hours: `train-scorecard.py 1`.
- Before any change meant to cut the train's cost: `profile.py` with a fresh steps file. Compile, not test, was 12 Dec's cost.
- Red rows: `red-split.py` before charging a red to a change.

- Machines idle with rows waiting: `poll_latency.py`, then `fill_read.py`. Only then the hold and the charges.
- A host over its cores: the sampler's line for that minute, then `starts_since.py` for the starts before it.
- Reds after a bad stretch on a host: `reds_through.py`, then each row's own verdict lines on its host.
- Before building a pacing rule: replay it on the hour it is meant to fix (`load1_raw_whatif.py` is the pattern).

### `hold_gate_shadow.py` (16 Dec 2026, observe-only trial; observer YES)

Read-only. Joins every slot-picker answer (`rr/slotpick-answers.log`) to the nearest worker_b sample in `~/train-v3/load-spikes.log` (within 60 s) and says, per hour, what a candidate start gate would have answered beside the live hold: release when cpu pressure some avg60 < `--psi` (5) and load5 < `--ceil` (75), the pick charge kept. Prints live holds, would-go, waiter-minutes spent under a hold at low pressure (the Captain's comparison figure), and for picks made above `--base` (56) at low pressure the pressure 5 and 10 min later and the row's end code and red steps from state.db. Changes nothing. `python3 train/bin/measure/hold_gate_shadow.py --from 2026-12-15T13:00Z`. First read 15 Dec 13:00-21:35Z: 5164 holds, 2058 would-go, 1371 waiter-minutes under a hold at pressure < 5. Tests: `train/tests/test_hold_gate_shadow.py`.
