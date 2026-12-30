# Slot selection

Run from the repository root with Python 3.8 or later. The examples and tests use the standard library and fixed in-memory snapshots.

```sh
python3 -B -m train.sched.demo
python3 -B -m unittest discover -s train/sched/tests
```

## Four decisions

[demo.py](demo.py) prints JSON. `policy_choice` reports the placement rule's recommendation. `host` and `result` report what the engine actually selected.

| Input | Decision | Reason |
| --- | --- | --- |
| Placement in observe mode, previous start 24 seconds ago | Worker B, slot `9` | The baseline 120-second gap excludes A. Placement recommends A. |
| Same state, placement on | Worker A, slot `e` | The 15-second minimum gap has elapsed. A's projected load is 62 and B's is 69, a difference above the margin of 5. |
| Placement on, previous start 8 seconds ago | `HOLD`, code 4 | A is still inside its minimum gap. The rule waits because B is more than 5 points busier. |
| Two ordinary starts since the last priority exception, a class 5 caller waiting 7,500 seconds | Worker B, slot `9` | The class floor admits the older caller ahead of a class 2 waiter. A class 0 or 1 waiter would block that exception. |

## How to read the engine

[decide](pick.py) supplies caller, worker and queue snapshots to `decide_steps`. The generator filters slots for exclusions, load and suite capacity, then evaluates start spacing and recent charges. In ordered mode it ranks active waiters by effective priority class, enqueue time and ID. The optional head and floor rules can admit a caller behind the first waiter. An eligible caller gets the lowest-cost remaining slot. Queue depth and recent picks contribute to cost, with additional penalties for cold slots and busy workers. List order breaks equal scores.

Placement estimates each worker's load as the larger of its one-minute and five-minute readings plus outstanding charges. A's estimate in the demo is `max(52, 50) + 10 = 62`. The incoming charge of 10 must keep the total at or below the target of 80. The original five-minute load ceiling still applies. Within the charge window, a start less than 30 seconds old counts even when its slot looks empty. After that, the rule uses queue depth to estimate which starts are still running. It counts unread slots in full.

## Scope and limitations

This extraction retains the Python decision logic and adapts its unit tests. Worker names, slot sets, request tags, identifiers and readings are synthetic. The caller supplies all option values, time readings and liveness checks. A decision contains proposed effects in order. Nothing applies them. Remote reads, locking, persistence, deployment and operational logs are excluded.

The parser preserves several shell and awk conventions. Pattern matching uses Python `re` with a translation for `[[:space:]]`, so other POSIX expressions can differ. Queue depth approximates ongoing work and cannot identify which job finished. The tests exercise decision boundaries and compare observe-mode predictions with enabled rules on synthetic inputs. They cannot establish concurrency safety, production throughput or equivalent behavior for arbitrary shell inputs.
