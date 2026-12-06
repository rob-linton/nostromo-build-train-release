# "Re-test only what changed": the size of it, measured before the design

The operator's ruling (6 Dec 21:44 AEDT): credit a check from a green run on an identical input tree; after release 37;
owner lane 9; record-only trial first; no cap on rounds. This page is the measurement for that design, not the design.
Written 6 Dec 16:19Z. Script: `train/bin/measure/reuse.py` (read-only: the event store and git plumbing in the product
clone).

## Method

Single-step rows only (3,052 rows, 1,011 slot-hours in the store's 2.7 days: a row's time can then be put on its
step). For each change, its rows in time order. When a step ran green at commit A and runs again:
- at the same commit A: a repeat after a green;
- at a later commit B: the files that differ between A and B are put to the gate's own "applies-when" entry in
  `scripts/local-gates.tsv` at B (its globs, or the list's "any Rust change" rule). No changed file matching means that,
  by the repo's own list, nothing this gate is triggered by changed between the two commits.

That second test is a PROXY for "identical inputs", and an upper bound: a gate may read files its trigger entry does
not name. The real mechanism needs the hash of the tree each check reads (lane 9's design).

## Result

| | Rows | Slot-hours | A day | Share of single-step row time |
|---|---|---|---|---|
| All single-step rows | 3,052 | 1,011.4 | 370.7 | 100% |
| Re-run at the SAME commit after a green run of that step | 105 | 63.7 | 23.3 | 6.3% |
| Re-run at a later commit after a green: nothing the gate is triggered by changed | 192 | 60.7 | 22.3 | 6.0% (upper bound) |
| Re-run at a later commit after a green: a triggering file did change | 552 | 150.3 | 55.1 | 14.9% (a real re-test) |
| Not judged (gate not in the list, a trigger text the script cannot read, or a gate that applies to every change) | 138 | 12.4 | 4.6 | 1.2% |

Where the 60.7 slot-hours sit: `check-vector-security-suites` 18.7 (18 of its 40 re-runs), `check-tests-lane` 17.3 (13
of 58), `test-build-train` 13.9 (12 of 12), `check-bin-target-tests` 3.8, `check-integration-targets-compile` 2.6; the
rest under 1.2 each.

## What it says

- Crediting across commits is worth at most about 22 slot-hours a day (6% of single-step row time), in three gates.
  It is real, and it is a quarter of what the first reading of this script gave: that reading took the list's prose
  trigger "any Rust change" as no trigger at all, and showed 57 a day with four gates at 100%; the 100% was the tell,
  and the figure was corrected before it was quoted to anyone.
- Repeats at the SAME commit after a green are as large (23 a day) and need no tree hash at all: the row launcher
  can see a green record for the same gate at the same commit. Some are deliberate (a second run asked for after a
  flaky sibling); the record-only trial should say how many, by who launched them.
- Three quarters of re-runs after a green are real re-tests: a file the gate is triggered by did change. Nothing to
  credit there; what reduces those is fewer commits per change.
- Against the other measured levers: one whole-crate run per change is about 165 slot-hours a day; this is 22 to 45.
