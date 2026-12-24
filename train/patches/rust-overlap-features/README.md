# rust-overlap.sh: compile the code behind a feature too (24 Dec 2026)

**State: STAGED**, for the observer's read, then lane 6. The check itself is OFF (`rr/RUST-OVERLAP-OFF`), so this is for the next time it is on.

**Defect.** The per-merge check runs `cargo check --all-targets -p <crates>` with no crate feature. A file behind `#![cfg(feature = "x")]` compiles
to nothing, so a break in it reads PASS. #89285 merged on #88653 at 04:59:58Z 24 Dec: the check ran on sampleci-agent, said PASS in 303 s, and
main's sampleci-agent tests stopped compiling (E0063 in `pr_2026_12_24_work_files_not_read_tests.rs`, behind `runner`).

**Change.** `rov_feats` gives each checked crate the features its own files name in a file-level `#![cfg(...)]`, read on the merged tree and declared
on both the tip and the merged tree. Left out: `not(...)` lines, cluster-mode, embedded-frontend, crates outside `backend/`. Trouble reading = none,
as before. Off: `RUST_OVERLAP_FEATURES=0`. The stand-in row reads its list elsewhere (the lane's `--print-features --workspace`); that list does
not name sampleci-agent's features at all, it gets them only because the whole workspace is built together. So the two lists are different by design.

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
