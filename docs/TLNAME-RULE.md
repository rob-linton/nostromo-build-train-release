# Named rows ask the full test-suite cap (`rr/SCHED-V3-TLNAME`)

**State on 9 Dec 2026: not installed.** The pinned engine is revision-cb3038738 and does not know the file. The engine on
branch `tl-name-only` (sha256 in `~/train-v3/evidence-tlname/engine.sha`) carries this rule and nothing else new; with
no file present its answers equal the bash picker's and the installed engine's (the differential runs are in
`~/train-v3/evidence-tlname/`). It installs on the observer's read, observe first.

## The fault

`rr/TL-CAP` (6 a host) refuses a full test-suite row on a host that already runs that many. The host COUNTS every row
script that mentions `check-tests-lane` and has not ended. The picker ASKS the cap only for a caller whose hint names
that script, or whose kind is tests-lane. A row whose hint does not name it is counted and never asked.

9 Dec 2026, worker_b: six full test-suite rows by 04:39:33Z, the cap met. Then `l2lktl` at 04:40:12Z and `l3tls14961`
at 04:42:17Z, both started through the engine with the hint `<name> mcp`: eight under six, verified in the store and in
the host's own list of open row scripts. Six of the eight had started inside eight minutes; forty minutes later their
test phases ran together and the host was over its processors from 05:03Z (1-minute load to 134, the test databases
at about 38 processors). The charge watch withdrew the charge file at 05:08:02Z and the guard set the engine aside at
05:08:14Z.

## The rule

With the file in `mode on`, a caller asks the cap like a hinted row when its row NAME (the hint's first word) is:

- a lane name ending in `tl`, or `tl` and one letter: `l3s1tl`, `l3s1tlf`, `l4lotl`, `l2lktl`; or
- a lane's scoped row: `l<N>tls<4 to 6 digits>` and at most one letter: `l3tls14961`.

Never when the hint carries the word `tlscope=none`: that is lane 6's uncapped form for a row that runs no crate
(approved by the observer), whatever its name. A hinted row asks the cap exactly as before, whatever the file says.

`mode observe`: every answer is as without the file, and each decision by such a row records `tlname` in the decision
log: that it is one, the cap, and which of its hosts are at the cap. File absent: nothing changes and nothing is logged.

Replay on the 24 hours of decisions to 05:05Z on 9 Dec: 594 asks and 8 starts by rows the rule would call named (27 more
asks carried `tlscope=none` and are left alone). The two of 04:40Z and 04:42Z are the ones onto a host at its cap.

The fix at the source is the lanes' launchers naming `check-tests-lane` in the hint, as lane 6's `nltl` does. This rule
is the net under that.

## Switch and tests

`train/sched/tlname.sh observe|on|off|status` (on only from observe and only while the engine decides).
`tests/test_tlname.py` (10 cases), `tests/tlname-mutants.py` (17 planted faults, all caught),
`tests/diff-test.py --tlname "mode observe"`.

Also on this branch: `train/bin/measure/fill_read.py` reads the cap and the hold from their files (it printed "of 5"
after the cap changed).
