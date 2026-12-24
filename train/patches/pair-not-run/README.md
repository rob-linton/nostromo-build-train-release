# pair-not-run (A250): a pair-watch GREEN means every test program ran

**LIVE since 2026-12-24T16:36:14Z** (lane 6, e931d9d6).

For `train/bin/pairwatch.py` and `train/bin/watchdog.py`, built ON A248 (`train/patches/pair-red-cure/`: 7604df75, 7d544851). **Install only after A248 is live**, with
`test_pairwatch.py` in the same step.

- **The feature switch is read from the whole file.** It was read from the first 4,000 characters. On main at c2fda5f8, 11 of 636 test files with a switch are
  read differently (three in sampleci-inference, five in sample_project-api). `pwdo-65c7496f-2f` read GREEN on one of them with 0 tests run.
- **A green step with a test file that holds NO test as built ends 103**: the row reads `NOT-RUN (no test in <files>, ...)`, never GREEN. A real red keeps its own code.
  NOT-RUN opens no red.
- **A file whose tests are all switched off is not that** (the observer, 25 Dec 02:17 AEDT; 13 files). Cargo tells them apart: `0 passed; 0 failed; 0 ignored` is an empty
  file, `0 passed; 0 failed; N ignored` is switched off by design. The second only adds "2 programs hold only switched-off tests" to the line. A252 runs five of them daily.
- **NOT-RUN is on the status page**: `PAIR-NOT-RUN <row>`, a warning that names the row and the files, for 12 hours (`PAIR_RED_SHOW_S`, as an old RED line). It has no
  cure rule: nothing re-runs the file. A stopped row's NOT-RUN shows there too.
- **`GREEN, 40 of 51 files`** when the row left some of its merges' test files out.
- **The product's `if-built` scanners** (`scripts/check-tests-lane-scanners.tsv`, four today) run as `T:pw-scan-<crate>` when the row builds that crate anyway, with the
  same features, so there is no second build (measured in an API row: 20 s to run). The observer's yes, 25 Dec 2026 02:08 AEDT: in the pair rows, not on each change and
  not on node_a. A scanner red is an open red of its crate, repeated and cured by A248's rule.

**The observer's condition, 25 Dec 02:21 AEDT:** 12 hours is accepted, but a hole must not close by the clock alone. When a `PAIR-NOT-RUN` line goes up, the optimiser sends the XO
the row and its files ONCE as a finding, so each empty file has an owner before the line expires. The `RESULT` line in `results.log` is the lasting record.

**How many files are empty today** (read from the source of main at 355ff6c4, all 3,236 test files; no build): with the live reader 4 (three in sampleci-inference, one in
sample_project-crypto); with this patch 0. Another 102 need cluster-mode, which is off by order; the pair watch does not run them and names them in its launch line.

## How the count is made

- **The API's step (fold runner, `scripts/api-fold-ci-run.sh`)** starts the program once per test FILE, so there is one `test result` line a file. Read in the script on main,
  and seen in `pwdy-afbfc9e4-t`'s log. It also catches an empty file itself: `FOLD-ZERO <file>` and exit 4, given only when no test failed. Without this patch the pair watch
  calls that exit 4 a RED, and its nextest repeat could label it "red in one process". Exit 4 is now NOT-RUN, and the file's name comes from the `FOLD-ZERO` line.
- **Every other crate (`cargo test --test a --test b`)**: one program and one `test result` line a file, but the line does not name it. Only when an empty one is seen is each
  built program asked for its list (`--list`), and the ones with `0 tests` are named.
- The names go into the row's log as `PW-EMPTY <file>`, and `pairwatch.py` reads them from there. If the log cannot be read, the row is still NOT-RUN, with "name not read".
- A repeat step of an open red (A248) that meets an empty file is NOT-PROVED, never CURED, also when the red's test names are not known.

Check: `python3 test-not-run.py` (11 pass; on A248's files all 11 fail). On the new files `test_pairwatch.py` 19 of 19, the status page's `test_watchdog.py` 136 of 136, and
`test-pair-red.py` 13 of 13 (A248's, with one line changed: the gate log is no longer the FIRST log read).
**Verified on a real row**, `optnr-c8eaa704-0` on main c8eaa704, ended 24 Dec 2026 16:23:15Z: the empty file's step ended 103 and named it (`PW-EMPTY`),
`column_visibility` (all switched off) ended 0 with a `PW-OFF` line, the other three steps ended 0. The observer's final yes: 25 Dec 03:34 AEDT.

Undo: the `.bak` of each file.
