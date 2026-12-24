# A255: the daily run's clippy job in two halves, one compiler at a time (25 Dec 2026)

**State: `v3/` is LIVE since 25 Dec 2026 08:46 AEDT (lane 6, 3dd4aad6); its trial was green, 23 of 23 steps. It went in after A256
(`train/patches/daily-no-lost-step/`).** The root and `v2/` are earlier forms, kept for their shas. `v3/run.sh` is A256's with the
clippy line changed, nothing else; `bash v3/test-clippy-split.sh <folder>` 39 of 39. It sits on top of A252 v3 (`train/patches/daily-lane-ignored/v3/`): `run.sh` and
`groups.tsv` here contain A252's lines, so install A252 first or both together (with A252's `steps.main.txt`).

**Why.** On 24 Dec at 18:54Z the job `rest clippy` (000000000000, main 2d38f8ac) lost its machine in its first step, exit 143, with
151 MB free and all 11,263 MB of swap in use. On 20 to 23 Dec it passed with 209 to 256 MB free and 11,140 to 11,263 MB of swap in use.

**What changes**
- `run.sh`: one build job at a time for `clippy` and `clippy-api`, as for the `api-*` groups.
- `groups.tsv`, `rest.yml`: a new job `clippy-api` takes the two `clippy-gated-sample_project-api-*` steps; `clippy` keeps the other 21.
- `run.sh`: a step that no job of a whole run takes, or that two take, is a red in the `light` job and is named; a job that ran no
  step is red. `api-cluster` is left out: it runs by name only.
- `test_github_full_run.py` (goes to `train/tests/`): 16 daily jobs in place of 15, and the one-at-a-time test names both halves.

**v2 (lane 9's reading, 25 Dec 2026).** Two ways a step could vanish on a green job:
- a step's input was the step list, so a command that read its input ate the steps after it. Its input is now empty, and a job
  that ran fewer steps than its group selects is a red (`steps: N of M ran`);
- the `light` check said nothing when it could not read the workflow's list of jobs. That is a red now.
`bash v2/test-clippy-split.sh <folder>`: 39 of 39; the first form fails 5.

**Checks of the first form.** `bash test-clippy-split.sh <folder with run.sh, groups.tsv, rest.yml, steps.main.txt>`: 20 of 20; 12 fail on the files
before. The repo's 22 full-run tests pass with the files in place.

**Trial.** `full-run/main-clippyhalf-20261224` at main 2d38f8ac: both halves, nothing else. Not proven until it ends: that each half
stays clear of the memory limit and under the 355-minute stop.

**Install.** When today's run has ended and `train-fullrun-daily-main.service` is inactive: copy `v3/`'s `run.sh`, `groups.tsv` and
`rest.yml` to `train/github-full-run/runner/` and the test to `train/tests/`, run the test, one commit. **Undo:** revert it.
