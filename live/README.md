# Operational scripts and controllers

This directory contains source snapshots of the programs that coordinated builds and checked proposed merges. The scripts depend on an external workspace, machine state, credentials and tools. They can start processes, modify repositories or contact services. Read them as implementation history. Leave service and timer files uninstalled and keep live credentials out of this checkout.

## Follow a decision

| Starting point | What to inspect |
| --- | --- |
| [Shared slot selection](rr/slotpick.sh) | Compare the shell implementation's load checks, locking, pacing, recent starts and wait decisions with the [Python scheduler](../train/sched/pick.py). |
| [Queue driver](rr/queue-X-gaterow.sh) | Follow the selected slot, check results, timeouts and hold conditions for a candidate revision. |
| [Single-change automation](rr/auto-one.sh) | Inspect the draft and head checks, build gates, waiting conditions and merge path. |
| [Python controller](lane-nine/autosign-l9.py) | Start with `main` and `collect`. Follow the gate evidence, head revisions, verdict handling and deferred work. This module uses Python 3.12 syntax. |

The scripts reflect several stages of development. They do not all run in a single pipeline. A shared filename or similar rule does not establish that two implementations were deployed together. Read each script alongside the caller and configuration from the same revision.

## Selection and limitations

The review keeps reusable lane controllers, launch helpers, shell libraries, scheduler and check logic, monitoring programs, tests, and example service and timer definitions. Selection considered the path, revision history, references from other programs, parameters, functions and control flow.

Generated per-job commands, job-specific evidence, identifiers, machine records, private instructions, hidden scratch files and many single-use patches are omitted. Some files in the source represent alternate copies or experiments. A reference can therefore point to an omitted file. Sensitive settings have been replaced and encoded payloads removed. Any path that depends on private material is incomplete here.

The selection was made from the captured repository. Historical revisions retain the selected paths when those paths existed. A revision changing only excluded records can have the same tree as its parent. No operational service or build was run to validate these snapshots.
