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

## As installed (L6, 24 Dec 2026 ~14:04Z): `rr/auto-restack.sh` sha256 ae08100ec18b, units `l6-auto-restack.{service,timer}` every 10 min

Where the build differs from the design above (the build is the source):
1. Verdict source: the newest signer block at the PR's current head among the last 24 h of rounds; a
   SKIPPED-UNCHANGED block counts, by the reasons after its S: line.
2. Also SKIPs: any FEATURE-GATE-MISSING, N: or D: line; 8 or more reasons shown (the signer prints why[:8], so more
   may be hidden); SKIPPED-CONFLICTING; an R: whose rc is not a number (NOT-RUN).
3. Shared: each red step label red at the current heads of 3 or more other open PRs, drafts counted.
4. Main gate: the newest main tip check classed GREEN, LINT-ONLY or RED, its reds mapped to families (clippy*, chat,
   frontend, other); a PR step in a red family, an unknown step or a tip "other" red SKIPs.
5. Stamp key (changed ~14:20Z 24 Dec, `rr/auto-restack.sh` 09c30376, XO agreed, observer YES; diff
   `/var/tmp/l6rd/stage-curesha/curesha.diff`): `rr/auto-restack/<PR>-<cure8>`, where the cure is the newest main
   first-parent sha at which every one of the PR's red labels is green. Green means an exact-label rc 0 step in a
   PR-less ended row in the last 72 h, or a main tip check whose chat, frontend or clippy family is not among its reds
   (an "other" red credits nothing). No cure: SKIP "no main row shows <label> green". A head that already contains
   the cure (compare `<cure>...<head>` behind_by 0): SKIP "already contains the cure". Main's tip is read before the
   planner; the first-parent chain comes read-only from `/var/tmp/lane-nine/dryG.git` (clone alternates, no fetch).
6. DRY tag `DRY-RESTACK`; cap `AUTO_RESTACK_MAX` (default 10); a PASS summary line per pass.
7. One log line per open, non-draft, base-main PR per pass, plus OFF, BUSY and PASS-ABORT; drafts and other bases
   are not logged.
8. flock `rr/.auto-restack.lock`; the off switch and holds are re-checked just before each PUT.
First live restack: #89052 14874dbc -> 33e0ed73 at 14:04:28Z (parents 14874dbc ad276e16, own diff identical).
