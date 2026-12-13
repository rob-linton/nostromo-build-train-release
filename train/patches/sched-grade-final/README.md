# sched-grade-final: a RED scheduled grade is final only when nothing is still running

For lane 6 (rr/lintcut/sched-grade-tick.sh is lane 6's file), through the XO. Optimiser, 13 Dec 2026.

- Live file at staging: sha256 in LIVE-SHA (copy: sched-grade-tick.sh.live). Patched: sched-grade-tick.sh; diff: sched-grade-tick.diff.
- The bug: the tick marks a commit graded on rc 1 even while gates are PENDING and step rows read "row still running", so the
  13 Dec 12:10Z grades of main 6f4383d9 and int bcebbdab froze with 185 gate verdicts PENDING (00:10Z int 6b559a86 the same).
- The fix: rc 1 with a PENDING / still running / not ended line grades again next tick, until SCHED_FINAL_AFTER_S (6 h)
  after the fire. OWNER lines are deduplicated in state/owners.log, so a re-grade adds none.
- Test: `bash fixture.sh sched-grade-tick.sh.live` fails 3 of 8; `bash fixture.sh sched-grade-tick.sh` passes 8 of 8.
- Install: check the live sha still equals LIVE-SHA, .bak, copy, bash -n, run fixture.sh on the installed file, rr/CHANGES line;
  then move state/graded-main.sha and state/graded-int.sha aside (.bak) so the 12:00Z fires are graded again before 18:00Z.
- Undo: restore the .bak.
