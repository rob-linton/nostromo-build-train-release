# The signer reads a change's checks once, not twice (A301, 26 Dec 2026)

`autosign-l9.py` reads every change with its check states (`statusCheckRollup`: one list a round, or one `gh pr view` for a dry read), then asks GitHub
again for the same field of each change when it grades it. Ten minutes on 26 Dec 2026 (15:13 to 15:23 AEDT): 44 such second requests from the signer's round and 33 from
the launcher's sweep, out of a GraphQL allowance of 5,000 an hour that ran low that hour.

`autosign-l9.diff` (against da70fe8e): the first read is graded by the same `ci-grade.py` when it is at most 5 minutes old. Older, not a list, 100 entries
or more (the list request stops there), or a grader that does not answer: the second request is made as before. The merge loop still reads the checks itself right before each merge.

The trade: in a round, a check that turns red after the round's list was read and before the change is graded (up to 5 minutes) is seen by the merge loop, not by the signer.

Fixture: `test_one_check_read.py <patched autosign-l9.py>`. State: STAGED, for the observer's yes and lane 9's install. Undo: lane 9's backup.
