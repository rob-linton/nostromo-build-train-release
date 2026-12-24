# named-nearest-sixty (A251): which 60 tests run when more than 60 import the changed files

For `rr/named-cover.py` (lane 6), built on 22577a04. The number stays 60; the change's own tests still come first and are never cut. Only the order of the rest
changes: most changed files imported first, then by name. It was by name alone, so a test called `turn_...` almost never ran.

- 17 to 25 Dec: 156 of 385 changes to `chat/lib` had over 60 importing tests (median 198).
- Replay: 33 times a chat test newly went red in main's check. For nine of those tests, a change in that window imported them and had over 60. Among the 32 test-and-change pairs, the order by name had picked 16
  pairs and 4 of the 9 tests; this order picks 16 pairs and 8 tests. Other orders tried: share of the test's imports 5 tests, words in the name 7, newest 6.
  A pair is not a proof that the change broke the test. Small sample, and it was also used to choose the order.
- On 12 open changes today: same step labels on all 12; 7 of them get some different tests (2 to 46), the same number of tests.

No more tests and no more minutes per change, so the per-change run is not widened.

Check: `bash test-nearest-sixty.sh named-cover.py` (7 pass; the live file fails 3). Undo: the `.bak`.
