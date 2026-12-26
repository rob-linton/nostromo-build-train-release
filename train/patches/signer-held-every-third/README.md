# signer-held-every-third: the signer grades changes without a hold label first, those on hold every third round

**Fault.** Rounds took 5 to 9 minutes from 08:12 to 12:45 AEDT on 26 Dec 2026 and 16 to 19 minutes since, as the list grew from about 70 changes to 125. In
round 686, 532 of its 832 grading seconds went to 83 changes that carried the hold label when it was read at 13:39. They cannot merge, whatever the verdict.
The time from a change's last test to its signature rose from a median of 5 to 9 minutes (`pr_flow.py 2`, 11:18 to 13:18 against 09:18 to 11:18).

**Cure.** One line in `autosign-timer.sh`: the label is read with the list, free changes come first, held ones are in the list only when the round's number divides by three.
What makes a signature is not touched: same program, same grading, same bar. A change whose label goes is in the very next round.

**What changes for others.** The verdict of a held change can be two rounds old. `signed_on_hold.py` reads the last four rounds instead of two.

**Install (lane 9).** Copy over `/var/tmp/lane-nine/autosign-timer.sh` (live a4193fe38664) with a backup, restart the signer between two rounds. **Undo:** the backup.
**Read after:** the gaps between rounds over two hours, expected under 9 minutes, and stage 5 of `pr_flow.py 2`.

## Second edition, 26 Dec 2026 13:50 AEDT: lane 9's finding cured

The first edition was not installed. Lane 9 read that a round writes `feature-gate-missing.json` from its own changes only, so a held change left out of a round would lose the
entry from which its missing rows are placed, and not get it back while it is skipped as unchanged. **Both parts go in together, or neither.**

`fgm-keep.diff`, on the signer 7d648d51 (result e9b4e6270a21f405): the entry of a change that was not in the round is kept for a day from the last round it was in. Every reader
compares the entry's head with the change's own, so an entry of a moved or closed change is not used. No verdict and no reason changes. `test_fgm_next.py <signer>`: 6 tests, lane
9's case first; all 6 fail on 7d648d51.

**Costs to read after the install (lane 9):** `auto-one` grades a held change afresh (35 to 55 s) when the newest round does not hold it; `wholecrate-ready.json` lists judged heads only,
so a held one costs GitHub requests. If the two cost more than the round saves, undo both parts.
