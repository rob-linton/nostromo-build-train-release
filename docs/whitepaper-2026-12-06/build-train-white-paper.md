# The Build Train: Anatomy, Measured Performance and Optimisation Candidates for an Agent-Fed Merge Queue

<div class="meta">

NOSTROMO fleet engineering · white paper · 6 December 2026 · version 1.0

</div>

## Abstract

<div class="abstract">

The build train is the in-house merge queue that verifies every change to the product repository before it reaches the main branch. It is fed by a fleet of AI coding agents, which merged 4,249 changes to main between 6 October and 6 December 2026. This paper documents the train as the first step of an optimisation programme. We read the live scripts, service state and logs, the history of main, GitHub records for 4,214 merged pull requests and a 28-hour sample of 3,013 finished test jobs; every figure carries its sample size, window and evidence tier. The design passed through six generations in ten weeks. The current merge loop made 178 of the 291 merges to main from 1 to 6 December. Their median time from last commit to merge was 2.85 hours, against 0.65 hours before 14 November: signing took a median 74 minutes, and a change with no hold then merged in 7. Of 592 merged-result check launches, 43% passed, 52% were cancelled or replaced, and the only failure was a seeded probe. Only 14.0% of sampled machine time tested the commit that merged; 45.7% tested commits later replaced. All 304 loop merges landed exactly the tree that was checked and main needed no revert, yet 34 commits repaired a red main and control-plane stops cost about 31 hours in five days. A frontier-model observer found causes that scripts missed and made about 45 recorded errors. The decision rules are sound; the machinery around them, work on replaced commits and missing instrumentation are where optimisation should start. Published practice supports batching, supersede-aware scheduling and build reuse; no purpose-built open-weight model exists for this job.

</div>

## 1 Introduction

**Problem.** The product repository is a Rust workspace of about 75 crates with Flutter front ends. Almost all of its changes are written by AI coding agents. Each agent session with its own clone is a **lane**; a controller agent, the **XO**, directs the lanes; a separate frontier-model session, the **observer**, reports to the human **operator** and rules on the operator's behalf. Between 6 October and 6 December 2026 this fleet merged 4,249 changes to main, a mean of 69.4 a day. The **build train** is the system that decides whether a pull request may merge. Published merge queues assume a change is pushed once or twice and then waits. Agents push repeatedly, open many changes at once and rework them while tests run, and the train must absorb that on two build machines with test jobs that take from minutes to hours.

**Why now.** On 3 December 2026 the operator changed the train's goal: [private quotation omitted] The same day, after a cloud bill described as a "major crisis", the operator asked to halve the train's cost. The stated purpose of this paper is: [private quotation omitted]

**Contributions.** The paper gives a dated history of six generations (Section 3); the architecture as read from the running scripts, including planned parts that do not yet exist (Section 4); a performance dataset (Sections 5 and 6); a ledger of the observer's contributions and errors (Section 7); failure modes, strengths and root causes (Section 8); a comparison with Uber's SubmitQueue and other published queues and a survey of open-weight models (Sections 9 and 10); and ranked optimisation hypotheses with the instrumentation needed to test them (Sections 11 and 12).

**Scope.** The paper covers the train for main and for the chat program's integration branch. All research was read-only on the fleet box; the build machines were not read, no build was run and no cloud call was made. The candidates in Section 11 are inputs to the optimisation programme, not decisions.

**Terms** (full glossary in Appendix A). A **row** is one detached test job in one slot of a build machine. A **slot** is a lock file plus a directory tree that holds one row at a time. The **head** is the commit at the tip of a pull request. An **arm** is a per-head run of the repository's script gates with the Rust build tool stubbed out. A **cover row** runs, with the real build tool, a gate the arm could not run. The **signer** is the script that grades a head against the merge bar and writes a **receipt**. A **union** is a compile-level check of the exact tree a merge would produce. A **hold** is a file or label that stops merging. A **cut** is a release build taken from the tip of main.

## 2 Background and related work

**Merge queues.** A merge queue tests a change against the state it will land on. Published designs give three guarantees of decreasing strength: every commit on main was tested exactly as merged (Uber SubmitQueue in 2019 [1], Zuul's gate [14], Rust's bors [15][16]); every batch was green, though not every commit in it (Kubernetes Tide [20], Rust rollups [15], GitHub merge groups [17]); or main may break while a "verified" pointer advances only over tested commits (Google's green head [10], Uber in 2026 [7][8], Anthropic [27]).

**Uber.** SubmitQueue is the most complete published account of a speculative queue: a tree of possible outcomes ranked by learned probabilities (2019) [1], a bypass rule for small changes behind large ones (2023) [3], build-time prediction and probabilistic prioritisation (2025) [4][5], and in 2026, under AI-generated load, a relaxation of the always-green guarantee [7]. Section 9 covers it.

**Batching.** Testing several changes together and splitting on failure is the best-evidenced way to raise throughput with few machines. At Ericsson it saved 72% of test executions, or 42% once flaky failures were counted [24]. Across open-source projects, batches of four cut executions by 48% and feedback time by 32% where fewer than 40% of builds fail [25].

**Test selection.** Large organisations run only the tests a change can affect and keep a full run as a net. Google selects by build-graph dependency [9][11]; Meta's learned selector runs under a third of those tests and still reports over 99.9% of faulty changes, backed by a full run on trunk every few hours [31]. In hosted CI fixed overhead erodes the saving [32].

**Flaky tests.** At Google 84% of pass-to-fail transitions were caused by flaky tests [11]. In a 52-project study 46.5% of flaky tests changed their failure rate when CPU or memory was restricted [39]. Queues therefore pair retries with a per-test reliability record [6][13][40][41].

**Agent-driven load.** Merge replays of agent-authored pull requests find textual conflict rates of 27.67% [29] and, in a preprint, 19.8% to 41.7% [30]. No peer-reviewed or first-party publication was found on a language model supervising a merge queue.

## 3 System history: six generations, 24 Sep to 6 Dec 2026

The train passed through six generations in ten weeks, with a further layer in progress (Table 1). Every transition followed a named incident or a recorded operator order. Tier: measured (commits, file dates and log lines read on 6 December) unless marked.

**Table 1.** Generations of the build train. Dates are 2026.

| Gen | Dates | Design | Trigger |
|---|---|---|---|
| G0 | 24 Sep (hours) | Hand-run owner scripts on the fleet box | Operator ruling: [private quotation omitted] |
| G1 | 24 to 28 Sep | In-repo batch runner: one union of all registered branches under one build lock | One build at a time on the shared box; lanes waited "about an hour" |
| G1b | 29 Sep to 6 Nov | Same runner in remote mode: shared build VMs, then the fleet's own cloud host (28 Oct) | More cores than the box allowed (inferred); later, contention on the shared VMs |
| G2 | 7 to 17 Nov | "Pilot" rules: test what changed, full run every 6 h; a lane-run two-slot dispatcher | Operator's pilot order of 6 Nov |
| G3 | 16-18 Nov to 28 Nov | train2: a daemon that reads its queue from GitHub labels, builds a union once and merges | Plan goal: registration to merge under 60 min |
| G4 | 1 Dec to date | Rows train on two 96-core machines: per-head rows, signer, union chain, merge loops | Operator: [private quotation omitted] |
| G5 (layer) | 4 Dec to date | Guest self-service; services, watchdog and model manager; batching on main | Crash of 4 Dec; operator orders of 4 and 5 Dec |

**G0 to G1b.** On 24 September the fleet box allowed one Rust build at a time and each lane compiled the whole workspace, so the operator ruled that changes be batched into one build. The first in-repo train had 15 candidates and dropped more than half on merge conflicts in one shared document (the notes give 8 in one place and 9 in another); its lint step took 42 minutes and was red from a fault already on main, which cost a second run to prove. Remote mode arrived on 29 September, a shared pool of build VMs on 6 October and the fleet's own cloud host on 28 October.

**G2.** On 6 November the operator ordered that efficiency rules proven on a sister fleet transfer here: a lighter merge bar, tests for the changed crates and their dependants, and a full run about every six hours. The first pilot train faced [private quotation omitted]. Main received 212 and 273 merges on 7 and 8 November, the two highest days in the window.

**G3.** train2 went live between 16 and 18 November. On its first day registration to merge took 20 to 100 minutes; the slow cases were held by GitHub's own test shards, which took 89 to 102 minutes. On 18 November, on the observer's advice, four green changes merged ahead of two still in checks; two of them broke a test target together and main was red for over an hour. The operator: [private quotation omitted]. On 28 November the daemon merged four changes that a lane had marked as held in a ledger but not with the label the daemon read. It was stopped, then restarted four minutes later with merging off, and kept running test-only unions into December.

**G4.** On 1 December the observer showed that the chat branch's test queue was 3 to 9 hours deep on three slots while the one build host averaged 18% CPU (recorded). The operator authorised two more machines. In about 72 hours the lanes built the present design live, and the heavy GitHub test lanes were moved off pull requests onto a schedule, after each change had waited about 50 minutes for them and after a hosted-CI bill of about USD 15,000 (recorded). A third machine was launched on 2 December and stopped the same day: [private quotation omitted].

**G5.** On 3 December the goal became time on the train, then cost. On 4 December at 00:47 AEDT a crash on the fleet box killed every train loop (Section 5.4). The operator ordered that the train run without the agent harness, with a watchdog, and that the queue have [private quotation omitted]. On 5 December the operator ruled that per-change tests cover only the changed parts, with a full run before a cut, and approved combined checks of up to four changes on main. Neither the service cut-over nor batching on main is switched on as of 6 December.

**What the record shows.** Each generation kept the previous one's plumbing: the rows train still launches every row through the first runner's remote-run command. The unit of testing shrank from a union of all ready branches to one head's rows plus one union per queued change, and is now moving back towards batches of four (H). Git records 232 commits on the core train paths since 24 September, but from 1 December most change happened in untracked live scripts: the signer alone has between 103 and about 130 dated copies in five days (two counts).

## 4 Current architecture

This section describes the train as read on the fleet box on 6 December 2026 between about 10:00 and 10:45 AEDT (measured unless marked). Figure 1 shows the components and the flow.

![Figure 1](figures/fig5-architecture.svg)

<p class="caption"><b>Figure 1.</b> Components and flow of the current train. A change is pushed; the cover launcher starts its rows; the slot picker and mover place them on 43 slots across two 96-vCPU build hosts; the signer grades each head and writes a receipt and a queue line; the union chain checks the tree each queued merge would produce; the merge loop squash-merges only a head that still matches its receipt. Supervision (lanes, XO, observer, operator) is outside the merge path: only scripts merge. Source: live scripts and unit state read 6 Dec 2026.</p>

### 4.1 Components

The train is about twelve polling loops in bash and Python. They run on the fleet box, a 12-core machine shared with every agent session, and drive two build hosts over ssh. Files are the only shared state; no component holds a global view. The scripts that run are untracked files under `/var/tmp`, edited in place several times a day. The tracked copies in the product repository are an older port that has not been run.

**Table 2.** Main components (owner lane in brackets).

| Component | Period | Role |
|---|---|---|
| Main merge loop (L6) | 60 s | Walks the main queue; applies the merge-step checks; squash-merges |
| Main tip guard (L6) | each round | Finds a commit on main the loop did not make; writes a hold; the loop exits |
| Signer timer (L9) | nominal 600 s | Grades every ready head; writes receipts and queue lines; launches missing rows |
| Integration runner `amrun` (L9) | 120 s | Bash wrapper that re-arms the chat-branch merge loop after each merge |
| Union prune loop and chain (L9) | 120 s | Predicts each queued merge tree; launches and cancels union rows |
| Autocover (L6) | 60 s | Launches a cover row for each gate the arm could not run |
| Slot picker (L9, L6) | per launch | Chooses a slot by queue length and host load, or answers HOLD |
| Slot mover (L6) | 60 s | Moves rows queued over 120 s; cancels queued rows whose head moved |
| Guest intake (L6) | 120 s | Admits an external contributor's changes in the lowest queue tier |

### 4.2 The path of a change

A change reaches main only through a squash merge issued by the main merge loop, guarded against a moved head. Before that: (a) three light GitHub checks are green (change detection, Rust formatting, Flutter analysis); (b) the arm, its cover rows, feature-gated rows and the lane's own rows have run at that head; (c) the signer has written a receipt for that exact head and appended a queue line; (d) a union has passed on the tree the squash will produce, unless the head's tree already equals it or the change is documentation only. Heavy test lanes never run on a pull request; they run on a schedule twice a day and by hand on a cut commit.

Every hand-off is a poll, so the floor on latency is the sum of the poll periods, dominated by the signer's round. The union is launched only after signing, so cover rows and the union run in series for a given head.

### 4.3 The merge bar

- **Layer 1, per head (signer).** The verdict is SIGN only when no refusal reason remains: the pull request is open and not a draft; every step's newest result at the head is green and none is running; a step that names a test ran at least one; every feature-gated row selected by the changed crates is green; every changed code unit has a green step that ran its own tests; every crate with a changed Rust file passed the linter with warnings as errors; each arm gate is green, identical to a fixed baseline failure, or covered by a green cover row; and the light CI checks are green.
- **Layer 2, per merge result (merge step).** The receipt exists; the signer re-checks the head just before merging; CI is green; a simulated merge is clean; and either the head's tree equals the merge result, or the change touches only documentation Markdown, or a union passed on the simulated tree for this change.

The union is compile-only: a workspace check that includes test code, a feature build, compile-only versions of the selected feature-gated rows and, by switch, three script gates. It runs no backend test and no Flutter test. The guarantee is therefore "the merged tree compiles with its tests, and the head's own tests passed on the head", not "the tests pass on the merged tree". A newer green re-run clears an older red for all but one step label; there is no attempt cap. Rows cancelled or lost to host faults are recorded as void, not red (696 lines in the void list).

### 4.4 Slots, worktrees and builds

Each build host has 96 vCPUs and 185 GB of memory. Forty-six slot names map to the two hosts and three are withdrawn, leaving 43. Each slot has its own clone and its own persistent build output directory. Every row creates a new git worktree and builds into the slot's directory with incremental compilation off and no compiler cache. Because the build tool judges freshness by file times, a new worktree makes it rebuild every workspace crate on every row: a lane measured 88 crates rebuilt per row against 1 with a kept worktree (recorded, 3 December). Test databases come from a RAM-disk PostgreSQL limited to three concurrent fresh users per host.

Admission is governed by host load, not slot count. A host whose 5-minute load is above 90 gets no new row, and each recent start adds 10 to the load compared with that limit. In a 5.4-minute live sample on 6 December the picker recorded 11 picks and 564 HOLD answers while both hosts sat at a load near 40 on 96 cores and 92 launcher units waited. On 3 December a lane's plan had described slots as full round the clock. The binding constraint appears to have moved from slot count to the admission rule (H; two single-moment samples).

### 4.5 The integration branch and batching

The chat program's integration branch shares the signer, slots, picker and union machinery. Its merge runner merges strictly in queue order, exits after one merge and is re-armed by `amrun`; any stop writes a file that blocks all integration merges until a person removes it. On main a stop parks only that queue line.

Batching is live on the integration branch (since 2 December) and off on main. On integration one union covers up to four queued changes and a red is bisected; the chain log shows 24 credits and no bisect, so the cost of a red batch is unmeasured. On main the batching code went into the live scripts on 5 December (UTC) behind a flag file that does not exist, and main's chain log has no batch line. The operator's decision requires a trial showing the same verdicts as singles first; no record of one was found.

### 4.6 Services, supervision and what does not exist

The plan to make the train independent of the agent harness ("Program D") is half done. Nine `train-*` service unit files were installed on 6 December; all nine are disabled and inactive. The loops still run as seven transient units, which a reboot would lose, plus three processes inside the harness's own process group: the signer timer, the union prune loop and the ssh agent every loop depends on. The main merge loop restarts only after its 115-minute cap; a deliberate stop (a tree difference or a foreign commit on main) ends it with a success status and no alert. Nothing prevents a second copy of it from starting.

No train watchdog and no model-run queue manager exist on disk, and `amrun` is a bash wrapper of about twelve lines, not a model (Section 7.8). The only monitor today is the observer's 30-minute check.

### 4.7 Holds and release cuts

Three hold files stop all merges, main merges or integration merges. A label containing "hold" stops one change at the chain and at the merge step; the signer reads no labels. Files named `HOLD-<PR>.txt` look like per-change holds and are not: no merge script reads them.

A release cut is not a mode of the train. It is run with hand-placed hold files, a priority list, protected rows and temporary edits to caps inside the scripts, and the release itself is built on a fresh machine made for that cut. Release rows compete for the same 43 slots. The release ledger shows 26 cuts between 13 November and 6 December.

## 5 Method

### 5.1 Data sources, windows and sample sizes

**Table 3.** Data sources. AEDT is UTC+11; times ending in Z are UTC.

| Source | Window | Size |
|---|---|---|
| First-parent history of main | 6 Oct to 6 Dec 09:17 AEDT (last fetch) | 4,249 commits |
| GitHub pull-request records | merged in the same window | 4,214 to main; 186 to integration |
| Train logs: merge loops, chain, signer, tip guard | 1 Dec to 5 Dec 23:18Z | 408 signer rounds; 10,543 launch records; 592 union launches |
| Finished-row table with durations | 1 Dec 23:01Z to 3 Dec 03:11Z (28.2 h) | 3,013 rows |
| Observer check records | 1 Dec 13:36Z to 5 Dec 22:54Z | 215 checks |
| Live scripts, units and state files | 6 Dec, about 10:00 to 10:45 AEDT | read once |
| Older generations | 27 Oct to 30 Nov | 358 batch-train result files; a free-text ledger |

Git and GitHub cover the whole window. The train's own logs on the fleet box cover 1 December onward, and row durations and exit codes exist locally for one hand-collected 28-hour snapshot. Nothing was read on the build hosts.

### 5.2 Definitions

The train metric is **head commit to merge**: from the commit date of a pull request's last commit to GitHub's merge time. Created-to-merged includes draft time and backlog age and is not used to judge the train. Periods: A = 6 October to 13 November, B = 14 to 30 November, C = 1 to 6 December. Merge route: "merge loop" means the merge commit is logged by the current train's main loop; "train2 label" means the pull request carried that label and was not merged by the loop; "other" is neither. Percentiles use linear interpolation over the stated n.

### 5.3 How dates were recovered

Eight train logs stamp each line with a time of day and no date. Dates were assigned by counting midnight roll-overs back from the file's modification time and re-pinning at every line with an independent absolute time. Checks: 194 of 194 merge lines fall within 18 seconds of their merge commit; 153 of 153 chain launches within 1 second of their launch record. The method failed on the cover launcher's log, whose writers interleave, so no per-day figure is quoted from it.

### 5.4 Disagreements between sources

**Table 4.** Where the research notes disagree, both readings are given.

| Topic | Reading A | Reading B | Treatment |
|---|---|---|---|
| Length of the 4 Dec outage | "About 8 h"; nothing merged 00:47 to 08:46 | Main merge gap 00:05 to 08:59 (8.9 h); loops silent 496 min; 584 min between loop merges; chat branch 787 min | All reported; they measure different things |
| Cause of that outage | The desktop session crashed | The harness crashed; the box crashed | Not resolved; the loops died together |
| Main loop stop, 4 to 5 Dec | Unit down 15 h 57 min after a foreign-commit exit | Log silent 918 min; main still took merges by other routes | Both; whether the stop was wanted is not recorded |
| Chat runner stop, 5 Dec UTC | Stop file in place 2 h 53 min | No chat merge for 409 min; "about six hours" in the observer's note | All reported |
| Is `/tmp` a RAM disk | Yes (the lanes' change log; one researcher) | `df` shows the root disk | Not resolved |
| Build-host disk | 3,000 GiB (launch record, 1 Dec) | 8 TiB, 7.8T, 8,192 GB (later files) | Not resolved; possibly resized |
| train2 "disabled since 28 Nov" | Skill text and a memory note | Ledger: re-enabled the same hour with merging off | "Disabled" means it no longer merges |
| Period A "before any train" | No row runner before 14 Nov | Batch trains ran from 24 Sep; 358 result files from 27 Oct | Period A is "before the row runner" |
| Signer round interval | Median 10 min, 90th percentile 29 (408 rounds) | 23 to 40 min (12 rounds, 5 Dec 16:52Z to 22:43Z) | Both; the later sample is the degraded state |

### 5.5 What could not be measured

Row start, end and exit code are kept only on the build hosts, so queue wait, run time, outcome rates and slot-hours exist for the 28-hour sample only, for finished rows only. Union verdicts are overwritten on relaunch, so 138 of 592 launches have no local outcome. train2 left no local record of its queue or merges. No log records when a change entered a merge queue or when a hold was added or lifted. No local record ties cost to days or to changes. Push time is not available.

### 5.6 Evidence tiers

- **Measured (M):** counted or read from a primary artefact (git history, GitHub record, log, script, unit state) by this study on 6 December 2026.
- **Recorded (R):** written down earlier by the observer, the XO or a lane and not re-measured here.
- **Hypothesis (H):** an inference.

Figures in Section 6 are measured unless marked. Where an earlier observer figure could not be reproduced, both are given.

## 6 Results: performance

### 6.1 Throughput

Main received 4,249 merges in 61.4 days. Over the 61 complete days from 6 October to 5 December the mean was 69.4 a day, the median 53, the minimum 0 and the maximum 273. The median interval between merges was 4.4 minutes (n = 4,248), and there is no night trough.

![Figure 2](figures/fig1-merges-per-day.svg)

<p class="caption"><b>Figure 2.</b> Changes merged to main per day, 6 October to 6 December 2026 (n = 4,249 merges; 6 December is a part day), split into merges made by the current train's merge loop (178, all from 1 December) and merges by other routes (4,071). The peak is 273 on 8 November; the week of 19 to 25 October has 45 merges. Source: data/merges_per_day.csv. Tier: measured.</p>

**Table 5.** Merges to main and head-commit-to-merge time by week. Lead-time n per week: 420, 569, 45, 535, 626, 592, 506, 574, 347.

| Week from (Mon) | Merges | Per day | By merge loop | p50 (h) | p90 (h) |
|---|---|---|---|---|---|
| 5 Oct (6 days) | 420 | 70.0 | 0 | 0.29 | 1.99 |
| 12 Oct | 569 | 81.3 | 0 | 1.43 | 10.8 |
| 19 Oct | 45 | 6.4 | 0 | 0.07 | 0.55 |
| 26 Oct | 536 | 76.6 | 0 | 1.90 | 17.4 |
| 2 Nov | 629 | 89.9 | 0 | 0.35 | 5.37 |
| 9 Nov | 619 | 88.4 | 0 | 0.55 | 4.34 |
| 16 Nov | 507 | 72.4 | 0 | 1.29 | 5.91 |
| 23 Nov | 574 | 82.0 | 0 | 3.56 | 35.3 |
| 30 Nov | 350 | 50.0 | 178 | 1.44 | 10.4 |

The current merge loop made 178 of the 291 merges to main from 1 to 6 December (61%): 10 of 46, 77 of 89, 32 of 36, 8 of 29, 34 of 73 and 17 of 18 by day. The low shares on 4 and 5 December coincide with 41 and 33 tip-guard hold lines for commits the loop did not make. Merges by other routes continued after the operator's 3 December order that only the train merge to main (R). On the integration branch 186 pull requests merged from 30 November, 126 of them by a merge loop.

Before 1 December the split between "train" and "other" cannot be made: the train2 label marks registration, and GitHub records the same account for every route. Daily counts swing between 2 and 273 with no change to the train, so throughput reflects the fleet's output and release cuts as much as the train (H).

### 6.2 Lead time by route and period

Across the 4,214 pull requests merged to main, head commit to merge has median 1.10 h, 90th percentile 9.27 h and 99th percentile 84.1 h.

![Figure 3](figures/fig2-lead-time-by-week.svg)

<p class="caption"><b>Figure 3.</b> Time from a change's head commit to its merge on main, median and 90th percentile by week of merge, log scale (n = 4,214 pull requests; weekly n from 45 to 626). The latest week (from 30 November, n = 347) has median 1.44 h and 90th percentile 10.4 h; the week from 23 November (n = 574) has 3.56 h and 35.3 h. Source: data/lead_time_by_week.csv. Tier: measured. The head commit time is the commit's own date, not the push time.</p>

**Table 6.** Head commit to merge on main by route and period, hours.

| Period and route | n | p50 | p75 | p90 | p99 |
|---|---|---|---|---|---|
| A, 6 Oct to 13 Nov, all | 2,649 | 0.65 | 2.63 | 7.66 | 73.1 |
| B, 14 to 30 Nov, other | 561 | 0.62 | 2.57 | 4.79 | 13.6 |
| B, train2 label | 716 | 2.98 | 7.77 | 27.4 | 110.0 |
| C, 1 to 6 Dec, merge loop | 178 | 2.85 | 6.77 | 14.0 | 61.5 |
| C, other | 98 | 1.06 | 3.76 | 6.10 | 13.6 |
| C, train2 label | 12 | 4.44 | 6.75 | 10.0 | 11.7 |

Changes that went through a train took about three hours at the median in both November and December, against 0.6 to 1.1 hours for changes that did not. The December loop's 90th percentile (14.0 h) is half that of train2-labelled changes (27.4 h) at an unchanged median, but the December sample is 178 changes in five days that include a release cut and many holds, so the difference cannot be attributed to the machines or the loop (H).

By change type, documentation-only changes (n = 793) have a median of 0.23 h and backend code (n = 1,222) 2.04 h. In December test-only changes were slowest: median 10.1 h (n = 24). On the integration branch (n = 186) the median is 1.84 h.

### 6.3 Train-internal timing

**Table 7.** Intervals for the 194 changes merged by the main loop (178 to main, 16 early ones to integration), 1 to 5 December, minutes. "Signed" is the earlier of the first SIGN verdict and the receipt file time.

| Interval | n | p50 | p90 | Max |
|---|---|---|---|---|
| Head commit to signed | 194 | 74 | 380 | 4,923 |
| Signed to merged, all | 194 | 24 | 351 | 3,271 |
| Signed to merged, never held by label | 131 | 7 | 122 | 217 |
| Signed to merged, held at least once | 63 | 226 | 1,617 | 3,271 |
| Union pass logged to merged | 94 | 1 | 1 | 13 |
| Head commit to merged | 194 | 148 | 749 | 4,976 |

Three results follow. The wait before signing is larger than the wait after it for an unheld change (74 against 7 minutes). A hold label, not machine time, drives the long tail after signing: hold-label refusals are 71.8% of the 10,905 refusal lines in the main loop's log (the lines count waiting passes, not changes). Once a union passes, the merge follows within a minute.

Signed-to-merged for unheld changes was 3 and 5 minutes at the median on 1 and 2 December (n = 18, 81) and 77 and 79 minutes on 5 and 6 December (n = 15, 12). The early merges were mostly changes whose union was already complete or not needed; from 3 December main was serialised behind the chain with an in-flight cap. On the integration branch (n = 110) signed to merged has median 57 minutes and head commit to signed 114.

The signer ran 408 rounds from 1 to 5 December. Of 943 heads graded, 328 (35%) reached SIGN; first graded to first SIGN took a median 82 minutes. A round graded a median 88 ready changes on 2 December and 166 on 6 December, and its duration rose from 5.4 to 11.8 minutes. In the last 12 rounds read, rounds started 23 to 40 minutes apart. The likely cause is that each round also tries to launch up to eight missing rows, at up to 180 seconds each, while the picker is holding (H). The signer's skip cache has an age limit shorter than the round, so it skipped nothing in the last six rounds.

### 6.4 Rows and slot-hours

**Table 8.** Rows by kind in the 28-hour sample (n = 3,013 finished rows, 1 Dec 23:01Z to 3 Dec 03:11Z), minutes.

| Kind | Rows | Slot-hour share | Wait p50 / p90 | Run p50 / p90 | Red |
|---|---|---|---|---|---|
| Cover row | 1,392 | 26.8% | 13.5 / 92.1 | 7.0 / 22.0 | 9% |
| Lane's own row | 698 | 19.5% | 9.0 / 71.3 | 13.1 / 39.7 | 25% |
| Vector security suites | 134 | 15.2% | 3.7 / 68.5 | 64.9 / 88.0 | 31% |
| Whole-backend tests | 97 | 15.0% | 12.5 / 65.9 | 112.8 / 148.7 | 54% |
| Feature-gated row | 327 | 8.2% | 10.9 / 67.1 | 8.3 / 38.4 | 4% |
| Other named row | 190 | 8.1% | 2.5 / 38.5 | 11.4 / 63.4 | 25% |
| Union | 113 | 4.8% | 0.5 / 17.2 | 28.8 / 52.9 | 0% |
| Release proof | 62 | 2.5% | 0.5 / 36.9 | 19.1 / 55.1 | 5% |

Over all rows the queue wait has median 9.7 minutes and 90th percentile 76.9; 49% of rows waited over 10 minutes and 14% over an hour. Run time has median 11.0 and 90th percentile 54.7. An earlier observer note gave a median wait of 28 minutes; it was not reproduced.

A head's cover rows number 7 at the median and take 105 minutes from first queued to last finished for 107 slot-minutes of work (n = 234 heads); the observer's earlier [private quotation omitted] was not reproduced. Over 1 to 6 December (10,543 launches, 546 pull requests) a pull request had a median of 9 launches (90th percentile 40, maximum 131) on a median of 2 head commits.

Of the 3,013 rows, 78.7% were green, 15.1% red and 6.2% ended with no step recorded. Red rows used 27.6% of the slot-hours, and the whole-backend test row was red more often than green. Per-row cost was recorded, not re-measured: about 58 cores compile and link while about 4 run tests; one crate has 1,405 integration-test programs of about 245 MB each, and a whole-backend row spends about 55 of 85 minutes building them (R).

### 6.5 Work on superseded commits

![Figure 4](figures/fig3-slot-hours-by-what-tested.svg)

<p class="caption"><b>Figure 4.</b> Share of slot-hours by what the row tested, 28-hour sample (n = 3,013 finished rows; 1,022 slot-hours as the sum of the table's rounded rows, 1,021 in the notes' text; 1 Dec 23:01Z to 3 Dec 03:11Z; pull-request state read on 6 December). 32.5% went on a since-replaced commit of a change still open, 13.2% on an earlier commit of a merged change, 14.0% on the commit that merged, 22.2% on rows with no change number (lane and release rows), 7.5% on the current commit of an open change, 4.8% on merged-result trees, 4.1% on changes closed without merging and 1.7% on changes outside the data pull. Source: data/slot_hours_by_what_tested.csv. Tier: measured.</p>

Only 14.0% of sampled slot-hours tested a commit that merged; 45.7% tested a commit that was later replaced. The measure depends on the date the pull-request state is read: the observer, reading on 3 December, recorded 7% and 31 to 35% for nearly the same rows. By launches over 1 to 6 December, 1,654 of 3,180 launches for since-merged changes (52.0%) were on a superseded commit, and only 91 of those (6%) were queued after the final head's commit time.

That last figure matters. Most "superseded" work is ordinary iteration: a row ran, went red or was overtaken, and the agent pushed a fix. The avoidable part (rows that started, or kept running, after their head was replaced) has never been split out. The slot mover cancels queued cover rows whose head moved (113 logged) but does not stop a row that has started.

### 6.6 Merged-result (union) checks

![Figure 5](figures/fig4-union-outcomes.svg)

<p class="caption"><b>Figure 5.</b> Outcomes of 592 merged-result (union) check launches on both branches, 1 Dec 17:43Z to 5 Dec 23:04Z: 254 passed (43%), 172 were cancelled because their tree was no longer a queued merge result or the row was stopped (29%), 138 were replaced by a relaunch so that no outcome was kept (23%), 27 were pending when read (5%) and 1 failed (0.2%). Source: data/union_outcomes_by_kind.csv. Tier: measured.</p>

About half of union launches produced no usable verdict. The single failure is a seeded negative probe; no real red union is recorded in 479 status files, although a red that was later relaunched would have been overwritten. Launch to recorded pass took a median 49 minutes (n = 254), of which the run itself is about 29 (n = 113 rows). A cancelled union had been queued or running a median 14 minutes (n = 165). Of 190 changes with a union, 96 had more than one launch (mean 2.36, maximum 15), and on main's chain 43% of successful launches were relaunches. Single and chained unions do not differ: median 49 and 50 minutes, 30% and 33% cancelled.

The union's cost is therefore latency and re-queued work, not machine time (4.8% of slot-hours) and not caught defects. On 6 December the operator ruled "Narrow only" for the pre-merge combined check after a replay in which none of 473 checks since 1 December had caught a real failure (R; one memory note).

### 6.7 Flaky signal

In the 28-hour sample 77 (commit, step) pairs went red and then green with no new commit: 1.29% of all 5,981 pairs and 15.4% of the 499 pairs with any red run. Vector security suites account for 24 of the 77. Repeat runs of a step on the same commit used 89 slot-hours (8.7%). The count is an upper bound on test flakiness, because a red caused by host load, a full disk or a refused database and repaired by a re-run counts the same as a nondeterministic test.

### 6.8 Outages and gaps

Over the window there were 47 gaps longer than 3 hours between consecutive merges to main, totalling 449 of 1,474 hours; 13 of them (172 hours) fall in the week of 19 October. Before December a gap cannot be tied to train state. In December there were three: 4.1 hours on 1 December, 8.9 hours on 4 December (the crash) and 3.8 hours later that day.

The merge loops' logs show 18 silences over 15 minutes on main (36.9 hours) and 28 on integration (52.5 hours) from 1 to 6 December. A silence is not proof of an outage: the loop writes only for a queue member, so an empty queue and a dead loop look the same. Section 8 lists the stops confirmed from independent logs.

### 6.9 Utilisation

**Table 9.** Utilisation by day from the observer's 30-minute checks (n = 215) and launch records.

| Day (AEDT) | Checks | Slots held | Rows waiting (mean) | CPU idle | Launches |
|---|---|---|---|---|---|
| 2 Dec | 55 | 84% | 27.7 | 34.1% | 2,918 |
| 3 Dec | 54 | 98% | 151.7 | 24.4% | 3,405 |
| 4 Dec | 36 | 75% | 19.4 | 32.7% | 1,519 |
| 5 Dec | 50 | 53% | 0.9 | 52.8% | 1,931 |
| 6 Dec (part) | 20 | 55% | 0.0 | 45.0% | 770 |

In the 28-hour sample a mean of 36.3 slots were busy (median minute 40.5), which reproduces earlier figures from the observer and a lane. The fall in held slots after 3 December coincides with fewer launches as well as with the pacing changes of 4 and 5 December, so it cannot be credited to one change.

### 6.10 Cost as recorded

None of these figures was re-measured (R). Each build machine was recorded at about USD 5,182 a month (instance about 4,084, disk 1,098) and train2's two machines at about USD 1,710, giving about USD 12,075 a month (a lane's figure; the observer's is 12,060). The cloud bill the operator cited was USD 10,176 for October and 29,071 for November for the whole account; hosted CI for November was USD 15,187. Dividing the recorded monthly machine cost by the measured output of 1 to 5 December (273 merges to main and 161 to integration) gives roughly USD 4.6 of machine cost per merged change, ignoring hosted CI and model usage. A lane's plan of 3 December concluded that removing one machine needs demand cut by about half and that [private quotation omitted].

### 6.11 Before and after

Only one change has a clean before-and-after. A retry on GitHub's "mergeable UNKNOWN" answer, added on 1 December, cut loop stops for that cause from 67 in 79 merges to 1 in the next 115. Every other comparison (two 96-core machines, the chain, service units, pacing) is confounded by release cuts, hold labels and a change of merge route in the same days. The kept-worktree and placement changes have no record of going live.

## 7 The observer: a frontier model in the loop

### 7.1 Definition and evolution

`/observer` is a slash command, 383 lines of prose instructions, that runs a second agent session beside the XO on a stronger model: in the operator's words, [private quotation omitted]. It reports to the operator, works out what is holding the outcome, directs the XO by message [private quotation omitted], and takes no fleet action itself except on the build train's queue, services and machines. Two session-only timers drive it: an hourly watch and a 30-minute train check.

**Table 10.** How the role widened (M: the command file's nine commits; quoted orders are recorded in memory notes).

| Date | Change | Trigger |
|---|---|---|
| 13 Nov | Read-only watcher; relays only when asked | Created |
| 18 Nov | Relays findings to the XO unasked | Operator: [private quotation omitted] |
| 18 Nov | New limit: no speed shortcuts on the merge bar | Its merge-order advice left main red for over an hour |
| 28 Nov | Director: rules for the operator; the XO treats its directions as the operator's | Operator order to [private quotation omitted] |
| 2 Dec | Permanent 30-minute train check; may have an idle machine stopped | Operator: [private quotation omitted] |
| 4 Dec | May itself act on the queue, services and machines | The crash; operator: [private quotation omitted] |

Under the 4 December text the observer may restart a dead train service; move, cancel or requeue a waiting row; reorder a queue or the priority list; place a hold and lift its own; and stop an empty build machine. It may never sign or merge, change the merge bar, the signer's rules or a train script, touch a running row, lift someone else's hold, or start or terminate a machine. Its thresholds are prose ("about 75% busy", "two checks in a row") applied by judgment.

### 7.2 The rationale as recorded

No design document argues for a model observer. The logic is in the operator's orders and the observer's notes (R). First, a stronger model with distance from minute-to-minute work should judge what actually matters and decide for the operator, so that the fleet does not wait on a human: one XO question once stayed open for 3 hours 11 minutes with all eight lanes idle. Second, it should research and measure for itself. Third, after the loops died silently on 4 December: [private quotation omitted]. The trust rests on model tier; no record compares the observer's decisions with the XO's (H).

### 7.3 The check and its cadence

The observer wrote its own read-only check script and ran it 215 times in 105.3 hours at a median gap of 30.0 minutes (M). Its one long gap, 553 minutes, is the 4 December crash: the observer session died with the box it was watching. Every check raised at least one flag and three flags were present in 96 to 100% of checks, so the flag list could not tell a normal check from an abnormal one (H). The script never gained the service, watchdog and merge-runner reads that the 4 December instructions require; those depend on the model remembering to do them by hand.

### 7.4 Benefit ledger

**Table 11.** Selected findings credited to the observer.

| Date | What it found | Outcome | Tier |
|---|---|---|---|
| 1 Dec | Test queue 3 to 9 h deep while the build host averaged 18% CPU | Two machines authorised | R |
| 2 Dec | Disk test-database settings 25 times slower (178.2 s against 7.2 s) | Changed | M |
| 2 Dec | Whole-backend row ran 96 test threads where hosted CI uses one; no green in 10 h | Product fix merged | R |
| 3 Dec | Main's loop discarded 14 of 24 unions in four hours | Chain ported to main | R |
| 3 Dec | Three draft fixes silently moved a 3-second security bound to 30 seconds | Directed that the bound stay | R |
| 4 Dec | Slot mover dead since its cap | Re-armed about 25 min after it died | M |
| 5 Dec | A signer change would have credited a 12-gate battery from a self-test row | Caught before go-live | R |

The benefit is of one kind: finding causes from primary data that scripts and the busier XO had missed. Time to detect ranges from about 20 minutes (a dead loop) to 5 to 10 hours (failures that looked like queueing). Of 976 lines in the lanes' change log, 117 name the observer, almost always as a direction relayed through the XO. No record was found of the observer using its 4 December queue powers with its own hands, so that grant is untested, and no counterfactual exists for what the XO alone would have found.

### 7.5 Harm ledger

**Table 12.** Classes of recorded observer error, one example each (R unless marked).

| Class | Example | Cost | Caught by |
|---|---|---|---|
| Merge-bar shortcut under speed pressure | 2 Dec: signed changes on rows from an older base | Chat branch red 53 min | XO's review panel |
| Direction to a live mechanism | 5 Dec: lifted six holds at once | An in-flight union voided after about 30 min (M) | XO, lane |
| Unverified count relayed as fact | 2 Dec: "127 compiles held" from a substring match | A cap was raised on it; real count 0 | Itself |
| Guess ahead of data | 2 Dec: 85 min on queueing before opening a failing log | About 20 runs that could not pass | Operator |
| Missed alarm | 5 Dec UTC: reported "0 merges, 4 waiting" while the chat runner was stopped | Stop unalerted 2 h 53 min (M) | XO via a lane |
| Over-reach | 2 Dec: ruled GO for a third machine | Stopped that day | Operator |
| Invented timestamps | 4 Dec: about 20 messages stamped by adding minutes | Future-dated order times in the plan | Itself |

The record holds about 45 distinct errors or false alarms between 18 November and 6 December, at least 35 of them in the five days after the 30-minute check began (H: a derived tally and a lower bound). Two mechanisms recur. The first is authority amplification: the XO must treat an observer message as the operator's, so an idea, a count or a ruling was acted on within minutes without independent confirmation. The second is speed pressure turning into bar-lowering under new words ("carry", [private quotation omitted]). Independent checks worked at least four times: the XO's review panel, the signing lane declining a ruling, the train's target guard and the signer's refusals.

### 7.6 Limits

The observer is a long-lived interactive session on the fleet box, so it shares the box's failures. Its timers must be re-created after a restart. Its first session produced a 219 MB transcript with 53 context-compaction markers in about 4.5 days, so continuity rests on memory notes. It cannot compile the product where it runs, and in its own words [private quotation omitted]. Its token cost is not recorded anywhere that was read.

### 7.7 Governance ambiguities

1. **Scope by self-interpretation.** The 4 December grant is one sentence; the may and never lists are the observer's own reading of it.
2. **Ruling on the bar against changing it.** The observer may not change the signer's rules, yet the change log shows live signer edits made on an "observer GO" and one ruling applied as twelve per-head overrides.
3. **Command against runbook.** The command allows restarting a dead service; the fleet's runbook says a loop that stopped on purpose is not to be restarted, and the chat runner's stop file is not the observer's to remove.
4. **Ideas executed as orders.** The command labels suggestions "ideas, not orders"; in practice the XO passes them to a lane as work.
5. **Rules held only in session memory.** The no-third-machine order and the optimise order are not in the versioned command.
6. **Shared memory, no intervention log.** The observer and the XO write notes into one folder that both load, and there is no observer-owned record of interventions.

### 7.8 What exists and what is planned

To be plain: **no model-run queue manager and no watchdog exist on disk.** Both are plan steps. The watchdog is to be a plain script that alerts and may stop an empty machine. The manager is to be an Opus-class session run as its own service, with only an allow-listed command tool, no shell, a per-cycle action cap, a decision log, an off switch, a shadow day and a measured monthly cost before its hands are enabled. **`amrun` is the chat-branch merge runner, a bash loop with no model in it.** The manager's design is stricter than the observer's, whose limits are prose (H: an implicit admission that prose limits were not enough). Today the [private quotation omitted] is the lane sessions that own and hand-edit the scripts, plus the XO and the observer.

## 8 Failure modes and strengths

### 8.1 Failure taxonomy

The study catalogued 33 failure modes. Table 13 lists those with the largest measured cost or widest reach. "Rows train" is generation G4.

**Table 13.** Selected failure modes (M unless marked R).

| Mode | Frequency | Cost | Detected by | Status |
|---|---|---|---|---|
| All loops died in the fleet-box crash | Once, 4 Dec | About 8.3 h, both branches | Human | Service units installed, disabled |
| Main loop exits on a foreign commit and is not restarted | Once, 4 to 5 Dec | Unit down 15 h 57 min | Nobody | Open |
| Chat runner stops on a stop file, no alert | Once, 5 Dec UTC | 409 min without a chat merge | Model, late | Open |
| train2 merged four held changes | Once, 28 Nov | Merging switched off | Model, 13 min | train2 no longer merges |
| A reorder stops in-flight unions | 43% of main launches are relaunches | Latency | Model | Partial |
| Rows on superseded heads | 35.5% of merged changes' cover rows (477 of 1,342) | Section 6.5 | Model | Queued rows only |
| Load hold refuses work, including main's head union | 32,424 held row-rounds in 3 days | Head-of-line waits | Model | Mitigated |
| Host load above core count | 68 of 215 checks | Timed tests fail | Script flag | Mitigated; led to the row above |
| A row frozen with no CPU | Flag in 16 of 215 checks | Up to 12 slot-hours each | Model | No timeout |
| Test database lost on a host | 131 void rows, 1 Dec | 25.5 slot-hours | Script flag | Mitigated |
| Union pass credited to the wrong change | Once, 4 Dec | One merge on a check that did not cover it | Model | Fixed |
| GitHub answers that are not the truth | 67 stops, then 1 after a retry | Stops; a 502 after a real merge | Script | Partly fixed |

Three findings stand out. First, the costliest failures of the rows train were not test failures: three control-plane stops add up to about 31 hours of one or both merge paths not working in five days, against 25.5 slot-hours for the worst environment incident. Second, mitigations create the next failure: the load hold answered overload and produced refusals and starvation. Five of the 33 modes are side effects of an earlier fix. Third, detection depends on a reader: 24 modes were first seen by a model reading logs or code, 5 by a script, 1 by a human, and 3 were not known as live state until this study. Ten of the 33 are textbook merge-queue problems; 23 are specific to this implementation.

### 8.2 Strengths

**Table 14.** What the train demonstrably delivers (M).

| Strength | Evidence | Limit |
|---|---|---|
| What merges is what was checked | 304 of 304 loop merges record merged tree = simulated tree | Compile-level check |
| No reverts | No "Revert" subject in 4,246 commits on main | The policy is patch-forward |
| Refuses when it cannot look | 76 stops; all 35 changes stopped on "UNKNOWN" merged later; 14 foreign tips held until a union passed | Every read error becomes delay |
| Cancels stale queued work | 113 stale cover rows; 163 union rows pruned | Running rows are not stopped |
| Finds text conflicts before spending a slot | 468 refusal lines for 26 changes | None found |
| Skips work safely | 36 trees "nothing to compile"; 11 documentation-only merges | None found |
| Holds work at label and branch level | 7,629 label refusals for 71 changes | Per-change hold files do not hold |
| Named faults stay fixed | "UNKNOWN" stops 67 to 1; dead-pending stops 6 to 0 in the next 67 h | None found |

### 8.3 Counter-findings

**Main does go red.** Thirty-four commits on main say so in their own subject. By generation: 1 of 1,031 commits before 27 October (0.1%); 11 of 1,963 under the batch trains (0.6%); 19 of 961 under train2 (2.0%); 3 of 291 under the rows train (1.0%, one an upstream dependency fault). The count is a floor, and three cases are too few for a trend.

**The union almost never finds a defect.** No real red union is recorded in 479 trees, and the check is compile-level. Where a compile break was caught, it was by a per-change row.

**Per-change selection misses cross-impact.** In one week of 1,582 hosted runs the heavy lanes caught 15 breaks that per-change tests would not have (R). The scheduled full run is the net. An open backlog item of 10 November records that neither the train nor hosted CI ran the Flutter tests.

The train's guarantee is therefore narrow and strong: the exact tree that was compiled as a merge result is the tree that landed, and nothing merges on an unknown. It is not "main is green". In the terms of Section 2 it sits between per-commit testing and a verified pointer: exact at compile level, per-head for tests, with the full surface checked twice a day and before a cut (H).

### 8.4 Structural root causes

**Table 15.** Root causes that explain several modes at once (grouping is H; counts M).

| Cause | Reach |
|---|---|
| R1. Control state in hand-editable files, read by loops with no supervisor or alert | 12 modes, including every control-plane stop |
| R2. Several controllers acting on the same rows with no shared state machine | 7 modes; 552 moves, 214 skipped moves, 43 failed stops |
| R3. A cold build for every row | Cost, disk pressure, compile load |
| R4. Admission by slot, with load control added afterwards | 5 modes; 68 overload and 34 idle flags in the same week |
| R5. One union per change in queue order, with whole-chain invalidation | 43% relaunches; 31% of trees cancelled |
| R6. Verdicts derived from a proxy: log text, a label, a "required" flag | 6 modes; two confirmed wrong merges |
| R7. Observability that needs a reader | Long detection times |
| R8. The agents' push pattern | 1.89 covered heads per change; multiplies R3 and R5 |

R1 and R2 are one problem seen from two sides: no single owner of a row's or a change's state (H). The strengths are properties of the decision rules; the failures are mostly properties of the machinery that runs them. The merge bar itself is a deliberate trade recorded in the operator's rulings; the counter-findings are its measured price, not an implementation defect.

## 9 Comparison with Uber and other published systems

### 9.1 Which Uber process

The operator asked for a comparison with [private quotation omitted]. The literature review concludes that this most probably means **BLRD, [private quotation omitted]** [3], together with its successor, probabilistic build prioritisation [4][5], which Uber presents as one line of work. Confidence is medium, about 65%. About 20% goes to the 2026 conflict-relaxation work [7] and about 15% to something not found. No Uber publication applying reinforcement learning to the queue was found.

### 9.2 Uber, 2019 to 2026

**SubmitQueue (2019)** guarantees an always-green mainline at thousands of commits a day [1]. A single serial queue cannot: at 1,000 changes a day and 30 minutes each, the last change would wait over 20 days. SubmitQueue builds a tree of possible merge outcomes and ranks builds by value, `V = benefit x P_needed`, where `P_needed` is the probability that a build's result will be used. Two logistic-regression models over about 100 features (reported accuracy 97%) predict success and conflict, and a conflict analyser treats changes as independent when they share no build target. It reaches within 1.2 times an oracle's turnaround only with as many workers as changes per hour. It did no test selection and decided conflicting changes in arrival order.

**Go monorepo (2022).** Changed-target calculation, sharding and remote caching let a whole-repository change land in under 15 minutes at 50 changes an hour [2].

**BLRD (2023).** If every path in a change's speculation tree is verified with the same result, the change may bypass conflicting changes ahead of it. The 95th-percentile wait fell by 74%. Builds double with each conflicting change ahead, and the rule assumes hermetic builds and deterministic tests [3].

**Probabilistic prioritisation (2025).** In the 2019 design, aborting in-flight builds affected an estimated 40 to 65% of builds. The 2025 work predicts build time (error 3 to 6%), estimates which build will finish first and schedules a build only above a probability threshold. Builds per change fell from between 3.39 and 5.43 to between 1.85 and 2.57; CI resources fell about 53%, CPU 44% and 95th-percentile wait 37% [4][5]. The evaluation compares weeks before and after the rollout and is uncontrolled.

**2026, under AI-generated load.** A conference talk, known here only through a secondary write-up, reports land requests rising from about 90 to about 130 an hour between January and March 2026 and land time from about 30 minutes to 3 to 4 hours (the write-up is inconsistent on whether that is a median or a 95th percentile) [7]. Uber gated expensive changes at peak, added a deferred queue, then dropped the weakest edges of its conflict graph, reaching about 250 lands an hour. The stated price: "main can now be broken". A post-land validator advances a "verified main" pointer; no breakage rate is given. The open-source repository describes the same components, including a scorer whose odds factors are configured, not fitted [8].

### 9.3 Dimension by dimension

**Table 16.** This train against Uber's SubmitQueue.

| Dimension | This train | SubmitQueue 2019 to 2025 | Uber 2026 |
|---|---|---|---|
| Guarantee | Exact tree at compile level; tests per head; full run twice daily | Every commit tested as merged | Main may break; verified pointer |
| Scale | 69 merges a day; 43 slots on 2 hosts | Thousands of commits a day; evaluated with up to 500 workers | 130 to 300 land requests an hour |
| Speculation | Linear chain; 3 unions in flight on main | Probability-ranked tree; threshold from 2025 | Budgeted; running builds kept by default |
| Conflict test | Text merge simulation; path-based check plan | Build-target hash overlap | Overlap scores; weak edges dropped |
| Batching | Up to 4 on integration; off on main | Named as future work | Changes enter as batches |
| Ordering | Queue-file order; hand priority list | Bypass (2023); finish-time order (2025) | Peak-hour gating and deferral |
| Learned models | None | Logistic regression; build-time regressor | Hand-set odds factors |
| Builds per change | 2.36 union launches; median 9 row launches | 3.39 to 5.43, then 1.85 to 2.57 | Not stated |

**Table 17.** Other published systems.

| System | Concurrency model | On failure | Reported figures |
|---|---|---|---|
| Zuul gate [14] | Optimistic parallel speculation; adaptive window | Retest everything behind; halve the window | None |
| GitHub merge queue [17][18] | A temporary branch per entry with all entries ahead; groups of 1 to 100 | Remove the entry; rebuild those behind | GitHub's own use: 2,500 merges a month; wait down 33% |
| GitLab merge trains [19] | Parallel pipelines, 20 by default | Remove; restart later pipelines | None |
| Rust bors and rollups [15][16] | One tested merge at a time; hand-built, risk-labelled rollups | Rebuild the rollup without the culprit | About 10 merges a day at 2 to 3 h CI |
| Chromium CQ [13] | Try jobs; passing builds reusable within 1,300 commits | Retry the shard, then rerun without the patch | About 20,000 flaky tests |
| Google TAP [9][10] | Fast presubmit subset; full post-submit in batches; green head | Split the batch; find the culprit; roll back | 95%+ of presubmit passes pass the rest |
| Shopify [21] | Batches of 8, three at a time | Remove after failures exceed a tolerance of 3 | 400 commits a day |

### 9.4 What transfers and what does not

The setting here is two build machines, test jobs that take from minutes to about two hours, a high arrival rate and many superseded pushes. No published system matches that combination. The nearest structural analogue is the Rust project itself, with one long build at a time, about 10 merges a day and throughput recovered by rollups [15], but under arrival pressure closer to Uber's in 2026.

**Transfers.**

- **Batching with a split on red**, where the failure rate is well under 40% and flakes are contained [24][25][26]. Locally the union's real failure rate is near zero.
- **Risk-aware batch composition and ordering.** Rust's rollup labels are a manual form [15]; Uber's strongest predictors are a change's own earlier results and its number of resubmissions [1]; a simulation at BMW gained 7 to 13 merges a day at about 200 [22].
- **The value function for the next one or two builds.** Ranking by the probability that a result will be used applies without deep speculation.
- **Result reuse keyed on content**, as in Chromium's reuse window [13].
- **Adaptive limits on in-flight work**, as in Zuul's window [14], once flaky failures are excluded from the signal.
- **Gating expensive changes at peak** [2][7] and **agent-side discipline**: Stripe allows an agent change at most two CI rounds [28].

**Does not transfer.**

- **Deep speculation.** It needs workers on the order of the hourly arrival rate [1].
- **Full BLRD.** Builds double with each conflicting change ahead [3].
- **Relax, then verify after landing.** Uber and Anthropic both moved this way under agent load [7][27]. Neither reports breakage rates, and it needs post-land verification that is fast relative to arrivals plus automated bisect and revert, which long builds on two machines do not provide.
- **Target-level conflict analysis as a large win.** A Rust workspace with a few hub crates has a deep dependency graph, so many changes conflict (H).

Superseded pushes are an invalidation source the literature barely models. A queue for agent changes should treat "will this head still be current when the build finishes" as a second probability beside "will it pass" (H).

## 10 Open-weight models for build-train optimisation

**Table 18.** Does a purpose-built open-weight model exist? State of the literature at 6 December 2026.

| Task | Purpose-built open weights | Published practice | Verdict here |
|---|---|---|---|
| Build or batch outcome prediction | None found | Small classical models on own history [1][45][46][47] | Train in-house after an event log exists |
| Test selection | None found | Gradient-boosted trees on own history [31][48] | Crate-level dependency selection first |
| Flaky-test detection | None official; one unofficial checkpoint [60] | Code-only classifiers fall to baseline; open LLMs near random [49][50] | No model; use rerun statistics |
| Log triage and repair | None for CI logs | Log reduction plus a general LLM [51][52][53]; repair weak [54] | Usable now with a general model |
| Ordering, batching, duration | None found | Duration regressors [4]; heuristic batch sizes [23] | Classical regressors |
| Build-time optimisation | LLM Compiler, for code size [55] | Nothing for Cargo or rustc | Nothing usable |
| Queue-manager agent | Not applicable | No published evaluation | General models only [56][57][58] |

**Verdict.** For five of the seven tasks no purpose-built open-weight model exists; published systems use small classical models trained on the organisation's own CI history. A 2025 review of 97 studies found machine learning in 54.3% of build-duration studies, deep learning in about 6.5% and language models only marginally [44]. Flaky-test classifiers are a negative result: code-only detectors do no better than constant baselines once projects are kept apart, and open-weight language models reach a correlation of at most 0.27 [49][50]. The reliable signal is execution history, which needs no model.

Log reading is the exception. One industrial pipeline reached the same root-cause score with an open-weight model as with two proprietary ones, at about one call and under 20,000 tokens per failure, with accuracy above 85% in production [51]. A benchmark shows that a "grep plus tail" reduction beats sending the raw log at one fourteenth of the tokens [52]. Automatic repair is far weaker: 7.9 to 18.9% on a 2026 benchmark [54].

**Assisting or replacing the observer.** Three permissively licensed models fit one modest GPU: Qwen3.8-27B, Devstral Small 2 and gpt-oss-20b [56][57][58]. Their scores are vendor-reported, and the strongest open-weight models need multi-GPU nodes (secondary source) [59]. The evidence supports this division of labour:

- **A local model, at high volume:** reading a red row's log and saying whether the cause is the machine, the database, the disk, a stale base or the change. This is the planned manager's stated first job.
- **Classical models:** pass probability, duration and memory predictors, which the build hosts can train and serve on CPU.
- **The frontier model:** open-ended judgement, such as cause-finding across systems and rulings. No study measures any model, open or closed, supervising a merge queue.

The risks are specific. None of these models is trained on Rust build logs. One benchmark measured 13.3% confidently wrong diagnoses under its most aggressive log reduction [52], and outputs differed between repeated runs by up to 25% in one study [49]. Before any decision moves to a local model it should be scored against a held-out set of the fleet's own past incidents. Every approach needs the same input, a structured event log, so that is the first deliverable, not a model choice.

## 11 Discussion

### 11.1 Where it is good

- **The decision rules.** In 304 of 304 loop merges what merged was what was checked; nothing merged on an unknown; main needed no revert.
- **Evidence per head.** Rows start at push, in parallel, bound to an exact commit; a signature is re-checked at merge time.
- **Cheap paths.** Tree-equal, documentation-only and nothing-to-compile changes skip the union; text conflicts are refused before a slot is spent.
- **Repair and diagnosis.** Named faults were fixed within hours and stayed fixed; a frontier-model reader found causes that scripts and a busier controller had missed.

### 11.2 Where it fails

- **Control-plane availability.** About 31 hours of stopped merge paths in five days; deliberate stops raise no alert; the service units are disabled; no watchdog exists.
- **Work on replaced commits.** 45.7% of sampled slot-hours, against 14.0% on the commit that merged.
- **Cold builds.** Every row rebuilds the workspace.
- **Signing latency.** A median 74 minutes from head commit to signature; signer rounds of 23 to 40 minutes at the latest reading.
- **The union.** A floor of about 49 minutes, half of launches discarded, no real defect found in 479 trees.
- **Admission control.** Overload and idleness in the same week.
- **Holds.** A third of merged changes were held by a label at least once; their median from signed to merged was 226 minutes.
- **Observability and supervision.** Most failures were found by a reader, not a signal. Observer directions carry the operator's weight and were acted on within minutes, right or wrong.

### 11.3 Constraints already ruled

The candidates below must respect operator rulings on record:

- Combined checks on main cover at most four changes; a red splits to singles; every check stays as heavy as before; a trial showing the same verdicts as singles comes first (5 December).
- No third build machine unless the operator directs; idle machines are stopped, never terminated (2 and 5 December).
- Per-change tests cover only the changed parts, with a full run before a cut; no widening without asking (5 December).
- No shortcut that lowers the merge bar or weakens a test that exercises the product (18 and 28 November).
- Halve the train's cost if possible; for now retire train2 only (3 December).
- The pre-merge combined check stays narrow (6 December; one memory note).

### 11.4 Candidate optimisations, ranked

These are hypotheses to test, not proven gains. The ranking puts first what the local evidence most strongly supports and what other candidates depend on. All need the instrumentation in Section 12 to be measured.

**1. Make stops visible and loops supervised.** *Mechanism:* a heartbeat per loop round; an alert on every deliberate-stop exit and on the chat runner's stop file; cut-over to the installed service units with a one-copy lock. *Local evidence:* three stops totalling about 31 hours, found by a human, late, or not at all. *Published evidence:* recovery time is a standard delivery metric [43]. *Hypothesis:* time from a loop stopping to someone knowing falls from hours to one poll period. *Precondition:* the cut-over, outside a release window. *Risk:* automatic restart of a deliberate stop. *Confirm by:* stop-to-alert time per incident.

**2. Stop spending slots on replaced heads.** *Mechanism:* delay expensive rows until a head is marked ready or a quiet period passes; stop a running cover row when its head moves; cap verification rounds per change. *Local evidence:* 45.7% of slot-hours and 52.0% of merged changes' launches on replaced commits; only 6% of the latter were queued after the final head, so the avoidable share is unknown. *Published evidence:* cancelling superseded runs saved 4.1% of machine time on human-paced repositories [42]; Google leaves about 43% of affected targets unexecuted between milestones [9]; Stripe caps agent changes at two CI rounds [28]. No source measures agent-driven queues. *Hypothesis:* some share of slot-hours, bounded above by 45.7%, is recoverable. *Precondition:* push-time and row-start records. *Risk:* slower feedback to the agent; stopping a row minutes from done. *Confirm by:* slot-hours on commits already replaced when the row started.

**3. Reuse the build for a commit.** *Mechanism:* a kept worktree per slot, with a commit's rows sent to the slot that already built it; or one row per head. *Local evidence (R):* two gates of one commit built in 543 seconds against 1,606; only 4% of rows follow the same commit on the same slot; a replay moves build reuse from 4.8% to 12.6% with no added wait and to 41.1% with 60 minutes of tolerance, and no setting keeps every row's wait at or below today's. *Published evidence:* the build tool judges freshness by file times [34]; a compiler cache cannot cache linked test executables [35]; no reviewed source describes commit-affinity placement. *Hypothesis:* placement with no added wait recovers about 3% of slot-hours; one row per head between 1.5% and 24% (a lane's replay bounds). *Precondition:* a build directory only ever sees one worktree, switched in place. *Risk:* a stale artefact linked into a test; longer waits. *Confirm by:* crates rebuilt per row and slot-hours per head over one day.

**4. Shorten the signer's loop.** *Mechanism:* take row launching out of the signing pass; fix the skip cache's age limit; sign when a head's last row finishes. *Local evidence:* 74 minutes median to sign; rounds of 23 to 40 minutes; nothing skipped. *Published evidence:* none found. *Hypothesis:* head commit to signed falls by up to one round interval. *Precondition:* a test on a copy. *Risk:* editing the script that guards the bar. *Confirm by:* interval between a head's last green row and its signature.

**5. Batch main's union, as ruled.** *Mechanism:* one union for up to four queued changes; a red splits to singles. *Local evidence:* a 49-minute median union with three in flight; no real failure in 479 trees; on integration 24 credits and no bisect, so a red batch's cost is unmeasured. *Published evidence:* batches of four save about half of executions when under 40% of builds fail [25]; flaky failures cut the saving from 72% to 42% [24]; batches yield "shippable batches, and not shippable commits" [1]. *Hypothesis:* the merge-rate ceiling rises; cost does not move, since unions are 4.8% of slot-hours. *Precondition:* the trial the ruling requires. *Risk:* an untested prefix on the tip; a red batch costs a round. *Confirm by:* merges per hour while the queue is non-empty; verdict agreement with singles.

**6. Keep in-flight unions valid.** *Mechanism:* place newly eligible members behind in-flight ones; lift holds one at a time. *Local evidence:* 43% of main's union launches are relaunches; a cancelled union had run a median 14 minutes. *Published evidence:* every optimistic queue restarts the work behind a change [14][17][19]; Uber's open-source allocator keeps running builds by default [8]. *Hypothesis:* a larger share of launches end in a verdict. *Precondition:* none. *Risk:* priority inversion for release members. *Confirm by:* share of union launches with a verdict.

**7. Admit by resource, not by pick charge.** *Mechanism:* bound concurrent compile-heavy stages per host and reserve capacity for timing-sensitive tests. *Local evidence:* 32,424 held row-rounds in three days; 68 overload and 34 idle flags in 215 checks; a picker refusing 98% of calls at 44% of its load limit. *Published evidence:* an adaptive window [14]; test groups in the Rust test runner [33]; 46.5% of flaky tests are resource-affected [39]. *Hypothesis:* fewer rows waiting beside empty slots and fewer load-induced reds. *Precondition:* per-row CPU and memory records. *Risk:* two pacing trials reverted themselves on 5 December. *Confirm by:* rows waiting beside empty offered slots; red rate of timed tests against load.

**8. Make hold time visible.** *Mechanism:* log who placed and lifted each hold, and why. *Local evidence:* 63 of 194 merges held; 226 against 7 minutes. *Published evidence:* none found. *Hypothesis:* the long tail after signing is a process cost, and visibility shortens it. *Precondition:* the event log. *Risk:* none technical. *Confirm by:* the distribution of hold durations.

**9. Cut link cost in the product repository.** *Mechanism:* fewer, larger integration-test executables; less debug information; build once and run from an archive. *Local evidence (R):* 1,405 test programs of about 245 MB; about 55 of 85 minutes of a whole-backend row is building them. *Published evidence:* three times less compile time and five times less disk for the build tool's own suite, with one counter-example [36]; a faster default linker [37]. *Hypothesis:* the build phase of the longest row shrinks severalfold. *Precondition:* tests that do not depend on per-process global state. *Risk:* any test edit relinks one large executable. *Confirm by:* build minutes and bytes per whole-backend row.

**10. Separate load-sensitive tests and record flakes.** *Mechanism:* a record per test attempt with host load; timed tests under a concurrency cap. *Local evidence:* 77 red-then-green pairs, 24 in one gate; whole-backend rows red 54% of the time. *Published evidence:* resource-affected flakiness [39]; a rerun without the patch before blaming a change [13]; quarantine with tickets [6][41]; culprit search that allows for flakes [12]. *Constraint:* a recorded direction of 3 December rules out retries, quarantines and failure tallies, so the ledger needs an operator ruling. *Hypothesis:* the red share of the longest rows falls. *Precondition:* per-test attempt records. *Risk:* hiding real intermittent faults; in one study 24% of flaky-test fixes changed the code under test [38]. *Confirm by:* red-then-green rate by host load.

**11. Learned ordering and local-model triage.** *Mechanism:* a small classical model ranks the next check and predicts row duration; a local general model reads red logs. *Local evidence:* none yet; 15.1% of sampled rows were red and each is read by an agent. *Published evidence:* Section 10. *Hypothesis:* less agent time per red row and better batch composition. *Precondition:* the event log and a held-out set of past incidents. *Risk:* confidently wrong diagnoses. *Confirm by:* agreement with the supervisor's actual decisions on held-out incidents.

Behind these sits a structural option: one state store and one scheduler for rows and changes, which would remove most of the modes under root causes R1 and R2 without touching the merge bar (H). The evidence so far says batching main is a merge-rate lever, and that cost depends on rows per change, which candidates 2 and 3 address.

## 12 Missing instrumentation

Before any candidate can be measured, the train must record:

- **One dated, append-only record per row** on the fleet box: queued, started, ended, run-level end code (including a TERM), commit, change, gate, slot and host.
- **One record per queue transition:** signed, queued, held (by whom, why), lifted, union launched, union verdict per launch (not overwritten), merged, stopped.
- **A date on every log line**, one log home per loop, and a heartbeat per round.
- **Push time per head**, to split avoidable work on replaced commits from ordinary iteration.
- **Per-test attempt records** with host load.
- **Cost per day:** machine-hours, hosted CI minutes, and model usage of the sessions that run the train.
- **An intervention log** for the observer and, when built, a decision log for the manager.

With these, "cost per green merge" (all machine cost in a period, including superseded, cancelled, retried and red runs, divided by changes merged) becomes computable. No published source reports that figure.

## 13 Threats to validity

- **One sample.** Queue wait, run time, outcomes and slot-hours come from one 28-hour snapshot of finished rows, taken in the train's busiest days.
- **Inferred dates and commit dates.** Eight logs had no dates; lead time rests on commit dates, not push times.
- **Read-date dependence.** Shares of work on superseded commits change with the day the pull-request state is read.
- **Confounding.** Only the retry fix was introduced alone. Twenty-six release cuts in 24 days, holds and route changes overlap every other comparison. Period A is not train-free.
- **A moving target.** The live scripts change several times a day; the architecture is a snapshot of one morning. Parts of the signer were read by delegated readers.
- **Self-report.** The observer ledger rests largely on the observer's and the XO's own notes in a shared folder; only noticed errors are recorded.
- **Recorded costs.** No billing source was read.
- **Literature.** Uber's 2026 work is known through a secondary write-up; several figures are vendor claims; no published system matches this setting, so all expected effects are analogies.
- **The readers.** This study was carried out by agent sessions on the fleet box, read-only, without access to the build hosts.

## 14 Conclusion

The build train's decision rules do what they claim: the tree that lands is the tree that was checked, and nothing merges on an unknown. What surrounds those rules is where the time and money go. Changes that pass through the train take about three hours at the median from last commit to merge; most of that is waiting to be signed, waiting on a hold, or waiting for a union that half the time is discarded and has not yet found a defect. Just under half of the sampled machine time was spent on commits that were later replaced. The control plane stopped for about 31 hours in five days without raising an alert.

The published record supports batching, supersede-aware scheduling, build reuse and explicit flake handling at low machine counts; it does not support deep speculation here. No downloadable model does this job. The first step of the optimisation programme is therefore not a new mechanism but the event log that makes every figure in this paper continuous, and the alerts that make a stopped train visible.

## References

All URLs were retrieved on 6 December 2026. "Secondary" marks a source that reports someone else's work; "vendor" marks figures published by a product's own maker. Titles and author lists of the arXiv entries were checked against the arXiv listing on the same day.

[1] Ananthanarayanan S., Saeida Ardekani M., Haenikel D., Varadarajan B., Soriano S., Patel D., Adl-Tabatabai A.-R. Keeping Master Green at Scale. EuroSys 2019. DOI 10.1145/3302424.3303970. https://www.masoud.io/docs/eurosys19.pdf

[2] French T., Rukas M., Tan X. How We Halved Go Monorepo CI Build Time. Uber Blog, 23 June 2022. https://www.uber.com/blog/how-we-halved-go-monorepo-ci-build-time/

[3] Lin Z., Williams M. Bypassing Large Diffs in SubmitQueue. Uber Blog, 31 August 2023. https://www.uber.com/us/en/blog/bypassing-large-diffs-in-submitqueue/

[4] Juloori D., Lin Z., Williams M., Shin E., Mahajan S. CI at Scale: Lean, Green, and Fast. ICSE-SEIP 2025; arXiv 2501.03440. https://arxiv.org/html/2501.03440v1

[5] Lin Z., Juloori D., Williams M. Slashing CI Costs at Uber. Uber Blog, 23 June 2025. https://www.uber.com/us/en/blog/slashing-ci-costs-at-uber/

[6] Tan X., Lin Y., Balabanov S. Flaky Tests Overhaul at Uber. Uber Blog, 4 June 2024. https://www.uber.com/blog/flaky-tests-overhaul/

[7] Write-up of Dwivedi P., Akella M., "AI Writes Code Faster Than Uber Can Merge It" (AI Engineer conference talk). BigGo, 9 November 2026 (secondary; primary recording not retrieved). https://finance.biggo.com/news/d6b65eaa9f1e5e48

[8] Uber. submitqueue: repository and design documents (Speculation, Outcome Scorer, Tango Conflict Analyzer, Stovepipe workflow). 2026. https://github.com/uber/submitqueue and https://uber.github.io/submitqueue

[9] Memon A., Gao Z., Nguyen B., Dhanda S., Nickell E., Siemborski R., Micco J. Taming Google-Scale Continuous Testing. ICSE-SEIP 2017, pp. 233-242. https://research.google/pubs/taming-google-scale-continuous-testing/

[10] Tannenbaum R. Continuous Integration. Chapter 23 of Winters T., Manshreck T., Wright H. (eds.), Software Engineering at Google. O'Reilly, 2020. https://abseil.io/resources/swe-book/html/ch23.html

[11] Leong C., Singh A., Papadakis M., Le Traon Y., Micco J. Assessing Transition-based Test Selection Algorithms at Google. ICSE-SEIP 2019. https://mpapad.github.io/publications/pdfs/ICSE-SEIP2019.pdf

[12] Henderson T., Dorward B., Nickell E., Johnston C., Kondareddy A. Flake Aware Culprit Finding. ICST 2023. https://research.google/pubs/flake-aware-culprit-finding/

[13] Chromium project. Commit queue documentation (docs/infra/cq.md). https://chromium.googlesource.com/chromium/src/+/HEAD/docs/infra/cq.md

[14] Zuul project. Project gating; pipeline configuration. https://zuul-ci.org/docs/zuul/latest/gating.html

[15] Rust project. rustc-dev-guide, CI chapter; Rust Forge, Rollup Procedure. https://rustc-dev-guide.rust-lang.org/tests/ci.html and https://forge.rust-lang.org/release/rollups.html

[16] Rust project. bors design document. https://github.com/rust-lang/bors/blob/main/docs/design.md

[17] GitHub Docs. Managing a merge queue (Enterprise Server 3.20). https://docs.github.com/en/enterprise-server@3.20/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue

[18] Smythe W., Gripper L. How GitHub uses merge queue to ship hundreds of changes every day. GitHub Blog, 6 March 2024. https://blog.github.com/engineering/engineering-principles/how-github-uses-merge-queue-to-ship-hundreds-of-changes-every-day/

[19] GitLab Docs. Merge trains. https://docs.gitlab.com/ci/pipelines/merge_trains/

[20] Kubernetes Prow. Tide documentation. https://docs.prow.k8s.io/docs/components/core/tide/

[21] Li J. Successfully Merging the Work of 1000+ Developers. Shopify Engineering, 14 November 2019. https://shopify.engineering/successfully-merging-work-1000-developers

[22] Jungwirth M., Gruber M., Fraser G. Improving Merge Pipeline Throughput in Continuous Integration via Pull Request Prioritization. arXiv 2508.08342, 2025 (preprint). https://arxiv.org/html/2508.08342v1

[23] Mergify. Speculative checks documentation; Maurin J., dynamic merge-queue batch size, 6 July 2026 (vendor). https://docs.mergify.com/merge-queue/speculative-checks/ and https://mergify.com/blog/dynamic-merge-queue-batch-size

[24] Najafi, Rigby, Shang. Bisecting Commits and Modeling Commit Risk during Testing. ESEC/FSE 2019. https://ece.uwaterloo.ca/~wshang/pubs/Armin_FSE_2019.pdf

[25] Beheshtian, Bavand, Rigby. Software Batch Testing to Save Build Test Resources and to Reduce Feedback Time. IEEE TSE 2021. DOI 10.1109/TSE.2021.3070269. https://conf.researchr.org/details/icse-2022/icse-2022-journal-first-papers/61/Software-Batch-Testing-to-Save-Build-Test-Resources-and-to-Reduce-Feedback-Time

[26] Fallahzadeh, Bavand, Rigby. Accelerating Continuous Integration with Parallel Batch Testing. ESEC/FSE 2023. https://arxiv.org/abs/2308.13129

[27] Anthropic. Redesigning source control. 13 October 2026. https://www.anthropic.com/research/redesigning-source-control

[28] Gray A. "Minions" (Stripe's coding agents). Stripe blog, 9 February 2026. https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents

[29] Ogenrwot D., Businge J. AgenticFlict: A Large-Scale Dataset of Merge Conflicts in AI Coding Agent Pull Requests on GitHub. AIware 2026; arXiv 2604.03551. https://arxiv.org/abs/2604.03551

[30] Xu G., Subramanian A., Karthik N. AI Agent Pull Requests on GitHub: Frequency, Structure, and Merge Conflict Rates. arXiv 2607.04697, 2026 (preprint). https://arxiv.org/abs/2607.04697

[31] Machalica, Samylkin, Porth, Chandra. Predictive Test Selection. ICSE-SEIP 2019; arXiv 1810.05286. https://arxiv.org/abs/1810.05286

[32] Shi, Zhao, Marinov. Understanding and Improving Regression Test Selection in Continuous Integration. ISSRE 2019. https://par.nsf.gov/servlets/purl/10175678

[33] cargo-nextest documentation: filtersets, archiving, retries, test groups. https://nexte.st/docs/filtersets/reference/

[34] Cargo project. Fingerprint module documentation; unstable features; build performance guide. https://doc.rust-lang.org/nightly/nightly-rustc/cargo/compiler/fingerprint/index.html

[35] sccache. Rust caveats (docs/Rust.md). https://github.com/mozilla/sccache/blob/main/docs/Rust.md

[36] Kladov A. Delete Cargo Integration Tests. 27 February 2021. https://matklad.github.io/2021/02/27/delete-cargo-integration-tests.html

[37] Rust Blog. lld on 1.90.0 stable. 1 September 2025. https://blog.rust-lang.org/2025/09/01/rust-lld-on-1.90.0-stable

[38] Luo Q., Hariri F., Eloussi L., Marinov D. An Empirical Analysis of Flaky Tests. FSE 2014. https://huang.isis.vanderbilt.edu/cs8395/paper/flakytest.pdf

[39] Silva, Gruber, Gokhale, Arteca, Turcotte, d'Amorim, Lam, Winter, Bell. The Effects of Computational Resources on Flaky Tests. arXiv 2310.12132; FSE 2025 journal-first track. https://arxiv.org/abs/2310.12132

[40] Raine J. Reducing flaky builds by 18x. GitHub Blog, 16 December 2020. https://blog.github.com/engineering/reducing-flaky-builds-by-18x/

[41] Machalica, Chmiel, Swierc, Sakevych. Probabilistic flakiness. Meta Engineering, 10 December 2020. https://engineering.fb.com/2020/12/10/developer-tools/probabilistic-flakiness/

[42] Bouzenia, Pradel. Resource Usage and Optimization Opportunities in Workflows of GitHub Actions. ICSE 2024. DOI 10.1145/3597503.3623303. https://software-lab.org/publications/icse2024_workflows.pdf

[43] DORA. Software delivery metrics guide, updated 5 January 2026. https://dora.dev/guides/dora-metrics-four-keys/

[44] Aïdasso H., Sayagh M., Bordeleau F. Build Optimization: A Systematic Literature Review. arXiv 2501.11940, 2025. https://arxiv.org/html/2501.11940v1

[45] Jin X., Servant F. A Cost-efficient Approach to Building in Continuous Integration (SmartBuildSkip). ICSE 2020. https://jxianhao.github.io/files/ICSE20.pdf

[46] Jin X., Servant F. HybridCISave: A Combined Build and Test Selection Approach in Continuous Integration. ACM TOSEM 2023. https://vtechworks.lib.vt.edu/items/3c54b0f7-5a2b-43d7-b639-d63b958993de

[47] Macho C., Stengg K. Anticipating Future Build Results with BuildPredictor. arXiv 2611.26476, 2026 (preprint). https://arxiv.org/abs/2611.26476

[48] Plyusnin P., Antonov A., Ermakov V., Khaybriev A., Kikot M., Alimova I., Moiseev S. Targeted Test Selection Approach in Continuous Integration (T-TS). arXiv 2509.10279, 2025. https://arxiv.org/html/2509.10279

[49] Berndt A., Bekmyradov V., Gemulla R., Kessel M., Bach T., Baltes S. Can We Classify Flaky Tests Using Only Test Code? An LLM-Based Empirical Study. arXiv 2602.05465, 2026. https://arxiv.org/html/2602.05465v1

[50] Gültekin Ö. O., Berndt A., Bell J., Bach T., Baltes S. How Far Are We from Detecting Flaky Tests? On the Limits of Code-Based Detection. arXiv 2607.09345, 2026. https://arxiv.org/abs/2607.09345

[51] Xu W., Luo J., Huang T., Sui K., Geng J., Ma Q., Akasaka I., Shi X., et al. LogSage: An LLM-Based Framework for CI/CD Failure Detection and Remediation with Industrial Validation. arXiv 2506.03691, 2025. https://arxiv.org/html/2506.03691v2

[52] Qin B. LogDx-CI: Benchmarking Log Reduction Tools for LLM Root-Cause Diagnosis. arXiv 2605.28876, 2026 (preprint). https://arxiv.org/html/2605.28876

[53] Ziftci C., Liu R., Greene S., Dalloro L. LLM-Based Automated Diagnosis Of Integration Test Failures At Google. ICSE 2026 (venue as given in the research notes); arXiv 2604.12108. https://arxiv.org/abs/2604.12108

[54] Muna R. K., Rafi M. N., Chen T.-H. CI-Repair-Bench: A Repository-Aware Benchmark for Automated Patch Validation via CI Workflows. arXiv 2604.27148, 2026. https://arxiv.org/abs/2604.27148

[55] Cummins C., Seeker V., Grubisic D., Roziere B., Gehring J., Synnaeve G., Leather H. Meta Large Language Model Compiler: Foundational Models of Compiler Optimization. arXiv 2407.02524, 2024; model card. https://huggingface.co/facebook/llm-compiler-13b-ftd

[56] Alibaba. Qwen3.8-27B model card, 2026 (vendor). https://huggingface.co/Qwen/Qwen3.8-27B

[57] Mistral. Devstral Small 2 model card, December 2025 (vendor). https://huggingface.co/mistralai/Devstral-Small-2-24B-Instruct-2512

[58] OpenAI. gpt-oss-20b model card, August 2025 (vendor). https://huggingface.co/openai/gpt-oss-20b

[59] Thunder Compute. Guide to open-source language models (title paraphrased), updated 1 December 2026 (secondary). https://www.thundercompute.com/blog/best-open-source-llms

[60] Third-party CodeBERT flaky-test checkpoint (a reproduction not endorsed by the original authors). https://huggingface.co/Ariful1904129/codebert-flakytest-fold2

## Appendix A Glossary

| Term | Meaning |
|---|---|
| Operator | The human who owns the fleet and rules on capacity, cost and releases |
| XO | The controller agent session that directs the lanes |
| Lane | A worker agent session with its own clone; L6 and L9 own the train scripts |
| Observer | A separate frontier-model session that reports to and rules for the operator |
| Fleet box | The shared 12-core machine that runs every agent session and every train loop |
| Build host | One of two 96-vCPU cloud machines that run rows |
| Slot | A lock file and directory tree on a build host; holds one row at a time |
| Row | One detached job in one slot |
| Head | The commit at the tip of a pull request |
| Arm | A per-head run of the script gates with the build tool stubbed out |
| Cover row | A row that runs, with the real build tool, a gate the arm could not run |
| Feature-gated row | A row that tests a crate with its optional features switched on |
| Signer | The script that grades a head against the merge bar |
| Receipt | The file the signer writes for a signed head |
| Union | A compile-level check of the tree a merge would produce |
| Chain | The sequence of predicted merge trees for the queue, in order |
| Hold | A file or label that stops merging |
| Cut | A release build taken from the tip of main |
| Foreign tip | A commit on main that the merge loop did not make |
| train2 | The generation-3 daemon; no longer merges |
| Program D | The plan to run the train as services with a watchdog and a model manager |

## Appendix B Tunables and state files (condensed)

More than a hundred tunables exist, almost all as defaults inside the live scripts or as one-line flag files. None is in a single configuration file. Values as read on 6 December 2026.

| Name | Value | Meaning |
|---|---|---|
| Main merge loop sleep; cap | 60 s; 6,900 s | Round pause; the loop exits and is restarted |
| Signer period; pass timeout | 600 s nominal; 1,500 s | Measured rounds are longer (Section 6.3) |
| Missing-row launches per round | 8, at 180 s each | Run inside the signer's loop |
| Signer skip-cache age | 1,800 s | Shorter than a round, so nothing is skipped |
| Chain length; main unions in flight | 10; 3 | Hand-raised to 6 in release windows |
| Batch size | 4 (integration); main inert | `MAIN-BATCH-ON` absent |
| `LOAD-HOLD` | 90 | 5-minute load above which a host gets no new row |
| Pick charge; window | 10; 300 s | Load added per recent start |
| Start gap per host | 120 s; 20 s when load is under 48 | Pacing |
| `TL-CAP` | 5 | Whole-backend rows resident per host (trial) |
| Row timeout | 21,600 s; 43,200 s for long gate rows | Per row |
| Build jobs; host compiler cap | 12 or 16; 48 | Per slot; per host |
| RAM database fresh users | 3 per host | Raising it to 6 crashed the instance |
| `HOLD-ALL`, `HOLD-MAIN`, `HOLD-INTEGRATION` | Absent at read time | Stop merges |
| `AMRUN-STOPPED` | Absent; last cleared 5 Dec 19:49Z | Blocks the chat runner until removed |
| Void list; one-off rulings | 696; 336 lines | Rows treated as never run; per-head hand rulings |

## Appendix C Data and reproducibility

All paths are relative to the harness repository root.

- **Research notes:** `reports/research_notes/Build train white paper/01_history_and_evolution.md`, `02_current_architecture.md`, `03_performance_data.md`, `04_observer_model_in_the_loop.md`, `05_failure_modes_and_strengths.md`, `06_uber_and_merge_queue_literature.md`, `07_test_selection_build_caching_flaky.md`, `08_open_weight_models_for_ci.md`.
- **Tables:** `reports/research_notes/Build train white paper/data/` holds 47 CSV files. The figures use `merges_per_day.csv`, `lead_time_by_week.csv`, `slot_hours_by_what_tested.csv` and `union_outcomes_by_kind.csv`. The tables in Section 6 use `merges_per_week.csv`, `lead_time_by_route_and_period.csv`, `row_queue_wait_minutes_by_kind.csv`, `row_run_minutes_by_kind.csv`, `row_outcomes_by_kind.csv`, `slot_hours_by_category.csv`, `signed_to_merged_main_never_held_by_day.csv`, `signer_rounds_by_day.csv`, `utilisation_by_day_observer_checks.csv`, `launches_per_day_by_kind.csv` and `merge_gaps_over_3h.csv`.
- **Scripts:** `reports/research_notes/Build train white paper/scripts/perf/` (18 files, including `pull-prs.sh`, `lib.py`, `c_leadtime.py`, `d1_merge.py`, `d2_union.py`, `d3_rows.py`, `d4_util.py`, `z_csv.py`) and `scripts/failures/` (7 files, including `daywrap.py`, `gaps.py`, `rows.py`).
- **Figures:** `reports/whitepapers/build-train-2026-12-06/figures/` (five SVG files). Figures 2 to 5 are generated from the CSV tables by `tools/figs.py` and Figure 1 by `tools/arch.py` in the same folder; `tools/md2pdf.py` renders this Markdown file to the PDF.
- **Primary artefacts** (on the fleet box): `/var/tmp/example-lane/rr/` (merge loops, picker, mover, launch records, change log), `/var/tmp/lane-nine/` (signer, union state, `amrun`), `/var/tmp/l8-train-plan/` (the finished-row table and a lane's plan), and `reports/orchestrator/observer-train-loop-2026-12-02/checks.jsonl` (observer checks).

The row-duration table was collected by hand on 3 December and cannot be regenerated without reading the build hosts. Pull-request states were read on 6 December; figures that depend on them carry that date.
