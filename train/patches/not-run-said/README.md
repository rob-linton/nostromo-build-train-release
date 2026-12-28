# not-run-said: the daily "full-surface" job says that its release half did not run (28 Dec 2026)

**What.** The daily full run on GitHub runs one half of the full-surface check (the test build). Its job was green with one line in the log, "release half
not run (it runs at each cut on worker_b)". That was not so: the half had last been started on 19 Dec, by hand, and was red. The observer's order, 28 Dec 18:15.

| File in `train/` | Change |
|---|---|
| `github-full-run/runner/steps.main.txt`, `steps.int.txt` | the step is called `full-surface-debug-half-NOT-RUN-release-half`; the false half sentence is gone. The command and its exit code are as before |
| `github-full-run/runner/groups.tsv` | the step's new name, so the job still finds it |
| `github-full-run/runner/run.sh` | for this job only: the last line, and one line in the run's summary, say `NOT RUN: release half`, where it runs, and its last run |
| `tests/test_github_full_run.py` | holds the name and the last line; its comment no longer says that the half runs at the cut |

**What does not change:** which tests run, and how the job decides its result. `proof.sh <old runner dir> <new runner dir>` runs the real `run.sh` with a
stand-in for the lane in its four endings (half passed, red, held, both passed): the same exit code and the same step code, old and new.

**Undo.** `git apply -R change.diff`.

**Not in it: the row's closing line "END rc=0" under a red step.** That code is read by the signer and by the detach grade as part of the result, so it goes to
the observer as a proposal first.
