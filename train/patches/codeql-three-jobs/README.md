# codeql-three-jobs (A272): CodeQL Rust in three jobs, one verdict

State: live since 25 Dec 2026 19:08 AEDT, on the yes of lane 9, the observer and the XO. Not yet run on GitHub: main at 05:17 AEDT on 26 Dec is the first.

**Why.** On GitHub the whole Rust scan is one step of the `security` job: 3 h 15 min to 4 h 16 min in the four runs read. A job may take 355 minutes. The
proof run 51711541295 of 25 Dec took 5 h 11 min in it, 5 h 20 min for the whole job. The three parts of the plan ran one after the other; free disk at the end was 14 GB.

**What.** Jobs `security-rust-1`, `-2` and `-3` scan one part each. The new job `security-verdict` starts when all jobs have ended, also when one
died, and gives the one line `BUILDCHECK-VERDICT step=codeql`. The queries, the parts (`codeql-chunk-plan.py`), the thresholds, the baseline and the
code that grades are the ones of today. The other security steps stay in the job `security`.

**A part that is not there is a red.** The verdict job takes a part only when the part's own line names this commit, this part, this part's plan, at least
one source file, and the sha256 of its result file. Anything else is `part-<n>-missing` and FAIL. A part job never prints a security verdict
(`step=codeqlpart ... NOT GRADED`).

| File | Goes to |
|---|---|
| `buildcheck_parts.py`, `codeql-parts.patch` (new) | `train/github-full-run/` |
| `fullrun.py` | `train/github-full-run/` |
| `runner/` (`rest.yml`, `groups.tsv`, `run.sh`, `steps.main.txt`, `steps.int.txt`) | `train/github-full-run/runner/` |
| `test_github_full_run.py` | `train/tests/` |

`buildcheck.sh` here is the patched script, for reading. The cut's own copy (`rr/lintcut/buildcheck-steps.txt`, lane 6) does not change: `buildcheck_parts.py --write`
makes the full run's lines from it. After a new waiver or pin there, run it again; a test fails until that is done.

**Checked.**
- `test-codeql-parts.sh`: 19 ok. A part that never reported, one cut off in the middle, no part at all, a part of another commit, a changed result file,
  a part that read no file, a fourth part in the plan: all FAIL.
- The real result files of run 51675567153 (444e350e), through the join with that run's baseline: the same log, line for line (4 NEW-BLOCK, 38
  NEW-MINOR, 109 EARLIER, 5468 files), and the same 151 findings. The part lines were written by hand there, since that run had none.
- A run with no verdict line at all (the verdict job absent, cut off, or silent) is red by name: `fullrun.py security <run>`, and `watch` at a run's end. Its test goes red without the guard.
- The repo's tests with these files in place: 25 pass.
- Not checked: a run on GitHub.

Undo: `git checkout de5fae1d -- train/github-full-run/runner/` for the five runner files, and `fullrun.py` and the test from the same commit, in a side worktree; then push.
