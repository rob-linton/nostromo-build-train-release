# NOSTROMO Build Train

*System design and experimental results · Rob Linton*

## Introduction

Build Train is a merge queue for a software project where many AI coding agents work in parallel. Each agent has a checkout, can push several revisions of a pull request and can change a file another agent is editing. A build can finish successfully after its author has already replaced the code. Even two changes that pass independently can break the branch when they land together.

The project set out to keep up with that stream of changes, spend limited build time on useful tests and make every merge decision traceable to the revision and evidence that justified it. A second goal was to measure where the time went, from the first request for a worker to the moment the change reached `main`.

## Design summary

The scheduler decides **which work can start**. The signer decides **which checks count for this revision**. The merge loop decides **whether that revision can still land on the target branch**. Separating these decisions lets the train reconsider a change when a worker finishes late, the author pushes again or the branch advances.

The original system moved from testing predicted merge results in queue order to running a smaller set of checks on each change, with broader checks after landing and before a release. On 26 December 2026, the project recorded **570 changes on main in one UTC day**. The change in policy also shifted risk onto the branch. The [measurements](#performance-and-research) show both the throughput and how long some failures took to detect.

This repository contains the application, the engineering record and a [runnable offline example](#try-the-offline-walkthrough). The original build infrastructure and product are outside this edition.

## Index

1. [Architecture](#architecture)
2. [Follow a build](#follow-a-build)
3. [Placement and recovery](#placement-and-recovery)
4. [Evidence and branch health](#evidence-and-branch-health)
5. [Performance and research](#performance-and-research)
6. [Try the offline walkthrough](#try-the-offline-walkthrough)
7. [Source and release scope](#source-and-release-scope)
8. [Maintainer and licence](#maintainer-and-licence)

## Architecture

A **lane** is an agent session with its own checkout. A **row** is a job containing one or more steps for a particular revision. A **slot** is a place on a worker where a row can run. A **gate** is a check whose outcome can block progress.

```mermaid
flowchart TD
    A[Pull request at a known revision] --> B[Select tests and gates]
    B --> C{Slot picker}
    C -->|Hold and retry| B
    C -->|Dispatch| D[Worker runs a row]
    D --> E{Signer grades current revision}
    E -->|Missing work| B
    E -->|Receipt| F[Target branch queue]
    F --> G[Recheck head and simulate merge]
    G -->|Checks pass| H[Land change and verify tree]
    H --> I[Branch checks and release gates]
    C -.-> J[Collectors and event store]
    D -.-> J
    E -.-> J
    F -.-> J
    J --> K[Watchdog, status page and analysis]
```

The diagram traces the decisions shared by the recorded versions. The original controllers were polling loops in Bash and Python. Files held queue entries, locks, switches and grading receipts. The loops could act independently, so an earlier decision could be out of date by the time the next loop read it. The [original overview](docs/original-overview.md) describes the handoffs. The [12 December operating record](docs/STATE-2026-12-12.md) documents a major change in which checks ran before a merge.

## Follow a build

Consider a pull request that edits a Rust crate. Its author pushes revision A, then pushes B while the tests for A are still running.

1. **Choose the work.** The [single-change controller](live/rr/auto-one.sh) checks the pull request and its head revision. In the later design, the files touched by the change help select the named tests and applicable gates. A separate [guest planner](train/bin/guest_rows.py) and [launcher](train/bin/guest_launch.py) handle external contributions. The launcher replans immediately before acting and tracks work already launched for the change and commit.
2. **Request a slot.** The [queue driver](lanes/rr/queue-X-gaterow.sh) checks the requested work and asks the picker for capacity. A hold leaves the request waiting upstream. Once admitted, the row runs on a worker and reports the outcome of each step.
3. **Handle a new head.** When B replaces A, a passing result for A alone cannot clear B. The [reaper](train/bin/reaper.py) can cancel superseded jobs. It checks for other uses of the commit, including another open change or a pinned queue entry, and excludes protected work. A stopped, superseded row is recorded as work that did not run to completion.
4. **Grade B.** The [signer](live/lane-nine/autosign-l9.py) gathers the evidence required at B, identifies missing checks and records the verdict. A successful grade produces a receipt keyed to the head commit and an entry for the target branch. A hold can still prevent a signed change from landing.
5. **Check the proposed merge.** The [merge loop](lanes/rr/automerge.sh) checks the current head, target, holds, ordering and receipt. The [pre-merge simulation](lanes/rr/premerge-sim.sh) fetches the proposed head and base, refuses a changed head and uses Git to compute the resulting tree. A conflict stops this attempt. The main path pins the merge to the revisions it evaluated and compares the resulting tree with the simulated one.

That last comparison answers a narrow question about the files that landed. A matching tree can still contain a bug outside the checks that ran.

## Placement and recovery

### Why an idle slot can wait

Several compiles starting together can overload a worker before its load average catches up. The [shell picker](live/rr/slotpick.sh) and [Python scheduler](train/sched/pick.py) account for queued work, recent starts, host load and waiting requests. The [placement rule](docs/SCHEDULER.md) can charge recent starts against a host's projected load and enforce a minimum gap between starts. The [head rule](docs/HEAD-RULE.md) and [class floor](docs/FLOOR-RULE.md) address which waiting request gets a turn.

The Python port separates reading the inputs, computing a decision and applying its effects. This made it possible to test the rules in memory and run the new picker in shadow mode alongside the shell implementation. The [7 December results](docs/RESULTS-2026-12-07.md) describe about 7,000 comparisons, with no differences in holds and five differences in picks. The investigators traced four to the timing of ledger reads and inferred the same cause for the fifth.

### Detecting a stalled queue

A scheduler can keep answering `HOLD` successfully while the queue makes no progress. The [scheduler guard](train/bin/sched_guard.py) uses [state checks](train/lib/schedstate.py) to detect stalled starts or sustained overload. Two consecutive adverse rounds can switch decisions back to the shell picker.

The [event collector](train/bin/evlog.py) samples host activity, jobs, pull requests and queues. The [admission collector](train/lib/collect_admission.py) counts holds before jobs reach a worker, so a short host queue need not imply a short wait. The [state store](train/lib/trainlib.py) uses SQLite in write-ahead logging mode and records events in daily JSON Lines files. The [watchdog](train/bin/watchdog.py) raises and clears alerts. Operators can follow them on the [status page](train/bin/live.py). The scheduler guard owns the fallback decision.

## Evidence and branch health

The [6 December architecture](docs/whitepaper-2026-12-06/research-notes/02_current_architecture.md) predicted the tree each queued merge would produce. A test of that combined tree was called a *union* row. If an earlier change moved, later predictions could become obsolete. Of 592 launches on 1–5 December, the first paper recorded 172 cancellations and 138 relaunches that overwrote the original outcome.

From 12 December, the train narrowed the checks each change waited for. The later paper describes formatting, analysis, selected tests, path-specific gates and merge simulation before landing. Wider coverage moved to scheduled runs, branch checks and the release cut. A failed or missing required slow check could block a release even after the change had merged.

This left a specific failure mode. Two branches could independently pass their tests while changing the same Rust file in incompatible ways. The [pair watcher](train/bin/pairwatch.py) finds overlapping merges and runs tests from both sides against the new tip. It reports suspect pairs after landing. The [last-green tracker](train/bin/lastgreen.py) records the last passing commit per scheduled check to narrow the range of suspect merges.

## Performance and research

The figures below come from the original system. The fleet, workload and test policy changed during the study.

![Daily first-parent commits on main, with the test policy change on 12 December and a peak of 570 on 26 December](docs/whitepaper-2026-12-28/figures/landings-per-day.png)

*Figure 1 from the [28 December paper](docs/whitepaper-2026-12-28/agentic-git-and-cicd.md). The authors counted first-parent commits on main by UTC day from 21 November to 27 December 2026. They read the final day at 23:50 UTC.*

| Observation | Sample and result | Interpretation |
| --- | --- | --- |
| Work on superseded revisions | [6 December paper](docs/whitepaper-2026-12-06/build-train-white-paper.md), 3,013 completed rows over 28.2 hours on 1–3 December. Only 14.0% of slot-hours tested the commit that merged. 45.7% tested commits later replaced. | A slot-hour is one slot occupied for an hour. The classification depends on when the authors read the pull requests. It includes tests that prompted fixes, so only a fraction was avoidable. |
| Merge fidelity | The first paper recorded a matching simulated and merged tree for 304 of 304 loop merges. | The comparison checks tree identity. It does not measure test coverage. |
| Merge latency | In the 24 hours ending 27 December at 23:51 UTC, 380 pull requests merged. Median open-to-merge time was 0.7 hours and the 90th percentile was 3.9 hours. | The early December median of 2.85 hours started at the **last commit**. The two clocks cannot support a speedup ratio. |
| Where time went | Across those 380 merges, rework after the change was ready took 42% of pull-request hours and running rows took 32%. | Long waits on a subset of changes matter even when the median rework time is zero. |
| Detection delay | In a separate 24-hour sample ending 23 December at 16:04 UTC, the chat tests on main were failing for 12 hours. New failures surfaced 28–153 minutes after merge. | Higher landing rates left a substantial window during which other changes could build on a broken branch. |

The [result reuse study](docs/RESULT-REUSE.md) illustrates how the team estimated potential savings. Across 3,052 single-step rows, 6.3% of slot time repeated a passing step at the same commit. Another 6.0% ran at a later commit with no change to files named by the gate's trigger rules. That second figure is an **upper bound**. A check may read inputs its triggers omit.

The [research index](docs/README.md) links the papers, [research notes](docs/whitepaper-2026-12-06/research-notes/), [measurement methods](docs/whitepaper-2026-12-06/research-notes/03_performance_data.md), [aggregate tables](docs/whitepaper-2026-12-06/research-notes/data/), [analysis scripts](train/bin/measure/) and [measurement guide](docs/MEASURE-TOOLS.md). The [28 December implementation plan](docs/whitepaper-2026-12-28/IMPLEMENTATION-PLAN.md) proposes further throughput and portability work. Use the [dated change tracker](docs/CHANGE-TRACKER.md) to distinguish trials, installed changes and reversals.

## Try the offline walkthrough

Use Python 3.12 from the repository root. The [scenario](sandbox/train/scenario.py) uses the standard library, two fictional workers and a virtual clock. It needs no accounts or external services.

```sh
(cd sandbox && python3 -B -m train.scenario)
```

At second 10, look for Beta's passing build marked `stale` and Gamma held despite two idle workers. The fixture requires 15 seconds between starts on each worker. Alpha succeeds on retry at second 25. At second 40, Beta passes at its new revision and Gamma exhausts its retry budget. The [walkthrough](sandbox/WALKTHROUGH.md) explains each JSON event and the simplified `would_merge` rule. Compare its [synthetic pull request checks](sandbox/lanes/rr/merge_bar.py) with the [original merge checks](lanes/rr/merge_bar.py).

For the [application scheduler tests](tools/test_scheduler.py), the separate sandbox suite and the source parser, use Python 3.12 and Bash 5.2 or later.

```sh
python3 -I -B -S tools/test_scheduler.py
(cd sandbox && python3 -B -m unittest discover -s train)
python3 -I -B -S tools/check_sources.py
```

The [verification notes](docs/verification.md) describe 208 in-memory application tests and 232 sandbox tests. The suites overlap. These checks exercise decisions and syntax. They cannot reproduce worker throughput, concurrent locking, service recovery or real merges.

## Source and release scope

[Application code](train/) contains the scheduler, collectors, services and measurement tools. [Lane sources](lanes/README.md) track the merge path. [Operational snapshots](live/README.md) preserve versions of the controllers as they evolved. Similar files can belong to different experiments. The [history notes](docs/history.md) explain the preserved dates and parentage, substitutions and omitted private inputs.

**Use only the offline commands above for evaluation.** Leave `NOSTROMO_BUILD_TRAIN_LIVE_OPT_IN` unset. The guard covers selected entry points. Other scripts can use ambient credentials, start services, modify workspaces and push or merge code. Read historical deployment instructions as engineering records and keep service units uninstalled. See [data handling and operational boundaries](SECURITY.md).

## Maintainer and licence

Rob Linton maintains this edition. The [MIT licence](LICENSE) covers the first-party software. Third-party software retains its own terms. The papers preserve their sources, assumptions and experimental limitations.
