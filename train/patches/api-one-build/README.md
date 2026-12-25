# api-one-build (A270): one build of sample_project-api per row

State: staged 25 Dec 2026, measured, not installed. For lane 6.

**Why.** Cargo builds sample_project-api again for each different feature set in a row. On 24 to 25 Dec 2026 that was 83.2 row-hours in 24 h of
second and later builds over 4 minutes. In about 70% of rows the `T:sample_project-api-named` step has `--features test-license-injection`, so an
edge without features builds the crate again (A268 saves only beside a plain step).

**What.** `api-one-build.sh` (3289629ded765704) is sourced by the launcher (`queue-X-l1-rows-run.sh`, 669b7dc3142e3da9). A sample_project-api `--test` step may be
given `test-license-injection`, `e2e-test-aids` or `test-harness` when a neighbour in the row asks for it. Nothing else is ever added.

**The observer's rule** (25 Dec 2026, 17:28 and 17:37 AEDT): "never add these three to a step that did not ask for them. Steps that do ask keep
them" (test-hooks, dev-mock-storage, provenance-topology; monoio-storage added by my reading: sample_project-storage `filesystem.rs` 372, `lib.rs` 181).
They leave out code that customers run. Conditions: the same number and names of tests per step with and without, 0 tests is red, and the row's
log says the feature set (its `REMOTE-RUN START` line holds each step's full command).

**Measured** on main 85f6cdac, 25 Dec 2026: rows optby (without) and optnx (with) ran the same tests by name in every step: API named 6, audit 4,
storage 13. The audit built in 34 s against 13 min 3 s. (optnx also shared the storage build, which this package no longer does.)

**What it saves**, by calculation from the row logs and launch records: 27 to 28 row-hours a day, of which 8.8 need the chat reads sweep to lose
its own list of 13 features (a separate change to `auto-one.sh`, through the XO).

**It also takes A269 out of the launcher** (see the tracker).

Check: `bash test-api-one-build.sh`. Off: `touch rr/API-ONE-BUILD-OFF`.
