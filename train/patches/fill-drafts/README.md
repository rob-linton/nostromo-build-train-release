# fill-drafts: draft heads into free slots (STAGED for L6, 23 Dec 2026)

**Why.** The Captain, 23 Dec 2026 01:06:50Z: "whats going on, why aren't all the slots full?! 154 in the queue load at56%,
only 9 slots used?"; 01:09:40Z: "you need to be filling 100% of the slots and minitoring cpu load. Make it happen". At
01:08Z 8 of 21 slots ran with no launch waiting at the picker; the ready heads were placed or red at their heads (the
observer's corrected review, 12:2x AEDT), and about 100 open drafts got one quick row each. The observer's conditions
(12:14 AEDT), all in the code: lowest class; only while a slot is free and no READY or CRIT row waits; never the last 4 free
slots; only a draft head unmoved for 20 minutes; the hand-run clean-up (GO 2) installed first.

**What.** `auto-one.sh --fill-drafts`, a new mode in L6's launcher, run by its own timer every 2 minutes under its own lock
(`launch/.autoone-fd.lock`, never the sweep's). It places the normal `l6one<PR>` row and its cover row through `one()`, with
every guard of a ready head (the marker once per head, live-dup-check, guest gate, CONFLICTING, coverage) and
`AUTOONE_FILL_DRAFT=1`, so the rows are NOT critical. It places only when:

- `rr/FILL-DRAFTS` exists (absent = off);
- no line of `rr/slotpick-waiters.tsv` was seen in the last 180 s;
- free slots (32 minus `rr/SLOTS-RETIRED` minus the event store's running rows on worker_b) exceed `AUTOONE_FD_RESERVE` (4):
  at most free minus 4 drafts, and at most `AUTOONE_FD_MAX` (4) in a pass;
- the draft's head has been the same for `AUTOONE_FD_STILL_S` (1200 s): `launch/.autoone-fdseen-<PR>` keeps the head and the
  epoch it was first seen;
- its base is main or integration/ExampleOrg-agents.

`--fill-drafts-list` prints the choice and writes nothing.

**After a reboot (fixed 24 Dec 2026, 09:20Z)**: the drop-in below must also set `OnBootSec=120`, because its empty `OnUnitInactiveSec=` clears the
base file's. Without it the filler did not run for 8 hours after the reboot of 24 Dec (lane 6 found it).

**A pass every minute since 23 Dec 2026 about 01:45Z** (the Captain: "start them every minute, not every 2 minutes"), by the timer drop-in `train-autoone-filldrafts.timer.d/every-minute.conf` (copy here).

**At most 6 a pass since 23 Dec 2026 about 01:46Z** (the Captain: "and start 6 not 4"; `AUTOONE_FD_MAX=6` in the same drop-in).

**Reserve 2 since 23 Dec 2026 about 01:45Z** (the Captain: "keep the margin at 2"), by the drop-in `~/.config/systemd/user/train-autoone-filldrafts.service.d/reserve.conf` (`Environment=AUTOONE_FD_RESERVE=2`; copy here). Undo: remove the drop-in, daemon-reload.

**Note.** A draft's rows count toward the head's cap of two rows that ran (one build per PR head). If the draft turns ready
at the same head, its greens credit, and the sweep's re-look places only what is still missing, under the same cap.

**Files.** `auto-one.sh` is the live `rr/auto-one.sh` (91f928bdae34575b at staging) plus the mode: `fill-drafts.diff`, 42
lines changed. `test-fill-drafts.sh` covers it: 12 checks on a fake rr/, a fake gh and a fake event store. 8 planted faults
were each caught: the waiter gate, the reserve, the 20-minute still, the base filter, the once-per-head marker, list mode
writing, the switch, and the critical flag. The timer and service are `train-autoone-filldrafts.{service,timer}`.

**Install (L6, after the observer's OK and after GO 2 is in).** Rebuild the diff on the live file if it has moved. Keep a
`.bak` and write an rr/CHANGES line. Copy the file and run `bash -n`. Run `bash rr/auto-one.sh --fill-drafts-list` once with
`rr/FILL-DRAFTS` present. Install and enable the timer. Then `echo on > rr/FILL-DRAFTS`.

**Brake.** FILL-FREE's `l6-load-brake`. To stop: `rm rr/FILL-DRAFTS`. Undo: disable the timer and restore the `.bak`.
