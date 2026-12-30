# Verification

Use Python 3.12 and Bash 5.2 or later on Linux or macOS. All commands below start from the repository root. They require no credentials, real workers or service installation.

```sh
python3 -I -B -S tools/check_sources.py
python3 -I -B -S tools/test_scheduler.py
(cd sandbox && python3 -B -m unittest discover -s train)
(cd sandbox && python3 -B -m train.scenario)
```

## Live command boundary

Running the guest launcher, watchdog, status page, queue driver, slot picker, pre-merge simulation or merge loop linked from the top-level README requires the explicit environment setting `NOSTROMO_BUILD_TRAIN_LIVE_OPT_IN=1`. The same check applies to the queue driver, single-change automation and signing controller linked from the [operational index](../live/README.md). Without it, those commands exit with status 78 before reading host settings or invoking external tools.

Leave this setting unset. This check covers direct invocation of the named commands. Imports, other archived scripts and older commits have different behaviour. Only run the offline commands above in an evaluation checkout.

## What the checks establish

- The [source parser](../tools/check_sources.py) parses Python with the standard library and shell files with Bash in syntax-check mode. It does not execute the operational shell scripts. The Bash shipped with older macOS installations can reject syntax accepted by Bash 5.2.
- The [scheduler runner](../tools/test_scheduler.py) selects eight in-memory suites from the application. The 208 tests exercise placement, ordering, queue rules, pacing and decision boundaries. The runner watches for unexpected file access, processes and network operations. It deliberately excludes host reads, live replay and deployment tests.
- The [offline tree](../sandbox/) contains 232 tests of adapted scheduler and health decisions, result comparison, merge evidence and the simulated queue. The two suites share some cases. Their totals should be read separately.
- The [scenario](../sandbox/WALKTHROUGH.md) demonstrates synthetic outcomes and the treatment of stale results. Its retry budget, simulated workers and final approval rule are fixtures.

No production service, repository operation, live deployment, host recovery or external CI provider is exercised by this review. The tests do not establish production throughput, concurrency safety or drop-in compatibility with the original environment. The performance measurements in the papers were recorded separately.
