# parked-audit-shared-build (A268): the parked-library audit uses the build the row already has

For `rr/auto-one.sh` (lane 6), built on the live file ab2a99fd. In step `T:edge-parked-library-query-audit` the `--features` list goes; two comment lines are added. Same test, same binary, same filter.

- **Why.** The test reads source files for library queries without `parked_at IS NULL`. It has no feature of its own to need. With the 13 CI features cargo builds sample_project-api a second time in the row, because
  `T:sample_project-api-named` beside it builds without them (219 of 227 rows in 7 days had both).
- **Before**, 24 h to 15:19 AEDT 25 Dec 2026: 147 runs, build median 11.1 min, p90 14.9, 22.3 machine-hours in all; the tests themselves about 5 s.
- **After**, measuring row optfs-e11c70a5-2f on main e11c70a5: `api_22` first with default features (13 min build), then this step: 18 s build, 4 tests run, 4 passed, 28 s in all.
- **The check stays.** It ended red in 34 rows in 7 days. Nothing runs less and nothing runs more.
- A row with this step and no `T:sample_project-api-named` (8 of 227) still pays one build, as before.

Check: `bash test-parked-shared-build.sh auto-one.sh` (4 pass; the live file fails 1). Undo: the `.bak`, or `AUTOONE_PARKEDAUDIT=0` for the whole step.
