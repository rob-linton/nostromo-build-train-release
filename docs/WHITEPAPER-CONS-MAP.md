# First white paper's cons mapped to build train v3

> **Provenance and state.** Written by a read-only audit agent on 6 Dec 2026, 21:15 to 21:25 AEDT, at the operator's
> instruction that a second paper should not repeat the first paper's major cons. The build-train session has verified
> only the items it then acted on. Count at that snapshot: **50 cons: 6 live, 17 partly, 3 built not live, 24 not
> addressed.** The log below records what changed after the snapshot; the table itself is as the audit wrote it.
>
> **Changed since the snapshot (6 Dec evening, UTC):**
> - Section F, the 11 `sched.guard.tripped` events: confirmed as test data (a test file ran without its temp state
>   directory). Moved out of the live event file at 10:26Z, a correction event appended, the test fixed (revision-4bb7d30f8).
> - E1 (pacing result), E2 (hung-row backlog line), E3 (reaper stage), E6, E7, E12, E13: documents corrected (revision-35852b1b2).
> - E4: the status page now always says which engine decides and which pacing settings are in force (revision-63a27223f).
> - E8, E9: now true: store views `row_attempts` and `change_launches`; watchdog information alert `CHANGE-OVER-BUDGET`.
> - E10 (Slack sink): still not built; marked so in the plan. Needs the XO's ruling on a sender.
> - E11 (who placed a hold): still the author; marked so in the plan.
> - Row 30/31 (overload with idleness): the load-aware host choice is built behind `rr/SCHED-V3-PLACE`, not yet live.
> - Rows 2, 3, 5 (loops): the XO ruled five loops move under their units tonight (union-prune and lane 6's four); the
>   ssh agent, signer and chat-branch runner after the release 37 show (owner lane 9).
>
> **Changed since, second log (written 6 Dec 13:26Z by the build-train session; each line says measured or built):**
> - Rows 13, 14 (work on replaced commits): the split is now published by `report.py`. Measured, 24 h to 13:26Z, 1,706
>   rows: rows that STARTED after their commit had been replaced: 6 rows, 0.2 slot-hours (0%). Rows on an earlier head
>   that started before the head moved: 391 rows, 132.7 slot-hours (24%, the time they ran before the reaper or their
>   own end). Rows at the head that merged: 16% of slot-hours (the first paper: 14.0%). 15% is still "unknown" (an
>   open change at another head with no head move recorded: head moves are recorded only from 6 Dec 00:53Z).
> - Row 15 (launches per change): the watchdog's CHANGE-OVER-BUDGET is live (information only; 5 open changes over 40
>   launches at 13:03Z). No enforcement: that is fleet policy.
> - Row 17 (cost): operator ruling, one build host is stopped at 18:00 AEDT on Wednesday 9 December. Not done yet. The
>   one-host test on the status page says NOT MET today (combined 5-minute load mean 109.6 against 72).
> - Row 18: machine cost per merged change from the store, 24 h: USD 5 (62 merges; machine cost only).
> - Rows 19, 21, 39 (the long test row): measured for the first time where the time goes. Census: the full test-suite
>   check is 181 of 557 slot-hours a day. In 1.15 days 134 rows of an hour or more ran at 109 commits and the signer
>   signed 24 of those commits. Operator rulings: the only whole-suite run on the train is the pre-cut one; one
>   whole-crate run per change, when ready (`docs/TEST-SCOPE-B.md`, accepted by the observer; phase 1 planned on for
>   Tuesday 8 Dec 20:00 AEDT; nothing live yet). Row 21's figure ("about 55 of 85 minutes is building") is NOT what a
>   three-hour process sample on both hosts shows: in 7 rows sampled from start to end (689 row-minutes), a compiler ran in
>   27% of the minutes and test programs alone in 64% (final figures, 14:17Z; `docs/TEST-SCOPE-B.md`).
> - Row 22 (lead time): from the store, 24 h: queue entered to merged p50 64 min, p90 368; first SIGN to merged p50 90,
>   p90 355. Last commit to merge is still not in the store (head-commit time is not recorded).
> - Row 23 (signer): rounds median 775 s, cycle median 1,623 s over 53 rounds. Not improved.
> - Row 24 (union): 66 launches in 24 h: PASS 70%, cancelled 12%, no recorded outcome 9%, FAIL 6% (first paper: 52%
>   cancelled or replaced).
> - Row 27 (holds): 7 of 62 merged changes were held by a label (11%); SIGN to merged median 347 min against 80.
> - Row 28 (`HOLD-<PR>.txt`): the status page now says these files hold nothing, and HOLD-FILE-HOLDS-NOTHING warns when
>   one exists without the label. Built and live.
> - Row 29 (waiting): the wait moved from the host (now 0 at p90) to before dispatch, and that is now measured: 135
>   launchers waiting at 13:03Z, longest listed wait 5 h 06 min (class 5); the listed wait understates the real one
>   because yielding launchers lose their place (141 resets in 15 minutes, measured). Not fixed.
> - Rows 30, 31 (overload with idleness): the v3 engine has run in shadow since 12:25Z (2,956 calls compared to 13:24Z,
>   0 different). Two causes of idleness are measured: the per-host start gap chose the host, and a capped or quiet
>   head of the queue stops everyone behind it. Built for each: the load-aware host choice (in the engine file being
>   installed at 13:35Z; observe mode from 13:50Z) and the asking-head rule (on a branch with its tests; not installed).
>   Neither is deciding yet.
> - Row 38 (main goes red): the watchdog now reads GitHub's two daily full runs on main and the chat branch and pages on
>   a red one with the merges since the last green run. Built and live; no count of red days is kept yet.
> - Row 6 (a reader is still needed): unchanged. Nothing pushes an alert to a person; the Slack sink is not built.
>
> **Third log (7 Dec 15:25Z, the end of the night; what a second paper would still be able to say):**
> - Rows 30, 31 (the scheduler): NOT switched on. The hand-over lines installed in the live picker would have set the
>   engine aside at the first pick; found before any switch-on; fixed in the repo through three versions (lane 6 and the
>   observer each found a fault); installed after the release 37 cut. The engine is in shadow (11,067 calls compared in
>   3 hours; no difference in any hold; 5 differing picks, all the old picker cutting its ledger before the shadow reads
>   it). The placement rule is observing. A second paper written today would repeat the con: 97.6% of the picker's
>   answers are still refusals at a median host load of 52 of 96.
> - Row 32 (mitigations create the next failure): three fresh examples from this session, all caught before they acted:
>   the hand-over lines' argument check, the first fix that was too loose, the pipe under pipefail. And one that did
>   act earlier in the day (the pacing steps that put a host over its cores at 09:58Z and reverted themselves). The
>   lesson recorded: list the real callers and every setting first; have the owning lane check the list; repeat any
>   check that can fail one time in ten; make a validator call the validated program's own code.
> - Row 36 (verdicts from proxies): one more case found and written down: the old picker's memory of starts is a text
>   ledger cut by line count; tonight it reached back 150 to 250 seconds where the rule charges for 300. Not fixed
>   (lane 6's file, after the cut).
> - Row 46 (recorded errors): this session's own, tonight, each corrected in writing to the XO and observer: the cause
>   of the five red merges (hand rulings, not the signer's crate reading); the build-and-run split first quoted from a
>   polluted sample; which picker file each differential seed had read; an undo line naming the wrong commit.
> - Rows 2, 3, 5 (loops under units): still only guest-intake. The five cut-overs wait on the cut.
> - Rows 19, 21, 39: design accepted and partly built (lane 9's signer function in a private copy; `wholecrate-due.py`);
>   nothing live. `record` planned Monday, `on` Tuesday 8 Dec 20:00 AEDT.
> - Row 17: unchanged; one host stops Wednesday 9 Dec 18:00 AEDT by the operator's ruling.
> - Full before-and-after table: `docs/RESULTS-2026-12-07.md`.

Read-only audit. Snapshot: Sunday 6 December 2026, 21:15 to 21:25 AEDT. The plan's own deadline is 06:00 AEDT Monday 7 December and its header reads "Status: IN PROGRESS", so several rows can change overnight. Re-read before the second paper is written.

Sources read: the first white paper (`/example/review/src/build-train/docs/whitepaper-2026-12-06/build-train-white-paper.md`, all sections; research note 05 for the list of 33 modes), `docs/PLAN.md` (sections 1 to 12), `docs/RUNBOOK.md`, `docs/SCHEDULER.md`, `docs/CUTOVER.md`, `docs/BATCHING-TRIAL.md`, `/example/review/train-v3/STATUS.md` (the 21:15:31 AEDT page), and greps under `train/` and `live/rr/CHANGES.md` in the same repository.

Status rule used: status comes from what those documents and the status page say. Where I also read a small on-disk fact (a mode file, a flag file's presence, a count of event kinds in `~/train-v3/events/`), the cell says "on-disk read" so it can be told apart from a document claim. Nothing was executed, changed or measured afresh.

"Paper" below means the first white paper. "PLAN" means `docs/PLAN.md`. Line numbers are as read on 6 December.

## A. Con by con

| # | Con (one sentence) | Where in the paper | What was built for it | Status | Evidence for the status | What would still let a second paper repeat it |
|---|---|---|---|---|---|---|
| 1 | Control-plane stops cost about 31 hours in five days and raised no alert. | §8.1, §11.2, §14; "three control-plane stops add up to about 31 hours" | WP3 watchdog: `train/bin/watchdog.py`, unit `train-watchdog`, `~/train-v3/STATUS.md`, `ALERTS.jsonl`. | LIVE | STATUS.md header "by the watchdog", 21:15 AEDT; alert lines LOOP-DOWN, HOLD-FILE; RUNBOOK lists 59 test cases. No stop-to-alert table: docs claim only. | Alerts go to two files on the fleet box; no Slack sink in the code. The 19:57 page says "not been running for 16 min"; HOLD-INTEGRATION stood 4 h 57 min. |
| 2 | All loops died with the fleet box (about 8.3 h); loops were transient units or harness processes and the nine service units were disabled. | §4.6, Table 13; "all nine are disabled and inactive" | WP4: `train/services/*.service`, `install.sh`, `train/bin/cutover.sh`, `docs/CUTOVER.md`. | PARTLY (guest-intake only, 1 of 9 loops) | CUTOVER.md row 1 "DONE 01:50-01:58Z", rows 2 to 8 only "Proposed"; STATUS.md: five loops "plain process (no unit)", three on `l6-*` units. | A crash or reboot today still takes down eight of nine loops. The reboot rehearsal list (PLAN WP4 "done when") is not written. |
| 3 | The main merge loop exits on a foreign commit with a success status, is not restarted and nobody is told (unit down 15 h 57 min). | Table 13, §4.6; "ends it with a success status and no alert" | Watchdog rule LOOP-STOPPED-ON-PURPOSE; HOLD-FILE alert; WP4 `OnFailure=` and stop-reason file. | PARTLY (alert rule live; merge-main unit and stop-reason file not) | `watchdog.py:723`; RUNBOOK "does not restart"; STATUS 19:39 "HOLD-FILE HOLD-MAIN ... FOREIGN-TIP". The rule has not fired live (no such id in ALERTS.jsonl, on-disk read): fixture test only. | Restart is still a person's job. The loop runs on transient unit `l6-automerge-loop2`. No measured stop-to-alert for a deliberate stop. |
| 4 | The chat-branch runner stops on a stop file with no alert (409 min with no chat merge) and stays blocked until a person removes the file. | Table 13, §4.5; "blocks all integration merges until a person removes it" | Watchdog rules RUNNER-STOP-FILE and LOOP-DOWN merge-int. | LIVE (alert only) | `watchdog.py:748`; STATUS 19:57 "ALERT LOOP-DOWN merge-int (page ...", cleared after 8 min. | Still a manual unblock. The runner is a "plain process (no unit)". BATCHING-TRIAL finding 4 describes a new stop that "nothing restarts". |
| 5 | Nothing prevents a second copy of the merge loop from starting. | §4.6; "Nothing prevents a second copy of it from starting." | `train/services/one-copy.sh`, `install.sh --guard`. | PARTLY (guest-intake only) | CUTOVER.md step 7 and row 7: the merge-main guard, "one line in `rr/automerge-loop2.sh`", is still proposed. | Merge-main, the signer and the integration runner are not under the one-copy lock. |
| 6 | Detection depends on a reader: 24 of 33 modes were first seen by a model reading logs, and the only monitor was the observer's 30-minute check (R7). | §8.1, §4.6; [private quotation omitted] | Watchdog, one status page, event log. | LIVE | STATUS.md [private quotation omitted]; RUNBOOK [private quotation omitted]. | A reader is still needed: nothing pushes an alert to a person. If the watchdog dies the only sign is a stale time on the page. |
| 7 | The scripts that run are untracked files edited in place several times a day; the tracked copies are an old port never run (R1). | §4.1, §3; "untracked files under `/var/tmp`, edited in place" | WP1: repo `ExampleOrg/build-train`, `live/`, `train-drift.timer`, `train/bin/snapshot.py`. | PARTLY (edits recorded within 10 min; deploy from git not built) | STATUS "drift recorder ... last ran 5 min ago"; git log "live: N file(s) changed"; PLAN §10.4 and §10.7 defer deploy-from-git and retiring the product-repo copies. | Scripts are still hand-edited in place with `.bak` copies. The repo records; it does not control. 6 December's edits can be counted from `live/rr/CHANGES.md`. |
| 8 | Over a hundred tunables live as script defaults or one-line flag files, none in one configuration file. | App. B; "None is in a single configuration file." | Nothing. The v3 engine reads "the same files with the same meaning". | NOT-ADDRESSED | SCHEDULER.md "What carries over unchanged"; "Host list from config" is under "After parity". | v3 added flag files of its own: `REAPER-MODE`, `SCHED-V3-ON`, `PICK-GAP`, `PICK-CHARGE-BY-KIND`, `PICK-LOAD-WEIGHT`. |
| 9 | Several controllers act on the same rows with no shared state machine (R2: 552 moves, 214 skipped moves, 43 failed stops). | §8.4 Table 15; "Several controllers acting on the same rows" | Nothing. The reaper is one more actor that ends rows. | NOT-ADDRESSED | PLAN §10.2: "the mover, the union pruner, the reaper and the lanes can each end or move a row". | Deferred to phase 2. The number of actors went up, not down. |
| 10 | About twelve polling loops share only files; the latency floor is the sum of poll periods; cover rows and the union run in series. | §4.1, §4.2; [private quotation omitted] | Phase 2 design (one scheduler owning state). WP10 replaces only the picker's decision. | NOT-ADDRESSED | PLAN §3 "Phase 2 (after Monday, not in this plan's deadline)"; SCHEDULER.md "Not replaced: the signer, the merge step, the union check, the launch scripts". | Same loops, same polls. v3 added four polling services and a timer. |
| 11 | The train runs on the 12-core fleet box shared with every agent session, and the ssh agent every loop needs sits in the harness process group. | §4.1, §4.6; [private quotation omitted] | `train-build-agent.service` (cut-over step 6, not done). | NOT-ADDRESSED | STATUS "build ssh agent ...: UP, plain process (no unit), pid 3971071"; CUTOVER.md log: the unit ended "failed" after 10 retries and was cleared. | v3's own services also run on the fleet box. PLAN §10.13: about 165 new ssh connections a minute per host from it. |
| 12 | Six generations in ten weeks, each keeping the previous one's plumbing. | §3; "Each generation kept the previous one's plumbing" | v3 is a platform around the same loops. | NOT-ADDRESSED | PLAN §3: "the same files, byte for byte, now tracked"; §10.1: about 800 hand-generated launcher scripts. | A second paper can call v3 a seventh layer on the same plumbing unless phase 2 lands. |
| 13 | 45.7% of sampled slot-hours tested commits later replaced and only 14.0% tested the commit that merged; a started row always ran to its end. | §6.5, §11.2; "Only 14.0% of sampled slot-hours tested a commit that merged" | WP5 reaper: `train/bin/reaper.py`, unit `train-reaper`. | LIVE | STATUS "reaper (stops rows whose commit was replaced): UP"; `live/rr/CHANGES.md:987` "REAPER LIVE mode all", 01:38:11Z; PLAN §9.3 dry pass "1 of 19 live rows". No after-figure: docs claim only. | No slot-hour share since go-live. The rule is narrower than "head moved". The event log holds 11 `reaper.ended` rows for 6 December (on-disk read). |
| 14 | The avoidable share of superseded work (rows that started or kept running after the head moved) was never split out. | §6.5; "has never been split out" | `train/bin/report.py` classes "started before / after the head moved"; `v3ctl.py reaper-list`. | PARTLY (collection live; no figure published) | `report.py:266-268`; PLAN §9.3 gives one dry pass only. | No published split. Head-move time comes from a 60 s poll, not a push time. |
| 15 | A pull request has a median of 9 row launches (p90 40, maximum 131); the agents' push pattern multiplies every cost (R8). | §6.4, §8.4; [private quotation omitted] | PLAN §4: the watchdog [private quotation omitted]; `train/patches/headcheck` (inert). | NOT-ADDRESSED | No budget rule in `watchdog.py`'s alert list; headcheck README "ships inert"; PLAN §4 "Enforcement needs an operator ruling". | No cap, no quiet period, no ready mark. PLAN says the watchdog reports budgets; the code has no such rule. |
| 16 | Every row is a cold build: a new worktree rebuilds 88 crates against 1 with a kept worktree (R3). | §4.4, §11.2; "rebuild every workspace crate on every row" | WP7 kept worktree and commit affinity (lane 8's recipe); a trial comparison view in `v3ctl.py`. | BUILT-NOT-LIVE | PLAN §9.4 "lane 8 is rebasing its patches for a PR, lane 6 trials it on two slots"; nothing under "Results so far". | Nothing has changed on the hosts. No trial result is recorded anywhere read. |
| 17 | Two 96-core hosts are always on (about USD 12,075 a month recorded); the operator asked to halve cost and [private quotation omitted]. | §6.10; [private quotation omitted] | WP6 one host: `v3ctl.py gate`, watchdog CAPACITY rule, the fleet's `interim-stop.sh`. | BUILT-NOT-LIVE | PLAN §11.1 "Keep both until safe" (about USD 10,364 a month); STATUS: both hosts reachable, 10 and 13 rows running; PLAN §9.4: combined load 103 against a gate of 72. | Cost is unchanged. The gate depends on row 16, which is not live. |
| 18 | Machine cost per merged change (about USD 4.6) came from recorded figures; nothing ties cost to days or changes. | §6.10, §5.5; [private quotation omitted] | `report.py` section "Cost per merged change (machine cost only)". | PARTLY (table code exists; no figure in the docs) | `report.py:19-22` hard-codes USD 5,182 per host-month; `:336` [private quotation omitted]. | Still a recorded rate with no billing source and no hosted-CI or model cost. train2's machines are not mentioned in PLAN. |
| 19 | Red rows used 27.6% of slot-hours and the whole-backend row was red 54% of the time. | §6.4; "the whole-backend test row was red more often than green" | Nothing in v3. Lane 6's TL-CAP trial; backlog items 10, 12 and 15. | NOT-ADDRESSED | PLAN §2.6 (no retries or quarantines); "Results so far" quotes reds of 7 to 12 per 100 rows over 30-minute windows only. | No like-for-like red share by kind or by slot-hours. Backlog 15 adds a new unstable step: "13 green, 12 exit 2 and 6 exit 1". |
| 20 | Flaky signal: 77 red-then-green pairs (15.4% of pairs with a red); repeat runs used 8.7% of slot-hours; no per-test record. | §6.7, cand. 10; "Repeat runs of a step on the same commit used 89 slot-hours" | The event log keeps each row's result with host load at start and end. | PARTLY (row-level record live; per-test attempts and any policy not) | `evlog.py:114` (`load_start`, `load_end`). PLAN §4 claims "attempt number"; no such field in `evlog.py` or the rows schema. | Row-level only. No red-then-green rate by load is reported. |
| 21 | One crate has 1,405 test programs of about 245 MB; about 55 of 85 minutes of a whole-backend row is building them. | §6.4, cand. 9; "spends about 55 of 85 minutes building them" | Nothing. | NOT-ADDRESSED | PLAN never mentions it (grep for "link" and "archive": one citation in §4, used for the kept worktree). | Unchanged. It is product-repo work that no one owns in this plan. |
| 22 | Train-routed changes take a median 2.85 h from last commit to merge against 0.65 h before 14 November (p90 14.0 h). | Abstract, §6.2; "about three hours at the median" | No package of its own; `report.py` lead-time table. | PARTLY (contributing changes live: signer patch, union class 0; no lead-time figure) | "Results so far" has no lead-time line; the schedule's "first v3 report from the store" (03:00-06:00) is still ahead. | No after-figure exists. STATUS shows 154 launches waiting, "longest wait 5 h 00 min". |
| 23 | Signing takes a median 74 min; signer rounds start 23 to 40 min apart; the skip cache skips nothing. | §6.3, §11.2; "rounds started 23 to 40 minutes apart" | WP8.2: `train/patches/launch-missing-hold`, version 3 installed by lane 9. | PARTLY (shorter hold wait live; launch step still inside the signer; no skip-cache fix recorded) | PLAN "launch-missing version 3 live 05:07:34Z"; patch README: before, "median cycle ... 2,233 s over 37 rounds". No after-figure. | The README projects cycles of "16-to-19-minute", above the 10-minute design. A harness memory note of 6 December (outside these docs) records rounds killed at the 1,500 s timeout. |
| 24 | The union has a floor of about 49 min; 52% of launches were cancelled or replaced; 43% of main's successful launches were relaunches (R5). | §6.6, §11.2; "About half of union launches produced no usable verdict." | Union waiter class 0 in the picker (lane 6); WP8.3 "in-flight unions stay valid"; the store keeps each union transition. | PARTLY (union-first live; WP8.3 has no patch) | `live/rr/CHANGES.md:1112` "INSTALL union class 0", 05:59:40Z; no WP8.3 folder under `train/patches/`; PLAN §10.11 "about 87 minutes of union for nothing". | No share-with-a-verdict figure since. Still one union per change. STATUS 20:50: change-revision-1544ae0e5 "first in the main merge queue for 2 h 01 min with no hold in force". |
| 25 | Batching was off on main, the cost of a red batch was unmeasured and the required trial was not on record. | §4.5, cand. 5; [private quotation omitted] | The lanes' batching code; trial arms in `train/patches/main-batch-trial/`; `docs/BATCHING-TRIAL.md`. | BUILT-NOT-LIVE | BATCHING-TRIAL.md: [private quotation omitted]; "Still open: findings 2, 3, 4, 5 and 6"; `rr/MAIN-BATCH-ON` absent (on-disk read). | Worse than in the first paper: batching was live on integration then and is now "still off on both branches". [private quotation omitted] |
| 26 | The union is compile-only and found no real defect in 479 trees; the guarantee is not "tests pass on the merged tree". | §8.3, §4.3; "The union almost never finds a defect." | Nothing (operator ruling: union check narrow only). | NOT-ADDRESSED | PLAN §2.4 [private quotation omitted]. | Unchanged by ruling. BATCHING-TRIAL finding 1 shows what the narrowing allowed: [private quotation omitted] |
| 27 | A third of merged changes were held by a label (63 of 194); their signed-to-merged median was 226 min against 7; no log of when a hold was placed or lifted. | §6.3, §11.2; "A hold label, not machine time, drives the long tail" | WP9: change records in the event log; the "Holds" section of STATUS.md. | PARTLY (age of each hold shown; who placed it and why not recorded) | STATUS "28 open changes carry one; 28 for over 2 h 00 min"; `watchdog.py:588` shows the change's author, not the placer; durations read "at least". | No hold-duration distribution. 28 changes held over 9 h today, one of them first in the main queue (change-revision-2fd05fa2a). |
| 28 | `HOLD-<PR>.txt` files look like per-change holds and no merge script reads them. | §4.7, Table 14; "look like per-change holds and are not" | Nothing. The status page counts them. | NOT-ADDRESSED | STATUS "per-change hold files: 6 (change-revision-4df426fd0, ...)" with no note that they do not hold; `watchdog.py:1365`. | The status page lists them under "Holds", which repeats the confusion. |
| 29 | Row queue wait had a median of 9.7 min and a p90 of 76.9; 14% of rows waited over an hour. | §6.4; "49% of rows waited over 10 minutes and 14% over an hour" | Pacing patches; `admission.sample` events; the STATUS line for launches waiting at the picker. | PARTLY (wait on the host fell, before v3; wait before dispatch did not) | PLAN §9.1: "79.6 minutes on 3 Dec and 9 seconds on 5 Dec" (an independent paper's figure); STATUS "154 launcher unit(s) ... longest wait 5 h 00 min". | The wait moved upstream of the hosts. `report.py` notes that pre-dispatch wait "is not in the rows table". |
| 30 | Admission control gave overload and idleness in the same week; the picker refused 98% of calls at 44% of its load limit (R4; 32,424 held row-rounds in 3 days). | §4.4, Table 13, cand. 7; "Overload and idleness in the same week." | `train/patches/charge-by-kind`, `patches/start-gap`, `rr/PICK-LOAD-WEIGHT`; WP10 engine `train/sched/pick.py`; `train-sched-guard`. | PARTLY (load weight live; charge table and gap reverted themselves; engine not on) | PLAN results: starts "0.47 to 1.07" then "1.30 then 1.67" a minute; `CHANGES.md:1208-1209` both "REVERTED BY THE PICKER'S OWN RULE", 09:58Z; STATUS loads 31 and 72 with 154 waiting. | The same picture on 6 December: one host over its cores, the other near 46, over 140 launches waiting. Admit-to-target-load is "After parity". |
| 31 | Host load went above the core count in 68 of 215 checks and timed tests failed under it. | Table 13; "Host load above core count" | Load hold kept; the sched guard's overload rule acts only when the engine is on. | NOT-ADDRESSED | SCHEDULER.md: "At 09:58Z worker_b reached a 5-minute load of 96.7 (1-minute 110)". | It recurred on 6 December after v3's own pacing steps. |
| 32 | Mitigations create the next failure: five of 33 modes are side effects of an earlier fix. | §8.1; "mitigations create the next failure" | Self-revert rules; the fall-back guard; a trial before batching. | NOT-ADDRESSED | SCHEDULER.md overload section (pacing steps, then overload, then self-revert); BATCHING-TRIAL finding 1 (a narrowed check, then under-tested merges). | Two fresh examples on 6 December, both in changes made after the first paper. |
| 33 | A row can sit frozen with no CPU for up to 12 slot-hours; there is no timeout. | Table 13; "A row frozen with no CPU" | Watchdog HUNG-ROW rule from each row's CPU time (`train/host/rowscan.py`, `train/tests/test_hungrow.py`). | LIVE (alert only; still no timeout) | STATUS "rows with flat CPU time ...: none"; "CLEAR HUNG-ROW ... (cleared after 16 min)". No slot-hours-saved figure: docs claim only. | Nobody ends the row automatically. PLAN §10.6 still lists "A real hung-row signal" as backlog (see section E). |
| 34 | A host lost its test database (131 void rows, 25.5 slot-hours); the RAM database allows three fresh users per host. | Table 13, §4.4; "Test database lost on a host" | Nothing new. | NOT-ADDRESSED | PLAN §10.10: every row on a host shares one cluster, and one row's transaction can fail another row's tests (6 December 02:46Z). | Backlog only. A new cross-row failure was found on 6 December. |
| 35 | GitHub answers that are not the truth stopped the loop (67 stops; a 502 after a real merge); only partly fixed. | Table 13; "GitHub answers that are not the truth" | GITHUB-QUOTA alert; the reaper does nothing on a stale read. | NOT-ADDRESSED | `watchdog.py:868`; STATUS "GitHub quota" section. PLAN has no item for the merge loop's handling of bad answers. | The state is as the first paper left it ("Partly fixed"). |
| 36 | Verdicts come from proxies (log text, a label, a "required" flag): six modes and two confirmed wrong merges, one a union pass credited to the wrong change (R6). | §8.4, Table 13; "two confirmed wrong merges" | Store view `row_results` (worst step, not the wrapper's code); the batching trial arms. | NOT-ADDRESSED | PLAN §10.14: "REMOTE-RUN END rc=0" over a failed step in 18 of 31 rows; BATCHING-TRIAL: "Three changes ... merged to the chat branch on such credits". | A new wrong-credit case happened on 6 December. The signer and merge step are unchanged by design. |
| 37 | Rows cancelled or lost are recorded as void, not red (696 lines), and there is no attempt cap. | §4.3; "there is no attempt cap" | Nothing. The reaper adds `NOT-RUN stopped-superseded` voids. | NOT-ADDRESSED | RUNBOOK: "which graders read as void, never red"; "rows the reaper stopped at that head must be re-run (lane 9)". | The void list now grows with every reaped row. No cap exists. |
| 38 | Main does go red: 34 commits say so; 3 of 291 under the rows train. | §8.3; "Main does go red." | Nothing. | NOT-ADDRESSED | PLAN is silent (grep for "red main", "go red": none). | No count has been kept since. The event log has no "main red" record. |
| 39 | Per-change selection misses cross-impact (15 breaks in a week caught only by heavy lanes); neither the train nor hosted CI ran the Flutter tests. | §8.3; "Per-change selection misses cross-impact." | Nothing (operator ruling: changed parts only). | NOT-ADDRESSED | PLAN §2.4; no mention of Flutter anywhere in PLAN. | Unchanged by ruling. The Flutter gap is not picked up anywhere. |
| 40 | Merges by other routes continued after the order that only the train merges (113 of 291; 41 and 33 tip-guard hold lines on 4 and 5 December). | §6.1; [private quotation omitted] | Nothing new. A foreign tip's hold file now raises an alert. | NOT-ADDRESSED | STATUS 19:39 "ALERT HOLD-FILE HOLD-MAIN (info: ... It says: FOREIGN-TIP"; PLAN §2.2 states the rule only. | A foreign tip still stopped main on 6 December. No share-by-route figure since. |
| 41 | A release cut is not a mode of the train: hand-placed holds, protected rows and temporary cap edits; 26 cuts in 24 days confound every comparison. | §4.7, §13; "A release cut is not a mode of the train." | Nothing. The reaper never ends cut or proof rows; `REAPER-NEVER` is a hand list. | NOT-ADDRESSED | PLAN mentions a cut only in constraint §2.4; RUNBOOK reaper section. | v3's changes landed in release 36's week, so the confound is repeated. |
| 42 | Row timings existed only on the build hosts, from one hand-collected 28-hour sample; union verdicts were overwritten (138 of 592 with no outcome); queue entry was not logged. | §5.5, §12, §13; "one hand-collected 28-hour snapshot" | WP2: `train/bin/evlog.py`, `state.db`, `events/*.jsonl`, `train/host/rowscan.py`, `train/lib/collect_*.py`, `report.py`. | LIVE | STATUS "event recorder (evlog) ...: UP, heartbeat 44 s ago"; RUNBOOK unit table. WP2's "done when" (report checked against git for 2 hours) is not recorded as met. | No report output is in the docs. The live log holds 11 `sched.guard.tripped` events with no record of the engine being switched on (on-disk read; cause unexplained). |
| 43 | Eight train logs stamp a time of day with no date. | §5.3, §12; "a time of day and no date" | WP8.4 "Dated lines in every loop's log" (not done); v3 dates lines as it reads them. | PARTLY (dated on read, not at the source) | PLAN §10.5 "Eight loops still stamp a time of day with no date"; STATUS "the merge log carries no date". | Literally unchanged at the source. |
| 44 | Push time per head, per-test attempt records and cost per day (hosted CI minutes, model usage) are not recorded. | §12; "Push time per head" | Head moves seen by a 60 s poll; machine cost by a fixed rate. | PARTLY (head-move time live; the rest not built) | PLAN WP2 list has "head moves"; `report.py:336` excludes model and GitHub cost. | "Cost per green merge" as the paper defines it is still not computable. |
| 45 | Only one change had a clean before-and-after; every other comparison was confounded. | §6.11, §13; "Only one change has a clean before-and-after." | 30-minute before and after windows for each pacing switch; `v3ctl.py step`. | PARTLY (pacing switches measured; reaper, watchdog, union-first and the signer patch not) | PLAN results, start gap: [private quotation omitted]. | Changes went in "10 minutes apart" in a release week. The pacing gains that were measured were later self-reverted. |
| 46 | The observer made about 45 recorded errors, at least 35 in five days: bar shortcuts, unverified counts, guesses ahead of data, a missed alarm. | §7.5; [private quotation omitted] | Nothing. | NOT-ADDRESSED | PLAN has no observer package. BATCHING-TRIAL: the observer's review [private quotation omitted]. | No error ledger is kept. A fresh miss is already on record for 6 December. |
| 47 | Authority amplification: an observer message carries the operator's weight and was acted on within minutes, right or wrong. | §7.5, §11.2; [private quotation omitted] | Nothing. | NOT-ADDRESSED | `live/rr/CHANGES.md:1116` and `:1143` (6 December) record live signer swaps citing "OBSERVER-GO". | Unchanged. |
| 48 | Governance ambiguities: scope by self-interpretation, signer edits on an "observer GO", command against runbook, rules held only in session memory, no intervention log. | §7.7; [private quotation omitted] | Nothing. `train/services/OBSERVER-RUNBOOK.md` was taken over as it was. | NOT-ADDRESSED | PLAN never mentions an intervention log; the runbook still points at "any sample_project clone ... `scripts/buildtrain/services/install.sh`". | All six ambiguities stand. The runbook names a path that PLAN §10.7 plans to retire. |
| 49 | The observer session shares the fleet box's failures, loses its timers on restart, and its check raised flags in 96 to 100% of checks. | §7.3, §7.6; [private quotation omitted] | Watchdog as an enabled service with linger; an open-alert count on the status page. | PARTLY (stop detection moved to a service; the observer session itself unchanged) | RUNBOOK [private quotation omitted]; STATUS [private quotation omitted]. | The watchdog is on the same box. The observer's own check is not covered by these docs. |
| 50 | No model-run queue manager exists; the observer's queue powers are untested; its token cost is not recorded. | §7.4, §7.6, §7.8; [private quotation omitted] | The watchdog only (a script). No manager. | NOT-ADDRESSED | PLAN never mentions the manager (grep for "manager": none). | "A model in the loop" (operator, 4 December) is still the lane sessions, the XO and the observer. |

Count by status: LIVE 6, BUILT-NOT-LIVE 3, PARTLY 17, NOT-ADDRESSED 24 (50 rows).

## B. Cons with no measured before-and-after

Something is live for each of these, and the documents give no figure showing it worked.

- **Stops and alerts (rows 1, 3, 4, 6).** The watchdog is live. There is no stop-to-alert time per incident, which is the paper's own "confirm by" for candidate 1. The one page on the status page fired at 16 minutes, by rule, and a hold file stood 4 h 57 min after its alert.
- **Rows on replaced commits (row 13).** The reaper has been live in mode `all` since 01:38Z on 6 December. The only figure is the dry pass (1 of 19 rows). No share of slot-hours on replaced commits since go-live, and no new value for the 14.0% on the merged commit.
- **Event log (row 42).** Live, but the plan's own acceptance test (the report reproduces merges and row counts against git and the hosts for two hours) is not recorded as run, and no report output is in the documents.
- **Signer loop (row 23).** A before-figure exists (median cycle 2,233 s over 37 rounds). No after-figure.
- **Union first in the picker (row 24).** Live since 05:59:40Z. The change-log line states a pass bar; no result is in the documents read.
- **Hung rows (row 33).** The alert is live. No count of slot-hours saved.
- **Hold visibility (row 27).** Live on the status page. No hold-duration distribution and no sign that visibility shortened a hold.
- **Load weight (row 30).** `rr/PICK-LOAD-WEIGHT` is live. It was measured only together with the start gap, and that window showed [private quotation omitted].
- **Service unit for guest intake (row 2).** Live. No restart or recovery has been exercised.
- **Edits recorded in git (row 7).** Live. No figure for how many in-place edits a day still happen.

Measured, then lost: the per-kind charge has a before-and-after (starts 0.47 to 1.07, then 1.30 to 1.67 a minute), but the picker set the charge table and the start gap aside by its own rule at 09:58Z, so the measured state is no longer the live one.

## C. Cons the plan explicitly defers

- **One scheduler that owns row and change state; deploy from git (rows 7, 9, 10).** "Phase 2 (after Monday, not in this plan's deadline)". Reason: the signer and merge step are "2,300 lines that encode two months of rulings ... and are the part that works"; the event log must first give replay data to prove equal verdicts.
- **One writer per row (row 9).** PLAN §10.2, phase 2.
- **One build host (row 17).** Operator ruling, PLAN §11.1: [private quotation omitted]. The measured gate is not met (combined load about 103 against 72).
- **Kept worktree (row 16).** PLAN WP7: "it follows WP6's drain rather than gating it"; roll-out "only on a clean trial"; lane 8 is still rebasing its patches.
- **Batching on main (row 25).** Off "until the batch-base defect and the five lesser findings ... are fixed" (PLAN §11); BATCHING-TRIAL lists what must pass first.
- **Admission by measured resource (row 30).** PLAN §10.3 (a cgroup per row) is phase 2; admit-to-target-load is "After parity" in SCHEDULER.md; [private quotation omitted].
- **Cap on verification rounds per change (row 15).** PLAN §4: "Enforcement needs an operator ruling".
- **Quiet period before expensive rows (row 15).** PLAN §4: "Later".
- **Head re-check at dispatch (row 13).** SCHEDULER.md "After parity"; the patch "ships inert".
- **Row result reuse by (tree, gate).** PLAN §4: "phase 2, needs the event log".
- **Retries, quarantine, failure tallies (rows 19, 20).** Ruled out: PLAN §2.6, "recorded direction, 3 Dec". [private quotation omitted]
- **Deep speculation, full BLRD, relax-then-verify.** "Not adopted": they need workers on the order of the arrival rate, or give up the tree-equality guarantee.
- **Dated logs at the source (row 43).** PLAN §10.5, phase 2.
- **Retiring the product repo's copies (row 7).** PLAN §10.7: "once the service cut-over is complete".
- **A real reboot (row 2).** PLAN WP4: "A real reboot is not part of tonight."
- **Shared test database cluster (row 34), failed rows keeping their output, the wrapper's exit code (row 36).** PLAN §10.10, §10.12, §10.14: backlog, owners partly named (lane 6).
- **Rewriting the signer or merge step (row 36).** PLAN §3: "v3 is NOT a rewrite of the signer or the merge step in 18 hours."

## D. In the first paper's recommendations or candidate list, never mentioned in PLAN.md

- **Candidate 9, cut link cost in the product repository** (fewer and larger test executables, less debug information, build once and run from an archive). PLAN cites "nextest archives" once, as a source for the kept worktree, and proposes nothing.
- **Candidate 11, learned ordering and local-model triage** (a small model to rank the next check and predict row duration; a local model reading red logs), with §10's precondition of a held-out set of past incidents.
- **Candidate 4, third mechanism:** "sign when a head's last row finishes". PLAN covers only the launch step and the skip cache.
- **Candidate 6, second mechanism:** "lift holds one at a time".
- **Candidate 2, first mechanism:** delay expensive rows "until a head is marked ready". Only the quiet period is named, as "Later".
- **Candidate 7, second half:** "reserve capacity for timing-sensitive tests". PLAN notes lane 6's TL-CAP trial and adds nothing of its own.
- **Candidate 8, "and why":** PLAN's WP9 covers who and since when; the reason for a hold is not mentioned (and the live page shows the change's author, not the placer).
- **§12 instrumentation:** per-test attempt records; push time per head (PLAN records head moves, never push time); cost per day with hosted CI minutes and model usage; an intervention log for the observer; a decision log for the manager.
- **§9.4 transfers:** risk-aware batch composition and ordering; adaptive limits on in-flight work; gating expensive changes at peak.
- **§7 as a whole:** the observer's harm ledger, authority amplification and the six governance ambiguities; the model-run queue manager of §7.8.
- **§11.3, "for now retire train2 only":** train2's two machines (about USD 1,710 a month) and its test-only unions are not mentioned.
- **§8.3:** the Flutter tests that neither the train nor hosted CI ran; the count of red-main commits.
- **§4.7:** a release cut as a mode of the train.
- **Appendix B:** one configuration file for the tunables.

## E. Where the documents disagree with each other

1. **Pacing result.** PLAN "Results so far": "Bar met; the table stays." `live/rr/CHANGES.md:1209`: "PICK-CHARGE-BY-KIND REVERTED BY THE PICKER'S OWN RULE at 09:58:57Z". SCHEDULER.md: "The picker's own rules set aside `rr/PICK-GAP` (09:58:01Z) and `rr/PICK-CHARGE-BY-KIND` (09:58:57Z)." PLAN's results were not updated.
2. **Hung-row signal.** PLAN §10.6 lists as backlog: "A real hung-row signal ... the host scanner should report the row's CPU time." RUNBOOK: "`test_hungrow.py` # 6 cases (a row's CPU time from the host; the hung-row rule)". STATUS: "rows with flat CPU time ...: none".
3. **Reaper stage.** RUNBOOK: "`dry` (default when absent)"; PLAN §9.3 reports only a dry pass. `live/rr/CHANGES.md:987`: "REAPER LIVE mode all". None of the five listed documents states the reaper's live stage.
4. **Which engine decides.** RUNBOOK: "The first lines of `STATUS.md` say which engine decides." The 21:15 STATUS.md has no such line (the code prints one only for the v3 engine or its shadow).
5. **Scheduler replacement.** PLAN §11.2: "Replace the scheduler too"; §12.1: "The load-aware placement rule goes live tonight as well". `train/sched/README.md`: "built and tested on stub hosts only ... no flag file has been created anywhere". On-disk read at 21:17 AEDT: the live `rr/slotpick.sh` has no hand-over lines and no `SCHED-V3-*` file exists. So the engine is BUILT-NOT-LIVE, with no shadow running.
6. **One host.** PLAN §3 table: "one host by default". PLAN §11.1: "Keep both until safe". The later ruling stands.
7. **Work package numbers.** PLAN §4 says "The reaper (WP6)", "Its stops become alerts (WP5)", "Main batching up to four (WP8)", "Kept worktree (WP7)". In PLAN §5 the reaper is WP5, the watchdog WP3 and one host WP6.
8. **Attempt number.** PLAN §4: "Event log records each row's result, attempt number and host load." No attempt field exists in `evlog.py` or the rows schema.
9. **Budget report.** PLAN §4: "the watchdog reports changes over a budget." No such rule is in `watchdog.py`.
10. **Slack.** PLAN WP3: "plus Slack through the fleet's sender when one is reachable from a service." No Slack sink is in the v3 code.
11. **Who holds a change.** PLAN WP9: "who has which change held, since when". The status page prints the change's author (`watchdog.py:588`).
12. **Signer patch scope.** PLAN WP8.2: "take `launch-missing.sh` out of the signing pass (its own unit) and fix the skip-cache age". The patch README: one hunk that shortens the hold wait inside the cycle.
13. **Where the paper lives.** PLAN header: "`reports/whitepapers/build-train-2026-12-06/...` in the harness repo". PLAN §12.2: "committed to this repository (`docs/whitepaper-2026-12-06/`, commit revision-014d35a4c)".
14. **Batching on integration (a change of state, not a contradiction).** Paper §4.5: "Batching is live on the integration branch (since 2 December)". BATCHING-TRIAL.md: "Batching is still off on both branches."

## F. Notes on evidence quality

- Rows 13, 25, 42 and item E5 each lean on one small on-disk read beyond the listed documents (`~/train-v3/REAPER-MODE` reads `all`; `rr/MAIN-BATCH-ON` and `rr/SCHED-V3-*` absent; counts of event kinds in `~/train-v3/events/2026-12-06.jsonl`). These were read once, at 21:17 AEDT.
- The 11 `sched.guard.tripped` events in the live event log are unexplained. Hypothesis, not confirmed: a test or rehearsal run wrote to the live store. If the second paper counts trips from the store, check this first.
- The event files for 1 to 5 December carry a modification time of 6 December 12:06 (on-disk read), so they are a backfill from the old logs, with the old logs' limits, not five days of v3 recording.
- No figure in this file was measured afresh. Every number is quoted from a document, the status page or a file named beside it.
