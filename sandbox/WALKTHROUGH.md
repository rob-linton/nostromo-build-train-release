# Follow three changes through a simulated build queue

Run these commands from this directory with Python 3.8 or later. The demonstration uses the standard library and synthetic data. It only writes to standard output.

```sh
python3 -B -m train.scenario
python3 -B -m unittest discover -s train
```

Each output line is a JSON event. The three changes share two workers. Each attempt takes ten virtual seconds. The scheduler enforces a minimum interval of 15 seconds between starts on a worker. The interval still applies when a slot has become idle.

| Virtual second | Observation |
| ---: | --- |
| 0 | Alpha and Beta start. Beta advances to revision `b2` while the worker is building `b1`. |
| 10 | Alpha's integration check fails. Beta's passing result is stale. Both changes return to the queue behind Gamma. The picker holds Gamma because both starts were too recent. |
| 15 | Gamma starts for the first time. Alpha retries on the other worker. |
| 25 | Gamma fails. Alpha now passes both checks. The picker holds Beta until the next interval. |
| 30 | Beta starts at `b2` and Gamma retries. |
| 40 | Beta passes at its current revision. Gamma fails again and exhausts its retry budget. |

## How to read the result

[The scenario](train/scenario.py) supplies the first pending request and idle slots to the [slot picker](train/sched/pick.py). The picker chooses a worker or holds the request. The scenario keeps the returned waiter rows and dispatch ledger in memory for the next turn. No record expires during this short run.

On completion the [result helpers](train/lib/guests.py) check revision freshness and classify the synthetic exit codes. [Baseline comparison](train/bin/optional_looks.py) compares failures with a clean baseline. [Merge facts](lanes/rr/merge_bar.py) summarize the synthetic pull request. For example, `a1 False OPEN 2 integration - -` means the change is open and out of draft, two checks were evaluated, integration failed, and there were no hold labels or closing phrases.

The queue, clock, simulated build results, single retry and final decision rule are review fixtures. A `would_merge` event requires an exact revision match and one ordinary pass each for compile and integration on the current attempt. No actual merge takes place. The separate [scheduler examples](train/sched/README.md) explore placement and priority under different inputs.

This simulation never runs a build command, starts a worker, opens a network connection or changes a repository. It does not exercise live locking, recovery after a process crash, authentication or provider-specific merge approvals. The [regression tests](train/tests/test_scenario.py) cover timing, retries, missing evidence and stale results.
