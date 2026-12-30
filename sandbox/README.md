# NOSTROMO Build Train

A build queue has two free slots. One worker has just started a job. The other already carries more load. Should the scheduler start another build, redirect it or wait?

This repository contains the Python code that makes those decisions, checks for missed dispatches and weighs the evidence from completed checks. It runs on synthetic snapshots. It will never launch a build or merge a pull request.

## Run the walkthrough

Use Python 3.8 or later from the repository root. All examples and tests use the standard library.

```sh
python3 -B -m train
python3 -B -m unittest discover -s train
```

The [walkthrough](train/__main__.py) prints a JSON report. Each part answers a separate question using fixed inputs. Times are in seconds.

| Evidence | What the functions report |
| --- | --- |
| Five jobs are waiting and the scheduler has made no dispatch for ten minutes. A fresh sample shows spare capacity. | The health check flags a possible stall. Missing or stale samples would leave that diagnosis unconfirmed. |
| Worker A last started a job 24 seconds ago. The estimated loads are 62 on A and 69 on B. | In observe mode, the new policy recommends A while the existing 120-second spacing sends the job to B. With the new policy enabled, A clears the 15-second minimum gap and wins. |
| The same start happened just eight seconds ago. | The decision is `HOLD`. A is still in its minimum gap and the difference in projected load exceeds the five-point margin. |
| A lower-priority caller has waited 7,500 seconds. Two ordinary starts have already taken place. | The priority floor gives the older caller the third start. A class 0 or 1 waiter would prevent that exception. |
| A check arrived recently but recorded an earlier revision. | Its timestamp cannot make it current. The revision comparison yields `earlier`. |
| Unit tests were cancelled and then passed. Integration failed. Lint already failed on the baseline. | The rerun replaces the cancellation. Two checks remain in the merge report. The separate baseline comparison identifies integration as a new failure. |

Run `python3 -B -m train.sched.demo` for the four placement and priority examples alone. To reproduce the timing boundary, call the [placement function](train/sched/demo.py) directly. The decision changes from `HOLD` at 14 seconds to slot `e` at 15 seconds.

```sh
python3 -B - <<'PY'
from train.sched.demo import placement
for seconds in (8, 14, 15, 24):
    decision = placement("on", seconds)
    print(seconds, decision.out, decision.info["host"])
PY
```

## Read the code

| Area | Implementation | Reason to inspect it |
| --- | --- | --- |
| [Scheduling](train/sched/README.md) | [Slot selection](train/sched/pick.py) | Compare predictions with actual choices. Follow how start spacing, load charges, class order and starvation protection interact. |
| [Health checks](train/lib/README.md) | [Scheduler state](train/lib/schedstate.py) | Distinguish missing evidence from a stalled queue. Compare load alone with recent dispatch counts. |
| [Merge evidence](lanes/rr/README.md) | [Check grouping](lanes/rr/merge_bar.py), [result freshness](train/lib/guests.py), [baseline comparison](train/bin/optional_looks.py) | See why a green status can describe an old revision and how to avoid attributing existing failures to a new change. |

## Scope and evidence

These functions describe a decision given a snapshot. The caller supplies clocks, queue samples, liveness and status records. The decision engine returns proposed effects as data. The live recorders, host configuration, credentials, build runners, synchronization, publishing and merge automation are excluded. The examples establish behavior at the tested boundaries. They cannot measure production throughput or prove safety under concurrent dispatch.

The [history notes](docs/history.md) explain why 38 of the 5,560 original revisions change the retained tree relative to the first parent. They also document the adaptations made for this edition. See [data handling](SECURITY.md) before contributing an example.
