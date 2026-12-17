# auto-one places the tests a PR lists (TRAIN2-TESTS)

State on 18 Dec 2026: **staged, not installed**. The observer ruled YES at 00:04 AEDT on 18 Dec, with five conditions, then read
the patch and ruled YES at 00:23 AEDT (cap 40, same test row) once one line was fixed; it is (below). L6 installs after the proof below. The signer's half (a refusal while a listed test has no green) is L9's and goes in with this or after it, never before.

## Why

A PR body can carry one line, `TRAIN2-TESTS: ["-p sample_project-api --test <file>", ...]`: the tests its author says it affects. Train 2 read
it. Train 2 stopped on 28 Nov 2026 and nothing has read the line since. Of the last 200 PRs merged to main (16 Dec 05:55Z to 17 Dec
12:59Z), 79 listed tests, and 22 of them listed `pr_*` test files (63 in all) that they did not change and that no step at the merged head
ran by label (an upper bound: greens carried from an earlier head are not counted).

## What changes

- `train2_tests.py` (new, goes to `rr/`): the one reading of the line, for the launcher and the signer.
- `auto-one.sh`: the listed tests that no green, waiting, running or red step at this head runs join the head's one test row. A listed test
  covers itself only, never its crate's own need.

| Condition | How it is met |
|---|---|
| Strict shapes; an unknown entry goes to a hand row, named | Every word must match a pattern, and the crate, features and file must exist at the head. `NOTE T2-HAND-ROW "<entry>": <why>` in `auto-one.log`. A broken line is "unreadable", never "no line" |
| Features are part of the match | A step counts only with at least the listed features and the file's own `#![cfg(feature)]` gates |
| Nothing runs twice | Matched by test, not by command, against every launch record at the head and the steps already in this row. A red is not run again at that head |
| A cap | 40 tests a head. The largest list in the 200 had 20; #87321 has 39. Measured: 38 steps took 22.4 min in one row (`l3dt17321-b3c8088f-m`), about 10 of them the build. Above it nothing is placed and the log says so |
| The fixture | `fixture.sh`, below |

The line is text from a PR, outside authors included. No raw word of it reaches a shell, and the log shows unusual characters as `?`.
The same holds for what is read from the PR's own files: package names, feature names and test names must match the same patterns. The first
version (28ba407e) let a package name from the PR's Cargo.toml through unchecked; the observer found it, and c0fd5815 refuses it.

sample_project-api tests run under nextest with `test-license-injection,dev-mock-storage` (L6's form; the signer credits that crate's test files
under nextest only). Other crates use the plain `cargo test` form that the signer's carry rules read.

## Cost

- Tests: about 20 s each.
- At most one extra build of sample_project-api in a row (about 10 min), because the listed tests' features differ from the named step's.
- The signer's carry rules never carry a nextest step, so listed API tests run again at every new head.

## Limits

- `-p X` with no test named is refused: a whole crate is not run for one change. So are `--tests`, `--all-features` and any option after
  `--` other than `--test-threads` and `--nocapture`. In the 200 PRs, 6 of 334 entries were refused.
- A `--lib` filter is a substring, as it is in cargo: `compliance::` can match more than one module.
- Covering is read from the commands. Whether at least one test ran is the signer's check, except that an API step in which no test passed
  is red by itself.

## Test, install, undo

`bash fixture.sh <auto-one.sh> <train2_tests.py>` needs the product clone with the heads of #87321, #87324 (95fce3cb) and #87329. It
launches nothing. On the live file of 17 Dec the end-to-end checks fail.

The observer's proof, by L6 on a copy before the install: every listed test placed shows in the row's results with its own pass count (so the strip
drops none silently); one API step and one plain cargo step run on a build host; a row with one red listed test ends red and is not placed
again at that head.

Install: `train2_tests.py` into `rr/` first, then `auto-one.sh` (built on 23003fbc7a46d79b), each with a `.bak` and a `rr/CHANGES` line. Off:
`touch rr/T2TESTS-OFF` (read at every look), or `AUTOONE_T2TESTS=0`.
