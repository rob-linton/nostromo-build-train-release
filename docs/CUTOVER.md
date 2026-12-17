# Service cut-over (plan WP4; formerly "D-4")

Moving each train loop from a hand-started process to its installed, supervised unit. One loop at a time, at least
30 minutes apart, each between rounds, each with a read-back at once and after 3 minutes, and a rollback line written
before the stop. The watchdog (WP3) is running before the second cut-over.

Tools: `train/services/install.sh` (`--check`, `--guard <loop>`, `--enable <loop>`, `--rollback <loop>`), taken over
from the product repo at revision-a17cd5143; `train/bin/cutover.sh` (the generic steps); lane 6's guest-intake notes in
`docs/handover/`.

| # | Loop | Owner of the script | Runs today as | Guard needed first | Proposed (UTC, 6 Dec) |
|---|---|---|---|---|---|
| 1 | guest-intake | lane 6 | transient unit `l6-guest-intake` (pid 117993) | no (wrapper carries it) | **DONE 01:50-01:58Z**: unit `train-guest-intake`, read-back OK twice, loop down about 90 s |
| 2 | rampg-avoid-sync | lane 6 | transient unit `l6-rampg-avoid-sync` | yes: `install.sh --guard` adds one line to `rr/rampg-avoid-sync.sh` | **DONE 17 Dec 10:48-10:53Z**: unit `train-rampg-avoid-sync` |
| 3 | autocover | lane 6 | transient unit `l6-autocover` | yes: one line in `rr/autocover-loop.sh` | **DONE 17 Dec 10:55-11:10Z**: unit `train-autocover` |
| 3a | headcache | lane 6 | transient unit `l6-headcache` | no (two copies are harmless: atomic writes) | **DONE 17 Dec 11:10-11:16Z**: unit `train-headcache` |
| 4 | slot-mover | lane 6 | transient unit `l6-slot-mover` | yes: two lines in `rr/slot-mover.py` | 03:00 |
| 5 | union-prune | lane 9 | shell in the harness scope (pid 4068976) | no (takes its own flock) | 03:35 |
| 6 | build-agent | lane 9 | `ssh-agent` in the harness scope (pid 3971071) | no | 04:10 |
| 7 | merge-main | lane 6 | transient unit `l6-automerge-loop2` | yes: one line in `rr/automerge-loop2.sh` | 04:45 |
| 8 | signer, then merge-int | lane 9 | shells in the harness scope | lane 9's staged edit: the timer starts the runner by unit | after lane 9's signer layers are in; lane 9 names the round |

Each cut-over:

0. Re-check: `claims.json` is `[]`; `install.sh --check` prints CHECK OK; the old copy's pid is as listed.
1. Write the rollback line to `~/train-v3/cutover/<loop>.rollback` and read it back.
2. If a guard is needed: `install.sh --guard <loop>` (backup `.bak-guard`; the running copy is not affected, the
   guard line is read at the next start).
3. Wait until the old copy is between rounds (its only children are `sleep`), then stop it: by unit name for a
   transient unit, by its exact pid for a shell in the harness scope. Never the scope itself.
4. Confirm no copy runs outside the unit (`install.sh --check`).
5. `install.sh --enable <loop>`.
6. Read back at once and after 3 minutes: unit enabled and active, 0 restarts, the one-copy lock held by a live pid,
   no copy outside the unit, the loop's own proof of a round (below) newer than the start.
7. Show a second copy is refused: the lock cannot be taken (`flock -n` on the loop's lock file fails).
8. One line in `rr/CHANGES.md` (start and done), a note to the XO and the observer.

Proof of a round, per loop: guest-intake `rr/guest-state/open.json`; rampg-avoid-sync `rr/SLOTPICK-AVOID-DB.d/`
or its unit log; autocover `rr/autocover.stamp` (its log is written only when there is work); slot-mover the unit journal; union-prune `union/prune-loop.log` or the
`.prune-loop.last` marker; merge-main `rr/main-tip-guard.log` (a GUARD line each round); signer
`autosign-timer.log` (a round line).

Rollback triggers within 30 minutes: a failed read-back after 3 minutes; restarts above 0; no proof of a round within
three periods; a second copy anywhere; an error line the old loop never printed. Rollback: `install.sh --rollback
<loop>`, confirm no copy, start it the old way (the exact command is in the rollback file).

Deliberate stops (exit 2, 6, 7) do not restart, by design. The watchdog raises LOOP-STOPPED-ON-PURPOSE for them.

## Log

- 6 Dec 01:58Z, guest-intake: done. Stopped 01:51:23Z between rounds, enabled 01:52:50Z, read-backs OK at 01:53Z and
  01:58Z, second copy refused. The 90 s the loop was down is mostly `install.sh --check` (a /proc scan per loop); the
  watchdog paged LOOP-DOWN and cleared it. The remaining cut-overs follow the XO's chain of lane changes (smodc,
  head re-check, launch-kind fix, charge step 1, launch-missing hold, charge step 2, old-main), then 35 minutes apart.
- 6 Dec, found 09:57Z: every loop unit carries `Wants=train-build-agent.service`, so enabling guest-intake at 01:52:50Z also
  asked systemd to start the ssh-agent unit. Its start check refused, as designed, because the hand-started agent
  (pid 3971071, in the harness scope) already answers on the socket; systemd retried 10 times in 5 minutes and left the
  unit `failed`. The live agent was not touched (the check refuses before the socket is opened; `ssh-add -l` still
  lists its key). Cleared with `systemctl --user reset-failed train-build-agent`. The same will happen at each later
  cut-over until the agent itself is cut over (step 6); it is harmless, and `install.sh --check` shows it as
  "disabled failed restarts 10". Cut the agent over before the remaining loops, or expect the line.
