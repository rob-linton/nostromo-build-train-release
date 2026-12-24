# named-cover.py: the `--lib` step turns on the features of the code it tests (24 Dec 2026)

**State: STAGED.** The observer's YES 12:35 AEDT 24 Dec, on the fixture both ways; lane 6 installs it, through the XO. Undo: the `.bak` beside the live file.

**Defect** (#88803). A change that edits only `src/` files, with no test program picked, gets `cargo test -p <crate> --lib` with no
feature. When the edited file sits behind one (`#[cfg(feature = "mcp-server")] pub mod audit_tool;`), its unit tests compile to
nothing, and the signer refuses the head for a row nobody places. 26 crate-edits in the 7 days to 24 Dec.

**Change.** `src_feats()` reads the features on the `mod` lines from the crate root to the file, plus the file's own
`#![cfg(...)]`, and adds them as `--features`. `not(...)` gates, undeclared features and mod lines it cannot find add nothing.
`sample_project-api` is left as it was. No new row: the step is one the head already runs.

**Files.** Built on live sha256 9fc874e9764e81d1; patched 5f6d063cd03eb78a. `test-lib-feature-gate.py <file>`: the live file fails 3
of 10 cases, the patched file passes 10. `replay.sh <list>` compares
old and new on past merges (its header says how to make the two files it runs).

**Replay, 24 Dec 2026.** 590 merges to main in 7 days edit crate `src/`. 401 of them edit a crate other than `sample_project-api`: all 401
ran, 372 the same, 29 differ, and each difference is a `T:<crate>-lib` step gaining `--features`: sampleci-mcp[mcp-server] 11,
sampleci-agent[runner] 8, sampleci-agent[pg] 1, sampleci-inference[inference-engine] 3, sample_project-docextract[classify-adapter] 3,
sampleci-connect[service] 2, sample_project-storage[azure] 1. The other 189 edit only `sample_project-api`'s `src/`, which the patch leaves
alone; 135 of them were run in full as well, none differed.

**Watch:** `sample_project-docextract[classify-adapter]` is in no daily job, so its first row may show an old red that is not the change's.

**Cost, an estimate:** 0.42 row-hours a day (29 in 7 days, 1.78 heads, 3.4 min), 0.06% of 672 slot-hours. Measure after a day; over
2% it comes off and goes to the Captain (the observer).
