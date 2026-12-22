# Compile weight: compiles at half the CPU share of tests under contention (design, 23 Dec 2026)

**State: built and staged 23 Dec 2026 (`train/patches/cpu-weight/`), not installed.** The Captain then said [private quotation omitted]: `sudo -n` works for builder there (checked 23:18Z), so way 1 below is the build. The Captain, 23 Dec 2026 about 10:30 AEDT, in the optimiser terminal: [private quotation omitted] Then, to this write-up: [private quotation omitted]. The observer's
weighing (23 Dec, about 23:2xZ): no per-compile cap; the weight waits for a measurement on the 48-core machine.

## What the record says (`train/bin/measure/row_cpu_profile.py`, 22 Dec 2026 00:00-23:00Z, 96 cores)

- 768 core-hours in rows over 488 row-hours: a mean of 1.6 cores a running row. Cores busy in rows, per minute: p50 61,
  p90 102, max 170 (the shared test PostgreSQL is on top, in no row).
- CPU by row family: API builds 28%, API tests 21%, clippy 18%, rows that start with rustfmt 12% (they compile after it),
  sampleci 9%, chat 3%.
- There are no sustained hogs: a row is over 4 cores 8% of its time, over 8 cores 2%. Compiles burst.
- A per-row core cap: 4 cores moves 14% of row CPU later and makes 1,417 rows 27.6 row-hours longer; 8 cores moves 3%
  (472 rows, 2.9 row-hours); 12 or 16 moves almost nothing. The slots' `BUILD_TRAIN_JOBS` of 12 to 16 already is that cap.
  **So there is no per-compile cap** (the observer agrees).
- On 48 cores (the r7i.12xlarge the Captain ordered the same morning) yesterday's mix wanted more than 48 cores in over
  half the minutes. The day's mean, 33 cores, fits: the work fits, the bursts do not, and in a burst every row slows.

## The rule

While the host is short of CPU, a running compile gets half the CPU share of a running test. When CPU is free a compile
still uses all it can (a weight, never a quota). It adds no throughput: it moves a burst's cost from tests, which hold
database connections and have timing-sensitive asserts, to compiles.

## How it can be built, and what stops each way

The CPU controller is on for rows: each row is its own login `session-N.scope` under `user-1001.slice`, weight 100, so
CPU is already shared equally per row under contention, whatever its thread count. Read on worker_b, 23 Dec 23:1xZ:

| Way | What it needs | Why not, today |
|---|---|---|
| Set the row scope's `cpu.weight` to 50 while it compiles, 100 otherwise (a small host loop, or the rustc-sem wrapper) | Root: the scope files are owned by root | None: builder has sudo on worker_b (the Captain, 23 Dec). THE BUILD: `train/patches/cpu-weight/` |
| Move each rustc into a scope under `contributor@example.invalid` (builder-owned, cpu delegated) with `systemd-run --user --scope -p CPUWeight=50` | Nothing new | Every compile would share ONE weight-100 sibling against ~20 row scopes, about 1/21 of the CPU under contention: throttled nearly all the way, not by half. It also takes rustc out of its row's cgroup, so the sampler's per-row memory and CPU lose it |
| Launch every row in a user-manager scope (`row-<tag>.scope`, weight 100), compiles in a child at 50 | A change to how lane 6's launcher and slot scripts start rows, and to the sampler's row map | The largest change; lane 6's files |
| `nice` rustc | Nothing | Under cgroup v2, nice only orders tasks inside one cgroup: it does nothing between two rows |

## The order

1. **Measure first, on 48 cores** (the observer): for a few hours after the change-over, count the test steps that ran
   over their usual time or timed out in minutes when rows wanted more than 48 cores. Zero: the rule is dropped. Real:
   the number goes to the Captain with the choice of way 1 (his sudo GO) or way 3 (lane 6's launcher change).
2. Built behind its own switch file, off when absent, with a test that fails without it; lane 6 installs; a one-hour
   trial with a brake (a load red, or median row time up by more than the share it moves).
3. Recorded here, in `docs/STATE-2026-12-12.md` and `docs/CHANGE-TRACKER.md`.

## What it never does

It never caps a compile's cores, never holds a start, never touches the slot count, the load hold or the compile
limiter's counts, and never runs on a host the change has not reached.
