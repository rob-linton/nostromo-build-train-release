# A256: no step of a daily job can vanish on a green job (25 Dec 2026)

**State: built; not installed.** Goes in FIRST, on top of A252 v3 (installed, build-train 2b5f0f45); then A255 `v3/`.

**The fault (lane 9's find).** `run.sh` gave each step the step list as its input. A command that reads its input ate the rest of
the list: on a private copy the clippy job ran 1 of 21 steps and ended green. On main's daily run of 23 Dec (51405569334) it did
not happen: all 13 jobs that take their steps from the list ran every one.

**What changes, `run.sh` only (9a808fb1 -> c93f2bcd)**
- every step's input is empty;
- every job counts, `crates-a` and `crates-b` too: a step that must run and has no result line is a red, by name;
- the `light` job reads the workflow's list of jobs: a step that no job takes, or that two take, is a red by name; a list that
  cannot be read is a red. `api-cluster` is left out (it runs by name only). A hand run of some groups skips this one check.

**Check.** `bash test-no-lost-step.sh <folder with run.sh, groups.tsv, rest.yml, steps.main.txt>`: 52 of 52; today's files fail 16.
The repo's 22 full-run tests and A252's 16 checks pass with it in place.

**Not covered.** `gated` is not run in the test (it installs Azurite and a database first). The jobs of the other daily workflow
(`tests.yml`: the API shards, Iceberg, sample_storage) do not use `run.sh`; how they count was not looked at here.

**Install.** While `train-fullrun-daily-main.service` is inactive: `run.sh` to `train/github-full-run/runner/`. **Undo:** revert the commit.
