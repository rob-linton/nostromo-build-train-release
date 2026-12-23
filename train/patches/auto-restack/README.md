# Auto-restack: the train brings a ready PR up to main when only an inherited red holds it

Proposed by the optimiser, flow review 2 (23 Dec 2026 14:00Z): 20 ready PRs were refused only for the sentence-case
ratchet red that #89084 had already fixed on main, each waiting a median 1.2 h (p90 5.8 h) for its lane to restack.
The observer: YES, install first, bounded (24 Dec 2026). The XO: GO to L6 to build and install.

## What it does

Every 10 minutes (a timer, like `train-autoarm`), for each candidate PR, it asks GitHub to merge current main into the
PR's branch (GitHub's "Update branch", merge method). auto-one then sees a new head and places its rows as usual.
No waiver: the red stays a refusal until the rows pass at the new head (the observer's ruling of 23 Dec).

## Candidates (all must hold)

1. Open, not draft, base `main`, its head branch in `ExampleOrg/sample_project` (not a fork).
2. Not held: no `rr/HOLD-<PR>.txt`, no `hold`, `train-hold` or `merge-only-hold` label (bound 2).
3. The signer's latest full verdict for its current head (the last round in `/var/tmp/lane-nine/autosign-timer.log` that
   gave reasons other than `S:`) holds ONLY `R:` reasons naming a step with a non-zero rc (no T:, A:, V:, G:, M:, C:,
   B: and no "still running").
4. Every red step is SHARED: the same step name is red at the current heads of 3 or more other PRs in the last 24 h.
   A red that only this PR has is its own and is left to its lane. (On 23 Dec all 20 ratchet PRs passed this.)
5. Main is green now: the newest main tip check (`/var/tmp/lane-nine/tipcheck/`) has no red, or names none of the PR's
   red steps.
6. The PR's branch is behind main (GitHub `mergeStateStatus` BEHIND or the compare shows main commits it lacks).
7. Not done before for this fix: no stamp `rr/auto-restack/<PR>-<main tip sha8 at the last green tip check>` (bound 3:
   once per change per main fix).

## How it merges and pushes

`gh api -X PUT repos/ExampleOrg/sample_project/pulls/<PR>/update-branch -f expected_head_sha=<head>`. GitHub refuses a
conflicting merge (422) and a moved head; either is logged SKIP and nothing else is tried (bound 1: clean merges only).
No local clone, no force push, no rebase: the PR's own commits are untouched, and the new head is old head plus one
clean main merge, which is what lets the observer's CLEAN/YES carry (bound 2) and the signer's restack carry read it.
Pacing: serial, at most 10 restacks a pass, 5 s apart (bulk gh calls trip GitHub's secondary limit).

## Receipts

- `rr/auto-restack.log`: one line per PR per pass: `RESTACK #<PR> <old8> -> <new8> reds=<steps> main=<tip8>`, or
  `SKIP #<PR> <why>` (held, not only-R, unshared red, main red, conflict, done for this fix, cap).
- `rr/auto-restack/<PR>-<tip8>`: the once-per-fix stamp, written only after GitHub accepts.
- One `rr/CHANGES` line at install; none per restack (the log is the record).

## Switches

- Kill switch: `touch rr/AUTO-RESTACK-OFF` (the pass logs OFF and does nothing).
- `AUTO_RESTACK_DRY=1`: log `WOULD-RESTACK` lines only. Use it for the smoke pass.

## Bound 4: cost, after the first hour

Restacks made, PRs that then signed and merged, and the row-hours of the re-run rows at the new heads (state.db rows
at the new head shas). The optimiser reports it to the observer.
