# chargewin: the charge-window trial (SLOTPICK_CHARGE_S 300 -> 150), lane 6's read plus the optimiser's brake

The observer's YES, 20 Dec 2026 10:10 AEDT, as a trial and on conditions. The XO gives the word. This change goes in only after
L6's red-fix gate-row change has taken three clean picks, so that a fault has one cause.

- Why: 22:35-23:06Z 19 Dec, with 49-57 launches waiting, worker_b had load1 under 45 and CPU under 70% in 47% of the sampler's
  readings. The picker held on load5 plus 3 points for each start in the last 300 s, e.g. 34.62 + 8 x 3 = 58.62 over 56. load5
  already carries most of a start's load after two to five minutes, so a flat 300 s charge counts that start about twice
  (a model: about 1.1 points per pick, about 9 with 8 picks).
- Lane 6's part (rr/slotpick.sh is lane 6's file): 7 lines after the PCHS sanity line. rr/PICK-CHARGE-WINDOW, a line
  "window <s>" from 60 up to under the default, shortens the window; ABSENT = 300 exactly as today. The live sha at staging is in
  LIVE-SHA; the copy is slotpick.sh.live; the patch is slotpick.diff. `bash fixture.sh slotpick.sh.live` gives 4 of 5 (the
  150 case reads 300); `bash fixture.sh slotpick.sh` gives 5 of 5; bash -n passes.
- The setting is the optimiser's: rr/PICK-CHARGE-WINDOW containing "window 150", written on the XO's word, with a CHANGES line.
- The brake is the optimiser's: train/sched/charges/chargewin-brake.py as the unit train-chargewin-brake.service
  (Restart=always, outlives any session). With the file in, it reads the load sampler and renames the file to
  .reverted-<UTC>, with a CHANGES line, when worker_b's load1 is over 72 on two samples in a row, over 96 once, or unread for
  180 s. Test: train/sched/charges/test-chargewin-brake.sh, 8 of 8.
- Also reverted by hand (optimiser or XO): any row that ends red with a timeout under load during the trial.
- Readings owed at 30 and 60 minutes: starts per 30 min against 27; launches waiting over 10 min against 43. The load hold of 56
  does not move.
- Undo: remove rr/PICK-CHARGE-WINDOW. The lane 6 lines then do nothing.
