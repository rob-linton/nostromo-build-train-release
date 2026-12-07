# Work census: what the train's row time is spent on

Why this exists. On 6 Dec 2026 the operator asked why full-suite test runs continue after his ruling of 5 Dec that a
change is tested only on what it changed. The plan could not answer: it was built from how the train behaves (waits,
stops, load, time on replaced commits) and not from what its rows run. His words: [private quotation omitted]. This file is the answer to that, and the base the plan is re-ranked from.

The rule from here (it applies to every item in `docs/PLAN.md`): no change is proposed without the slot-hours a day it
addresses and where that figure came from. An estimate is labelled as one. An item with no measured size is marked
unmeasured.

Re-run any time: `python3 train/bin/census.py 24` (read-only, from the event store).

## Findings from the first census

1. **`check-tests-lane` (the backend unit and integration tests) is a third of all row time, and on changes that do not
   target main it runs the whole backend.** Cause, confirmed by the build-train session and by the observer's own read:
   the script measures "what changed" from the merge-base with `origin/main`, fixed in the script; a change that targets
   the chat branch carries that branch's whole difference from main, including the backend workspace manifest, which
   widens the run to everything. From the kept step logs of 24 hours (163 runs): base main 52 runs, 6 whole backend;
   base not main 90 runs, 77 whole backend. Fix: measure against the pull request's own base branch (draft patch in
   `train/patches/tests-lane-base/`; owners named by the XO).
   **Measured size of that fix: about 18 slot-hours a day (3%), not the 95 to 135 first estimated.** By how wide the
   check ran (single-step rows, same day): whole backend 90 runs, median 105.8 minutes; scoped with `sample_project-api`
   13 runs, median 110.3; scoped without it 35 runs, median 31.3; nothing to run 8 runs, 0.6. A run scoped to
   `sample_project-api` costs as much as the whole backend, and against their own base 48 of the 77 runs would be scoped
   to it. **The cause of "full suite on every change" is that the check stops at the crate and one crate holds nearly
   the whole suite.** The fix that matters is selection inside that crate (plan item 0b).
2. **No other step shows that widening** (second table: every other step costs the same on both kinds of change).
3. **Two thirds of all row time is on changes that do not target main** (the chat programme). Anything that measures
   against main instead of the change's base costs twice over.
4. **Open, not yet answered:** `check-vector-security-suites` ran 41 times at about 56 minutes, 95% of its time on
   changes not based on main (the base rate is 67%). Which base the step that decides "this change needs this gate"
   uses for a chat-branch change has not been read.
5. Lanes launch the same test-suite check by hand (53 of 132 rows). The XO's reading: because the signer's arm asks for
   it. Counted for the observer: see the figures sent on 6 Dec.

## The tables as of the first run

CENSUS last 24 h (to 2026-12-06T10:57Z): 1788 rows, 557 slot-hours; 42 rows with no step recorded
row time by the base branch of the row's change: not main 375 h (67%); main 123 h (22%); unknown 58 h (10%)

| what the row ran (first step) | rows | slot-hours | share | median min | rows with a red step | launched as | share of its time on changes not based on main |
|---|---|---|---|---|---|---|---|
| T:check-tests-lane | 132 | 181.0 | 32.5% | 101.9 | 31 | cover 78, lane 53, other 1 | 79% |
| T:check-vector-security-suites | 41 | 38.7 | 6.9% | 55.9 | 2 | cover 38, lane 3 | 95% |
| T:check-bin-target-tests | 91 | 28.3 | 5.1% | 18.2 | 0 | cover 91 | 69% |
| T:check-integration-targets-compile | 85 | 23.8 | 4.3% | 16.5 | 1 | cover 85 | 67% |
| (no step recorded: queue-X-gaterow.sh) | 30 | 20.5 | 3.7% | 44.1 | 0 | lane 19, cover 11 | 65% |
| T:check-bin-target-tests (+3 more steps) | 24 | 17.9 | 3.2% | 42.4 | 1 | lane 24 | 39% |
| T:governance-safety-battery | 60 | 12.3 | 2.2% | 12.2 | 0 | cover 60 | 81% |
| T:test-build-train | 7 | 10.4 | 1.9% | 106.0 | 3 | cover 4, lane 3 | 85% |
| T:check-consumer-workspaces-test | 83 | 9.8 | 1.8% | 6.9 | 0 | cover 80, lane 3 | 64% |
| T:union-cargo-check-workspace (+25 more steps) | 8 | 7.7 | 1.4% | 62.7 | 0 | union 8 | 0% |
| T:sample_project-api[..] | 37 | 7.7 | 1.4% | 12.0 | 1 | gated 35, lane 2 | 75% |
| T:check-bin-target-tests (+8 more steps) | 6 | 5.9 | 1.1% | 46.9 | 1 | lane 6 | 72% |
| T:sqlc-helper (+3 more steps) | 41 | 5.3 | 1.0% | 7.7 | 2 | lane 41 | 89% |
| T:test-build-train (+4 more steps) | 3 | 5.0 | 0.9% | 99.8 | 2 | lane 3 | 33% |
| T:check-retrieval-eval | 17 | 4.9 | 0.9% | 17.4 | 0 | cover 16, lane 1 | 94% |
| T:union-cargo-check-workspace (+22 more steps) | 6 | 4.8 | 0.9% | 49.2 | 0 | union 6 | 0% |
| T:check-required-contexts-are-produced.py (+8 more steps) | 65 | 4.4 | 0.8% | 2.5 | 4 | lane 65 | 41% |
| T:fmt (+8 more steps) | 2 | 3.9 | 0.7% | 123.4 | 2 | lane 2 | 0% |
| T:check-api-only-build | 59 | 3.8 | 0.7% | 3.8 | 0 | cover 59 | 84% |
| T:check-bin-target-tests (+7 more steps) | 2 | 3.7 | 0.7% | 113.4 | 0 | lane 2 | 100% |
| T:union-cargo-check-workspace (+14 more steps) | 6 | 3.4 | 0.6% | 32.6 | 0 | union 6 | 20% |
| T:sampleci-mcp[..] (+16 more steps) | 5 | 3.2 | 0.6% | 39.2 | 0 | gated 5 | 100% |
| T:union-cargo-check-workspace (+21 more steps) | 4 | 3.0 | 0.5% | 45.9 | 0 | union 4 | 0% |
| T:union-cargo-check-workspace (+5 more steps) | 5 | 3.0 | 0.5% | 36.7 | 0 | union 5 | 58% |

_the 24 largest are 74% of row time; 430 distinct first steps_

| single-step rows: the step | main: rows | median min | slot-hours | not main: rows | median min | slot-hours | not-main median / main median |
|---|---|---|---|---|---|---|---|
| T:check-tests-lane | 40 | 42.6 | 33.0 | 79 | 105.9 | 142.7 | 2.5x **WIDER** |
| T:check-bin-target-tests | 22 | 20.2 | 7.5 | 65 | 17.8 | 19.6 | 0.9x |
| T:check-integration-targets-compile | 22 | 17.6 | 6.7 | 59 | 15.8 | 16.0 | 0.9x |
| T:governance-safety-battery | 9 | 11.8 | 1.8 | 48 | 12.4 | 9.9 | 1.1x |
| T:check-consumer-workspaces-test | 23 | 7.8 | 3.0 | 56 | 6.7 | 6.3 | 0.8x |
| T:sample_project-api[..] | 7 | 11.6 | 1.3 | 29 | 12.2 | 5.8 | 1.1x |
| T:check-api-only-build | 8 | 3.6 | 0.5 | 49 | 3.8 | 3.2 | 1.1x |
| T:check-consumer-workspaces-compile | 21 | 1.8 | 0.8 | 60 | 1.6 | 1.6 | 0.9x |
| T:check-share-cap-guard | 6 | 1.3 | 0.1 | 40 | 1.1 | 0.7 | 0.8x |

_a ratio well over 1 means the step does more work for a change that does not target main: check which base it measures against_

## Where a union's seconds go (first cut, 7 Dec 2026 11:24Z; the observer's idea, no change proposed)

`train/bin/measure/union_steps.py` (read-only, idle priority on the hosts). 81 union rows ended in the 24 hours to
11:24Z on 7 Dec: 26.7 row-hours, 5.4% of the day's 492 row-hours.

| kind of union | rows | row-hours | median run | workspace check | api check | feature and crate checks | fixed steps + set-up (median) | share of the group |
|---|---|---|---|---|---|---|---|---|
| Rust union with the workspace check | 32 | 19.6 | 2,151 s | 484 s | 392 s | 277 s | 897 s | 37% |
| union with the fixed steps, no workspace check | 16 | 6.1 | 1,399 s | none | none | 3 s | 1,398 s | 99% |
| chat union and others | 33 | 1.0 | 95 s | none | none | none | 95 s | all |

- Limit: a union log carries no seconds per step. The script sums the times cargo prints inside each step; the three
  fixed steps (integration-targets compile, consumer-workspaces compile and test) print none, so their time is the
  remainder of the run and includes worktree set-up: an upper bound.
- Cost: the fixed steps are at most 13.5 of 492 row-hours a day (2.7%). Not a cost item.
- Merge time: 15 minutes of a 36-minute Rust union, and all 23 minutes of the sixteen unions that run nothing else
  of size.
- Reds on the 48 unions carrying the fixed steps that day: 0 (one day; too little to say what they catch).
  Counted by step result (a row can end with exit code 0 and a red step); the chat unions had 6 reds that day, not the 1
  first reported from exit codes alone.
- Before any decision: true seconds per fixed step (one printed line a step in the union script, lane 9's file), the
  reverse-dependency list of what those steps check, and a week of their reds.
