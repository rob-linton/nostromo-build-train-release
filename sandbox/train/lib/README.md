# Scheduler health checks

`schedstate.py` evaluates snapshots supplied by the caller. Each function returns a reason string or `None`. A missing report can mean the evidence was incomplete. These checks never collect samples or change scheduler state.

Use `mode="active"`, a positive `on_since` timestamp and one clock in seconds for all times. Supply a name in each sample’s `host` field. A usable sample must be reachable and include a five-minute load average (`load5`) and an `updated_at` timestamp at most 180 seconds old. The caller must exclude future timestamps.

- `stalled` requires 600 seconds since activation and since the last dispatch, when known. At least five jobs must be waiting **at the scheduler**. Counting every pending launch can include jobs that never request a dispatch. The check reports the least loaded eligible host if its load is at least 20 below the supplied `load_hold`.
- `overloaded` reports the highest qualifying load strictly above `cores` (default 96). If a `starts` mapping is available, the scheduler must also have started at least three jobs on that host during the last 600 seconds. The caller computes those counts. The `own_s` parameter describes the window.
- `over_not_own` reports the highest load above the same limit among hosts below that start count. Recent starts are a heuristic. They cannot establish what caused the load.

For example, take a synthetic sample with load 37 and pass `cores=32`. With `starts=None`, counts are unknown and `overloaded` reports the sample on load alone. With `starts={}`, counts are known and a missing host means zero, so only `over_not_own` reports it. At three starts the result switches back to `overloaded`.

The [offline tests](../tests/test_schedstate.py) cover these boundaries and mixed host samples. From the directory containing `train/`, run `python3 -m unittest train.tests.test_schedstate`.
