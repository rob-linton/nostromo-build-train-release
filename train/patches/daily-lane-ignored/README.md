# daily-lane-ignored (A252): the switched-off tests run once a day

**INSTALLED: `v3/`, 24 Dec 2026 19:09Z, build-train 2b5f0f45 (lane 6; observer yes; trial row 19 of 19).** The files in this folder's root and in `v2/` are earlier forms, kept for their shas. Do not install them.

**What.** Main's daily full run on GitHub gets one step, `T:lane-ignored`. It reads the product's own reviewed list, `scripts/lane-ignored-tests.tsv` (five files, 19 tests), and
runs only the `#[ignore]`d tests of each file, with `SAMPLECI_TEST_REQUIRE_PREREQS=1` and no `VECTORDROP_M8_*` variable. Nothing ran them before.

**Red when** a test fails; fewer or more tests ran than the file has `#[ignore` lines; a listed file is gone or has nothing switched off any more; the list is missing or empty.
A red file does not stop the ones after it. Each file prints `LANE-IGNORED ok|RED <crate> <file> rc= ran=N of M`.

**Where it runs: last in `crates-b`.** That job builds these five programs already, with the same crates and features (its log of 23 Dec shows them with 19 tests ignored), so little
is built again, and it ended with 25 GB of disk free (run 51405569334). The first form ran in `gated`, which ended with 12 GB free and would have had to build DataFusion and
vectordrop-api. Lane 9 found that risk.

| File in `v3/` | Goes to `train/github-full-run/runner/` | Change |
|---|---|---|
| `steps.main.txt` | same name | one line, `T:lane-ignored` |
| `run.sh` | same name | `crates-b` runs that line after its two steps, with its own `SEL` and `FEAT`; nothing changes when the line is absent (integration) |
| `groups.tsv` | same name | one line that names the step's job, for the repo's own check that every step has one |

**Check.** `bash v3/test-lane-ignored.sh v3`: 16 pass, five of them on the real `run.sh` with stubs. The live files fail it. `train/tests/test_github_full_run.py` passes with the
three files in place (22 tests). Not verified: the step on a GitHub runner, and how long it takes there.

**Order.** Lane 9 reads the difference, the observer answers, lane 6 installs all three files in one commit, while `train-fullrun-daily-main.service` is inactive.
**Undo:** revert that commit.

History: v1 dropped a last row with no line end (lane 9's finding); v2 cured it; v3 moved the step out of `gated`.
