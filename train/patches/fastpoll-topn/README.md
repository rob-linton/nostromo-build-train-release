# fastpoll-topn: HOLD-FASTPOLL for the top N of the start order (STAGED, not live)

Owner of the file: lane 6 (`rr/slotpick.sh`). Specified by the optimiser on 14 Dec 2026. The XO ruled at about 16:4xZ:
no change tonight. Re-specify with guards and a fixture, staged, for the observer's read after #86447 lands.

## Finding (14 Dec 2026, about 16:00-16:30Z, `rr/slotpick-answers.log`)

There were 62 picks in 30 minutes, with worker_b at 13 of 32 slots empty and load5 about 40. The 1,729 s between picks split as:

- 55% (953 s): no eligible row had asked yet;
- 35%: the 10 s start gap below load5 48;
- 9%: held past the gap by the flat charge.

The median spacing was about 28 s, or 2.1 picks a minute. A waiter that is not the head is answered HOLD, so `rr/slotdefault.sh:40` sleeps
`SLOTPICK_HOLD_SLEEP_S` (60 s). Only the head gets HOLD-FASTPOLL (5 s). After a pick, the new head is usually partway
through a 60 s sleep.

## History: this is A79 fastpoll3 again

On 10 Dec it was installed as 161db20a (`rr/CHANGES` :1123, :1218, :1225, :1310):

- Install 1 at 20:47Z tripped G1 at 21:37:50Z: the class-1 wait median was 266 against a limit of 264, and the p90 2,106 against 837. Both were compared with the hour before the install, not with a like-for-like hour.
- Install 2 at 21:40Z tripped G2 at 22:28:58Z: worker_b load was 104.07, then 100.67, against a limit of 96. On 14 Dec, worker_b reached load1 100.8 at 15:58Z with no fastpoll at all, so a load1 spike test trips on ordinary peaks.

## Change (to be rebuilt on the live slotpick.sh at install time)

- **Not at :459.** That line (WAIT-UNLOCKED) only serves callers at rank >= `SLOTPICK_HERD_RANK` (11).
- **At the PACE hold (:786-787)** and **at the ordered WAIT (:789)**: when the caller's `ORANK` (set by ord_upsert at :388) is <=
  `SLOTPICK_FASTPOLL_TOPN` (default 3), and the caller set `SLOTPICK_FASTPOLL_OK=1`, echo `HOLD-FASTPOLL` in place of
  `HOLD`.
- **What stays the same:** the head-only start rule (ord_may_pick), the start gap, the charge, the load hold and TL-CAP.
- **Off switch:** `SLOTPICK_FASTPOLL_TOPN=1` gives today's behaviour, byte for byte.

## Fixture (must fail on today's file)

Port `/tmp/lane_six/test-slotpick-fastpoll.sh` F1-F8 and add the following. Five ordered waiters sit under a PACE hold. Ranks 2 and 3 get
HOLD-FASTPOLL and rank 4 gets HOLD. Rank 2 never gets a slot while rank 1 is the head. With TOPN=1 the output matches today's file.

### The l6nxp/l6nxq case (14 Dec 2026, 18:57-19:13Z): NOT a fixture for this change (read from the ledger)

The observer asked why two of the sync's rows waited about 15 min with 16 slots free. The ledger (`rr/slotpick-answers.log`,
`rr/slotpick-recent.txt`) says:

- Both were ordinary class-5 rows, not burst rows; no burst was live. They were 7th and 8th in the order when placed.
- 18 rows started before them in that window. All of them were older class-5 rows at the head in turn, or class-lower CRIT
  rows (`l6one16731`, `l6one16684`). Every head in the window had waited about as long: 817 s, 941 s, 955 s and 1,116 s.
- Nothing started out of order. The pair waited their first-in, first-out turn: 36 WAIT-UNLOCKED answers, then 23 HOLD,
  then a start within about 30 s of reaching the head.
- What set the queue's pace in that window was the start gap (20 s at load5 48-80) and the charge: one HOLD read
  `load5 79.49 + 4 pick(s) x 3 = 91.49 over hold 90`. The status page's load5 58 was a moment outside that peak.

This change shortens the time from a gap opening to the next row asking. It does not help a window where the charge binds.

## Guards (auto-undo; any one trips it)

- **G1, waits:** the class-1 whole-wait median and p90 over 60 min, compared with the **same 60 min the day before**. Trips at more than 1.2x on both.
- **G2, load:** worker_b **load5 over 90** (the load hold itself) on 3 consecutive load-sampler readings, about 10 min. Do not trip on load1
  spikes.
- **G3, starts floor:** with 5 or more free slots, picks per 5 min below 10 (2.0 a minute), on two consecutive 5-minute windows.

## Expected (an estimate, not a replay)

The pick spacing falls from about 28 s to 13-15 s, until the charge binds. At load5 40, the charge allows about 16 picks per 300 s, or about
3.2 a minute. That is about 1.5 times the starts while slots are free. The cost is 2 extra 5-second pollers, about 0.4 more picker calls a second.
Before installing, replay it on the 16:00-16:30Z record of 14 Dec: rank-2/3 asks every 5 s against the actual pick times.
