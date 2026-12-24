# daily-lane-ignored (A252): the switched-off tests run once a day

One line for `train/github-full-run/runner/steps.main.txt`, `T:gated-lane-ignored`, after `T:gated-sample_project-crypto[...]`. The `gated` group's pattern already picks it up:
no change to `groups.tsv` or `rest.yml`. That job took 56 minutes on 23 Dec, against a limit of 355.

The step reads the product's own reviewed list, `scripts/lane-ignored-tests.tsv` (five files, 19 tests), and runs only the ignored tests of each file, with
`SAMPLECI_TEST_REQUIRE_PREREQS=1` and no `VECTORDROP_M8_*` variable. RED when: a test fails; fewer tests ran than the file has `#[ignore` lines; a listed file is gone or has
nothing switched off any more; the list is missing or empty. A red file does not stop the ones after it. Each file prints `LANE-IGNORED ok|RED <crate> <file> rc= ran=N of M`.

The features are the step's own knowledge: `engine` for sample_project-arrow-flight, none for the others. A new row whose crate needs a feature reads RED until it is added here.

**Not before `train-fullrun-daily-main.service` of 25 Dec 2026 05:17 AEDT is inactive** (the XO said "has started"; at 05:21 it was still building the `rest` half from the same checkout). `daily.sh` runs from the installed checkout, so this file goes to `runner/` on main only after it.
Order: lane 9 reads it (in lane 16's place, the XO 05:21 AEDT), then lane 6 installs. #89541 (04:20 AEDT) added an assert to one listed file, on its REMOTE path only; the step unsets the variables that lead there. The 19 tests were not run again since. Integration's list is not changed.

Check: `bash test-lane-ignored.sh steps.main.txt ../../github-full-run/runner/groups.tsv` (10 pass; the live file has no such step). Not verified: the step on a GitHub runner.
Undo: remove the line.

## v2 is the version to install (25 Dec 2026)

Lane 9 read the first file CLEAN and found one hole: `read` drops a last row that has no line end, so such a row would never run and the step would stay green. `v2/steps.main.txt`
runs it; only the loop's condition differs. `v2/test-lane-ignored.sh` has a case for it (11 pass; the first file fails exactly that case). Today's list does end with a line end.
Order now: lane 9 reads the difference, the observer answers, lane 6 installs `v2/steps.main.txt`.
