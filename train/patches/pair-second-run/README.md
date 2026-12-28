# The pair check's second run takes only the failed tests

State: **LIVE since 28 December 2026 (A339), the observer's yes 11:03:41 AEDT; not yet proven by a real red.** The observer's yes to bring the diff: 28 Dec 09:56:57 AEDT, three conditions.
Applies to `train/bin/pairwatch.py` eef5f6dc6392 (main) and gives 85fa9b1dd62a; tests `train/tests/test_pairwatch.py` f1c175fcb425.
Only `step_of` changes, in its sample_project-api branch: the text of the step. No rule of what is watched, how often, or what a red is.

## What it does
The first run stays whole. When it is red, the second run (each test in a process of its own) now takes the tests that failed instead of every file.
The row stays red either way: 102 says "red as the server runs it", 101 today's worst case.

## The observer's three conditions
| | How | Test |
|---|---|---|
| 1. It counts what it ran | 102 only when nextest's own Summary says that as many ran AND passed as were named. Nothing found, fewer, more, no Summary: 101 and a line `PW-SECOND-SHORT` | `test_condition_1_...` (five shapes) |
| 2. Names that cannot be read: everything again, as today | The names are taken only if it adds up: every file began and has its result line, as many names as failures counted, each of the plain shape, at least 1 and **at most 20**. Compile break, dead program, empty list, another shape, too many: the whole second run | `test_condition_2_...` (eight shapes) |
| 3. The dry switch is in the live step | `PW_DRY=<a kept first run>`: neither run starts, it prints what the second would take, and ends 101 | `test_condition_3_...` |

All 25 tests pass on the new file; the five new ones about the change fail on the old one.

## The count asked for
Second runs from 24 to 28 December, read from the rows' logs: 14, of them 9 in the last three days. **In none did a test fail in the second run that had passed in the first.**
One of the 14 (pwen-e4beb56d-2e, 25 Dec) has no summary of its second run, so nothing is known of it. Failed tests in a step: 1 to 4.
What is lost: a test that fails ONLY in a process of its own and passes in the shared one is no longer seen here. The change's own row and the daily full run still run it that way.

## Tried on the build machine, two rows that belong to no change (28 Dec)
| Row | First run | Second run | End |
|---|---|---|---|
| opDa-ff9c30cb-2z, the test that is red only in the shared process | 1 of 17 failed | named 1, ran 1, passed, 6 s | 102 |
| opEa-8f0995e7-4q, red either way | 1 of 3 failed | named 1, ran 1, failed, 57 s | 101 |

The row launcher took both steps unchanged (`fold-translate.sh`, rule 2b: one `-E`, every `--test` in it). The names go behind `-- --exact`, which nextest 0.9.149 takes together with `-E` (both must hold).
Today's second runs took 197 to 4,200 seconds.

## Install and undo
After the observer's word: both files to main; the timer starts `pairwatch.py` anew each time, so the next tick has it. Proof: the first real red with `PW-SECOND-RUN with nextest, named N`. Undo: revert the commit.
