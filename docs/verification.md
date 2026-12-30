# Verification

Use Python 3.12 and Bash 5.2 or later on Linux or macOS. All commands below start from the repository root. They require no credentials, real workers or service installation.

```sh
python3 -I -B -S tools/check_sources.py
python3 -I -B -S tools/test_scheduler.py
(cd sandbox && python3 -B -m unittest discover -s train)
(cd sandbox && python3 -B -m train.scenario)
```

## What the checks establish

- The [source parser](../tools/check_sources.py) parses Python with the standard library and shell files with Bash in syntax-check mode. It does not execute the operational shell scripts. The Bash shipped with older macOS installations can reject syntax accepted by Bash 5.2.
- The [scheduler runner](../tools/test_scheduler.py) selects eight in-memory suites from the application. The 208 tests exercise placement, ordering, queue rules, pacing and decision boundaries. The runner watches for unexpected file access, processes and network operations. It deliberately excludes host reads, live replay and deployment tests.
- The [offline tree](../sandbox/) contains 232 tests of adapted scheduler and health decisions, result comparison, merge evidence and the simulated queue. The two suites share some cases. Their totals should be read separately.
- The [scenario](../sandbox/WALKTHROUGH.md) demonstrates synthetic outcomes and the treatment of stale results. Its retry budget, simulated workers and final approval rule are fixtures.

No production service, repository operation, live deployment, host recovery or external CI provider is exercised by this review. The tests do not establish production throughput, concurrency safety or drop-in compatibility with the original environment. The performance measurements in the papers were recorded separately.
