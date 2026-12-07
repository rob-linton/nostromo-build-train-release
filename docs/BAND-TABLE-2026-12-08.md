# The placement rule in observe: the band table, the peaks, and what the queue is made of

Written 20:36Z on 7 Dec 2026 (8 Dec, 07:36 AEDT) for the observer, who asked for it by 09:00 AEDT with what there is
and again with a full day. The rule (rr/SCHED-V3-PLACE) has been in observe, changing nothing, since 09:31:00Z on
7 Dec. Everything here is read-only: the engine's decision log, the event store, the load sampler, the row logs on the
hosts and GitHub. Scripts: `train/bin/measure/place_bands.py`, `skip_census.py`, `union_steps.py`, `charge_whatif.py`.

## 1. The table (09:31:00Z to 20:34:38Z, 11.1 hours; 73,109 decisions carrying the rule; 1,013 picker starts)

A call's band is the LOWEST projected load among the hosts it could use. [private quotation omitted] is per call and one step: a
launcher that asks thirty times counts thirty times, and a start the rule would have made is not carried forward. It
is an upper bound on willingness, not a forecast. Reds are by step result; a stopped row is not a red.

| band | calls | picker started | rule would start at 80 | at 85 | at 90 | picker-started rows ended | of them red |
|---|---|---|---|---|---|---|---|
| 0-40 | 813 | 20 | 783 | 783 | 783 | 18 | 2 |
| 40-50 | 2,415 | 61 | 2,320 | 2,333 | 2,347 | 58 | 7 |
| 50-60 | 9,196 | 207 | 8,402 | 8,525 | 8,567 | 195 | 11 |
| 60-70 | 22,177 | 356 | 19,425 | 19,809 | 20,057 | 334 | 21 |
| 70-80 | 22,403 | 257 | 96 | 10,616 | 18,875 | 238 | 19 |
| 80-90 | 12,172 | 98 | 0 | 2 | 38 | 93 | 8 |
| 90+ | 3,933 | 14 | 0 | 0 | 0 | 14 | 2 |

- 369 of the picker's 1,013 starts (36%) were made when the lightest usable host was already projected at 70 or more.
  At its built target of 80 the rule would have started on 96 such calls.
- The three targets differ only in the 70-80 band (96, 10,616 and 18,875 calls).
- Reds are 7 to 14% of ended rows in every band and do not rise with the band. Section 3 says what they were.

## 2. Every time a host went over its 96 cores (the engine's own readings, about three a second)

| when (UTC) | host | minutes | highest 1-minute load | highest CPU pressure (60 s) | what was happening |
|---|---|---|---|---|---|
| 10:13 to 10:15 | worker_a | 3 | 102.6 | 8.3% | compile work; the yield had just been retired |
| 11:01 to 11:04 | worker_a | 4 | 130.5 | 12.6% | heavy rows reached their link and test phases together; 4 starts in 12 minutes |
| 11:57 | worker_b | 1 | 96.1 | 1.9% | |
| 12:03 | worker_a | 1 | 118.5 | 6.9% | a whole-crate cover busiest |
| 12:04 to 12:05 | worker_b | 2 | 102.7 | 5.8% | |
| 12:35 | worker_b | 1 | 96.9 | 3.6% | |
| 12:39 to 12:40 | worker_b | 2 | 98.8 | 6.6% | |
| 12:51 to 12:52 | worker_a | 2 | 99.7 | 4.2% | |
| 13:55 | worker_b | 1 | 101.9 | 6.0% | |
| 15:42 to 15:43, 15:51 | worker_a | 3 | 97.5 | 4.8% | release 38 full run 1 on this host |
| 17:41 to 17:42 | worker_b | 2 | 102.3 | 5.9% | the charge file was in; a cover of a compile gate charged 4 used 10 cores |
| 19:31 | worker_b | 1 | 103.2 | 6.8% | |
| 19:56 to 19:58 | worker_b | 3 | **151.5** | **18.2%** | release 38 run 2's cut-ready rows: eight started seven seconds apart at 19:51:10Z to 19:52:00Z, ALL EIGHT on pinned slots with no picker call (corrected 21:43Z 7 Dec: an earlier "five" was a slot match, not a read of the calls), beside five picker starts on this host; the peak came five minutes after them, see the note below |
| 20:28 to 20:29 | worker_a | 2 | 100.8 | 6.1% | release 38 full run 2 on this host |

28 host-minutes of 1,324 (2.1%). The 30-second sampler saw fewer and lower peaks than these (its highest was 129.4).

- The largest peak of the night, 1.58 times the cores with pressure at 18%, was not made by the pacing at all: the
  cut-ready rows are placed by pin, outside the picker, a few seconds apart. All eight of them ended green.
  Corrected and narrowed 21:43Z on 7 Dec, from the engine's log, lane 6's launcher output and the row CPU totals. No
  cut-ready row called the picker at all (0 calls 19:30Z to 20:05Z; the launcher printed eight pinned launches from
  its free list m n o u w 0 1 2). But "the eight pins made the peak" is a HYPOTHESIS and at most part of it: at
  19:57:10Z eleven rows were running on the host; three of the eight had already ended (crcon, crks, crimg); only two
  are heavy (crlkh 8.8 cores on average over its run, crfe-full 4.3; the other three still running 0.9 to 1.6). The
  30-second sampler names the busy programs through the peak in the slots of crlkh and crfe-full, a union check
  (slot 2b, 3.7 cores on average), a one-gate cover (slot l, 4.5), the release row r2gA (slot m) and lane 9's
  offload work (up to 19 processes at 19:57:50Z). Six sources meeting in their compile minutes, two of them cut rows.
- The second largest (11:02Z) came with only four starts in twelve minutes: rows already running met in their heavy
  phases. No pacing on starts would have seen it coming from the 5-minute load.

## 3. The reds, read for timing: none

Every row started since 09:31Z that had ended red by 20:35Z, 68 of 965, was read on its host for timeout, deadline or
kill text and for what failed (`~/train-v3/evidence-host-read/red-rows-read-for-timing-20261207T2035Z.json`).

| what the red was | rows |
|---|---|
| an ordinary failure: lint, a document or contract check, a test assertion, a harness fault | 45 |
| the integration branch's known red (agent-grant and chat-turns programs; branches without change-revision-9d17a4518's fix) | 16 |
| a deliberate red reproduction | 2 |
| timing text in the log, read by hand: three name the crate hyper-timeout, one a gate called check-timeout-probe-safety, one prints test names containing "timeout" | 5 |
| a timeout, a deadline or a killed process | 0 |

Rows that ran THROUGH an over-cores stretch, read one by one: the twelve on worker_a at 11:02Z (ten green, two red
on assertions that fail at any load); the twelve on worker_b at 17:41Z (nine green including the release row
l2tl16006f, three red, all the integration red); release 38 full run 1 (green, 23,332 tests); the release row
l2tl16006f through 102 on 96 cores (green, 22,815 tests). On this evidence the peaks cost no test result. That is
eleven hours and one release; it does not bound a longer or higher peak.

## 4. Named case: the rule would not have prevented the 11:02Z burst

From the rule's own record at each heavy start (target 80, a flat 10 while a row runs):

| start | row | picker put it on | rule would have | projected worker_a / worker_b |
|---|---|---|---|---|
| 09:39:30 | change-revision-b74c63466 whole-crate | worker_a | worker_a | 56.7 / 77.6 |
| 09:50:23 | change-revision-95d7424d2 whole-crate cover | worker_a | held it | 85.5 / 80.0 |
| 09:52:57 | change-revision-3c2058f24 package build | worker_a | either | 65.1 / 65.7 |
| 09:55:02 | change-revision-9d17a4518 whole-crate | worker_a | held it | 86.5 / 106.0 |
| 10:37:13 | change-revision-3c2058f24 whole-crate | worker_a | worker_a | 60.7 / 77.3 |
| 10:39:30 | change-071804852 whole-crate | worker_b | worker_a | 68.6 / 87.4 |
| 10:40:08 | change-071804852 whole-crate cover | worker_b | worker_a | 56.0 / 85.3 |

The rule would have put the fifth heavy row on worker_a as the picker did and moved two more there: seven at the peak
instead of five. It projects from the load now plus a flat charge for recent starts; a whole-crate row adds almost
nothing at its start and peaks 25 to 60 minutes later. So before any question of a target above 80 the rule needs the
count of heavy rows already on each host as an input. A higher target alone admits more of the same case.

## 5. What a row really uses, and what a faster pace did (the 22 minutes of charge by kind)

Mean cores over a run (median): script gates 0.9 for 2.4 min; one-gate covers 1.3 for 7.6 min (90th percentile 3.7);
lane tests 1.4; other lane rows 1.6; feature-gated 2.1; merged-result 3.2; clippy 4.0; whole-crate 4.2 for 100 min.
The flat reservation is 10 for 300 s whatever the row.

With rr/PICK-CHARGE-BY-KIND in from 17:20:00Z to 17:42:47Z (it could not set the engine aside; a tripwire at a
5-minute load of 70 removed it): starts 2.1 a minute against 1.4; the class 3 queue emptied; class 5 started 23 rows
in the half hour against none in the half hour before. Then worker_b read 70.3 on the 5-minute load and 102.3 on the
1-minute one. Two causes: the table charged a cover of a compile gate as a script check, and the picker paces on the
5-minute load, which read 45 while the 1-minute load was already 76.

## 6. The queue is short of starts, and the ordering puts the shortfall on one class

Over the engine's first 12 hours: 98 rows launched an hour, 75 started.

| class | launched an hour | started an hour | never started | wait of those started: median, 90th |
|---|---|---|---|---|
| 0 merged-result | 3.9 | 2.6 | 16 | 0, 1 min |
| 1 release | 12.3 | 12.0 | 4 | 1, 4 min |
| 2 members | 26.1 | 25.7 | 5 | 2, 25 min |
| 3 one-thing | 28.5 | 26.7 | 21 | 27, 132 min |
| 5 everything else | 26.8 | 6.6 | 244 | 34, 228 min |

- Classes 1 to 3 are hand-kept lists (16, 52 and 67 change numbers, plus tag prefixes). They are edited by lane 6 on
  an XO or observer word, change by change (77, 66 and 19 change-log lines since 5 Dec name the three files); no
  written rule for what earns class 2 or 3 was found.
- Class 4 ("a ready change updated in 36 hours") reads rr/class-ready-prs.json, which nothing writes. The picker's
  ageing rule lifts a three-hour class 5 waiter to class 4, still behind class 3: it changes nothing.
- So class 5 is 112 of the 182 open ready changes that target main or integration, and 24 of the 42 stack bottoms.

## 7. Rows a launcher gave up on (the four-hour drop)

Launchers written in the three days to 16:38Z on 7 Dec: 533 rows dropped on 216 changes; 119 still owed on 67 open
changes (open at the same commit, the row never ran, not in the queue). Since 6 Dec alone: 248 and 67. Thirteen stack
bottoms are among the owed, with change-revision-9b4efc2d2 (16 changes on it), change-revision-9eb5e383a (12), change-revision-96ad75d26 (9), change-revision-96022e65b (6), change-revision-dd5b7f5e6 (6). One of
them, change-revision-27f00d824, also owes eight feature-gated rows by the signer's own reasons at revision-39d4ab2f3 (its newest block, read 20:36Z on 7 Dec; the observer read twelve at about 16:00Z, a different moment, and the two counts are not to be reconciled): a bottom held
by rows nobody placed as well as by a dropped one.

## 8. Two things beside the table

- The signer's round: median 289 s on 1 Dec, 758 s on 7 Dec. It adds up to one round (two after a withdrawal) between
  "every check green" and "queued": 13 to 25 minutes now. `docs/RESULTS-2026-12-07.md`.
- A merged-result check: the three fixed steps with set-up are about 15 of a Rust union's 36 minutes and all 23
  minutes of a union that runs nothing else of size; at most 2.7% of row time. `docs/CENSUS.md`.

## 9. What this says about the rule

- Target: the data does not support raising it. At 85 or 90 the rule admits thousands more calls in the 70-80 band,
  which is where the over-cores minutes were, and section 4 shows it packs heavy rows together.
- The rule as built would refuse most of the 369 starts the picker made above a projection of 70. Whether those
  starts did harm is not shown: no timing red in 11 hours.
- What would help, in the observer's order (after the release 38 tag, each as text first): fewer launches; the ready
  cache; ageing that reaches class 3 and a floor for class 5, logged for a day without acting; the pacer reading a
  1-minute or pressure figure beside the 5-minute one. For the placement rule itself: the count of heavy rows per
  host as an input, and a bar that steps it to observe.
- A full day of observe data ends at 09:31Z on 8 Dec; this table is re-run then.
