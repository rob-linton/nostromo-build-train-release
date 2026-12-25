# named-closest-folder (A266): how ties are broken among the 60 tests

For `rr/named-cover.py` (lane 6), built on the live file 13ca483f (A251). The number stays 60, the change's own tests still come first and are never cut, and the tests that import the most
changed files still come first. New: equal counts go by the test folder closest to a changed file's folder (leading folders in common, `features` left out), then by name.

The observer's ruling, 25 Dec 2026 13:47 AEDT: "YES TO THE ONE SORT KEY: keep today's order of the 60 and break its ties by the folder closest to the changed files, not by name. Stage the
line with its test for L6; L6 lands it by its own route". And: "it is installed as a cheap improvement and NOT as the answer to #89665, which no order of these catches."

- Record: 40 chat and frontend test files newly red on main, 22 to 25 Dec. The order decides for 6 of them, from three changes. Each cause was found by running the test at the merges in its window.
- Caught at 60: #88625 (place 32 -> 31) and #88805 (61 -> 53); not #89665 (86 -> 82). Before: #88625 only. An older one, #86910 (15 Dec): 65 -> 57. No traced red is lost.
- 188 changes of 7 days with over 60 such tests: a median of 4 tests swapped, at most 43. No more tests, no more minutes.
- Not sure: three changes, nine orders tried. "Red on main in 7 days first, then rarely imported files" caught 4 of 5; look again about 1 Jan 2027 with fresh reds.
- Old against new on six merged changes: same steps and same number of tests on all six; #88805's and #86910's red tests are now named.

Check: `bash test-closest-folder.sh named-cover.py` (5 pass; the live file fails 3), and `../named-nearest-sixty/test-nearest-sixty.sh` still passes 7. Undo: the `.bak`.
