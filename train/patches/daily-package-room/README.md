# A261: room for the daily package job (25 Dec 2026)

**State: built and tested offline; no trial, not installed.** The observer, 25 Dec 09:00 AEDT: a trial on the morning of 26 Dec if the job passes 10 GB of
swap in that day's run; no install without the trial. On top of A262.

**Why.** `rest package` was green on 25 Dec, but used 9.0 of 11.3 GB of swap (233 MB free) and came down to 6 GB of disk, in 3 h 26.

**What the log shows.** The two low points are at different times. The swap is needed in the first 80 minutes (one compiler of 7 GB beside another), when
24 GB of disk is free. The disk runs low only at the end, when 0.3 GB of swap is in use.

**What.** The job starts with 16 GB of swap in the file `/swap-fr` where it now has 8. Once less than 12 GB of disk is left and less than 2 GB of swap is in
use, `run.sh` gives the file back to the disk and says so in the log (`SWAP-GIVEN-BACK`). By 25 Dec's figures: 16 GB of disk free at the swap peak, about
14 GB at the end. Estimates until a trial. One compiler at a time was not chosen: at up to double the time it could pass GitHub's limit of 5 h 55.

**Check.** `test-package-room.sh` 13 of 13 (the files before it fail 10); `test-no-lost-step.sh` 54 of 54; `test-clippy-split.sh` 39 of 39; the repo's 22
tests; the dry push.

**Trial.** In a copy of this repo with these files in `train/github-full-run/runner/`:
`fullrun.py rest main <40-character commit> package-20261226 --os 26.04 --groups package`.

**With A260.** Both change `setup.sh` and `rest.yml`. If A260 goes in first, this one is made again on top of it.

**Install.** `run.sh`, `setup.sh`, `rest.yml` to `train/github-full-run/runner/`. **Undo:** revert the commit.
