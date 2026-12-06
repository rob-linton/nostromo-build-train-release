# D-4 cut-over 1: guest-intake (L6), ready for 01:00Z on 6 Dec

Plain English: today the guest-intake loop runs as a hand-started transient unit, `l6-guest-intake`. After this
cut-over it runs as the installed service `train-guest-intake`, which keeps exactly one copy (the one-copy lock) and
restarts on failure. It is the same loop: one `guest-intake.py` pass with a 900 s cap, then a 120 s sleep.

## Facts read at 00:0xZ (re-read each one in step 0)

- The old unit is `l6-guest-intake`: MainPID 117993, started 4 Dec 00:38Z, RuntimeMaxSec infinity, KillMode
  control-group. Its cgroup holds only the bash loop and its `sleep 120`, with no other processes.
- Its exact ExecStart is `/usr/bin/bash -c 'while :; do timeout 900 python3 /var/tmp/example-lane/rr/guest-intake.py >> /var/tmp/example-lane/rr/guest-state/intake.out 2>&1; sleep 120; done'`.
- The installed files are identical to origin/main revision-a17cd5143 (`scripts/buildtrain/services` is the same tree as the
  revision-43602a761 copy). This covers `rr/one-copy.sh`, `rr/guest-intake-loop.sh` and
  `~/.config/systemd/user/train-guest-intake.service`. The unit is disabled and inactive.
- `/var/tmp/build-train/claims.json` is `[]`, so install.sh will not refuse.
- The unit runs with a clean environment (env -i). Its SSH_AUTH_SOCK is `nostromo-build.agent`, while the old loop
  has `gcr/ssh`, and the two agents hold different keys. This is harmless, because every ssh helper the pass calls
  (bh.sh, ec2-cancel-queued.sh) sets SSH_AUTH_SOCK to nostromo-build.agent itself. Under the unit's exact env,
  `gh api` returned rc 0 and `systemctl --user` returned rc 0.
- Proof that a pass ran: `guest-state/open.json` is written on every pass (about every 130 s). `intake.log` is NOT
  a good signal: its lift line stopped at 00:00:43Z, when change-revision-1442ae1a7 left the queue.

## Steps

0. Re-check: claims `[]`; `install.sh --check` gives CHECK OK; old unit active with MainPID 117993; services tree on
   origin/main unchanged (else re-extract and diff). Write T0=`date +%s` to /tmp/lane_six/d4/T0.
1. Rollback line first. Write it to /tmp/lane_six/d4/ROLLBACK and read it back:
   `systemctl --user disable --now train-guest-intake` (equivalently `install.sh --rollback guest-intake`), confirm
   0 copies with readback.sh's copies line, then
   `systemd-run --user --unit l6-guest-intake -p RuntimeMaxSec=infinity /usr/bin/bash -c '<the exact ExecStart above>'`.
   Note: install.sh's built-in rollback text names `stage-c/install-ca.sh 6-intake`, which is NOT how this loop ran.
   Use the exact ExecStart (a docs item for the runbook, not changed today).
2. CHANGES.md line: `<UTC> L6 D-4 guest-intake CUT-OVER START (XO order): stop l6-guest-intake (pid 117993) between rounds, install.sh --enable guest-intake; rollback /tmp/lane_six/d4/ROLLBACK`.
3. Stop the old copy BETWEEN rounds, by unit name only. Loop up to 40 x 3 s: when `pstree -a -p 117993` shows only
   `sleep` (no python3 or timeout child), run `systemctl --user stop l6-guest-intake`. This kills no computed pid and
   uses no pattern.
4. Confirm 0 copies: `systemctl --user is-active l6-guest-intake` is inactive, and
   `install.sh --check | grep '^guest-intake '` shows `outside the unit: none`.
5. `bash /var/tmp/lane_six/progD-revision-a17cd5143/scripts/buildtrain/services/install.sh --enable guest-intake`. Expect
   `train-guest-intake: active pid N`. It refuses (rc 4) if any copy is still outside the unit.
6. Read-back, at once and again after 3 min: `bash /tmp/lane_six/d4/readback.sh $(cat /tmp/lane_six/d4/T0)`. Pass needs:
   - the unit enabled and active, with 0 restarts;
   - the old unit not active;
   - every guest-intake process inside train-guest-intake's cgroup (exactly one loop);
   - the one-copy lock held by a live pid;
   - open.json written after T0.
   It also prints the unit log tail and the --check line.
7. Proof that a second copy is refused: `bash /var/tmp/example-lane/rr/guest-intake-loop.sh` by hand must print
   LOOP-ALREADY-RUNNING and exit 75 at once (it takes the same lock first).
8. CHANGES.md line: `CUT-OVER DONE` with the readback result, and a report to the XO. Enable-at-boot is already in
   `enable` (WantedBy=default.target). The next loop (rampg-avoid-sync) waits at least 30 min, in its own slot, and
   needs its guard first (`install.sh --guard rampg-avoid-sync`).

## Rollback triggers (any one, within 30 min)

- READBACK FAIL after the 3-minute re-run.
- NRestarts above 0.
- open.json not written for more than 5 min.
- A second copy anywhere.
- An error the old loop never printed in loop-logs/train-guest-intake.out or guest-state/intake.out.

Rollback = step 1's line, then readback.sh's copies line shows exactly 1 outside copy (the transient) and no unit.

## Dry run of readback.sh on today's state (00:09Z): READBACK FAIL, as expected before the cut-over

Unit disabled/inactive; old unit active; 1 copy outside the unit (117993); no lock holder. open.json PASS
(written 00:09:31Z).
