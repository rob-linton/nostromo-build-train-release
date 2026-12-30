# Build Train research and engineering records

The two papers describe different versions of the train. Read their dates alongside the [change tracker](CHANGE-TRACKER.md) and the [original project overview](original-overview.md). The measurements were recorded on the original system. The review environment does not reproduce that infrastructure or its throughput.

## Start with the papers

| Document | What it covers |
| --- | --- |
| [6 December 2026 · The Build Train](whitepaper-2026-12-06/build-train-white-paper.md) | How a change entered the queue, which work ran before merge, what the train measured and where it failed. Includes the original figures, references and caveats. |
| [7 December · Follow-up results](RESULTS-2026-12-07.md) | How the first paper's figures compared with the next observation period. |
| [28 December · How git and CI/CD must change](whitepaper-2026-12-28/agentic-git-and-cicd.md) | How the load changed, what the measurements suggest about testing every change and which guarantees a different approach would require. |
| [28 December · Implementation plan](whitepaper-2026-12-28/IMPLEMENTATION-PLAN.md) | Proposed work on throughput and portability. Treat the plan as a proposal. Check the dated records before inferring what shipped. |

## Evidence behind the first paper

The [history](whitepaper-2026-12-06/research-notes/01_history_and_evolution.md) distinguishes confirmed observations, second-hand measurements and hypotheses. The [architecture notes](whitepaper-2026-12-06/research-notes/02_current_architecture.md) describe the original components and how they interacted. The [performance notes](whitepaper-2026-12-06/research-notes/03_performance_data.md) explain the measurements and their limitations. The [data tables](whitepaper-2026-12-06/research-notes/data/) contain aggregates, and the [analysis scripts](whitepaper-2026-12-06/research-notes/scripts/) record how the researchers computed results. Some methods depend on original inputs that are absent from this edition.

The [observer study](whitepaper-2026-12-06/research-notes/04_observer_model_in_the_loop.md) examines the role of human and model supervision. The [failure analysis](whitepaper-2026-12-06/research-notes/05_failure_modes_and_strengths.md) records both strengths and failure modes. Three literature reviews compare [delivery metrics and merge queues](whitepaper-2026-12-06/research-notes/06_uber_and_merge_queue_literature.md), [test selection, build caching and flaky tests](whitepaper-2026-12-06/research-notes/07_test_selection_build_caching_flaky.md) and [open-weight models for CI](whitepaper-2026-12-06/research-notes/08_open_weight_models_for_ci.md). The original authors' source citations and uncertainty labels are part of the evidence.

## Investigate one decision

| Question | Records |
| --- | --- |
| Which jobs consumed slot time? | [Work census](CENSUS.md) and [measurement tools](MEASURE-TOOLS.md) |
| Which waiting job should start next? | [Scheduler](SCHEDULER.md), [head rule](HEAD-RULE.md), [class floor](FLOOR-RULE.md) and [next-to-start polling](NEXT-RULE.md) |
| How did worker state affect placement? | [Host reads](HOST-READ.md), [placement observations](BAND-TABLE-2026-12-08.md) and [CPU weighting proposal](CPU-WEIGHT-RULE.md) |
| When could a previous test result count? | [Result reuse](RESULT-REUSE.md), [test selection](TEST-SELECTION.md) and [branch tip checks](TIP-CHECK-PLAN.md) |
| What did external changes require? | [Guest test rows](GUEST-ROWS.md) |
| How did the team monitor and maintain the train? | [Status page](LIVE-PAGE.md) and [disk janitor](DISK-JANITOR.md) |

## Reading this edition

These historical documents describe the original operating environment. Names and private references have been replaced, and private quotations and operational material have been withheld. Labels such as `revision-…` and `change-…` refer to historical evidence. They are not Git objects in the review copy. Some references point to internal sources that cannot accompany the papers.

The Markdown manuscripts are the review editions of both papers. The original PDF exports contained unredacted information and are omitted. For a local run, use the [current README](../README.md). Treat commands in the historical papers, deployment notes and runbooks as descriptions of the original system.
