# Build train performance data, 6 Oct to 6 Dec 2026 (quantitative results)

All times are stamped AEDT (UTC+11, in force for the whole window) or UTC (`Z`). Percentiles are linear-interpolation percentiles over the stated n. "Main" is the product repository's `main` branch; "integration branch" is `integration/ExampleOrg-agents` (the chat program's branch, created 30 Nov 2026). A "row" is one remote test job queued on one slot of a build machine; a "union" is the merged-result check (the tree that main would have after the merge); "signed" is the signer's verdict that every required row at the PR head is green. Scratch folder (scripts, raw pulls, intermediate tables, outputs): `/tmp/claude-1000/-home-developer-src-example-observer/session-reference/scratchpad/perf/` (called `$S` below; it is on tmpfs and a reboot clears it). Machine-readable copies of every table: `reports/research_notes/Build train white paper/data/*.csv` (47 files, written by `$S/z_csv.py`).

## How were the figures derived, and what data exists for which dates?

### Takeaway
Git and GitHub cover the whole window (6 Oct 00:00 AEDT to 6 Dec 10:03 AEDT); the train's own logs on this machine cover only 14 Nov onward for launch counts and only 1 Dec onward for everything else, and row durations and exit codes exist locally for one 28-hour snapshot (1 Dec 23:01Z to 3 Dec 03:11Z). Every figure below names its source file, script, n and window.

### Cited Findings
- Main history: 4,249 first-parent commits on `origin/main` between 6 Oct 00:00 AEDT and the last local fetch (tip `revision-43602a761`, 6 Dec 09:17 AEDT); 4,217 carry a `(#N)` PR number, 4,220 were committed by GitHub's merge API, 29 were not (commits or merge commits pushed to main directly; the 20 sampled are dated 9 to 10 Nov). No fetch was run, so merges after the clone's last fetch are absent. — Source: `git -C ~/src/sample_project log origin/main --first-parent --date=iso-strict --since=2026-10-01` saved as `$S/main-log.tsv`; counted by `$S/a_throughput.py` (`$S/out-a-throughput.txt`).
- GitHub PR metadata: 4,409 merged PRs with `mergedAt` in the window (4,214 base main, 186 base integration, 9 other bases), pulled in 9 date slices of at most 582 PRs by one paged GraphQL search each (number, createdAt, mergedAt, additions, deletions, changedFiles, base, head oid, labels, mergedBy, commit count, head commit dates, merge commit, last force-push event, last ready-for-review event). Every slice returned exactly its `issueCount`. Plus 495 open PRs and 162 PRs closed unmerged since 14 Nov (head oid and draft flag). 15 `gh` calls in total (3 quota reads, 10 search pulls including one discarded test, 2 list pulls); GraphQL quota never read below 2,137 and core never below 3,574. — Source: `$S/pull-prs.sh`, raw JSON in `$S/gh/`; joined table `$S/pr-table.tsv` (written by `$S/c_leadtime.py`).
- Change type per PR comes from the file list of its squash commit on main (`git log --first-parent --numstat`, `$S/main-numstat.txt`), classified in this order: docs-only (every path under `Documentation/`, `docs/`, `reports/`, `.claude/`, `MCP-chrome-testing/`, `chat/design/`, or a `.md/.txt/` image file); test-only (all remaining paths are test paths: `backend/crates/*/tests|benches`, `frontend|chat/test|integration_test`, `e2e/`, `tests/`, `bench/`, `backend/fuzz/`); backend code (any other path under `backend/`); Flutter code (any other path under `frontend/`, `chat/`, `packages/`, the Dart tools); backend+Flutter (both); other (scripts, deploy, Rust tools outside `backend/`, key service, CI). — Source: `classify()` in `$S/a_load.py`.
- Train logs that carry only a time of day (`HH:MM:SSZ`) were dated by counting midnight roll-overs back from the file's mtime and re-pinning at every line that has an independent absolute time (a merge commit's time, a launch record's epoch). Check: 194 of 194 `AUTOMERGED` lines in `automerge.log` fall within 18 s of the merge commit's time; 153 of 153 chain launches in `chain-main.log` within 1 s of the launch record; `automerge-l9.log` (110 anchors) and `chain.log` (142) agree after anchoring (un-anchored, both were one day late). — Source: `$S/lib.py` (`dated_lines`, `dated_lines_anchored`), `$S/d0_dates.py`, `$S/d0b_dates.py`.
- Coverage of each local source (first to last record): `rr/*.launch.out` file names and mtimes 14 Nov to 6 Dec (18,872 files); `rr/launch/*.json` launch records 1 Dec 16:57Z to 5 Dec 23:16Z (10,543); `rr/automerge.log` 1 Dec 09:31Z to 5 Dec 23:18Z; `rr/automerge-l9.log` 1 Dec 13:38Z to 5 Dec 22:43Z; `rr/autocover.log` 2 Dec 02:08Z to 5 Dec 23:18Z; `rr/slot-mover.log` 1 Dec 17:08Z to 4 Dec 15:49Z (later rounds are in the systemd journal of unit `l6-slot-mover`, not analysed); `rr/main-tip-guard.log` 1 Dec 20:58Z to 5 Dec 23:22Z; `union/chain-main.log` 2 Dec 14:57Z to 5 Dec 23:04Z; `union/chain.log` 1 Dec 20:51Z to 5 Dec 22:50Z; `union/prune.log` 1 Dec 20:29Z to 5 Dec 22:20Z; `autosign-timer.log` 408 signer rounds 1 Dec 16:27Z to 5 Dec 22:43Z; `gated-ok/` 476 signer receipts from 1 Dec 13:16 AEDT; observer `checks.jsonl` 215 checks 1 Dec 13:36Z to 5 Dec 22:54Z; `sar-hourly.log` 19 samples per host 1 Dec 16:20Z to 4 Dec 09:20Z; `node_c-cpu.log` 1 Dec 09:45Z to 3 Dec 13:47Z; finished-row tables with durations `/var/tmp/l8-train-plan/data-rc/interim{1,2}.tsv` 3,013 rows started 1 Dec 23:01Z to 3 Dec 03:11Z. — Source: `$S/d0_dates.py` output; `$S/x_extract.py`; `find -printf` listing `$S/rr-files.tsv`.
- The build hosts used by the row runner, read from the `REMOTE-RUN requesting` line of each launch file: one older build host from 15 Nov to 1 Dec 14:47 AEDT (6,904 launch attempts), plus 121 attempts to two other addresses on 15 and 18 Nov; the two 96-core interim hosts first used 1 Dec 12:59 AEDT (5,702 and 5,825 attempts to 6 Dec); a third interim host carried 200 attempts on 2 Dec only. — Source: one `grep -m1` pass over `rr/*.launch.out` (`$S/launch-hosts.txt`), tabulated by `$S/g_hosts.py` (`$S/out-g-hosts.txt`, per-day counts 15 Nov to 6 Dec; host addresses are not printed).

### Inferences
- "The train" is three successive arrangements inside the window, and only the third left logs on this machine: (A) 6 Oct to 13 Nov, no row runner (GitHub CI plus direct merges); (B) from 14-15 Nov a row runner on one build host, and from 18 Nov PRs labelled `train2` (the second train, whose daemon and logs live on another host); (C) from 1 Dec the two 96-core hosts, the signer and the two merge loops analysed here.

### Gaps
- Nothing local records train2's own queue, checks or merges (its daemon host was not read: no ssh allowed). The `train2` label marks registration, not that train2 performed the merge.
- Row logs live on the build hosts. After the 3 Dec 03:11Z snapshot there is no local record of when a row started, when it ended or its exit code, except through the signer's verdict text and the union status files.
- The scratch folder is on tmpfs. If the scripts must survive a reboot they need copying to a durable place (not done: the assignment limited writes to the notes file, the data folder and the scratch folder).

## 1. Throughput: how many PRs merge to main per day and per week, and how many of them does the train's merge loop make?

### Takeaway
Main received 4,249 merges in 61.4 days (mean 69.4 a day over 61 complete days, median 53, range 0 to 273); the train's merge loop made 178 of the 291 main merges from 1 to 6 Dec (61%) and none before 1 Dec, when it started. The week of 30 Nov was the slowest full-activity week (350 merges, 50.0 a day) apart from the near-idle week of 19 Oct (45).

### Cited Findings
- Per-day merges to main over the 61 complete AEDT days 6 Oct to 5 Dec: mean 69.4, median 53, p10 6, p90 142, min 0 (26 Oct), max 273 (8 Nov). Median interval between consecutive merges 4.4 min, p90 45.7 min, p99 199.9 min (n=4,248 intervals). — Source: `$S/main-log.tsv` → `$S/a_throughput.py`; CSV `merges_per_day.csv`.
- Per week (Mon to Sun, AEDT; first week has 6 days in the window, last week ends Sun 6 Dec 10:03):

| week starting (Mon, AEDT) | days in window | merges to main | per day | by train merge loop | other | merges to integration | by chat merge loop |
|---|---|---|---|---|---|---|---|
| 2026-10-05 | 6 | 420 | 70.0 | 0 | 420 | 0 | 0 |
| 2026-10-12 | 7 | 569 | 81.3 | 0 | 569 | 0 | 0 |
| 2026-10-19 | 7 | 45 | 6.4 | 0 | 45 | 0 | 0 |
| 2026-10-26 | 7 | 536 | 76.6 | 0 | 536 | 0 | 0 |
| 2026-11-02 | 7 | 629 | 89.9 | 0 | 629 | 0 | 0 |
| 2026-11-09 | 7 | 619 | 88.4 | 0 | 619 | 0 | 0 |
| 2026-11-16 | 7 | 507 | 72.4 | 0 | 507 | 0 | 0 |
| 2026-11-23 | 7 | 574 | 82.0 | 0 | 574 | 0 | 0 |
| 2026-11-30 | 7 | 350 | 50.0 | 178 | 172 | 186 | 126 |

- Per day (the two right-hand columns are PRs merged to the integration branch, by GitHub `mergedAt`):

| day (AEDT) | dow | merges to main | by train merge loop | other | merges to integration branch (PRs) | of them by chat merge loop |
|---|---|---|---|---|---|---|
| 2026-10-06 | Tue | 91 | 0 | 91 | 0 | 0 |
| 2026-10-07 | Wed | 106 | 0 | 106 | 0 | 0 |
| 2026-10-08 | Thu | 35 | 0 | 35 | 0 | 0 |
| 2026-10-09 | Fri | 138 | 0 | 138 | 0 | 0 |
| 2026-10-10 | Sat | 48 | 0 | 48 | 0 | 0 |
| 2026-10-11 | Sun | 2 | 0 | 2 | 0 | 0 |
| 2026-10-12 | Mon | 196 | 0 | 196 | 0 | 0 |
| 2026-10-13 | Tue | 159 | 0 | 159 | 0 | 0 |
| 2026-10-14 | Wed | 46 | 0 | 46 | 0 | 0 |
| 2026-10-15 | Thu | 33 | 0 | 33 | 0 | 0 |
| 2026-10-16 | Fri | 38 | 0 | 38 | 0 | 0 |
| 2026-10-17 | Sat | 35 | 0 | 35 | 0 | 0 |
| 2026-10-18 | Sun | 62 | 0 | 62 | 0 | 0 |
| 2026-10-19 | Mon | 5 | 0 | 5 | 0 | 0 |
| 2026-10-20 | Tue | 6 | 0 | 6 | 0 | 0 |
| 2026-10-21 | Wed | 12 | 0 | 12 | 0 | 0 |
| 2026-10-22 | Thu | 10 | 0 | 10 | 0 | 0 |
| 2026-10-23 | Fri | 2 | 0 | 2 | 0 | 0 |
| 2026-10-24 | Sat | 7 | 0 | 7 | 0 | 0 |
| 2026-10-25 | Sun | 3 | 0 | 3 | 0 | 0 |
| 2026-10-26 | Mon | 0 | 0 | 0 | 0 | 0 |
| 2026-10-27 | Tue | 26 | 0 | 26 | 0 | 0 |
| 2026-10-28 | Wed | 118 | 0 | 118 | 0 | 0 |
| 2026-10-29 | Thu | 107 | 0 | 107 | 0 | 0 |
| 2026-10-30 | Fri | 93 | 0 | 93 | 0 | 0 |
| 2026-10-31 | Sat | 48 | 0 | 48 | 0 | 0 |
| 2026-11-01 | Sun | 144 | 0 | 144 | 0 | 0 |
| 2026-11-02 | Mon | 62 | 0 | 62 | 0 | 0 |
| 2026-11-03 | Tue | 3 | 0 | 3 | 0 | 0 |
| 2026-11-04 | Wed | 27 | 0 | 27 | 0 | 0 |
| 2026-11-05 | Thu | 8 | 0 | 8 | 0 | 0 |
| 2026-11-06 | Fri | 44 | 0 | 44 | 0 | 0 |
| 2026-11-07 | Sat | 212 | 0 | 212 | 0 | 0 |
| 2026-11-08 | Sun | 273 | 0 | 273 | 0 | 0 |
| 2026-11-09 | Mon | 179 | 0 | 179 | 0 | 0 |
| 2026-11-10 | Tue | 111 | 0 | 111 | 0 | 0 |
| 2026-11-11 | Wed | 28 | 0 | 28 | 0 | 0 |
| 2026-11-12 | Thu | 79 | 0 | 79 | 0 | 0 |
| 2026-11-13 | Fri | 84 | 0 | 84 | 0 | 0 |
| 2026-11-14 | Sat | 85 | 0 | 85 | 0 | 0 |
| 2026-11-15 | Sun | 53 | 0 | 53 | 0 | 0 |
| 2026-11-16 | Mon | 87 | 0 | 87 | 0 | 0 |
| 2026-11-17 | Tue | 92 | 0 | 92 | 0 | 0 |
| 2026-11-18 | Wed | 83 | 0 | 83 | 0 | 0 |
| 2026-11-19 | Thu | 73 | 0 | 73 | 0 | 0 |
| 2026-11-20 | Fri | 89 | 0 | 89 | 0 | 0 |
| 2026-11-21 | Sat | 46 | 0 | 46 | 0 | 0 |
| 2026-11-22 | Sun | 37 | 0 | 37 | 0 | 0 |
| 2026-11-23 | Mon | 139 | 0 | 139 | 0 | 0 |
| 2026-11-24 | Tue | 142 | 0 | 142 | 0 | 0 |
| 2026-11-25 | Wed | 104 | 0 | 104 | 0 | 0 |
| 2026-11-26 | Thu | 39 | 0 | 39 | 0 | 0 |
| 2026-11-27 | Fri | 63 | 0 | 63 | 0 | 0 |
| 2026-11-28 | Sat | 39 | 0 | 39 | 0 | 0 |
| 2026-11-29 | Sun | 48 | 0 | 48 | 0 | 0 |
| 2026-11-30 | Mon | 59 | 0 | 59 | 20 | 0 |
| 2026-12-01 | Tue | 46 | 10 | 36 | 44 | 8 |
| 2026-12-02 | Wed | 89 | 77 | 12 | 67 | 63 |
| 2026-12-03 | Thu | 36 | 32 | 4 | 27 | 27 |
| 2026-12-04 | Fri | 29 | 8 | 21 | 15 | 15 |
| 2026-12-05 | Sat | 73 | 34 | 39 | 8 | 8 |
| 2026-12-06 | Sun | 18 | 17 | 1 | 5 | 5 |

- Merge-loop share on main: 178 `AUTOMERGED … -> main` lines in `rr/automerge.log`, all 178 found on main's first-parent history; first one 1 Dec 21:45 AEDT. By day: 1 Dec 10 of 46, 2 Dec 77 of 89, 3 Dec 32 of 36, 4 Dec 8 of 29, 5 Dec 34 of 73, 6 Dec (to 10:03) 17 of 18. — Source: `rr/automerge.log` matched by merge sha to `$S/main-log.tsv` in `$S/a_throughput.py`.
- Integration branch: 186 PRs merged 30 Nov to 6 Dec; 126 by a merge loop (16 by `automerge.log` on 1 to 2 Dec before the chat loop had its own log, 110 by `automerge-l9.log`); the 60 others are the 20 of 30 Nov and 36 of 1 Dec before the loops, plus 4 on 2 Dec. — Source: `$S/gh/prs-*.jsonl` (base `integration/ExampleOrg-agents`) and the two merge-loop logs, `$S/a_throughput.py`.
- Labels on merged PRs in the window: `train2` 744 (base main 742, first merged 18 Nov 16:46 AEDT, last 6 Dec 07:46 AEDT; by week of merge 214, 487, 41), `gtc27` 66, `train-hold` 52, `release-30` 48. — Source: `$S/c_leadtime.py` (`$S/out-c-leadtime.txt`).
- GitHub's `mergedBy` does not separate routes: two accounts merged every main PR (3,667 and 547), and all 178 merge-loop merges and all 728 non-loop `train2`-labelled merges are under the larger one. — Source: `$S/c_leadtime.py`.
- Merges by hour of day (AEDT), whole window, show no night trough: the lowest hour (23:00) has 131 merges and the highest (11:00) 248. — Source: `$S/a_throughput.py`.

### Inferences
- From 4 Dec the loop's share fell (8 of 29, then 34 of 73): on those days `rr/main-tip-guard.log` recorded 41 and 33 `GUARD HOLD … FOREIGN-TIP` lines (a commit on main that the loop did not make), against 4 and 1 on 2 and 3 Dec. Non-loop merges continued after the operator's 3 Dec order that only the train merge to main (recorded in the observer's memory note `build-train-halve-cost.md`).
- Throughput is driven by the fleet's output and by release cuts as much as by the train: the daily count swings between 2 and 273 with no train change.

### Gaps
- Before 1 Dec the split "train merge versus other" cannot be made: train2 left no local merge log and GitHub records the same account for every route.
- The cause of the 19 to 26 Oct lull (45 merges in the week, one zero day) was not investigated; no train existed then.

## 2. Lead time: how long does a PR take from creation, and from its last push, to merge?

### Takeaway
Across 4,214 PRs merged to main, created→merged has median 1.89 h (p90 84.4 h, p99 463.7 h) and head-commit→merged median 1.10 h (p90 9.27 h, p99 84.1 h). Head-commit→merged was 0.65 h at the median before any train (6 Oct to 13 Nov), 2.98 h for `train2`-labelled PRs (18 to 30 Nov) and 2.85 h for the December merge loop's PRs, whose p90 (14.0 h) is half train2's (27.4 h).

### Cited Findings
- Definitions: created→merged = `createdAt`→`mergedAt`; ready→merged = last `ReadyForReviewEvent` (1,521 PRs have one), else `createdAt`; head commit→merged = `committedDate` of the PR's last commit→`mergedAt`; last push→merged = the later of that commit date and the last `HeadRefForcePushedEvent` (1,262 PRs have one). No head commit is dated after its merge. Hours throughout. — Source: `$S/gh/prs-*.jsonl` → `$S/c_leadtime.py` → `$S/out-c-leadtime.txt`; CSV `lead_time_*.csv`.
- Whole window:

| group | n | created→merged p50 (h) | p75 | p90 | p99 | ready→merged p50 | p75 | p90 | p99 | head commit→merged p50 | p75 | p90 | p99 | last push→merged p50 | p75 | p90 | p99 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 4214 | 1.89 | 10.9 | 84.4 | 463.7 | 0.45 | 3.73 | 22.1 | 325.9 | 1.10 | 3.62 | 9.27 | 84.1 | 1.08 | 3.57 | 9.18 | 84.0 |

- By week of merge:

| group | n | created→merged p50 (h) | p75 | p90 | p99 | ready→merged p50 | p75 | p90 | p99 | head commit→merged p50 | p75 | p90 | p99 | last push→merged p50 | p75 | p90 | p99 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-10-05 | 420 | 0.44 | 1.97 | 6.09 | 69.9 | 0.22 | 0.58 | 1.72 | 10.3 | 0.29 | 0.72 | 1.99 | 6.46 | 0.29 | 0.70 | 1.98 | 6.46 |
| 2026-10-12 | 569 | 3.86 | 22.1 | 320.9 | 441.3 | 0.04 | 2.52 | 37.2 | 372.4 | 1.43 | 4.94 | 10.8 | 79.6 | 1.35 | 4.76 | 10.8 | 79.6 |
| 2026-10-19 | 45 | 0.05 | 0.07 | 0.27 | 8.39 | 0.05 | 0.06 | 0.18 | 2.42 | 0.07 | 0.12 | 0.55 | 8.25 | 0.07 | 0.12 | 0.55 | 8.25 |
| 2026-10-26 | 535 | 6.46 | 87.3 | 393.3 | 795.0 | 0.07 | 0.77 | 24.6 | 377.3 | 1.90 | 6.40 | 17.4 | 212.6 | 1.89 | 6.31 | 17.4 | 212.6 |
| 2026-11-02 | 626 | 0.59 | 3.58 | 140.6 | 643.4 | 0.07 | 1.14 | 5.25 | 64.6 | 0.35 | 1.55 | 5.37 | 62.8 | 0.33 | 1.54 | 5.36 | 62.8 |
| 2026-11-09 | 592 | 0.74 | 3.00 | 7.80 | 20.8 | 0.39 | 2.14 | 6.06 | 17.0 | 0.55 | 1.80 | 4.34 | 12.5 | 0.55 | 1.78 | 4.34 | 12.5 |
| 2026-11-16 | 506 | 1.63 | 6.90 | 16.0 | 43.8 | 1.56 | 5.13 | 14.0 | 41.2 | 1.29 | 2.89 | 5.91 | 19.8 | 1.29 | 2.89 | 5.91 | 19.8 |
| 2026-11-23 | 574 | 9.43 | 50.2 | 92.6 | 157.8 | 4.45 | 46.6 | 87.0 | 157.8 | 3.56 | 8.47 | 35.3 | 129.7 | 3.54 | 8.47 | 35.3 | 129.7 |
| 2026-11-30 | 347 | 5.30 | 14.4 | 211.4 | 271.8 | 3.78 | 10.4 | 194.5 | 269.5 | 1.44 | 5.03 | 10.4 | 56.4 | 1.44 | 5.03 | 10.3 | 56.4 |

- By change type (whole window):

| group | n | created→merged p50 (h) | p75 | p90 | p99 | ready→merged p50 | p75 | p90 | p99 | head commit→merged p50 | p75 | p90 | p99 | last push→merged p50 | p75 | p90 | p99 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| other (scripts, deploy, tools, CI) | 1250 | 1.60 | 7.51 | 53.5 | 416.2 | 0.60 | 3.53 | 15.2 | 316.2 | 1.03 | 3.40 | 8.73 | 79.9 | 1.02 | 3.40 | 8.49 | 75.1 |
| backend code | 1222 | 5.82 | 32.4 | 185.2 | 785.6 | 1.14 | 7.73 | 42.7 | 331.0 | 2.04 | 5.19 | 11.8 | 86.7 | 1.98 | 5.05 | 11.7 | 86.7 |
| docs-only | 793 | 0.44 | 2.93 | 22.8 | 287.4 | 0.20 | 1.37 | 6.59 | 266.4 | 0.23 | 1.41 | 3.89 | 27.9 | 0.23 | 1.40 | 3.89 | 27.9 |
| flutter code | 430 | 0.30 | 6.32 | 57.5 | 419.6 | 0.07 | 1.97 | 35.3 | 320.3 | 0.25 | 2.47 | 12.0 | 74.4 | 0.24 | 2.46 | 12.0 | 74.1 |
| test-only | 376 | 1.88 | 7.47 | 49.0 | 477.1 | 0.48 | 2.24 | 9.24 | 197.2 | 1.21 | 4.86 | 10.4 | 196.2 | 1.19 | 4.81 | 10.3 | 196.2 |
| backend+flutter | 142 | 8.16 | 42.6 | 133.7 | 422.5 | 2.76 | 20.8 | 84.3 | 358.8 | 2.05 | 4.95 | 11.6 | 108.7 | 1.96 | 4.95 | 11.6 | 108.6 |
| empty | 1 | 3.67 | 3.67 | 3.67 | 3.67 | 0.00 | 0.00 | 0.00 | 0.00 | 3.68 | 3.68 | 3.68 | 3.68 | 3.68 | 3.68 | 3.68 | 3.68 |

- Change mix and size: 

| type | n | share | median files | median lines changed |
|---|---|---|---|---|
| other (scripts, deploy, tools, CI) | 1250 | 29.7% | 4 | 145 |
| backend code | 1222 | 29.0% | 8 | 491 |
| docs-only | 793 | 18.8% | 3 | 47 |
| flutter code | 430 | 10.2% | 8 | 252 |
| test-only | 376 | 8.9% | 3 | 102 |
| backend+flutter | 142 | 3.4% | 21 | 1202 |
| empty | 1 | 0.0% | 1 | 2 |

- By change type and period (A = 6 Oct to 13 Nov, B = 14 to 30 Nov, C = 1 to 6 Dec):

| group | n | created→merged p50 (h) | p75 | p90 | p99 | ready→merged p50 | p75 | p90 | p99 | head commit→merged p50 | p75 | p90 | p99 | last push→merged p50 | p75 | p90 | p99 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A 6 Oct-13 Nov / backend code | 791 | 4.01 | 37.3 | 346.5 | 803.9 | 0.04 | 1.83 | 11.2 | 362.4 | 1.37 | 4.16 | 10.8 | 71.8 | 1.31 | 3.92 | 10.7 | 71.4 |
| A 6 Oct-13 Nov / backend+flutter | 89 | 4.93 | 16.0 | 286.8 | 469.3 | 0.91 | 5.84 | 45.0 | 362.4 | 0.98 | 2.88 | 7.89 | 59.7 | 0.89 | 2.88 | 7.89 | 59.7 |
| A 6 Oct-13 Nov / docs-only | 463 | 0.21 | 1.58 | 9.81 | 370.7 | 0.08 | 0.33 | 1.51 | 61.6 | 0.19 | 0.75 | 4.26 | 54.4 | 0.19 | 0.74 | 4.24 | 54.4 |
| A 6 Oct-13 Nov / empty | 1 | 3.67 | 3.67 | 3.67 | 3.67 | 0.00 | 0.00 | 0.00 | 0.00 | 3.68 | 3.68 | 3.68 | 3.68 | 3.68 | 3.68 | 3.68 | 3.68 |
| A 6 Oct-13 Nov / flutter code | 296 | 0.06 | 1.05 | 11.6 | 428.5 | 0.05 | 0.21 | 2.93 | 357.3 | 0.07 | 0.52 | 2.57 | 14.7 | 0.07 | 0.52 | 2.51 | 14.7 |
| A 6 Oct-13 Nov / other (scripts, deploy, tools, CI) | 690 | 1.43 | 7.95 | 90.4 | 424.7 | 0.23 | 1.60 | 10.5 | 333.4 | 0.80 | 3.17 | 8.08 | 63.9 | 0.80 | 3.14 | 7.96 | 63.9 |
| A 6 Oct-13 Nov / test-only | 319 | 1.24 | 6.05 | 43.1 | 497.3 | 0.32 | 1.20 | 6.25 | 192.7 | 0.96 | 3.51 | 7.69 | 198.8 | 0.94 | 3.51 | 7.68 | 198.8 |
| B 14-30 Nov / backend code | 379 | 10.6 | 34.7 | 86.6 | 137.3 | 6.82 | 30.8 | 82.8 | 135.1 | 3.28 | 6.55 | 14.3 | 96.7 | 3.27 | 6.55 | 14.3 | 96.7 |
| B 14-30 Nov / backend+flutter | 44 | 29.3 | 77.2 | 114.1 | 203.5 | 22.7 | 76.2 | 100.0 | 203.5 | 4.07 | 7.34 | 52.4 | 132.7 | 4.07 | 7.34 | 52.4 | 132.6 |
| B 14-30 Nov / docs-only | 249 | 0.97 | 2.69 | 15.4 | 193.1 | 0.92 | 2.49 | 9.78 | 193.1 | 0.62 | 2.08 | 3.41 | 14.6 | 0.62 | 2.08 | 3.41 | 14.6 |
| B 14-30 Nov / flutter code | 108 | 7.53 | 40.2 | 71.7 | 214.0 | 1.90 | 31.6 | 66.6 | 214.0 | 3.98 | 13.9 | 43.0 | 84.4 | 3.98 | 13.9 | 43.0 | 84.4 |
| B 14-30 Nov / other (scripts, deploy, tools, CI) | 464 | 1.68 | 5.58 | 31.1 | 185.0 | 1.47 | 4.69 | 30.4 | 185.0 | 1.27 | 3.45 | 9.76 | 108.2 | 1.27 | 3.44 | 9.76 | 108.2 |
| B 14-30 Nov / test-only | 33 | 5.15 | 9.61 | 91.9 | 169.5 | 1.67 | 6.62 | 91.9 | 169.5 | 3.66 | 8.40 | 15.1 | 163.3 | 3.66 | 8.40 | 15.0 | 163.3 |
| C 1-6 Dec / backend code | 52 | 5.81 | 10.9 | 17.2 | 74.5 | 5.11 | 8.85 | 15.9 | 71.6 | 3.79 | 6.19 | 8.62 | 42.5 | 3.79 | 6.18 | 8.58 | 42.5 |
| C 1-6 Dec / backend+flutter | 9 | 9.13 | 16.2 | 73.2 | 216.1 | 5.65 | 9.13 | 60.1 | 214.8 | 3.72 | 6.10 | 9.95 | 12.9 | 3.72 | 6.10 | 9.95 | 12.9 |
| C 1-6 Dec / docs-only | 81 | 8.58 | 219.0 | 249.5 | 275.4 | 2.73 | 191.0 | 249.5 | 275.4 | 0.70 | 2.26 | 4.28 | 30.9 | 0.70 | 2.26 | 4.28 | 30.9 |
| C 1-6 Dec / flutter code | 26 | 5.73 | 38.2 | 231.3 | 309.2 | 5.73 | 28.4 | 225.9 | 232.7 | 2.70 | 6.08 | 25.3 | 76.5 | 2.69 | 6.08 | 25.3 | 76.5 |
| C 1-6 Dec / other (scripts, deploy, tools, CI) | 96 | 3.23 | 9.22 | 16.6 | 68.2 | 2.81 | 8.08 | 15.2 | 68.2 | 2.25 | 5.19 | 8.82 | 31.9 | 2.24 | 5.19 | 8.82 | 31.9 |
| C 1-6 Dec / test-only | 24 | 10.6 | 13.1 | 34.1 | 56.7 | 9.18 | 10.6 | 23.9 | 55.7 | 10.1 | 11.6 | 22.0 | 56.5 | 10.0 | 11.4 | 21.8 | 56.5 |

- By merge route and period ("l6 merge loop" = merge sha logged by `automerge.log`; "train2 label" = labelled and not merged by the loop; "other" = neither):

| group | n | created→merged p50 (h) | p75 | p90 | p99 | ready→merged p50 | p75 | p90 | p99 | head commit→merged p50 | p75 | p90 | p99 | last push→merged p50 | p75 | p90 | p99 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A 6 Oct-13 Nov / other | 2649 | 1.21 | 8.38 | 116.2 | 502.1 | 0.10 | 1.14 | 7.73 | 352.7 | 0.65 | 2.63 | 7.66 | 73.1 | 0.62 | 2.61 | 7.40 | 72.3 |
| B 14-30 Nov / other | 561 | 0.72 | 3.98 | 13.7 | 221.4 | 0.51 | 3.32 | 10.4 | 221.4 | 0.62 | 2.57 | 4.79 | 13.6 | 0.62 | 2.57 | 4.79 | 13.6 |
| B 14-30 Nov / train2 label | 716 | 7.55 | 39.6 | 85.1 | 172.9 | 4.01 | 34.9 | 81.9 | 170.0 | 2.98 | 7.77 | 27.4 | 110.0 | 2.95 | 7.77 | 27.4 | 110.0 |
| C 1-6 Dec / l6 merge loop | 178 | 6.71 | 29.5 | 234.3 | 277.9 | 4.55 | 19.2 | 232.1 | 274.3 | 2.85 | 6.77 | 14.0 | 61.5 | 2.84 | 6.77 | 13.6 | 61.5 |
| C 1-6 Dec / other | 98 | 4.16 | 10.7 | 16.4 | 134.9 | 2.86 | 7.84 | 12.9 | 20.6 | 1.06 | 3.76 | 6.10 | 13.6 | 1.06 | 3.75 | 6.09 | 13.6 |
| C 1-6 Dec / train2 label | 12 | 7.30 | 10.6 | 11.8 | 118.3 | 5.19 | 8.17 | 9.50 | 10.2 | 4.44 | 6.75 | 10.0 | 11.7 | 4.43 | 6.75 | 10.0 | 11.7 |

- Integration branch, 186 PRs (30 Nov to 6 Dec): created→merged median 5.04 h, p90 20.8 h; head commit→merged median 1.84 h, p75 6.13 h, p90 12.8 h, p99 21.9 h. — Source: same script.
- Rework signals by week (commits per PR and force-pushes):

| week | n | median commits | share force-pushed | median force-pushes (if any) | p90 force-pushes |
|---|---|---|---|---|---|
| 2026-10-05 | 420 | 1 | 28% | 2 | 2 |
| 2026-10-12 | 569 | 1 | 43% | 2 | 4 |
| 2026-10-19 | 45 | 1 | 2% | 1 | 0 |
| 2026-10-26 | 535 | 2 | 43% | 2 | 4 |
| 2026-11-02 | 626 | 1 | 25% | 1 | 2 |
| 2026-11-09 | 592 | 1 | 19% | 1 | 1 |
| 2026-11-16 | 506 | 2 | 24% | 1 | 2 |
| 2026-11-23 | 574 | 3 | 29% | 1 | 2 |
| 2026-11-30 | 347 | 2 | 35% | 1 | 2 |

### Inferences
- The docs-only path lost its speed advantage on created→merged in December (median 0.21 h in period A, 8.58 h in C, p75 219 h) while its head-commit→merged stayed short (0.70 h): old documentation PRs were being merged in bulk, so the creation-based figure measures backlog age, not train time. Head-commit→merged is the better train metric.
- Test-only PRs were the slowest class in December (head commit→merged median 10.1 h, n=24), consistent with the whole-crate test rows being the longest rows (section 3).

### Gaps
- Head commit date is the commit's own committer date, not the time GitHub received the push; a commit made long before its push overstates the interval. `pushedDate` is no longer served by GitHub and check-suite times were not pulled (they need a per-commit connection).
- Draft time is inside created→merged; ready→merged removes it only for the 36% of PRs with a ready-for-review event.
- No per-PR split of the lead time into "waiting for the author" and "waiting for the train" exists outside 1 to 6 Dec (section 3).

## 3. Train-internal timing: where does the time go between a push and the merge?

### Takeaway
For the 194 changes the main loop merged (1 to 6 Dec), head commit→signed had median 74 min (p90 380) and signed→merged median 24 min (p90 351, max 3,271); for the 131 never held by a hold label, signed→merged was 7 min at the median and 122 at p90. A merged-result check took 49 min at the median from launch to a recorded pass (p90 72), and in the one 28-hour window with durations a row waited 9.7 min at the median (p90 77, p99 190) and ran 11.0 min (p90 55).

### Cited Findings
- Main merge loop, 194 `AUTOMERGED` changes (178 to main, 16 early ones to integration), 1 Dec 09:31Z to 5 Dec 23:18Z; "signed" = the earlier of the head's first `SIGN` verdict in `autosign-timer.log` and the mtime of its receipt `gated-ok/<head>`; minutes:

| interval | n | p50 | p75 | p90 | p99 | max |
|---|---|---|---|---|---|---|
| first SIGN in signer log (same head) → merged | 104 | 152 | 298 | 485 | 3047 | 3266 |
| signer receipt file mtime (gated-ok/<head>) → merged | 194 | 22 | 148 | 342 | 3038 | 3271 |
| signed (earlier of the two) → merged | 194 | 24 | 172 | 351 | 3039 | 3271 |
| first line about the PR in the merge-loop log → merged | 194 | 20 | 157 | 345 | 3055 | 4898 |
| last hold-label refusal → merged (PRs that were held) | 51 | 103 | 135 | 195 | 305 | 330 |
| signed → merged, PRs never refused for a hold label | 131 | 7 | 51 | 122 | 204 | 217 |
| signed → merged, PRs refused for a hold label at least once | 63 | 226 | 386 | 1617 | 3132 | 3271 |
| head commit → signed | 194 | 74 | 199 | 380 | 1758 | 4923 |
| UNION-OK first logged → merged | 94 | 1 | 1 | 1 | 9 | 13 |
| head commit → merged (same PRs) | 194 | 148 | 367 | 749 | 3521 | 4976 |

- Signed→merged on main by day of merge:

| day merged (AEDT) | n with sign time | p50 | p75 | p90 | p99 | max | of the day's merges, n once held by label |
|---|---|---|---|---|---|---|---|
| 2026-12-01 | 18 | 3 | 50 | 54 | 156 | 176 | 0 |
| 2026-12-02 | 85 | 5 | 13 | 24 | 118 | 144 | 4 |
| 2026-12-03 | 32 | 243 | 336 | 442 | 485 | 488 | 28 |
| 2026-12-04 | 8 | 88 | 186 | 675 | 1589 | 1691 | 7 |
| 2026-12-05 | 34 | 152 | 223 | 3017 | 3197 | 3271 | 19 |
| 2026-12-06 | 17 | 99 | 202 | 364 | 601 | 646 | 5 |

- Signed→merged on main by change type:

| type | n | p50 | p75 | p90 | p99 | max |
|---|---|---|---|---|---|---|
| other (scripts, deploy, tools, CI) | 56 | 43 | 151 | 243 | 2151 | 3006 |
| docs-only | 50 | 8 | 21 | 146 | 1871 | 3047 |
| backend code | 37 | 56 | 155 | 246 | 1610 | 1626 |
| test-only | 23 | 325 | 428 | 486 | 3035 | 3039 |
| flutter code | 20 | 31 | 219 | 481 | 2971 | 3271 |
| backend+flutter | 8 | 28 | 74 | 93 | 127 | 130 |

- Integration merge loop, 110 changes (2 to 6 Dec AEDT): signed→merged median 57 min, p75 118, p90 250, max 543; head commit→signed median 114, p90 845; head commit→merged median 272, p90 919. By day the median was 18 (2 Dec), 155 (3 Dec), 48, 60, 55. — Source: `rr/automerge-l9.log`, `gated-ok/`, `autosign-timer.log` → `$S/d1_merge.py` (`$S/out-d1-merge.txt`).
- Once a union pass is logged the merge follows at once: `UNION-OK`→merged median 1 min, p99 9 (main, n=94) and median 0, p99 21 (integration, n=90). — Source: same.
- Signer: 408 rounds; a round graded a median of 88 ready PRs on 2 Dec rising to 166 on 6 Dec and took 5.4 min at the median on 2 Dec rising to 11.8 on 6 Dec; round start to round start median 10 min, p90 29. Of 943 PR heads graded (461 base main, 482 integration), 328 (35%) reached `SIGN`; first graded→first `SIGN` median 82 min, p75 284, p90 691; 76 were signed in the first round that saw them. — Source: `autosign-timer.log` → `$S/x_extract.py` → `$S/d4_util.py` (`$S/out-d4-util.txt`).
- Union (merged-result) check, 592 launch records 1 Dec 17:43Z to 5 Dec 23:04Z; launch→`PASS` written to `union/<tree>` (includes the wait for the slot and the status poll), minutes:

| kind | n | p50 | p75 | p90 | p99 | max |
|---|---|---|---|---|---|---|
| single union (tip + one change) | 81 | 49 | 56 | 64 | 129 | 179 |
| all | 254 | 49 | 60 | 72 | 188 | 333 |
| cancelled: launch→cancel | 165 | 14 | 30 | 43 | 64 | 88 |
| chained union | 123 | 50 | 61 | 71 | 89 | 97 |
| tip check (integration tip) | 50 | 41 | 56 | 138 | 298 | 333 |

- Union run time proper, from the finished-row table (113 union rows, 1 Dec 23:01Z to 3 Dec 03:11Z): median 28.8 min, p90 52.9, max 80; their queue wait median 0.5 min, p90 17.2, max 116. — Source: `/var/tmp/l8-train-plan/data-rc/interim{1,2}.tsv` → `$S/d3_rows.py` (`$S/out-d3-rows.txt`).
- Row queue wait (log file birth→`REMOTE-RUN START`), 3,013 finished rows, 46 slots on two hosts, 1 Dec 23:01Z to 3 Dec 03:11Z, minutes; 49% of rows waited over 10 min and 14% over 60:

|  | n | p50 | p75 | p90 | p99 | max | mean |
|---|---|---|---|---|---|---|---|
| wait, all rows | 3013 | 9.7 | 35.2 | 76.9 | 190.2 | 321 | 26.4 |
| wait, cover row (other gates) | 1392 | 13.5 | 45.1 | 92.1 | 187.9 | 321 | 31.3 |
| wait, lane's own row | 698 | 9.0 | 32.6 | 71.3 | 211.3 | 288 | 25.6 |
| wait, gated feature row | 327 | 10.9 | 35.7 | 67.1 | 188.3 | 203 | 26.1 |
| wait, other named row | 190 | 2.5 | 17.3 | 38.5 | 115.8 | 207 | 13.9 |
| wait, vector security suites | 134 | 3.7 | 33.1 | 68.5 | 170.9 | 193 | 22.8 |
| wait, merged-result check (union) | 113 | 0.5 | 9.2 | 17.2 | 64.3 | 116 | 6.9 |
| wait, whole-backend tests-lane | 97 | 12.5 | 37.2 | 65.9 | 157.7 | 181 | 25.5 |
| wait, release proof | 62 | 0.5 | 10.7 | 36.9 | 79.5 | 92 | 9.6 |

- Row run time, same rows, minutes:

|  | n | p50 | p75 | p90 | p99 | max | mean |
|---|---|---|---|---|---|---|---|
| run, all rows | 3013 | 11.0 | 21.8 | 54.7 | 148.0 | 276 | 20.3 |
| run, cover row (other gates) | 1392 | 7.0 | 16.3 | 22.0 | 95.7 | 276 | 11.8 |
| run, lane's own row | 698 | 13.1 | 24.7 | 39.7 | 63.7 | 101 | 17.1 |
| run, gated feature row | 327 | 8.3 | 14.6 | 38.4 | 121.0 | 185 | 15.3 |
| run, other named row | 190 | 11.4 | 25.9 | 63.4 | 195.4 | 205 | 26.1 |
| run, vector security suites | 134 | 64.9 | 76.7 | 88.0 | 162.5 | 201 | 69.6 |
| run, merged-result check (union) | 113 | 28.8 | 44.8 | 52.9 | 67.3 | 80 | 26.0 |
| run, whole-backend tests-lane | 97 | 112.8 | 137.1 | 148.7 | 179.6 | 211 | 94.6 |
| run, release proof | 62 | 19.1 | 38.0 | 55.1 | 71.3 | 72 | 24.4 |

- Rows per commit, same table: 3,013 rows on 887 commits = 3.40 per commit (median 1, p90 10, max 22). First row queued→last row finished per commit: median 52 min, p90 305, max 986. Cover rows: 1,543 rows on 234 (PR, commit) heads, 7 rows per head at the median; first queued→last finished median 105 min (p90 275) for a median 107 slot-minutes of work (p90 225); per PR over all its commits (n=173) 157 min for 139 slot-minutes. — Source: `$S/d3_rows.py`, `$S/f_recheck.py`.
- Launch records 1 to 6 Dec (10,543 launches, 2,505 commits, 546 PR numbers): 4.93 launches per commit excluding unions (median 2, p90 14, max 48); a PR had rows on a median of 2 different head commits (p90 5, max 16) and a median of 9 launches (p90 40, max 131). — Source: `rr/launch/*.json` → `$S/launch-records.tsv` → `$S/d3_rows.py`.
- Superseded heads, by launches (1 to 6 Dec; PR state read 6 Dec): 33.1% of launches were on a commit that is no longer the head of a still-open PR, 15.7% on an earlier commit of a since-merged PR, 14.5% on the commit that merged, 12.6% on the current head of an open PR, 14.8% carry no PR number, 5.5% are unions, 3.0% belong to PRs closed unmerged. For since-merged PRs alone, 1,654 of 3,180 launches (52.0%) were on a superseded commit; 91 of those (6%) were queued after the final head's commit time. — Source: same, joined to `$S/pr-table.tsv`, `$S/gh/open-prs.json`, `$S/gh/closed-unmerged-prs.json`.
- Superseded heads, by slot-hours (1 Dec 23:01Z to 3 Dec 03:11Z, 1,021 slot-hours; PR state read 6 Dec):

| what | slot-h | share of slot-h | rows | share of rows |
|---|---|---|---|---|
| open on 6 Dec, superseded commit | 332 | 32.5% | 1020 | 33.9% |
| no change number in the row name | 227 | 22.2% | 664 | 22.0% |
| merged change, the commit that merged | 143 | 14.0% | 478 | 15.9% |
| merged change, an earlier (superseded) commit | 135 | 13.2% | 346 | 11.5% |
| open on 6 Dec, current commit | 76 | 7.5% | 222 | 7.4% |
| merged-result tree | 49 | 4.8% | 113 | 3.8% |
| closed without merging | 42 | 4.1% | 111 | 3.7% |
| change not in the pull (not merged since 6 Oct, not open, not closed since 14 Nov) | 18 | 1.7% | 59 | 2.0% |

- Reruns: of 9,300 distinct row names launched 1 to 6 Dec, 1,056 (11.4%) were launched more than once (1,243 extra launches, 11.8% of all; cover rows 591 of 4,886 names, 12.1%). In the finished-row table 481 of 5,981 (commit, step) pairs (8.0%) ran more than once: 537 repeat runs, 89 slot-hours (8.7%). The slot mover moved 552 queued rows and made 161 priority moves between 1 Dec 17:08Z and 4 Dec 15:49Z; a moved row had been queued a median 10 min (p90 75, max 322). — Source: `$S/d3_rows.py`; `rr/slot-mover.log` → `$S/d4_util.py`.
- Earlier observer and lane figures re-checked on the same row files:

| earlier figure (source) | earlier value | recomputed | verdict |
|---|---|---|---|
| rows per commit (observer note, L8 hand-off) | 3.47 (2,852 rows) / 3.42 (2,846 rows) | 3.42 on `/var/tmp/l8-place` (2,846 rows, 832 commits); 3.40 on the later `data-rc` snapshot (3,013 rows, 887 commits) | reproduced |
| mean busy slots (observer; L8 plan) | 36 of 43; 36.3 | 36.3 (1,021 slot-h / 28.2 h); 46 slot names seen, 42 to 43 offered | reproduced |
| queue wait per row (observer note) | median 28 min, p90 94 | all rows median 9.7, p90 77; cover rows median 14, p90 91 (L8's plan states 9.6 / 75 for all rows) | median not reproduced; p90 matches cover rows only |
| cover rows per change (observer note) | 126 min first queued→last finished for 81 slot-min | per (PR, commit) 105 min for 107 slot-min; per PR 157 min for 139 slot-min | not reproduced (grouping not stated in the note) |
| per-commit median / p90 / worst (L8 `SIM-v2.txt`) | 37 / 254 / 843 min | raw rows on the same files: 51 / 288 / 892; later snapshot 52 / 305 / 986 | the earlier figure is the output of a FIFO replay model, not the measured span |
| share of slot-hours on the commit that merged / on superseded commits (observer note, PR state 3 Dec) | 7% / 35% | 14.0% / 45.7% with PR state of 6 Dec (32.5% open-superseded + 13.2% merged-superseded) | differs because more PRs have merged and more heads have moved since; the measure depends on the read date |
| slot-hours by kind (observer; L8) | lanes 36%, cover 27-28%, vector suites 15-16%, tests-lane 13-15%, unions 5%, proofs 2-3% | cover 26.8%, lane 19.5% + gated 8.2% + other named 8.1% (= 35.8%), vector 15.2%, tests-lane 15.0%, unions 4.8%, proofs 2.5% | reproduced |

— Source for the earlier values: observer memory notes `train-optimise-not-stabilise.md` and `build-train-halve-cost.md`; `/var/tmp/l8-place/SIM-v2.txt`, `PLACEMENT-HANDOFF.md`; `/var/tmp/l8-train-plan/PLAN.md` and `data/rows-observer.out`. Recomputed by `$S/d3_rows.py` and `$S/f_recheck.py`.

### Inferences
- A hold label, not machine time, dominates the long tail of signed→merged on main: 63 of 194 merged changes were refused at least once for `train-hold`/`hold`, and their signed→merged median is 226 min against 7 min for the rest. 71.8% of all refusal lines in the main loop's log are hold-label refusals (section 4).
- With a hold out of the way, the merged-result check is the floor on signed→merged whenever one is needed: about 49 min from launch, of which about 29 min is the run itself. On 1 and 2 Dec the median was 3 to 5 min because some changes needed no union (12 `TREE-EQ` and 4 `DOCS-MD-ONLY` log lines on 2 Dec) and many unions were already complete when the change was signed.
- The wait before signing (median 74 min on main, 114 on integration) is larger than the wait after it for an unheld change. Row queueing and the longest rows (whole-backend tests-lane, median run 113 min; vector suites, 65 min) set it.

### Gaps
- Queue wait, run time and per-commit spans exist only for 1 Dec 23:01Z to 3 Dec 03:11Z (one collector snapshot, finished rows only: rows cancelled while queued and rows still running are absent). They cannot be recomputed for 3 to 6 Dec from this machine.
- The lift time of a hold label is not logged locally; "last hold-label refusal→merged" (n=51, median 103 min) is the nearest local proxy for "hold lifted→merged".
- "Queued" has no single definition in the logs: the merge loop's log shows the first pass that saw a PR (median 20 min before the merge on main), not the time it entered `automerge-queue.txt`.

## 4. Outcome rates: how often are rows and merged-result checks green, red, cancelled or stopped, and how often do the loops stop?

### Takeaway
Of 3,013 finished rows (1 Dec 23:01Z to 3 Dec 03:11Z), 78.7% were green, 15.1% red and 6.2% ended without a recorded step; red rows used 27.6% of the slot-hours. Of 592 merged-result check launches (1 to 6 Dec), 43% passed, 0.2% (one) failed, 29% were cancelled and 23% were superseded by a relaunch, so about half of union launches produced no usable verdict. The main merge loop stopped 76 times, 67 of them for one cause that a retry removed.

### Cited Findings
- Row outcomes (a row is red if the last exit code of any of its steps is non-zero; n=3,013 finished rows, 1,021 slot-hours):

| outcome | rows | share | slot-h | share of slot-h |
|---|---|---|---|---|
| green (every step's last exit code 0) | 2370 | 78.7% | 672 | 65.8% |
| red (a step's last exit code non-zero) | 456 | 15.1% | 282 | 27.6% |
| no step recorded (ended before any step, or log without step lines) | 187 | 6.2% | 67 | 6.6% |

- By row kind (share of the kind's rows):

| kind | rows | green | red | no step recorded |
|---|---|---|---|---|
| cover row (other gates) | 1392 | 83% | 9% | 8% |
| lane's own row | 698 | 72% | 25% | 3% |
| gated feature row | 327 | 96% | 4% | 1% |
| other named row | 190 | 62% | 25% | 13% |
| vector security suites | 134 | 69% | 31% | 0% |
| merged-result check (union) | 113 | 93% | 0% | 7% |
| whole-backend tests-lane | 97 | 46% | 54% | 0% |
| release proof | 62 | 53% | 5% | 42% |

- Step exit codes in those rows (n=6,518 step results): 91.7% rc 0; non-zero codes 1 (234), 101 (177, a Rust test failure), 2 (105), 100 (12), 127 (7). No step line carries rc 143: a TERM ends the run, not a step, and the collector did not keep the run's end code. — Source: `/var/tmp/l8-train-plan/data-rc/interim{1,2}.tsv` → `$S/d3_rows.py`.
- TERM and cancelled rows, from the signer's reading of row logs at the heads of ready PRs (1 Dec 16:27Z to 5 Dec 22:43Z; distinct row logs): 512 rows ended abnormally, 422 with end code 1 (419 before any step: the code written when a queued row is cancelled or moved), 87 with end code 143 (77 before any step, 10 after steps), 3 others. Over the same days 10,543 rows were launched, but the signer reads only rows at ready PR heads, so 87 is a count, not a rate. — Source: `autosign-timer.log` (`DETACHED-END rc=`) → `$S/d4_util.py`.
- Stale rows: the slot mover cancelled 84 rows as `STALE` (PR head had moved) between 1 Dec 17:08Z and 4 Dec 15:49Z, 71 of them on 3 Dec AEDT; the cover launcher dropped 24 held markers as `HELD-STALE`. — Source: `rr/slot-mover.log`, `rr/autocover.log` → `$S/d4_util.py`.
- Union launches by outcome (592 launch records; outcome from the tree's status file and `union/prune.log`):

| kind | launches | CANCELLED (pruned: tree no longer a queued merge result, or stopped) | FAIL (red) | PASS (green) | PENDING at read time | superseded/unknown (status file names another row or none) |
|---|---|---|---|---|---|---|
| all | 592 | 172 (29%) | 1 (0%) | 254 (43%) | 27 (5%) | 138 (23%) |
| single union (tip + one change) | 219 | 65 (30%) | 1 (0%) | 81 (37%) | 23 (11%) | 49 (22%) |
| chained union | 318 | 106 (33%) | 0 (0%) | 123 (39%) | 4 (1%) | 85 (27%) |
| tip check (integration tip) | 55 | 1 (2%) | 0 (0%) | 50 (91%) | 0 (0%) | 4 (7%) |

- By day of launch:

| day | launches | CANCELLED (pruned: tree no longer a queued merge result, or stopped) | FAIL (red) | PASS (green) | PENDING at read time | superseded/unknown (status file names another row or none) | launch→PASS p50 min | p90 |
|---|---|---|---|---|---|---|---|---|
| 2026-12-02 | 245 | 75 | 1 | 62 | 25 | 82 | 29 | 60 |
| 2026-12-03 | 138 | 49 | 0 | 54 | 0 | 35 | 64 | 89 |
| 2026-12-04 | 54 | 5 | 0 | 36 | 0 | 13 | 49 | 57 |
| 2026-12-05 | 124 | 30 | 0 | 88 | 0 | 6 | 48 | 63 |
| 2026-12-06 | 31 | 13 | 0 | 14 | 2 | 2 | 50 | 66 |

- Union relaunches: 96 of 190 PRs (51%) had more than one union launch; mean 2.36 launches per PR, median 2, p90 5, max 15. In the main chain 41 of 88 PRs were launched more than once (153 successful launches), in the integration chain 30 of 76 (142). A cancelled union had been queued or running a median 14 min when cancelled (p90 43, max 88; n=165). Status files at read time: 278 `PASS`, 24 `PASS-BATCH`, 149 `CANCELLED`, 27 `PENDING`, 1 `FAIL` (479 trees). — Source: `rr/launch/*.json`, `union/<tree>`, `union/prune.log`, `union/chain-main.log`, `union/chain.log` → `$S/d2_union.py` (`$S/out-d2-union.txt`).
- Main merge loop events per AEDT day:

| day (AEDT) | AUTOMERGED -> main | AUTOMERGED -> integration | STOP | REFUSE | UNION-OK | TREE-EQ | DOCS-MD-ONLY | RE-ASK | WITHDRAWN | CWT-OK |
|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-01 | 10 | 8 | 4 | 114 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2026-12-02 | 77 | 8 | 67 | 553 | 19 | 12 | 4 | 9 | 10 | 2 |
| 2026-12-03 | 32 | 0 | 3 | 4379 | 34 | 1 | 0 | 20 | 3 | 5 |
| 2026-12-04 | 8 | 0 | 1 | 3662 | 6 | 1 | 2 | 5 | 0 | 0 |
| 2026-12-05 | 34 | 0 | 0 | 1086 | 30 | 2 | 2 | 29 | 0 | 0 |
| 2026-12-06 | 17 | 0 | 1 | 1111 | 13 | 2 | 3 | 13 | 4 | 0 |
| total | 178 | 16 | 76 | 10905 | 102 | 18 | 11 | 76 | 17 | 7 |

- Main loop `STOP` events (n=76): 67 `mergeable UNKNOWN` plus 1 combined with a closing keyword, 3 closing keyword in the PR body, 2 failed ref fetch, 2 GitHub 502, 1 closed-keyword bar. 67 of the 68 `mergeable UNKNOWN` stops happened before the first `RE-ASK` retry line (1 Dec 20:16Z), over 79 merges; 1 happened in the 115 merges after it. Per AEDT day: 4, 67, 3, 1, 0, 1. The integration loop logged 2 `STOP`s. — Source: `rr/automerge.log`, `rr/automerge-l9.log` → `$S/d1_merge.py`, `$S/e_extra.py`.
- Refusal reasons, main loop (10,905 refusal lines; one line per queue member per pass of about 2 min, so they count waiting passes, not PRs):

| reason | lines | share |
|---|---|---|
| hold label (train-hold / hold) | 7833 | 71.8% |
| union check pending | 1936 | 17.8% |
| head moved (new push after sign) | 572 | 5.2% |
| order: an earlier member must merge first | 120 | 1.1% |
| needs a green gate row | 90 | 0.8% |
| CI pending | 80 | 0.7% |
| union check launched this pass | 64 | 0.6% |
| union launch error (control pending) | 56 | 0.5% |
| draft | 48 | 0.4% |
| no signer receipt | 28 | 0.3% |
| already merged/closed | 24 | 0.2% |
| merge conflict (merge-tree rc!=0) | 23 | 0.2% |
| union launch error (other) | 13 | 0.1% |
| GitHub API read failed | 9 | 0.1% |
| other: CI NONE | 5 | 0.0% |
| other: anchors on result: check-anchors H rc=1  FAILED :  | 1 | 0.0% |
| other: CI  | 1 | 0.0% |
| other: HOLD-MAIN: L6 test 17:42:07 | 1 | 0.0% |

- Refusal reasons, integration loop (1,589 lines): merge conflict against the tip 28.0%, union pending 27.7%, "union is the chain's row" 14.5%, order (an earlier member first) 11.8%, stack carry 3.4%, fetch failure 3.0%, head moved 1.6%. — Source: `$S/d1_merge.py`.
- Load-hold refusals: none appear in the merge loops' own lines. They appear where the union is launched: main chain 7 launches refused by the load hold (all 3 Dec AEDT), integration chain 78 (7, 34, 27, 10 on 3 to 6 Dec). The cover launcher logged 2,595 `HELD … slotpick HOLD or no pick` lines (1,745 on 3 Dec, 612 on 4 Dec, 238 on 5 Dec, 0 on 6 Dec to 10:18). — Source: `union/chain-main.log`, `union/chain.log` → `$S/d2_union.py`; `rr/autocover.log` → `$S/d4_util.py`.
- `DEAD-PENDING` events: 4 in the main chain (all 3 Dec AEDT), 2 in the integration chain (3 Dec); the main chain also logged 771 `DEFER` lines for its in-flight cap (623 on 5 Dec AEDT). `union/prune-loop.log` holds 320 `CHAIN members=1` rounds and 511 `chain row stuck` lines. — Source: `$S/d2_union.py`.
- Main tip guard: 79 `GUARD HOLD` lines in 12 hold episodes totalling 1.9 h (median 1 min, p90 35, max 44); 41 of the lines on 4 Dec and 33 on 5 Dec AEDT. — Source: `rr/main-tip-guard.log` → `$S/d4_util.py`.
- Flaky signal (same step, same commit, red then green with no new commit; finished-row table): 77 (commit, step) pairs, which is 15.4% of the 499 pairs that had any red run, 16.0% of the 481 pairs run more than once and 1.29% of all 5,981 pairs; 11 pairs went green then red. By step: vector security suites 24, bin-target tests 5, an inference step 3, then eight steps with 1 to 2 each. — Source: `$S/d3_rows.py`.

### Inferences
- The merged-result check almost never finds a defect (1 `FAIL` in 592 launches, against 15% red rows before signing) but about half its launches are discarded because the tree it tested stopped being the next merge result; its cost is latency and re-queued work, not caught failures.
- The red-then-green pairs concentrate in one gate (vector security suites, 24 of 77). That gate also has the second-highest red share (31% of its rows) and uses 15% of slot-hours, so its instability is expensive.
- The red-then-green count is an upper bound on test flakiness: a red caused by host load, a full disk or a database refusal, and repaired by a rerun, counts the same as a nondeterministic test.

### Gaps
- Row outcome rates exist for one 28-hour window only, and only for rows that started and ended. The share of rows cancelled while queued, and the TERM share of all rows, cannot be computed locally.
- 138 union launches (23%) have no local verdict: the tree's status file names a later row, and the earlier row's own log is on the build host.
- `DEAD-PENDING`, `HOLD` and `STOP` counts are counts of log lines; some repeat for one underlying event (for example one union refused by the load hold on three successive passes).

## 5. Outage and idle time: when did merging to main stop for more than three hours?

### Takeaway
There were 47 gaps longer than 3 h between consecutive merges to main (27 over 6 h, 13 over 12 h), totalling 449 h of the 1,474 h window (30%); 13 of them and 172 h fall in the single week of 19 Oct. Since the December train started there have been three: 4.1 h on 1 Dec, 8.9 h on 4 Dec (the known outage) and 3.8 h later on 4 Dec.

### Cited Findings
- Per week:

| week starting (Mon, AEDT) | gaps >3 h | hours in such gaps | longest h |
|---|---|---|---|
| 2026-10-05 | 5 | 57.4 | 39.1 |
| 2026-10-12 | 4 | 30.9 | 12.2 |
| 2026-10-19 | 13 | 171.8 | 43.3 |
| 2026-10-26 | 2 | 18.6 | 14.3 |
| 2026-11-02 | 6 | 79.1 | 18.4 |
| 2026-11-09 | 3 | 9.9 | 3.4 |
| 2026-11-16 | 3 | 11.6 | 4.6 |
| 2026-11-23 | 7 | 44.8 | 12.1 |
| 2026-11-30 | 4 | 24.8 | 8.9 |

- Every gap (start = last merge before the gap, end = next merge; a gap is counted in the week it starts):

| last merge before (AEDT) | next merge (AEDT) | gap h | from UTC | to UTC |
|---|---|---|---|---|
| Tue 06 Oct 01:47 | Tue 06 Oct 08:02 | 6.3 | 2026-10-05T14:47Z | 2026-10-05T21:02Z |
| Tue 06 Oct 08:30 | Tue 06 Oct 11:59 | 3.5 | 2026-10-05T21:30Z | 2026-10-06T00:59Z |
| Thu 08 Oct 20:25 | Fri 09 Oct 00:08 | 3.7 | 2026-10-08T09:25Z | 2026-10-08T13:08Z |
| Fri 09 Oct 01:59 | Fri 09 Oct 06:54 | 4.9 | 2026-10-08T14:59Z | 2026-10-08T19:54Z |
| Sat 10 Oct 08:23 | Sun 11 Oct 23:28 | 39.1 | 2026-10-09T21:23Z | 2026-10-11T12:28Z |
| Wed 14 Oct 18:36 | Wed 14 Oct 22:02 | 3.4 | 2026-10-14T07:36Z | 2026-10-14T11:02Z |
| Thu 15 Oct 21:23 | Fri 16 Oct 09:36 | 12.2 | 2026-10-15T10:23Z | 2026-10-15T22:36Z |
| Fri 16 Oct 22:24 | Sat 17 Oct 08:37 | 10.2 | 2026-10-16T11:24Z | 2026-10-16T21:37Z |
| Sun 18 Oct 21:44 | Mon 19 Oct 02:48 | 5.1 | 2026-10-18T10:44Z | 2026-10-18T15:48Z |
| Mon 19 Oct 02:48 | Mon 19 Oct 11:37 | 8.8 | 2026-10-18T15:48Z | 2026-10-19T00:37Z |
| Mon 19 Oct 14:20 | Mon 19 Oct 19:24 | 5.1 | 2026-10-19T03:20Z | 2026-10-19T08:24Z |
| Mon 19 Oct 19:43 | Tue 20 Oct 07:32 | 11.8 | 2026-10-19T08:43Z | 2026-10-19T20:32Z |
| Tue 20 Oct 09:25 | Tue 20 Oct 15:59 | 6.6 | 2026-10-19T22:25Z | 2026-10-20T04:59Z |
| Tue 20 Oct 15:59 | Wed 21 Oct 11:22 | 19.4 | 2026-10-20T04:59Z | 2026-10-21T00:22Z |
| Wed 21 Oct 20:34 | Thu 22 Oct 09:58 | 13.4 | 2026-10-21T09:34Z | 2026-10-21T22:58Z |
| Thu 22 Oct 14:04 | Fri 23 Oct 08:58 | 18.9 | 2026-10-22T03:04Z | 2026-10-22T21:58Z |
| Fri 23 Oct 08:58 | Fri 23 Oct 15:39 | 6.7 | 2026-10-22T21:58Z | 2026-10-23T04:39Z |
| Fri 23 Oct 15:39 | Sat 24 Oct 06:56 | 15.3 | 2026-10-23T04:39Z | 2026-10-23T19:56Z |
| Sat 24 Oct 14:59 | Sun 25 Oct 06:03 | 15.1 | 2026-10-24T03:59Z | 2026-10-24T19:03Z |
| Sun 25 Oct 06:03 | Sun 25 Oct 10:18 | 4.2 | 2026-10-24T19:03Z | 2026-10-24T23:18Z |
| Sun 25 Oct 10:18 | Sun 25 Oct 13:37 | 3.3 | 2026-10-24T23:18Z | 2026-10-25T02:37Z |
| Sun 25 Oct 13:37 | Tue 27 Oct 08:52 | 43.3 | 2026-10-25T02:37Z | 2026-10-26T21:52Z |
| Tue 27 Oct 08:52 | Tue 27 Oct 13:14 | 4.4 | 2026-10-26T21:52Z | 2026-10-27T02:14Z |
| Fri 30 Oct 18:07 | Sat 31 Oct 08:22 | 14.3 | 2026-10-30T07:07Z | 2026-10-30T21:22Z |
| Mon 02 Nov 17:53 | Tue 03 Nov 10:17 | 16.4 | 2026-11-02T06:53Z | 2026-11-02T23:17Z |
| Tue 03 Nov 14:22 | Wed 04 Nov 07:39 | 17.3 | 2026-11-03T03:22Z | 2026-11-03T20:39Z |
| Wed 04 Nov 09:06 | Wed 04 Nov 17:27 | 8.3 | 2026-11-03T22:06Z | 2026-11-04T06:27Z |
| Wed 04 Nov 22:01 | Thu 05 Nov 16:24 | 18.4 | 2026-11-04T11:01Z | 2026-11-05T05:24Z |
| Thu 05 Nov 19:46 | Fri 06 Nov 07:16 | 11.5 | 2026-11-05T08:46Z | 2026-11-05T20:16Z |
| Fri 06 Nov 22:25 | Sat 07 Nov 05:35 | 7.2 | 2026-11-06T11:25Z | 2026-11-06T18:35Z |
| Wed 11 Nov 01:59 | Wed 11 Nov 05:24 | 3.4 | 2026-11-10T14:59Z | 2026-11-10T18:24Z |
| Wed 11 Nov 13:18 | Wed 11 Nov 16:18 | 3.0 | 2026-11-11T02:18Z | 2026-11-11T05:18Z |
| Wed 11 Nov 20:40 | Thu 12 Nov 00:07 | 3.4 | 2026-11-11T09:40Z | 2026-11-11T13:07Z |
| Mon 16 Nov 00:04 | Mon 16 Nov 03:52 | 3.8 | 2026-11-15T13:04Z | 2026-11-15T16:52Z |
| Wed 18 Nov 18:03 | Wed 18 Nov 21:12 | 3.2 | 2026-11-18T07:03Z | 2026-11-18T10:12Z |
| Sun 22 Nov 14:13 | Sun 22 Nov 18:51 | 4.6 | 2026-11-22T03:13Z | 2026-11-22T07:51Z |
| Wed 25 Nov 14:50 | Wed 25 Nov 18:09 | 3.3 | 2026-11-25T03:50Z | 2026-11-25T07:09Z |
| Thu 26 Nov 04:10 | Thu 26 Nov 11:36 | 7.4 | 2026-11-25T17:10Z | 2026-11-26T00:36Z |
| Fri 27 Nov 10:10 | Fri 27 Nov 14:42 | 4.5 | 2026-11-26T23:10Z | 2026-11-27T03:42Z |
| Fri 27 Nov 14:42 | Fri 27 Nov 22:31 | 7.8 | 2026-11-27T03:42Z | 2026-11-27T11:31Z |
| Sat 28 Nov 02:12 | Sat 28 Nov 05:32 | 3.3 | 2026-11-27T15:12Z | 2026-11-27T18:32Z |
| Sat 28 Nov 23:46 | Sun 29 Nov 11:55 | 12.1 | 2026-11-28T12:46Z | 2026-11-29T00:55Z |
| Sun 29 Nov 18:39 | Mon 30 Nov 00:51 | 6.2 | 2026-11-29T07:39Z | 2026-11-29T13:51Z |
| Mon 30 Nov 02:06 | Mon 30 Nov 10:10 | 8.1 | 2026-11-29T15:06Z | 2026-11-29T23:10Z |
| Tue 01 Dec 11:13 | Tue 01 Dec 15:16 | 4.1 | 2026-12-01T00:13Z | 2026-12-01T04:16Z |
| Fri 04 Dec 00:05 | Fri 04 Dec 08:59 | 8.9 | 2026-12-03T13:05Z | 2026-12-03T21:59Z |
| Fri 04 Dec 09:49 | Fri 04 Dec 13:36 | 3.8 | 2026-12-03T22:49Z | 2026-12-04T02:36Z |

- The 4 Dec outage in each independent record: main merges stopped 00:05 to 08:59 AEDT (8.9 h); the signer started no round between 00:42 and 09:04 (the only round-to-round interval over 60 min in 408 rounds); the main merge loop wrote no line 00:08 to 09:45 (577 min); the integration loop wrote none 00:47 to 09:15 (509 min); the observer's 30-minute check has its longest interval 00:42 to 09:55 (553 min). — Source: `$S/a_throughput.py`; `$S/d4_util.py` (signer rounds); `$S/d1_merge.py` (log silences); `$S/f_recheck.py` (observer check gaps).
- Merge-loop log silences over 15 min, 1 to 6 Dec: main loop 18 (36.9 h in total; the two longest 577 min from 4 Dec 00:08 and 918 min from 4 Dec 19:23 to 5 Dec 10:40 AEDT), integration loop 28 (52.5 h; longest 766 min, 5 Dec 00:31 to 13:17 AEDT, and 509 min). — Source: `$S/d1_merge.py`; CSV `merge_loop_main_log_silences.csv`.

### Inferences
- A gap in main merges is not by itself a train outage: before 14 Nov no train existed, and the fleet's own activity stops (the 39 h and 43 h gaps of 10 to 11 Oct and 25 to 27 Oct). Only the December gaps can be tied to train state.
- The main loop's 918-minute silence from 4 Dec 19:23 did not stop merging: main received merges throughout (no 3 h gap after 13:36 on 4 Dec), which matches the 39 non-loop merges of 5 Dec.

### Gaps
- A merge-loop silence means [private quotation omitted]. The loop writes a line only for a queue member, so an empty queue and a stopped loop look the same in the log; no heartbeat line exists to tell them apart.
- The cause of each gap is not in the logs read here.

## 6. Utilisation and cost context: how full are the machines, what do the slot-hours go on, and what does it cost?

### Takeaway
In the one window with durations the two 96-core hosts ran a mean 36.3 busy slots (median minute 40.5 of 42 to 46 offered); the observer's 215 half-hourly checks show slots held falling from 98% (3 Dec) to 53 to 55% (5 and 6 Dec) and waiting rows from a mean 152 to under 1. Cover rows, the whole-backend test row and the vector suites together take 57% of slot-hours; merged-result checks take 4.8%. Cost figures are the observer's and a lane's records of 2 to 3 Dec, not re-measured.

### Cited Findings
- Slot-hours by row kind (3,013 finished rows, 1,021 slot-hours, 1 Dec 23:01Z to 3 Dec 03:11Z):

| kind | slot-h | share | rows | mean min |
|---|---|---|---|---|
| cover row (other gates) | 274 | 26.8% | 1392 | 12 |
| lane's own row | 199 | 19.5% | 698 | 17 |
| vector security suites | 155 | 15.2% | 134 | 70 |
| whole-backend tests-lane | 153 | 15.0% | 97 | 95 |
| gated feature row | 84 | 8.2% | 327 | 15 |
| other named row | 83 | 8.1% | 190 | 26 |
| merged-result check (union) | 49 | 4.8% | 113 | 26 |
| release proof | 25 | 2.5% | 62 | 24 |

- Busy slots per minute, exact occupancy from row start and end, window trimmed 5 h at each edge (2 Dec 04:01Z to 22:11Z): mean 37.5, median 40.5, p10 21.6, p90 42.5, max 46.0. Untrimmed mean 36.3. — Source: `$S/d3_rows.py` (A7).
- Utilisation by AEDT day from the observer's checks (each check reads both hosts; n=215, median interval 30 min; over all checks 32.5 of 42.7 offered slots held, 76%; median 34, p10 20, p90 43):

| day (AEDT) | checks | with both hosts read | slots offered (mean) | slots held (mean) | held share | rows waiting (mean) | max waiting | CPU idle % (mean of hosts) | load1 host 1 | load1 host 2 | merged in last 60 min (mean) | open PRs | ready PRs | ready+green | ready+red | ready, no test log |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-02 | 55 | 55 | 42.0 | 35.3 | 84% | 27.7 | 233 | 34.1 | 66.6 | 82.2 | 7.5 | 204.6 | 96.1 | 34.8 | 27.3 | 25.2 |
| 2026-12-03 | 54 | 54 | 42.7 | 42.0 | 98% | 151.7 | 375 | 24.4 | 90.6 | 86.5 | 2.4 | 351.9 | 151.7 | 63.9 | 32.1 | 22.3 |
| 2026-12-04 | 36 | 36 | 43.0 | 32.2 | 75% | 19.4 | 278 | 32.7 | 76.1 | 78.9 | 2.9 | 399.5 | 157.3 | 81.3 | 43.0 | 20.0 |
| 2026-12-05 | 50 | 50 | 43.0 | 22.7 | 53% | 0.9 | 27 | 52.8 | 53.2 | 48.1 | 3.4 | 400.0 | 100.8 | 46.7 | 30.0 | 17.7 |
| 2026-12-06 | 20 | 20 | 43.0 | 23.8 | 55% | 0.0 | 0 | 45.0 | 55.0 | 59.8 | 2.4 | 400.0 | 115.8 | 54.4 | 13.8 | 38.0 |

- Host load (hourly 10-minute `sar` samples, 1 Dec 16:20Z to 4 Dec 09:20Z, n=19 per host): CPU idle median 31.9% and 32.0%; load average median 70 on both, p90 135 and 116, max 143 and 129 on 96 cores; load above 96 in 7 of 18 and 6 of 18 samples; oldest waiting row median 3 and 0 min, max 40 and 78. — Source: `/var/tmp/lane-nine/sar-hourly.log` → `$S/d4_util.py`.
- Slot mover rounds: a host was over the 90 load hold in 74% of rounds on 3 Dec AEDT (both hosts in 28%), 32% on 4 Dec, 35% on 5 Dec (to 02:49 AEDT). — Source: `rr/slot-mover.log` (`PRIO-ROUND … load5/cores`) → `$S/d4_util.py`.
- Rows launched per AEDT day by kind (launch records; counts, not time):

| day (AEDT) | launches | cover row | lane's own row | gated feature row | other named row | merged-result check (union) | chat full-suite row | distinct commits |
|---|---|---|---|---|---|---|---|---|
| 2026-12-02 | 2918 | 1160 | 664 | 467 | 274 | 245 | 108 | 822 |
| 2026-12-03 | 3405 | 1961 | 715 | 348 | 151 | 138 | 92 | 885 |
| 2026-12-04 | 1519 | 1000 | 299 | 114 | 35 | 54 | 17 | 338 |
| 2026-12-05 | 1931 | 1034 | 253 | 155 | 322 | 124 | 43 | 412 |
| 2026-12-06 | 770 | 394 | 233 | 91 | 9 | 31 | 12 | 176 |

- Launch attempts per week since the row runner began (one `.launch.out` per attempt; 14 Nov to 6 Dec):

| week starting (Mon, AEDT) | launch.out files | cover | lane rows (l<N>…) | gated | union | pre-merge (pre-) | other |
|---|---|---|---|---|---|---|---|
| 2026-11-09 | 96 | 0 | 5 | 0 | 0 | 0 | 91 |
| 2026-11-16 | 4566 | 0 | 310 | 0 | 0 | 567 | 3689 |
| 2026-11-23 | 1868 | 0 | 207 | 0 | 0 | 0 | 1661 |
| 2026-11-30 | 12342 | 5559 | 3598 | 1516 | 598 | 0 | 1071 |

- The fleet box that runs the loops (1 Dec 09:45Z to 3 Dec 13:47Z, 3,174 one-minute samples): 5-minute load median 14.7, p90 29.1, max 49.5; CPU idle median 21%; I/O wait median 14%, p90 28%. — Source: `/var/tmp/lane-nine/node_c-cpu.log` → `$S/d4_util.py`.
- Cost, recorded by lane L8 on 3 Dec 2026 from the billed rates of 2 Dec, not re-measured: each interim machine (c7i.24xlarge with an 8,192 GB volume) $5,182 a month (instance $4,084, volume $1,098); train2 $1,710 a month; the three together $12,075 a month; $0.309 per slot-hour of capacity (46 slots) and $0.391 per busy slot-hour at 36.3 busy. — Source: `/var/tmp/l8-train-plan/data/cost.out` and `PLAN.md` section "$".
- Cost, recorded by the observer on 3 Dec 2026, not re-measured: the AWS bill in the old payer account was $10,176 for October and $29,071 for November (the whole account, not the train alone); the operator chose on 3 Dec to retire train2 only (about $10,370 a month remaining) and did not take a one-year commitment. — Source: observer memory note `build-train-halve-cost.md`.
- Cost, recorded by the observer on 2 and 3 Dec 2026, not re-measured: GitHub Actions for November 2026 was $15,187 net ($9,441 on standard runners for 1,623,834 minutes; $5,483 on 16-core runners for 130,539 minutes, 24 to 30 Nov); 1 Dec alone cost $4,557 on 16-core runners; one full heavy run was 513 billable minutes on 16-core ($21.55) against 884 on standard runners ($5.30); the first full run after the move back to standard runners used 925 billable minutes (2 Dec). — Source: observer memory note `github-actions-billing-facts.md`.
- Capacity record, by the observer on 1 Dec 2026, not re-measured: before the two interim machines the single build host (c7i.8xlarge) averaged 18% CPU over 12 hours while the chat branch's test queue was 3 to 9 hours deep on three slots. — Source: observer memory note `test-capacity-throughput-over-cost.md`.

### Inferences
- At the recorded $12,075 a month (about $397 a day) and the measured 1 to 5 Dec output (273 merges to main and 161 to integration in five days, 87 a day), machine cost was roughly $4.6 per merged PR; this divides a recorded cost by a measured count and ignores GitHub Actions and model usage.
- The fall in held slots after 3 Dec coincides with fewer launches (3,405 on 3 Dec, 1,519 on 4 Dec) as well as with the pacing and service changes of 4 to 5 Dec; demand fell, so the lower utilisation cannot be credited to one change.

### Gaps
- Slot-hours by category exist only for the 28-hour snapshot. For 3 to 6 Dec only launch counts and the observer's held-slot samples exist.
- No record on this machine gives the train's cost by day, or the model (agent) cost of running the lanes that operate it.
- The observer's checks count slots "held", which includes a slot held by a row that is frozen or waiting on a lock.

## 7. Before/after: what changed around the dated changes?

### Takeaway
Only one change has a clean before/after: the retry on GitHub's "mergeable UNKNOWN" answer (1 Dec 20:16Z) cut loop stops from 67 in 79 merges to 1 in 115. Every other comparison (two 96-core machines, the merge chain, the systemd services, pacing) is confounded by release cuts, hold labels and a change of merge route in the same days, and the kept-worktree/placement change has no record of going live.

### Cited Findings
- Periods on main (merges per day; head commit→merged in hours):

| period | dates (AEDT) | days | merges | per day | p50 | p75 | p90 | p99 |
|---|---|---|---|---|---|---|---|---|
| before any row runner | 2026-10-06 .. 2026-11-13 | 39 | 2649 | 67.9 | 0.65 | 2.63 | 7.7 | 73 |
| old build host row runner, before train2 label | 2026-11-14 .. 2026-11-17 | 4 | 316 | 79.0 | 0.81 | 2.74 | 4.6 | 14 |
| train2 label era | 2026-11-18 .. 2026-11-30 | 13 | 961 | 73.9 | 2.26 | 6.10 | 16.3 | 103 |
| two 96-core hosts + l6 merge loop, to cut 33 | 2026-12-01 .. 2026-12-03 | 3 | 169 | 56.3 | 1.15 | 4.16 | 8.3 | 19 |
| after cut 33, Program D services | 2026-12-04 .. 2026-12-05 | 2 | 101 | 50.5 | 3.73 | 6.32 | 20.9 | 75 |

- Day by day around the changes (24 Nov to 6 Dec):

| day | n | head commit→merged p50 h | p90 h | created→merged p50 h | by l6 loop | train2-labelled | docs-only |
|---|---|---|---|---|---|---|---|
| 2026-11-24 | 142 | 3.53 | 12.9 | 2.76 | 0 | 103 | 36 |
| 2026-11-25 | 104 | 6.46 | 74.4 | 73.48 | 0 | 93 | 3 |
| 2026-11-26 | 39 | 1.91 | 103.1 | 100.13 | 0 | 34 | 2 |
| 2026-11-27 | 63 | 3.54 | 6.2 | 8.23 | 0 | 62 | 1 |
| 2026-11-28 | 39 | 0.81 | 175.5 | 1.09 | 0 | 13 | 15 |
| 2026-11-29 | 48 | 9.41 | 18.1 | 11.47 | 0 | 47 | 5 |
| 2026-11-30 | 59 | 0.24 | 2.1 | 0.82 | 0 | 15 | 33 |
| 2026-12-01 | 46 | 1.00 | 3.4 | 1.59 | 10 | 4 | 14 |
| 2026-12-02 | 88 | 0.71 | 4.1 | 4.75 | 77 | 2 | 39 |
| 2026-12-03 | 35 | 8.24 | 12.8 | 8.41 | 32 | 0 | 0 |
| 2026-12-04 | 28 | 2.28 | 7.4 | 2.89 | 8 | 2 | 6 |
| 2026-12-05 | 73 | 4.20 | 29.6 | 11.52 | 34 | 4 | 16 |
| 2026-12-06 | 18 | 4.65 | 13.6 | 5.23 | 17 | 0 | 6 |

- Two 96-core machines (first launch 1 Dec 12:59 AEDT): launch attempts per day rose from a mean 416 (median 208, max 1,886; 16 days, 15 to 30 Nov, one older host) to a mean 2,598 (median 2,668; 4 days, 2 to 5 Dec). — Source: `$S/rr-files.tsv` → `$S/e_extra.py`.
- Retry on "mergeable UNKNOWN" (`rr/CHANGES.md`: "2026-12-01 20:2xZ automerge.sh: re-ask"): 67 such stops before the first `RE-ASK` line, 1 after; 76 `RE-ASK` lines since. — Source: `$S/e_extra.py`.
- Single union per change against the merge chain (main chain's first line 2 Dec 14:57Z): launch→pass median 49 min for single unions (n=81) and 50 for chained (n=123), p90 64 and 71; cancelled 30% and 33%. By day of launch the median was 29 min on 2 Dec, 64 on 3 Dec, 49, 48, 50 after. — Source: `$S/d2_union.py`.
- Signed→merged on main for changes never held by a label, by day of merge: median 3 min (1 Dec, n=18), 5 (2 Dec, n=81), 192 (3 Dec, n=4), 2 (4 Dec, n=1), 77 (5 Dec, n=15), 79 (6 Dec, n=12). — Source: `$S/e_extra.py`; CSV `signed_to_merged_main_never_held_by_day.csv`.
- Services under systemd (Program D): the journal shows unit `l6-automerge-loop2` first started 4 Dec 19:09 AEDT and `l6-slot-mover` 4 Dec 20:37 AEDT; `rr/CHANGES.md` records the pull request for it opened 4 Dec 01:49Z. Around it, held slots went from 75% (4 Dec) to 53% (5 Dec), waiting rows from a mean 19.4 to 0.9, and cover-launcher `HELD` lines from 612 to 238. — Source: `journalctl --user -u <unit>` (first line only); `rr/CHANGES.md`; `$S/d4_util.py`.
- Kept worktree and commit-affinity placement: `rr/CHANGES.md` (271 KB, entries to 6 Dec) has no entry for `KEPT_WT`, a kept worktree, affinity or placement going live; both hand-offs (3 Dec) say "nothing here is live". — Source: `grep -n -i -E 'KEPT_WT|kept worktree|AFFINITY|placement' rr/CHANGES.md` (no match); `/var/tmp/l8-place/PLACEMENT-HANDOFF.md`; `/var/tmp/l8-kept/HANDOFF.md`.
- train2: the operator's decision to retire it is dated 3 Dec; PRs still merged carrying the `train2` label up to 6 Dec 07:46 AEDT (41 in the week of 30 Nov, 26 of them from 1 Dec, of which the December merge loop merged 14). — Source: observer memory note `build-train-halve-cost.md`; `$S/c_leadtime.py`.

### Inferences
- The move from train2 to the December loop coincides with a lower p90 for head commit→merged (27.4 h to 14.0 h) at an unchanged median (2.98 h to 2.85 h), but the December sample is 178 PRs in five days that include a release cut and a hold on 63 of 194 merges, so the difference is not attributable to the machines or to the loop.
- The December loop's first two days (signed→merged median 3 to 5 min) and its later days (77 to 79 min for unheld changes) differ because the early merges were dominated by changes whose union was already done or not needed, and because from 3 Dec main merges were serialised behind a chain with an in-flight cap (771 `DEFER` lines). Both are design changes made in the same days as the capacity change.

### Gaps
- No change was introduced alone or with a control period, so none except the retry can be evaluated causally from these logs.
- Kept worktree/placement cannot be evaluated: no go-live record, and no row durations after 3 Dec 03:11Z.
- train2's retirement date is not recorded locally; its effect cannot be measured.

## 8. What cannot be measured today (missing instrumentation)?

### Takeaway
The train keeps its decisive facts (when a row started, ended, and with what code) only on the build hosts and in free-text log lines with no dates, so most timing and outcome metrics exist for one hand-collected 28-hour snapshot; a small set of structured, dated records would make every table in this file continuous.

### Cited Findings
- Row start, end and exit code are not recorded on the fleet box. The local launch record (`rr/launch/<tag>.json`) holds only the launch epoch, commit, slot and script; the only local table with durations was collected by hand over ssh on 3 Dec. — Source: `rr/launch/*.json` fields (`$S/x_extract.py`); `/var/tmp/l8-train-plan/bin/collect-rows.sh`.
- The run-level end code (where TERM, rc 143, appears) is not in that table; only per-step codes are. — Source: `collect-rows.sh` (reads `== rc=N <step>` lines and `secs=` only).
- Eight of the train's logs stamp lines with a time of day and no date (`automerge.log`, `automerge-l9.log`, `autocover.log`, `slot-mover.log`, `main-tip-guard.log`, `chain-main.log`, `chain.log`, `amrun.log`); two of them were a day out until re-anchored on merge commits. — Source: `$S/d0_dates.py` output.
- The merge loops write no heartbeat, so an empty queue and a dead loop are indistinguishable (46 silences over 15 min, 89 h in total across the two loops). — Source: `$S/d1_merge.py`.
- No log records when a PR entered or left a merge queue file, when a hold label was added or lifted, or why a non-loop merge reached main. — Source: fields present in `rr/automerge.log` (verbs listed by `$S/d1_merge.py`).
- Union verdicts are kept per tree and overwritten on relaunch, so 138 of 592 launches (23%) have no local outcome. — Source: `$S/d2_union.py`.
- The slot mover's log moved to the systemd journal on 4 Dec and the file stops at 4 Dec 15:49Z; the signer, cover launcher and merge loops still write files. — Source: file mtimes; `journalctl --user -u l6-slot-mover` first line.
- Nothing local records train2 (18 Nov to early Dec): queue, checks, merges or cost per day. — Source: absence under `/var/tmp` (`find -maxdepth 3` for row and train tables).
- No local record ties GitHub Actions minutes or AWS cost to days or to PRs; the cost figures available are point-in-time notes. — Source: the three observer memory notes and `/var/tmp/l8-train-plan/data/cost.out`.
- Push time is not recorded: lead time from "last push" rests on the commit's own date. — Source: GraphQL fields available (`$S/pull-prs.sh`).

### Inferences
- One append-only, dated event record per row on the fleet box (queued, started, ended, end code, commit, PR, gate, slot, host) and one per merge-queue transition (signed, queued, held, lifted, union launched, union verdict, merged, stopped) would let sections 3, 4 and 6 be computed for every day rather than for one snapshot.
- Because the superseded-head share depends on the date the PR state is read (7% and 35% on 3 Dec, 14% and 46% on 6 Dec for the same rows), any published figure needs the read date beside it, or the metric should be defined against the push that replaced the commit (as the lane's C1 analysis did with push times).

### Gaps
- Not attempted: reading the build hosts (no ssh), the `l6-slot-mover` journal after 4 Dec, the per-row `.launch.out` contents beyond the host line, and GitHub check-run data (it needs per-commit calls).
- Not derivable at all from current records: time a change spent waiting on its author as opposed to on the train before 1 Dec; the fraction of rows cancelled while queued; cost per row.
