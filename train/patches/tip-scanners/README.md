# tip-scanners (A249b): the check of main runs every cross-crate scanner

**State: STAGED 25 Dec 2026, about 02:10 AEDT. Not live.** Direction: the observer, 02:03 AEDT, and the XO: these tests run on main,
not on each change (what runs on each change is widened by the Captain alone). Route: the observer reads, lane 9 installs (its file,
`/var/tmp/lane-nine/tipcheck/run2.sh`; `tc2.sh` copies it to node_a at each pass).

In plain English: the product keeps a list of tests that read every crate's source. The hourly check of main ran one of them. Now it
runs all seven, and names the one that fails.

- The step `share-cap-guard` becomes `scanners`: every `always` line of `scripts/check-tests-lane-scanners.tsv` at the tip, in one
  cargo call. `share_cap_guard` is one of the seven, so nothing is lost. The `if-built` lines need the API's tests and stay out.
- A red names its programs: `scanners(pr_2026_12_09_iceberg_name_collation_tests,...)`.
- Red, never skipped: no list, no `always` line, a listed file that is gone, a program that ran no test.
- Cost: `share-cap-guard` took 10 s. On worker_b all seven took 2 min (60 s build, 60 s run). On node_a not measured; its pass is 52 to
  72 min and does not use the build machine.
- **The chat half needs nothing.** The same script has run the WHOLE chat suite on every pass since 15 Dec, so all 63 files of A249's
  rule (q) already run on main. #89494 merged after the db7cb00c pass began, so the pass at e02481aa is the first that can show it.

Test: `bash test-tip-scanners.sh <run2.sh>`: 10 of 10 on the staged file; the live one (b6537ef1) has no such step. Not verified: the
step on node_a itself. PostgreSQL and Redis answer there; the last step that used a test database there ran on 20 Dec.
Undo: put back the `.bak`.
