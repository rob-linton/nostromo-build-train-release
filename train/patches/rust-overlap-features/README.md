# rust-overlap.sh: compile the code behind a feature too (24 Dec 2026)

**State: INSTALLED** 06:11:57Z 24 Dec 2026 (lane 6; the observer's YES 17:09 AEDT). Undo: `rust-overlap.sh.bak-l6-features-20261224T061155Z` beside the live file. The check itself is OFF (`rr/RUST-OVERLAP-OFF`), so this is for the next time it is on.

**Defect.** The per-merge check runs `cargo check --all-targets -p <crates>` with no crate feature. A file behind `#![cfg(feature = "x")]` compiles
to nothing, so a break in it reads PASS. #89285 merged on #88653 at 04:59:58Z 24 Dec: the check ran on sampleci-agent, said PASS in 303 s, and
main's sampleci-agent tests stopped compiling (E0063 in `pr_2026_12_24_work_files_not_read_tests.rs`, behind `runner`).

**Change.** `rov_feats` gives each checked crate the features its own files name in a file-level `#![cfg(...)]`, read on the merged tree and declared
on both the tip and the merged tree. Left out: `not(...)` lines, cluster-mode, embedded-frontend, crates outside `backend/`. Trouble reading = none,
as before. Off: `RUST_OVERLAP_FEATURES=0`. The stand-in row reads its list elsewhere (the lane's `--print-features --workspace`); that list does
not name sampleci-agent's features at all, it gets them only because the whole workspace is built together. So the two lists are different by design.

**Limit** (the observer, 24 Dec). Only a FILE-level `#![cfg(feature = ...)]` line switches a feature on. Code behind an item-level
`#[cfg(feature = ...)]` whose feature no file-level line names still compiles to nothing. On main at 06:11Z 24 Dec the backend crates declare 83
features: 36 are switched on by default or by this list, 7 are left out on purpose (cluster-mode, embedded-frontend), and 40 stay off. Of those
40, 32 gate some code in their own crate; the most lines are in sample_project-vector[test-hooks] 31, sample_project-storage[block_compression_zstd]
21, sampleci-nas[dev-ntlm] 20, sampleci-gss[test-support] 17. A break there is for main's own compile check and the daily run.

**Replays.**

| Merge | Old check | Fixed check |
|---|---|---|
| #89285 on #88653 (main's 04:59Z break) | PASS (wrong) | STOP, E0063, the broken test named |
| #89167 on #89182 (main's 02:49Z break) | STOP, E0277 | STOP, E0277 |
| #88867, an ordinary merge | PASS | PASS |

#89285 ran on the build machine through the script itself; the other two on node_d buildnode_a with the script's cargo command.

**Cost**, each form going from one commit to a later one by itself, buildnode_a, warm: sample_project-api 2 min 45 s old and 2 min 45 s fixed; sampleci-agent 2.3 s old
and 6.8 s fixed. The first run after the install builds the new feature set once (148 s for sampleci-agent on the loaded build machine).

**Files.** Built on live sha256 213641a4f9ae087f; patched 2c65df62a81723e9. `fixture.sh <file>`: patched 8 of 8, the live file fails.
