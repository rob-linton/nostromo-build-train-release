# url-source-scan (A294): main's check runs the tool server's address tests that only read source

**State: STAGED 26 Dec 2026, 10:59 AEDT. Not live.** Direction: the observer, 10:58 AEDT (reversible by the Captain). Route: the observer reads this,
then lane 9 installs (`/var/tmp/lane-nine/tipcheck/run2.sh`, 80412c81eb7f789d -> f0cd1959a0a13030).

In plain English: a test of the tool server was red on main from about 06:12 on 26 December, and main's check did not run it, because the test needs a build
feature. Four of its tests only read source files. They move to a file of their own without the feature, and main's check runs that file.

**Order: the product half first.** `backend/crates/sampleci-mcp/tests/url_source_scan.rs` must be on main before this goes in: a missing file is red.

- One name more in `scan_step`, on main alone. Not a line in `check-tests-lane-scanners.tsv`: an `always` line there also runs on every change, and
  that is the Captain's to widen.
- Red, never skipped: the file gone, no test run, a failed test (named in the verdict).
- Cost: not measured. The step takes 70 to 80 s today and builds sampleci-mcp's tests already. The observer's condition: lane 9 times it, and it stays only
  when it adds under a minute. The daily full run must still show the four tests in its log.

Test: `bash test-url-source-scan.sh <run2.sh>`: 12 of 12 on the staged file, 4 fail on the live one. Undo: put back the `.bak`.
