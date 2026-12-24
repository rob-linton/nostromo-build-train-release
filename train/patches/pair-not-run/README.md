# pair-not-run (A250): a pair-watch GREEN means every test program ran

For `train/bin/pairwatch.py`, built ON A248 (`train/patches/pair-red-cure/pairwatch.py` 7604df75). **Install only after A248 is live.** The watchdog needs no change.

- **The feature switch is read from the whole file.** It was read from the first 4,000 characters. On main at c2fda5f8, 11 of 636 test files with a switch are
  read differently (three in sampleci-inference, five in sample_project-api). `pwdo-65c7496f-2f` read GREEN on one of them with 0 tests run.
- **A green step in which a test program passed 0 tests ends 103**: the row reads `NOT-RUN (...)`, never GREEN. A real red keeps its own code. NOT-RUN opens no red.
- **`GREEN, 40 of 51 files`** when the row left some of its merges' test files out.
- **The product's `if-built` scanners** (`scripts/check-tests-lane-scanners.tsv`, four today) run as `T:pw-scan-<crate>` when the row builds that crate anyway, with the
  same features, so there is no second build (measured in an API row: 20 s to run). The observer's yes, 25 Dec 2026 02:08 AEDT: in the pair rows, not on each change and
  not on node_a. A scanner red is an open red of its crate, repeated and cured by A248's rule.

A file whose tests are ALL switched off (13 of them) will now read NOT-RUN in a pair row, which is true. The daily step (A252) is what runs five of them.

Check: `python3 test-not-run.py` (7 pass; on A248's file all 7 fail), `test_pairwatch.py` 19 of 19 and `pair-red-cure/test-pair-red.py` 13 of 13 on the new file.
**Not verified: a real row.** `optnr-c2fda5f8-l` was stopped by the optimiser at 02:14 AEDT for the 27 December package's row; it is to be run again. Its
`column_visibility` step must end 103.

Undo: the `.bak` of `pairwatch.py`.
