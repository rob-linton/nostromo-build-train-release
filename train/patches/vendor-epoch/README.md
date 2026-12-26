# A302: vendored crates are not built again in every row

**State, 26 Dec 2026: staged. Not installed; the one-slot trial waits for the observer's yes.**

In plain English: we keep eight outside code packages inside our own tree. Each test run makes a fresh copy of the tree, so their files look new, and the
build tool compiles them and everything that stands on them again. This step tells the build tool the truth: this code has not changed since this
build folder last compiled it.

- **What is repeated today.** `backend/vendor` holds arrow-ipc, parquet, datafusion-execution, datafusion-physical-plan, webauthn-rs-core,
  webauthn-attestation-ca, utoipa-swagger-ui and sqlx-sqlite. By `Cargo.lock`, 33 outside crates stand on them (arrow, arrow-flight, datafusion and 26 of its
  parts, sqlx, webauthn-rs). Counted on 26 Dec at 15:31 AEDT in six slots: 29 to 87 of these units were compiled again in the row that was running. In
  two rows with full times the set took 12% (`l9bx-16921235-4r`) and 29% (`pwfa-11958c87-2`) of all compile time, and the server crate waited for it.
- **The step** (`vendor_epoch.py`, put in by `detached-rr.py`, after the checkout and its guard, with the slot's lock held): the vendored files get the
  time at which this slot's build folder first held exactly this git tree. The slot's marker is `remote-target-l6/.l6-vendor-epoch`.
- **Why it cannot serve an old build.** The time only moves forward. A new time, so a full rebuild of the set as today, comes with: another tree id of
  `backend/vendor`; no marker; or a row that ran in this slot without the step (its log lacks the line). Code changed in the last 48 hours is handled
  as today. If the step fails, the files keep their fresh time and the marker goes.
- **What it leaves alone.** Our own crates, the lockfile, `Cargo.toml` and the commands of the steps. It does not change what is tested.
- **Checked first.** Vendored code last changed on main on 9 Dec. None of the 400 newest row scripts switches code inside a row. The guard on embedded
  checkout paths (`roots_in` in `build_train.py`) is in none of the 300 newest.
- **Known difference.** The debug information of the vendored crates names the checkout that built them, which may be gone. Tests do not read it.
- **Tests.** `test_vendor_epoch.py`: 17 cases with the real cargo on a tiny workspace; five of six planted faults are caught. The sixth (switched off, but the
  marker stays) changes nothing, because the log check covers it. `test_launcher_part.py <patched launcher> <a real row .sh>`: 8 cases.
- **Trial.** `launch-trial.sh same|changed <commit> [--go]`: two ordinary rows, no train file changed. `same`: the same server tests three times at one
  commit, step on, on, off; the tests are counted and their names and results compared. `changed`: green, green, a broken vendored crate RED, green, green.
- **Switch.** `~/review_lane/VENDOR-EPOCH-SLOTS` on the build machine: slot names, or `all`. No file = off.
- **Undo.** Remove that file. Then the launcher's `.bak`, if wanted.
- **Still to do before `strip_own = 1` (A296):** the janitor's strip must keep the vendored crates' units, or it takes this saving away.
