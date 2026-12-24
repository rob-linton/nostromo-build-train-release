# A262: the security job keeps CodeQL's own list and results (25 Dec 2026)

**State: LIVE since 25 Dec 09:34 AEDT (lane 6, build-train f2bbfe6c, run.sh 46b51d7e -> 8f438169)**, one file with A259. The observer, 25 Dec 09:12 AEDT: "YES TO THE INSTALL, with A259 or straight after it, never before it, while the
daily service is inactive", and "no install until the compile trial is green". No trial of its own needed to prove the copy: it runs after the steps and cannot change a result.

**Why.** On 25 Dec three lines blocked a cut. The job's log gives the rule and the line, but the scanner's own words and data path were on a machine
that GitHub deletes. Lane 9 has to rule on each line from them.

**What.** One line in `run.sh`, beside the one that keeps the full-surface logs: the `.sarif` and `.tsv` files of the scan go into the job's kept logs
(`rest-security-attempt-1`, 7 days, in the private repo). The scan's databases stay behind.

**Check.** `test-keep-codeql-list.sh` 4 of 4 (A259's file fails 1); `test-no-lost-step.sh` 54 of 54; `test-clippy-split.sh` 39 of 39.

**Install.** `run.sh` to `train/github-full-run/runner/` after A259, while `train-fullrun-daily-main.service` is inactive. **Undo:** revert the commit.
