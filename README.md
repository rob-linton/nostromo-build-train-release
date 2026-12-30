# NOSTROMO Build Train

Build Train schedules work across build workers, tracks the evidence for each proposed change and coordinates merges. The application grew alongside a set of experiments on queueing, resource limits, result reuse and the cost of testing every change.

The [original technical overview](docs/original-overview.md) describes the operating model, scheduling rules, state store, rollout sequence and known gaps. The [research index](docs/README.md) links to both papers, the underlying measurements and the team's engineering records.

**[Run the offline walkthrough](#try-the-offline-walkthrough)** with Python and synthetic data. The links in the table below are for reading the original code. Operational commands can modify workspaces, contact services and merge changes.

## Follow a build

| Stage | Source | What to follow |
| --- | --- | --- |
| Admission | [Guest launch](train/bin/guest_launch.py) and [admission collector](train/lib/collect_admission.py) | How a request enters the system and which facts a caller needs before dispatch. |
| Placement | [Python scheduler](train/sched/pick.py) and [shell picker](live/rr/slotpick.sh) | How waiters, load, recent starts, locks and priority exceptions interact. |
| Execution | [Queue driver](lanes/rr/queue-X-gaterow.sh) and [operational controllers](live/README.md) | How a choice of slot becomes a job with a result. |
| Observation | [State checks](train/lib/schedstate.py), [watchdog](train/bin/watchdog.py) and [status page](train/bin/live.py) | How to distinguish a stalled queue, a busy worker and missing evidence. |
| Integration | [Pre-merge simulation](lanes/rr/premerge-sim.sh), [merge evidence](lanes/rr/merge_bar.py) and [merge loop](lanes/rr/automerge.sh) | What changes when a candidate advances or a check completes late. |
| Measurement | [Analysis scripts](train/bin/measure/) and [measurement guide](docs/MEASURE-TOOLS.md) | How the team evaluated alternative policies and checked observed outcomes. |

Different revisions and experiments coexist here. The [change tracker](docs/CHANGE-TRACKER.md) helps distinguish proposals, observations and changes in use.

## Try the offline walkthrough

Use Python 3.12 and a clean checkout. The example needs only the standard library. Start in the repository root.

```sh
(cd sandbox && python3 -B -m train.scenario)
```

Three changes share two simulated workers. Alpha's first build fails and gets a retry. Beta advances while a build is in flight. A passing result for the old revision cannot clear the new one. Gamma fails twice and stays blocked. The event stream records each dispatch, hold, retry and proposed merge. See the [expected sequence and limits](sandbox/WALKTHROUGH.md).

The walkthrough uses adapted decision functions with synthetic inputs and a virtual clock. For the original scheduling code, run the [in-memory scheduler tests](tools/test_scheduler.py) from the repository root.

```sh
python3 -I -B -S tools/test_scheduler.py
(cd sandbox && python3 -B -m unittest discover -s train)
```

[Verification notes](docs/verification.md) describe the test boundaries and static checks.

## Read the research

- [The Build Train, 6 December 2026](docs/whitepaper-2026-12-06/build-train-white-paper.md) documents the first system, its measurements and its limitations. The [research notes](docs/whitepaper-2026-12-06/research-notes/) include the source survey, tables and methods.
- [How git and CI/CD must change, 28 December 2026](docs/whitepaper-2026-12-28/agentic-git-and-cicd.md) revisits the problem under a different workload. Its [implementation plan](docs/whitepaper-2026-12-28/IMPLEMENTATION-PLAN.md) describes proposed work.

## Review boundary

This edition preserves application source and historical evidence. Private host settings, identities, key lookups and individual job records have been removed or replaced. The original workers, external project, private configuration and service state are outside the checkout.

**Use the offline commands above for evaluation.** The application directories contain operational programs that can start processes, change files, call external services and push or merge code if run in a configured environment. Do not install historical units or run the deployment and merge scripts against a real account. See [data handling](SECURITY.md) and [history and omissions](docs/history.md).

## Maintainer and licence

Rob Linton maintains this edition. The [MIT licence](LICENSE) covers the first-party software. The papers preserve their own sources, assumptions and experimental limitations. Their workload measurements describe the recorded workers and queue. The [history notes](docs/history.md) explain how the [offline walkthrough](sandbox/WALKTHROUGH.md) relates to the original application. Any third-party software remains subject to its own terms.
