# A260: the fallback if the clippy or compile trial ends red (25 Dec 2026)

**State: NOT NEEDED (25 Dec 09:31 AEDT): both trials ended green.** Kept as a fallback; tested offline, no trial, not installed. Used only if the A255 or A259 trial ends red. The XO asked for it ready, 25 Dec 08:32 AEDT.

**What.** On top of A255 v3 and A259 (one compiler at a time), for both possible causes at once:
- **Memory:** the clippy and compile jobs get 16 GB of extra swap where every job now gets 8, so about 19 GB of swap in all (11.3 today). `rest.yml` gives
  `setup.sh` the job's name; every other job, and the tests workflow, keeps 8.
- **Time:** the compile job's two steps go to two machines: `compile` (`check-bin-target-tests`) and `compile-targets` (`check-integration-targets-compile`).

**Room.** Lowest free disk on 23 Dec: clippy 24 GB, compile 17 GB. 8 GB more swap leaves about 9 GB in compile, before the split relieves it. An estimate until a trial.

**Not covered.** The first clippy half running into GitHub's limit of 5 h 55: that would need a third clippy job.

**Check.** `test-memory-fallback.sh` 21 of 21 (the files before it fail 15); `test-no-lost-step.sh` 56 of 56; `test-clippy-split.sh` 40 of 40; the repo's 22 tests pass.

**Trial.** In a copy of this repo with these files in `train/github-full-run/runner/`:
`fullrun.py rest main <40-character commit> fallback-20261225 --os 26.04 --groups compile,compile-targets` (or `clippy`, or all three). The dry run passes.

**Install.** After A255 v3 and A259, by lane 6, while `train-fullrun-daily-main.service` is inactive: `run.sh`, `setup.sh`, `rest.yml`, `groups.tsv` to
`train/github-full-run/runner/`, the test file to `train/tests/`. **Undo:** revert the commit.
