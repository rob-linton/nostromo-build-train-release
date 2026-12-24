# daily-lane-ignored (A252): the switched-off tests run once a day

One line for `train/github-full-run/runner/steps.main.txt`, `T:gated-lane-ignored`, after `T:gated-sample_project-crypto[...]`. The `gated` group's pattern already picks it up:
no change to `groups.tsv` or `rest.yml`. That job took 56 minutes on 23 Dec, against a limit of 355.

The step reads the product's own reviewed list, `scripts/lane-ignored-tests.tsv` (five files, 19 tests), and runs only the ignored tests of each file, with
`SAMPLECI_TEST_REQUIRE_PREREQS=1` and no `VECTORDROP_M8_*` variable. RED when: a test fails; fewer tests ran than the file has `#[ignore` lines; a listed file is gone or has
nothing switched off any more; the list is missing or empty. A red file does not stop the ones after it. Each file prints `LANE-IGNORED ok|RED <crate> <file> rc= ran=N of M`.

The features are the step's own knowledge: `engine` for sample_project-arrow-flight, none for the others. A new row whose crate needs a feature reads RED until it is added here.

**Not before the daily run of 25 Dec 2026 05:17 AEDT has started** (the XO). `daily.sh` runs from the installed checkout, so this file goes to `runner/` on main only after it.
Order: L16 reads it against the list, the observer reads, lane 6 installs. Integration's list is not changed.

Check: `bash test-lane-ignored.sh steps.main.txt ../../github-full-run/runner/groups.tsv` (10 pass; the live file has no such step). Not verified: the step on a GitHub runner.
Undo: remove the line.
