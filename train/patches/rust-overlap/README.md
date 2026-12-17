# rust-overlap: the narrow compile check before a merge (staged for L6)

**Ruling:** the observer, 17 Dec 2026 about 00:3xZ, on the optimiser's replay of 484 main merges (14 to 17 Dec):
when a `.rs` file changed on the branch since the PR's arm base is also changed by the PR, run
`cargo check --locked --all-targets -p <the crates of the shared files>` on the merged tree; a new compile error refuses
the merge and the PR is re-armed on current main. Dart stays on `dart-overlap.sh` (13 Dec). Install first, observer reviews after.

**Why:** main stopped compiling at 23:58Z on 16 Dec when #87169 merged: its last arm (base 4ed1b2b9) was 36 merges old, and
#87167, #87180 and #87012 had changed the same files since. The signer's FINAL checks only a textual merge.

**Cost, measured on the replay:** the file-overlap rule fires on 53 of 484 merges (about 15 a day; 31 on the busiest day).
The crate rule would fire on 227 (47%). Check time: the first firings log `secs=`; the cold first run was 304 s (merged
plus tip, cache built from nothing).

**Proof, red first, on build-2604 for real:** `#87169 head 4485ad3f onto main adc565f9` (main just before it merged):
`STOP-NEW-ERRORS ... crates/sampleci-agent/tests/pr_2026_12_16_chat_turn_small_round_tests.rs: error[E0063]: missing field
'focus' in initializer of 'ChatThread'`. That is the error that broke main; the tip alone passes (`Finished ... in 3m 04s`).
Fleet-side fixture: `bash test-rust-overlap.sh` (8 checks: no overlap, fail open when the host is unreachable, crate names
from `[package]`, `secs=` logged, OFF, bad input fails open, the arm base narrows, the brake).

**Guards (the observer's):**
- Fails OPEN: anything that is not a compile error (no host, ship, lock busy 600 s, timeout 1500 s, a tooling error) is
  `CANNOT-RUN`, exit 0, and the merge goes ahead. The watchdog rule `RUST-OVERLAP-CANNOT-RUN` (train/bin/watchdog.py) says so.
- Brake: once 10 checks have run, a median over 600 s writes `rr/RUST-OVERLAP-OFF` (the watchdog shows `RUST-OVERLAP-OFF`).
  The slot-wait half of the brake is read by the optimiser's hourly pass; it writes the same file.
- Runs under rustc-sem (`RUSTC_WRAPPER=~/locks/rustc-sem.sh`), nice 10, debug off, in ONE kept worktree and target
  (`~/review_lane/rustov` on build-2604, via `rr/bh-train.sh worker_b`), serialised by flock. No slot, no slot target.

## Install (L6)

1. `cp rust-overlap.sh /var/tmp/example-lane/rr/rust-overlap.sh` (with a `.bak` if one exists; a `rr/CHANGES` line).
2. `rr/merge-pinned.sh`, right after the dart-overlap block (line ~59):
   ```bash
   rov=$(bash ${MP_RUST_OVERLAP:-/var/tmp/example-lane/rr/rust-overlap.sh} "$PR" main "$MAIN" "$HEAD" </dev/null 2>&1) && rrc=0 || rrc=$?
   echo "$rov" | tail -n 12
   [ "$rrc" = 0 ] || { echo "STOP rust-overlap rc=$rrc: $(printf '%s\n' "$rov" | tail -n 1)"; exit 15; }
   ```
   Then re-read main as the dart block does (the check takes minutes, and main may move).
3. `rr/merge-int.sh`, the same after its dart-overlap block, with `integration/ExampleOrg-agents "$EXP" "$h"`.
4. On exit 15, re-arm the PR on current main (your arm keying: drop that PR+head's arm result so auto-arm runs it again).
5. Read back: run `test-rust-overlap.sh` against the installed file, and send the observer the sha256s and the first line
   of `rr/rust-overlap.log`.

## Installed by L6 17 Dec 2026 00:33:44Z, with three deviations

- merge-pinned.sh STOPs with exit **17** (15 was already gh-merge-failed); rust-overlap.sh itself still exits 11.
- The re-arm is a marker, `rr/autoarm/rust-rearm-<PR>-<h8>`, that autoarm honours once.
- `merge-int-l9.sh` (L9's copy) is not patched.

## Verdict cache (L6's review point, 17 Dec)

A PASS or STOP for one exact (head, tip) is kept in `rr/rustov-cache/<head40>-<tip40>` and reused as `CACHED-PASS` (rc 0)
or `CACHED-STOP` (rc 11), with no host contact, so a refused PR at the queue front is not re-checked each pass until its head
or the tip moves. CANNOT-RUN is never cached. CACHED lines do not count in the brake's median. Entries over 2 days old are
dropped. Fixture: 11 checks.
