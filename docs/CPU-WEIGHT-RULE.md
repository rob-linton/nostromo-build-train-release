# Compile weight: compiles at half the CPU share of tests under contention (design, 23 Dec 2026)

**State: built and staged 23 Dec 2026 (`train/patches/cpu-weight/`), not installed.** The Captain then said [private quotation omitted]: `sudo -n` works for builder there (checked 22 Dec 23:18Z), so way 1 below is the build. The Captain, 23 Dec 2026 about 10:30 AEDT, in the optimiser terminal: [private quotation omitted] Then, to this write-up: [private quotation omitted]. The observer's
weighing (22 Dec, about 23:2xZ): no per-compile cap; the weight waits for a measurement on the 48-core machine.

**State, 22 Dec 2026 23:55:26Z:** installed on worker_b (cpu-weight.sh revision-b2448a0f6 in `/example/review/locks`, unit revision-83517801b, active since 23:52:41Z). The kernel proof passed both ways (50 within 5 s, 100 within 5 s after the compile ended; a non-row session stays 100). `systemctl daemon-reload` resets a lowered scope to 100 and the loop restores it within 6 s. Exempt file written once at 23:52:55Z (224 lines); the every-minute mirror timer awaits the observer. Trial `50 alternate 1200` ON from 23:55:26Z, on the Captain's 23:49:05Z line ([private quotation omitted]); the observer withdrew the one-hour wait.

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
CPU is already shared equally per row under contention, whatever its thread count. Read on worker_b, 22 Dec 23:1xZ:

| Way | What it needs | Why not, today |
|---|---|---|
| Set the row scope's `cpu.weight` to 50 while it compiles, 100 otherwise (a small host loop, or the rustc-sem wrapper) | Root: the scope files are owned by root | None: builder has sudo on worker_b (the Captain, 23 Dec). THE BUILD: `train/patches/cpu-weight/` |
| Move each rustc into a scope under `contributor@example.invalid` (builder-owned, cpu delegated) with `systemd-run --user --scope -p CPUWeight=50` | Nothing new | Every compile would share ONE weight-100 sibling against ~20 row scopes, about 1/21 of the CPU under contention: throttled nearly all the way, not by half. It also takes rustc out of its row's cgroup, so the sampler's per-row memory and CPU lose it |
| Launch every row in a user-manager scope (`row-<tag>.scope`, weight 100), compiles in a child at 50 | A change to how lane 6's launcher and slot scripts start rows, and to the sampler's row map | The largest change; lane 6's files |
| `nice` rustc | Nothing | Under cgroup v2, nice only orders tasks inside one cgroup: it does nothing between two rows |

## The order

One order, in `train/patches/cpu-weight/README.md`: install switched off at the observer's minute with a proof on the
real kernel, a baseline from the 15-20 Dec record, an interleaved on/off trial of three hours or more, a live brake,
a decision in machine-hours, and step (f). **This rule alone merges nothing extra**: if it protects tests, the next
trial is more slots or a higher load hold with it on, measured in merges per machine-hour (the observer rules).

## What it never does

It never caps a compile's cores, never holds a start, never touches the slot count, the load hold or the compile
limiter's counts, and never runs on a host the change has not reached.
