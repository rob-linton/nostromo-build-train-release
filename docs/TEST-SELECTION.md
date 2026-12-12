# What a per-change test run of the big crate should be: three options for the operator

For the operator's decision. 6 Dec 2026, about 23:15 AEDT. Nothing is built; lane 4 builds whichever he chooses, after
the observer has read the design.

## The fact behind it

One crate, `sample_project-api`, holds nearly the whole backend test suite: 1,419 test programs on main, 1,438 on the chat
branch. Any change that touches it runs all of them: a median of 110 minutes, the same as running the whole backend
(106). In 2.5 days the train spent 467 slot-hours on such runs (187 a day, a third of all its row time), and of those
36% were on commits later replaced, 17% were the same commit run a second time, and 3% were on the commit that merged
(27% were on changes outside the recorder's record). All measured from the event store and the kept logs.

The operator's ruling, 6 Dec 22:01 AEDT: [private quotation omitted]
GitHub runs the full suite twice a day on main and on the chat branch.

## The three options

| | Today | A. Selection only | B. Selection, plus one whole-crate run when the change is ready |
|---|---|---|---|
| What runs on each pushed commit | every test program of the crate | the unit tests, the test files the change touched, tests that name a changed module, and a fixed set of 22 to 48 "whole-table" tests | the same as A |
| What runs once, at the commit that is otherwise ready to merge | nothing more | nothing more | every test program of the crate, once; again only if the commit changes after that |
| Slot-hours a day on this check | 187 (measured) | about 10 (estimated: 3.6 to 5.4% of today's test programs, measured by replay; the build cost of a selected run is not yet measured) | about 40 (estimated: 17 changes a day touch the crate, about 1.8 slot-hours each, plus A's 10; re-runs after a late push are not counted) |
| Reds that reach the branch, per week | the baseline: 11 red test results sat on commits that merged anyway (measured) | the baseline plus up to 16 to 23 of the week's 55 red results that the selection would not have run (measured by replay; an upper bound, because some of those reds were inherited from a broken branch or are tests that fail on several unrelated changes) | the baseline: the whole-crate run at the ready commit catches what today's run catches there |
| Who finds a missed break, and when | n/a | GitHub's twice-daily run, up to 12 hours after the merge; then someone has to find which of about 20 merges caused it | the lane, at the end of its own change: one more round before merging |
| Minutes added to a ready change | 0 (the long run goes beside the other checks) | 0, and the 110-minute run is gone | up to about 110 (the whole-crate run starts when the other checks are green); less with the kept worktree |
| Matches "the only full run on the train is the pre-release cut" | no | yes | no: one whole-crate run per change stays on the train |

## What is not known

- The build share of a 110-minute run (a sampler is measuring it on real rows). It decides how much the kept worktree
  takes off every option, and what a selected run really costs.
- How often a commit changes after it is ready (each time costs option B another whole-crate run).
- Where the 27% of long runs on changes outside the recorder's record belong.
- How many of the "missed" reds are real. The replay cannot tell a red the change caused from one it inherited or from a
  test that fails by itself; one week of changes is a floor on the risk of option A, not a ceiling.
- Under option A a red twice-daily run has to be traced to one merge. On 2 December that could not be done (the log had
  expired); on 4 December it took a named fix. Option A needs that trace made mechanical first (record the merges since
  the last green run; on a red, run the failing test at each).

## Sources

Lane 4's replay over 113 changes and its oracle over 55 red results (`/var/tmp/l4-replay/out/`, read by the build-train
session); `docs/CENSUS.md`; the event store. Each figure above is marked measured or estimated.

## What 12 Dec 2026 measured after selection went in

Option A's selection is in use: a narrow step ran a median of 9 tests (p90 65) over 26 h to about 07:30Z. Selection
did not cut the cost much, because a selected run still compiles the crate's test binaries. One narrow row ran 4
tests in 21 minutes: about 9.5 minutes compiling `sample_project-api` and about 8 minutes of clippy. Cargo build time
split: whole-crate and feature builds 43%, named-test builds 28%, clippy 27%, gate checks 3%. Steps that recompiled
30 or more crates held 59% of build time. The cause: a fresh worktree stamps every file with the checkout time and
cargo judges freshness by file times, so each row's first cargo step rebuilt about 77 crates in a median 8.2 minutes.

## What a PR runs since 12 Dec 2026

Current state: `docs/STATE-2026-12-12.md`, sections 6 to 10. In short:

- **Per PR**: `rustfmt`, `flutter analyze`, the named tests of the changed crates, the gates the change's paths
  select and the arm's small gates. One test row (`l6one<PR>`) and one gate row per ready head; one quick row per
  draft head.
- **Twice a day at both branch tips (00:00 and 12:00 UTC) and before a release cut**: the whole test suite, clippy,
  the gates in `G34_DB` and `G34_ND` (`rr/lintcut/gates34-sched.sh`), every feature variant, the API-only build,
  `check-anchors` and `regenerate.sh --check`.
- **The exception**: a PR that edits a moved check's own files, or whose signer verdict keeps the check per PR
  (`GATE-PER-PR`, or a KEEP for a feature variant), still runs it.
- **The only whole-suite runs** are the twice-daily rows and the pre-cut rows. No lane launches a full-suite or
  whole-crate run (lane rule 6).
- **A red at a branch tip** goes to its owner from `rr/lintcut/sched-owners.tsv` and is fixed forward the same day.
  A cut is refused while any moved check is red or missing.
- The kept worktree, which removes the first-step rebuild, is on trial on slot `n`.

The measure is build-hours per merged PR and merges per hour, from `train/bin/measure/train-scorecard.py`.
