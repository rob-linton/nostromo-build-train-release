# A row must not build beside an earlier row's leftovers (25 Dec 2026)

**In plain English:** two commits that build in one folder can run each other's code, and cargo reports no error. A row is safe because it takes its slot's lock first and
makes a new checkout after that, so its files are newer than the last build. It is NOT safe when an earlier row's lock holder was killed alone and that row's build lives on.

| Test (build machine, cargo 1.94.1, the row's real script and queue program, a scratch folder) | Result |
|---|---|
| 1. Row after row in one folder, A B A B | right 4 of 4 |
| 2. B asks while A builds | B waits on the lock, right |
| Control: B's files first, then A builds, then B, no lock | WRONG: B runs A's code |
| 3. A's holder killed with -9, A's build lives on, B starts | **WRONG: B prints HEAD A and its test is green** |
| 4. A stopped with the real `rr/reap-pgid.sh`, B waiting | right; none of A's processes left |
| 5. As 3, with the cure at the start of B's script | right; B ended the 4 leftovers first |

**The record** (`ov-all.py`; every detached log on the host, 13,094 rows since 16 Dec 12:34Z): 60 rows without an end line of their own were followed by another row. In 52 the stop
program had read the row as gone before the next one began. In the other 8 (all 22 Dec) one following row's commit was merged, #88647 (6337fe83): it compiled all 67 workspace crates
from its own checkout, made 6 s after the earlier row's last output. No false result was found. Not covered: logs before 16 Dec, and `worker_a`, which no longer exists.

**The cure** is lane 6's: after the slot's lock is held and BEFORE `git worktree add`, end every process that still works in this slot's worktrees, and read back. A step inside the
row's own command is too late: the checkout is already made, and what the leftover compiled in between is newer than it.

**To run it:** take `scripts/build_train.py` (as bt.py) and `scripts/build-vm-queue.sh` (as bvq.sh) from the product repo's main; `python3 rowtest.py bt.py <40 digits 0123456789...> 71 72 > row.tpl`;
on the host run `proj.sh`, then `drive.sh` (tests 1 to 3) and `drive2.sh` (4 and 5; it needs `reaphost.sh`, which `REAP_SH=cat bash rr/reap-pgid.sh worker_b opttest-a testnew` prints)
from `/home/builduser/opt-rowtest/`, detached: `rcmd-l6.sh` cuts a call off at 60 s. `results-25dec.txt` holds the output.
