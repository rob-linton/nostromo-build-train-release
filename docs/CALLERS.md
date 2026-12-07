# Who calls the slot picker, and how

Made 6 Dec 2026 14:59Z by `python3 train/bin/callers.py` over the live script folders (/var/tmp/example-lane/rr,
/var/tmp/lane_six, /tmp/lane_six, /var/tmp/lane-fleet, /var/tmp/lane-nine). Backups, tests, logs and staged copies are left out, so
counts here are lower than a plain search of every file. **The tables below were regenerated on 7 Dec 2026 (the install day) at 03:49Z: 43 call forms, against 26 call signatures on 6 Dec.** The text up to them is the second version of 6 Dec. Lane 6 checked the first
(revision-092c8dc8f) and found it incomplete: 13 scripts that source `rr/slotdefault.sh` outside the `queue-X-*` names, and
every caller that restricts its slots through the ENVIRONMENT (`SLOTPICK_HEAVY_SLOTS`, `SLOTPICK_HEAVY_OK`) or
relies on `rr/SLOT-EXCLUSIVE`. Lane 6 found no caller in a systemd unit, a crontab or a lane's clone.
**Lane 6 is asked to check this version too: a caller or a setting missing here is the failure the list exists to
prevent.** `train/sched/tests/callers-test.sh` runs the forms below with the engine deciding through the real hand-over
lines, hosts stubbed.

## Why it exists: two defects of one family in the hand-over lines, both found before any switch-on

1. The first hand-over lines (in the live picker revision-171324feb since 6 Dec 12:10Z, inert without the flag file) accepted a
   slot from the engine only when it was among the call's arguments. Nearly every caller gives none. With the engine
   on, 21 of the 29 forms below would have set it aside at their first pick, each leaving two pick lines (and it lets
   through one of the 6 refusal rows: a caller that names a retired slot among its letters).
2. The first fix (revision-092c8dc8f, never installed) accepted, for a call with no letters, any of the picker's 46 slots. Lane 6
   and the observer pointed out that a caller can restrict its slots without giving letters. That fix would have
   accepted a slot outside the caller's own heavy lists, a retired slot named in `rr/SLOT-EXCLUSIVE`, or a slot on a
   host the database guard had flagged: all 6 refusal rows below got through it (run against that file: 6 of 6 NOT REFUSED).

**The rule now** (`train/sched/handover.diff`, picker revision-29340e446, not installed): the engine's slot is accepted only
when it is in the picker's own candidate list for that very call. The hand-over lines keep no list of their own: they
run the picker again with `SLOTPICK_V3_LIST=1`, which makes it print its candidate slots and stop before any host is
read or anything is written. So the allowed set is, by construction, what the picker itself would consider: the letters
given, or its default list; the caller's `SLOTPICK_HEAVY_SLOTS` and `SLOTPICK_HEAVY_OK` when `SLOTPICK_HEAVY=1`; minus
hosts in `rr/SLOTPICK-AVOID` and, for a row with `SLOTPICK_DB=1`, in `rr/SLOTPICK-AVOID-DB` and
`rr/SLOTPICK-AVOID-DB.d/*`; minus every slot in `rr/SLOT-EXCLUSIVE`. A slot retired tomorrow by a line in that file
is refused tomorrow, with no change here. Cost: one more start of the picker, up to its candidate list, on a pick only.

3. A third fault, found by the observer in the version of 15:02Z (revision-b2cad9964, never installed): the check matched the
   list through a pipe into `grep -q`. grep leaves at its first match, the list's writer can then die of SIGPIPE, and
   under the picker's `pipefail` the check failed for a slot that WAS in the list. Measured through the real picker:
   an engine answering the first slot of the list was set aside 6 times in 300. Now the list is read whole into a
   variable and matched there: 300 of 300 (hand-over test case O10), and the last row of the table repeats a real pick of
   a list's first slot 100 times.

## Not callers, but they depend on the picker or feed it

- `rr/prio_move.py` lines 36 to 48 and 226 read `rr/slotpick.sh` as text: the `host_of()` case arms and the `HEAVY=(`
  and `HEAVY_OK=(` lines. Checked: its own `parse_host_of` and `parse_list` give the same 46 slots (22 and 24) and the
  same two lists on the fixed file as on the live one; those four lines are byte-identical in both. It also reads
  `rr/SLOT-EXCLUSIVE` and the avoid files. `rr/slot-mover.py` line 408 uses the same parser.
- `rr/rampg-avoid-sync.sh` writes `rr/SLOTPICK-AVOID-DB.d/rampg-<host>` when a host's database memory is tight. The
  picker and the engine both read it for a row with `SLOTPICK_DB=1` (two rows of the table).

## What callers-test.sh covers: the picker of the one install, then today's live file

Regenerated 7 Dec 2026 at 04:11Z. First table: `tests/callers-test.sh` on the picker file to be installed
(`train/sched/slotpick.sh.install2-on-000000000000`, revision-770b23885) with the engine to be installed (revision-291d6e3dc) deciding
through the hand-over lines; **47 forms**, the repeat row 300 times. Forms added since 6 Dec, each from a census of the
day or from lane 6's re-check of these tables: lane 6's tests-lane placer (`tlplace.sh`, with and without the `wcready`
word), a placer that names its letters (`placer-r37-crall.sh`), the pre-cut launcher's call as changed at 03:06:04Z
(class 1 by `tag:crall-`: alone, ahead of a class-5 waiter, behind a union waiter), `rcpt-move.sh` (a one-gate row on
main), and four named by lane 6 at 04:04Z, each with its class line of the day and a class-5 waiter already listed: a
pre-cut non-backend group (`cutready-nonbackend.sh`, `tag:crcon`), the pre-cut frontend row (`tag:crfe`), the licence row
(`tag:l9lic15423`, class 3) and the cover loop's row for change-revision-4353fd904 (`tag:cover15972g`).

```
/tmp/lane_six/lp.sh:10, 757 launcher files, lp-pick.ordered.sh:12 | SLOTPICK_TAGHINT=[private quotation omitted] SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/lp-pick.ordered.sh:20 (the ordered launcher poll)       | SLOTPICK_WAITER_ID=[private quotation omitted] SLOTPICK_FASTPOLL_OK=1 SLOTPICK_TAGHINT=[private quotation omitted] SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/placer-r37-*.sh:26 (41 placers)                   | SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="l5tl15915m change-revision-c67283f2e" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/tlplace/tlplace.sh:22 (the tests-lane placer of 7 Dec: outside the ordered list, kind tests-lane) | SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_KIND=tests-lane SLOTPICK_TAGHINT=[private quotation omitted] SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/cutready-nonbackend.sh via slotdefault.sh (a pre-cut non-backend group, class 1 by tag:crcon) | SLOTPICK_TAGHINT="queue-X-gaterow.sh revision-b7a603cf5 crcon scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/cutready-nonbackend.sh:49 (the pre-cut frontend row: crfe in the hint through L6_TAGSFX, class 1 by tag:crfe) | SLOTPICK_TAGHINT="queue-X-fe.sh full revision-b7a603cf5 crfe  " SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/lp.sh pick for the licence row (hint "l9lic15423 change-revision-1442ae1a7", class 3 by tag:l9lic15423) | SLOTPICK_TAGHINT="l9lic15423 change-revision-1442ae1a7" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/autocover.sh via slotdefault.sh for change-revision-4353fd904 (class 1 by tag:cover15972g) | SLOTPICK_TAGHINT="queue-X-gaterow.sh revision-b7a603cf5 cover15972g0dac scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/tlplace/tlplace.sh:53 once the whole-crate switch is on (the hint gains the word wcready) | SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_KIND=tests-lane SLOTPICK_TAGHINT="l5tl15915m change-revision-c67283f2e check-tests-lane wcready" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/rcpt-move.sh:10 (a one-gate row on main: hint "<tag> #main", no database) | SLOTPICK_TAGHINT="l6rcpt #main" SLOTPICK_DB=0 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/placer-r37-crall.sh:38 (a placer that names its letters) | SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="crall #0123456789abcdef0123" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh b c d </dev/null
    answer 'b'  exit 0 | bash alone: 'b'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/slotdefault.sh:16,26 (609 queue-X scripts), light row   | SLOTPICK_TAGHINT="queue-X-gaterow.sh revision-b7a603cf5 cover15000g0dac scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/slotdefault.sh:16,26, heavy row (cut pre-proof, --all)  | SLOTPICK_TAGHINT="queue-X-cut33pp.sh abc" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 bash "$PWD/slotpick.sh" </dev/null
    answer 'g'  exit 0 | bash alone: 'g'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/slotdefault.sh via queue-X-l9union.sh (the union launch) | SLOTPICK_TAGHINT="queue-X-l9union.sh 15000 abc" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/slot-mover.py:101, light row, its own ledger            | SLOTPICK_HEAVY=0 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 bash "$PWD/slotpick.sh" </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/slot-mover.py:101, heavy row                            | SLOTPICK_HEAVY=1 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 bash "$PWD/slotpick.sh" </dev/null
    answer 'g'  exit 0 | bash alone: 'g'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/slot-mover.py:99-101, a union row with its hint         | SLOTPICK_HEAVY=0 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=0 SLOTPICK_TAGHINT="l9unionc15000-revision-a196ba745" bash "$PWD/slotpick.sh" </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/var/tmp/lane-nine/union-check.sh:106 (the union probe, letters given) | SLOTPICK_TAGHINT="queue-X-l9union.sh 15000 lab" SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash $RRp/slotpick.sh 1b 1c m u </dev/null
    answer '1b' exit 0 | bash alone: '1b' exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/launch-covers-*.sh:10-11, rr/pp-loop.sh:19 (one host's letters) | bash slotpick.sh l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g </dev/null
    answer 'l'  exit 0 | bash alone: 'l'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/pp-loop2.sh:40 (heavy, L6_PP_SLOTS unset)               | SLOTPICK_HEAVY=1 bash slotpick.sh ${L6_PP_SLOTS:-} </dev/null
    answer 'g'  exit 0 | bash alone: 'g'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/postcut-rows-454.sh:30 (a letter list)            | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh 1c 1d d b e z g p x r 1e j a i c k f s q h 1b y </dev/null
    answer '1c' exit 0 | bash alone: '1c' exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/postcut-heldq.sh:9 (heavy flag, one host)         | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g </dev/null
    answer 'g'  exit 0 | bash alone: 'g'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/crall-when-settled2.sh:8, relaunch-t21-special.sh:22, launchlist-t21.sh:23 | SLOTPICK_HOLD_OK=1 bash slotpick.sh b c d </dev/null
    answer 'b'  exit 0 | bash alone: 'b'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/crall-when-settled2.sh:8 since 7 Dec (class 1 by tag:crall-, letters given) | SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="crall-revision-a196ba745 revision-a196ba745" bash slotpick.sh b c d </dev/null
    answer 'b'  exit 0 | bash alone: 'b'  exit 0 | ACCEPTED | pick lines in the ledger: 1
  the same call with a class-5 waiter already in the list (class 1 goes first) | SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="crall-revision-a196ba745 revision-a196ba745" bash slotpick.sh b c d </dev/null
    answer 'b'  exit 0 | bash alone: 'b'  exit 0 | ACCEPTED | pick lines in the ledger: 1
  the same call behind a class-0 union waiter (it must wait: HOLD, no pick) | SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="crall-revision-a196ba745 revision-a196ba745" bash slotpick.sh b c d </dev/null
    answer 'HOLD' exit 4 | bash alone: 'HOLD' exit 4 | ACCEPTED | pick lines in the ledger: 0
/var/tmp/lane-nine/launch-when-free.sh:7 (bare, no hint)      | SLOTPICK_HOLD_OK=1 bash slotpick.sh
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/var/tmp/lane-nine/bvq/tl-waves.sh:74 (the letters as ONE quoted word) | SLOTPICK_HOLD_OK=1 bash slotpick.sh "h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e"
    answer 'j'  exit 0 | bash alone: 'j'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/launch-bat277.sh:5, rerun-bat277-i1.sh:4, launch-c4g.sh:5 (a proof for worker_a: its slots as BOTH heavy lists) | SLOTPICK_TAGHINT="queue-X-bat277.sh bat277 x" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="j k q r s y z e f" SLOTPICK_HEAVY_OK="j k q r s y z e f" bash "$PWD/slotpick.sh" </dev/null
    answer 'j'  exit 0 | bash alone: 'j'  exit 0 | ACCEPTED | pick lines in the ledger: 1
  the same call, an engine that answers a slot on the OTHER host | SLOTPICK_TAGHINT="queue-X-bat277.sh bat277 x" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="j k q r s y z e f" SLOTPICK_HEAVY_OK="j k q r s y z e f" bash "$PWD/slotpick.sh" </dev/null
    an engine answering 'l'  -> answer 'j'  exit 0 | bash alone: 'j'  | REFUSED, as it must be: the engine is set aside, the bash picker answers | pick lines: 1
/tmp/lane_six/launch-bat277.sh:5, launch-c4g.sh:6 (the proof for worker_b) | SLOTPICK_TAGHINT="queue-X-gaterow.sh c4g 15625" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="l m o t u v w 3 4 5 6 7 8 9 2b 2d 2e 2f" SLOTPICK_HEAVY_OK="l m o t u v w 3 4 5 6 7 8 9 2b 2d 2e 2f" bash "$PWD/slotpick.sh" </dev/null
    answer 'l'  exit 0 | bash alone: 'l'  exit 0 | ACCEPTED | pick lines in the ledger: 1
  the same call, an engine that answers a slot on the OTHER host | SLOTPICK_TAGHINT="queue-X-gaterow.sh c4g 15625" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="l m o t u v w 3 4 5 6 7 8 9 2b 2d 2e 2f" SLOTPICK_HEAVY_OK="l m o t u v w 3 4 5 6 7 8 9 2b 2d 2e 2f" bash "$PWD/slotpick.sh" </dev/null
    an engine answering 'j'  -> answer 'l'  exit 0 | bash alone: 'l'  | REFUSED, as it must be: the engine is set aside, the bash picker answers | pick lines: 1
/tmp/lane_six/launch-lkheal15643b.sh:7 (the heavy split: a FIPS build on the heavy slots) | SLOTPICK_TAGHINT="queue-X-gaterow.sh abc cover15643lkh2 scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS='h i p x a b c d g' SLOTPICK_HEAVY_OK='j k q r s y z e f' bash "$PWD/slotpick.sh" </dev/null
    answer 'h'  exit 0 | bash alone: 'h'  exit 0 | ACCEPTED | pick lines in the ledger: 1
  the same call, an engine that answers a light slot outside both lists | SLOTPICK_TAGHINT="queue-X-gaterow.sh abc cover15643lkh2 scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS='h i p x a b c d g' SLOTPICK_HEAVY_OK='j k q r s y z e f' bash "$PWD/slotpick.sh" </dev/null
    an engine answering 'm'  -> answer 'h'  exit 0 | bash alone: 'h'  | REFUSED, as it must be: the engine is set aside, the bash picker answers | pick lines: 1
any bare caller while rr/SLOT-EXCLUSIVE names 1e 2e 2f 3a  | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
  the same call, an engine that answers the retired slot   | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    an engine answering '2e' -> answer 'e'  exit 0 | bash alone: 'e'  | REFUSED, as it must be: the engine is set aside, the bash picker answers | pick lines: 1
  a caller that NAMES the retired slot among its letters, same engine | SLOTPICK_HOLD_OK=1 bash slotpick.sh 2e 2d 9 </dev/null
    an engine answering '2e' -> answer '2d' exit 0 | bash alone: '2d' | REFUSED, as it must be: the engine is set aside, the bash picker answers | pick lines: 1
a DB row (SLOTPICK_DB=1) while worker_a is flagged by the database guard | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'l'  exit 0 | bash alone: 'l'  exit 0 | ACCEPTED | pick lines in the ledger: 1
  the same call, an engine that answers a slot on the flagged host | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    an engine answering 'b'  -> answer 'l'  exit 0 | bash alone: 'l'  | REFUSED, as it must be: the engine is set aside, the bash picker answers | pick lines: 1
a union row (SLOTPICK_DB=0) under the same flag: the flag does not apply | SLOTPICK_TAGHINT="queue-X-l9union.sh 15000 abc" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/slotdefault.sh:16 while every host is over the load hold (the launcher then waits SLOTPICK_HOLD_SLEEP_S and asks again) | SLOTPICK_TAGHINT="queue-X-gaterow.sh abc cover15000g0dac scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'HOLD' exit 4 | bash alone: 'HOLD' exit 4 | ACCEPTED | pick lines in the ledger: 0
a caller that does not ask for the word HOLD (no SLOTPICK_HOLD_OK), same state | bash slotpick.sh l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g </dev/null
    answer ''   exit 4 | bash alone: ''   exit 4 | ACCEPTED | pick lines in the ledger: 0
a caller with SLOTPICK_HOLD_FALLBACK=1 over the hold (it is given a slot anyway) | SLOTPICK_HOLD_FALLBACK=1 bash slotpick.sh b c d </dev/null
    answer 'b'  exit 0 | bash alone: 'b'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/guest-intake.py:222, lane-nine/launch-missing.sh:36, union-wait-child.sh (SLOTPICK_HOLD_WAIT_S and HOLD_SLEEP_S are read by slotdefault.sh, not by the picker; the picker call is the same) | SLOTPICK_HOLD_WAIT_S=0 SLOTPICK_HOLD_SLEEP_S=5 SLOTPICK_TAGHINT="queue-X-gaterow.sh abc guest15000 scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
a caller that sets the pacing and scoring knobs and its own waiter pid and kind | SLOTPICK_COLD_MIN=30 SLOTPICK_COLD_MIN_WORKER_B=5 SLOTPICK_JOB_MIN=10 SLOTPICK_HOST_GAP_S=60 SLOTPICK_PICK_CHARGE=5 SLOTPICK_LOCK_WAIT=30 SLOTPICK_WAITER_PID=$$ SLOTPICK_KIND=tests-lane SLOTPICK_TAGHINT="l5tl15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'l'  exit 0 | bash alone: 'l'  exit 0 | ACCEPTED | pick lines in the ledger: 1
a caller that names the host helper itself (SLOTPICK_BH)   | SLOTPICK_BH="$PWD/bh.sh" SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
the per-host proof form, repeated in fresh fixtures        | the launch-bat277.sh:5 call, 300 times
    300 of 300 accepted with answer j (the first slot of the list), the engine never set aside

picker under test: revision-770b23885 (slotpick.sh.install2-on-000000000000); engine revision-291d6e3dc; 47 forms
CALLERS-TEST: PASS (every form accepted with the bash picker's own answer; every out-of-set answer refused)
```

Second table: the same test on the LIVE picker (000000000000, which still carries the first hand-over lines), from the
evidence run of 23:44Z to 03:11Z: expected to FAIL, because those lines accept an engine's slot only from the call's
arguments and so set the engine aside for every bare call. It is inert while `rr/SCHED-V3-ON` does not exist.

```
/tmp/lane_six/lp.sh:10, 757 launcher files, lp-pick.ordered.sh:12 | SLOTPICK_TAGHINT=[private quotation omitted] SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
rr/lp-pick.ordered.sh:20 (the ordered launcher poll)       | SLOTPICK_WAITER_ID=[private quotation omitted] SLOTPICK_FASTPOLL_OK=1 SLOTPICK_TAGHINT=[private quotation omitted] SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
/tmp/lane_six/placer-r37-*.sh:26 (41 placers)                   | SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="l5tl15915m change-revision-c67283f2e" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
/tmp/lane_six/tlplace/tlplace.sh:22 (the tests-lane placer of 7 Dec: outside the ordered list, kind tests-lane) | SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_KIND=tests-lane SLOTPICK_TAGHINT=[private quotation omitted] SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
/tmp/lane_six/placer-r37-crall.sh:38 (a placer that names its letters) | SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="crall #0123456789abcdef0123" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh b c d </dev/null
    answer 'b'  exit 0 | bash alone: 'b'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/slotdefault.sh:16,26 (609 queue-X scripts), light row   | SLOTPICK_TAGHINT="queue-X-gaterow.sh revision-b7a603cf5 cover15000g0dac scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=q) | pick lines in the ledger: 2
rr/slotdefault.sh:16,26, heavy row (cut pre-proof, --all)  | SLOTPICK_TAGHINT="queue-X-cut33pp.sh abc" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 bash "$PWD/slotpick.sh" </dev/null
    answer '0'  exit 0 | bash alone: 'g'  exit 0 | SET ASIDE (reason=its answer 'g' is not one this picker gives to this call hint=q) | pick lines in the ledger: 2
rr/slotdefault.sh via queue-X-l9union.sh (the union launch) | SLOTPICK_TAGHINT="queue-X-l9union.sh 15000 abc" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=q) | pick lines in the ledger: 2
rr/slot-mover.py:101, light row, its own ledger            | SLOTPICK_HEAVY=0 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 bash "$PWD/slotpick.sh" </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=) | pick lines in the ledger: 2
rr/slot-mover.py:101, heavy row                            | SLOTPICK_HEAVY=1 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 bash "$PWD/slotpick.sh" </dev/null
    answer '0'  exit 0 | bash alone: 'g'  exit 0 | SET ASIDE (reason=its answer 'g' is not one this picker gives to this call hint=) | pick lines in the ledger: 2
rr/slot-mover.py:99-101, a union row with its hint         | SLOTPICK_HEAVY=0 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=0 SLOTPICK_TAGHINT="l9unionc15000-revision-a196ba745" bash "$PWD/slotpick.sh" </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
/var/tmp/lane-nine/union-check.sh:106 (the union probe, letters given) | SLOTPICK_TAGHINT="queue-X-l9union.sh 15000 lab" SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash $RRp/slotpick.sh 1b 1c m u </dev/null
    answer '1b' exit 0 | bash alone: '1b' exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/launch-covers-*.sh:10-11, rr/pp-loop.sh:19 (one host's letters) | bash slotpick.sh l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g </dev/null
    answer 'l'  exit 0 | bash alone: 'l'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/pp-loop2.sh:40 (heavy, L6_PP_SLOTS unset)               | SLOTPICK_HEAVY=1 bash slotpick.sh ${L6_PP_SLOTS:-} </dev/null
    answer '0'  exit 0 | bash alone: 'g'  exit 0 | SET ASIDE (reason=its answer 'g' is not one this picker gives to this call hint=) | pick lines in the ledger: 2
/tmp/lane_six/postcut-rows-454.sh:30 (a letter list)            | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh 1c 1d d b e z g p x r 1e j a i c k f s q h 1b y </dev/null
    answer '1c' exit 0 | bash alone: '1c' exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/postcut-heldq.sh:9 (heavy flag, one host)         | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g </dev/null
    answer '0'  exit 0 | bash alone: 'g'  exit 0 | SET ASIDE (reason=its answer 'g' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
/tmp/lane_six/crall-when-settled2.sh:8, relaunch-t21-special.sh:22, launchlist-t21.sh:23 | SLOTPICK_HOLD_OK=1 bash slotpick.sh b c d </dev/null
    answer 'b'  exit 0 | bash alone: 'b'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/var/tmp/lane-nine/launch-when-free.sh:7 (bare, no hint)      | SLOTPICK_HOLD_OK=1 bash slotpick.sh
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=) | pick lines in the ledger: 2
/var/tmp/lane-nine/bvq/tl-waves.sh:74 (the letters as ONE quoted word) | SLOTPICK_HOLD_OK=1 bash slotpick.sh "h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e"
    answer 'j'  exit 0 | bash alone: 'j'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/launch-bat277.sh:5, rerun-bat277-i1.sh:4, launch-c4g.sh:5 (a proof for worker_a: its slots as BOTH heavy lists) | SLOTPICK_TAGHINT="queue-X-bat277.sh bat277 x" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="j k q r s y z e f" SLOTPICK_HEAVY_OK="j k q r s y z e f" bash "$PWD/slotpick.sh" </dev/null
    answer 'HOLD' exit 4 | bash alone: 'j'  exit 0 | SET ASIDE (reason=its answer 'j' is not one this picker gives to this call hint=q) | pick lines in the ledger: 1
  the same call, an engine that answers a slot on the OTHER host | SLOTPICK_TAGHINT="queue-X-bat277.sh bat277 x" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="j k q r s y z e f" SLOTPICK_HEAVY_OK="j k q r s y z e f" bash "$PWD/slotpick.sh" </dev/null
    an engine answering 'l'  -> answer 'j'  exit 0 | bash alone: 'j'  | REFUSED, as it must be: the engine is set aside, the bash picker answers | pick lines: 1
/tmp/lane_six/launch-bat277.sh:5, launch-c4g.sh:6 (the proof for worker_b) | SLOTPICK_TAGHINT="queue-X-gaterow.sh c4g 15625" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="l m o t u v w 3 4 5 6 7 8 9 2b 2d 2e 2f" SLOTPICK_HEAVY_OK="l m o t u v w 3 4 5 6 7 8 9 2b 2d 2e 2f" bash "$PWD/slotpick.sh" </dev/null
    answer 'HOLD' exit 4 | bash alone: 'l'  exit 0 | SET ASIDE (reason=its answer 'l' is not one this picker gives to this call hint=q) | pick lines in the ledger: 1
  the same call, an engine that answers a slot on the OTHER host | SLOTPICK_TAGHINT="queue-X-gaterow.sh c4g 15625" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="l m o t u v w 3 4 5 6 7 8 9 2b 2d 2e 2f" SLOTPICK_HEAVY_OK="l m o t u v w 3 4 5 6 7 8 9 2b 2d 2e 2f" bash "$PWD/slotpick.sh" </dev/null
    an engine answering 'j'  -> answer 'l'  exit 0 | bash alone: 'l'  | REFUSED, as it must be: the engine is set aside, the bash picker answers | pick lines: 1
/tmp/lane_six/launch-lkheal15643b.sh:7 (the heavy split: a FIPS build on the heavy slots) | SLOTPICK_TAGHINT="queue-X-gaterow.sh abc cover15643lkh2 scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS='h i p x a b c d g' SLOTPICK_HEAVY_OK='j k q r s y z e f' bash "$PWD/slotpick.sh" </dev/null
    answer 'HOLD' exit 4 | bash alone: 'h'  exit 0 | SET ASIDE (reason=its answer 'h' is not one this picker gives to this call hint=q) | pick lines in the ledger: 1
  the same call, an engine that answers a light slot outside both lists | SLOTPICK_TAGHINT="queue-X-gaterow.sh abc cover15643lkh2 scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS='h i p x a b c d g' SLOTPICK_HEAVY_OK='j k q r s y z e f' bash "$PWD/slotpick.sh" </dev/null
    an engine answering 'm'  -> answer 'h'  exit 0 | bash alone: 'h'  | REFUSED, as it must be: the engine is set aside, the bash picker answers | pick lines: 1
any bare caller while rr/SLOT-EXCLUSIVE names 1e 2e 2f 3a  | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
  the same call, an engine that answers the retired slot   | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    an engine answering '2e' -> answer 'e'  exit 0 | bash alone: 'e'  | REFUSED, as it must be: the engine is set aside, the bash picker answers | pick lines: 1
  a caller that NAMES the retired slot among its letters, same engine | SLOTPICK_HOLD_OK=1 bash slotpick.sh 2e 2d 9 </dev/null
    an engine answering '2e' -> answer '2e' exit 0 | bash alone: '2d' | NOT REFUSED: a slot outside the caller's set got through | pick lines: 0
a DB row (SLOTPICK_DB=1) while worker_a is flagged by the database guard | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'HOLD' exit 4 | bash alone: 'l'  exit 0 | SET ASIDE (reason=its answer 'l' is not one this picker gives to this call hint=l) | pick lines in the ledger: 1
  the same call, an engine that answers a slot on the flagged host | SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    an engine answering 'b'  -> answer 'l'  exit 0 | bash alone: 'l'  | REFUSED, as it must be: the engine is set aside, the bash picker answers | pick lines: 1
a union row (SLOTPICK_DB=0) under the same flag: the flag does not apply | SLOTPICK_TAGHINT="queue-X-l9union.sh 15000 abc" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=q) | pick lines in the ledger: 2
rr/slotdefault.sh:16 while every host is over the load hold (the launcher then waits SLOTPICK_HOLD_SLEEP_S and asks again) | SLOTPICK_TAGHINT="queue-X-gaterow.sh abc cover15000g0dac scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'HOLD' exit 4 | bash alone: 'HOLD' exit 4 | ACCEPTED | pick lines in the ledger: 0
a caller that does not ask for the word HOLD (no SLOTPICK_HOLD_OK), same state | bash slotpick.sh l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g </dev/null
    answer ''   exit 4 | bash alone: ''   exit 4 | ACCEPTED | pick lines in the ledger: 0
a caller with SLOTPICK_HOLD_FALLBACK=1 over the hold (it is given a slot anyway) | SLOTPICK_HOLD_FALLBACK=1 bash slotpick.sh b c d </dev/null
    answer 'b'  exit 0 | bash alone: 'b'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/guest-intake.py:222, lane-nine/launch-missing.sh:36, union-wait-child.sh (SLOTPICK_HOLD_WAIT_S and HOLD_SLEEP_S are read by slotdefault.sh, not by the picker; the picker call is the same) | SLOTPICK_HOLD_WAIT_S=0 SLOTPICK_HOLD_SLEEP_S=5 SLOTPICK_TAGHINT="queue-X-gaterow.sh abc guest15000 scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=q) | pick lines in the ledger: 2
a caller that sets the pacing and scoring knobs and its own waiter pid and kind | SLOTPICK_COLD_MIN=30 SLOTPICK_COLD_MIN_WORKER_B=5 SLOTPICK_JOB_MIN=10 SLOTPICK_HOST_GAP_S=60 SLOTPICK_PICK_CHARGE=5 SLOTPICK_LOCK_WAIT=30 SLOTPICK_WAITER_PID=$$ SLOTPICK_KIND=tests-lane SLOTPICK_TAGHINT="l5tl15000 change-revision-26bf6876b" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'l'  exit 0 | SET ASIDE (reason=its answer 'l' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
a caller that names the host helper itself (SLOTPICK_BH)   | SLOTPICK_BH="$PWD/bh.sh" SLOTPICK_TAGHINT="l5t15000 change-revision-26bf6876b" SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
the per-host proof form, repeated in fresh fixtures        | the launch-bat277.sh:5 call, 100 times
    0 of 100 accepted with answer j (the first slot of the list), the engine never set aside

picker under test: 000000000000 (slotpick.sh); engine revision-291d6e3dc; 38 forms
CALLERS-TEST: FAIL
```

## The census (callers.py output)

Run 7 Dec 2026 03:49Z.

```
files read that name slotpick.sh (scripts only; backups, tests, logs and staged copies left out): 1946

== scripts that source rr/slotdefault.sh (the picker is called from its lines 16 and 26, with no slot letters) ==
   rr/queue-X-*.sh: 631 source lines
   OUTSIDE the queue-X pattern: 17 script(s):
      /tmp/lane_six/q-l4-15052m-noapi.sh:2
      /tmp/lane_six/q-l4-15061-noapi.sh:2
      /tmp/lane_six/q-l4-15819.sh:2
      /tmp/lane_six/q-l4-15821.sh:2
      /var/tmp/example-lane/rr/queue-B-14872.sh:2
      /var/tmp/example-lane/rr/queue-D-14872.sh:2
      /var/tmp/example-lane/rr/queue-D-vec3x.sh:2
      /var/tmp/example-lane/rr/queue-E-c1p-urlinj.sh:2
      /var/tmp/example-lane/rr/queue-E-l7-pool503.sh:2
      /var/tmp/example-lane/rr/queue-l7-ae.sh:3
      /var/tmp/example-lane/rr/queue-l7-csh1.sh:3
      /var/tmp/example-lane/rr/queue-l7-owned.sh:3
      /var/tmp/example-lane/rr/queue-l7-owned2.sh:3
      /var/tmp/example-lane/rr/queue-l7-ownfmt.sh:3
      /var/tmp/example-lane/rr/queue-l7-owngov.sh:3
      /var/tmp/example-lane/rr/queue-l7-sddecode.sh:5
      /var/tmp/example-lane/rr/queue-l7-sddecode2.sh:26

== SLOTPICK_* settings that callers set (name=value before a command, or exported), by name ==
   read by the picker itself unless noted; SLOTPICK_HOLD_WAIT_S and SLOTPICK_HOLD_SLEEP_S are read by slotdefault.sh
   SLOTPICK_DB                  1076 file(s)   e.g. /tmp/lane_six/.r15406.sh:9
   SLOTPICK_HOLD_OK             1066 file(s)   e.g. /tmp/lane_six/.r15406.sh:9
   SLOTPICK_TAGHINT             1057 file(s)   e.g. /tmp/lane_six/.r15406.sh:9
   SLOTPICK_ORDERED_FLAG          70 file(s)   e.g. /tmp/lane_six/placer-r37-15405r.sh:26
   SLOTPICK_HEAVY                 43 file(s)   e.g. /tmp/lane_six/crallfix.Ew4k/slotdefault.sh:16
   SLOTPICK_HOLD_WAIT_S           40 file(s)   e.g. /tmp/lane_six/cover15818-b5fb.sh:5
   SLOTPICK_HOLD_FALLBACK         25 file(s)   e.g. /tmp/lane_six/crallfix.Ew4k/slotpick.sh:213
   SLOTPICK_LEDGER                14 file(s)   e.g. /tmp/lane_six/itemb-install/slot-mover.py:86
   SLOTPICK_WAITER_ID             11 file(s)   e.g. /tmp/lane_six/crallfix.Ew4k/slotpick.sh:65
   SLOTPICK_WAITER_PID             9 file(s)   e.g. /tmp/lane_six/crallfix.Ew4k/slotpick.sh:65
   SLOTPICK_HOLD_SLEEP_S           9 file(s)   e.g. /var/tmp/lane-nine/after-cut/lmhold/launch-missing.sh:27
   SLOTPICK_HEAVY_SLOTS            4 file(s)   e.g. /tmp/lane_six/launch-bat277.sh:5
   SLOTPICK_HEAVY_OK               4 file(s)   e.g. /tmp/lane_six/launch-bat277.sh:5
   SLOTPICK_JOB_MIN                3 file(s)   e.g. /tmp/lane_six/red5.Hsuh/wait-gen3.sh:21
   SLOTPICK_KIND                   3 file(s)   e.g. /tmp/lane_six/lp.sh:23
   SLOTPICK_FASTPOLL_OK            2 file(s)   e.g. /var/tmp/example-lane/rr/lp-pick.ordered.new.sh:20
   SLOTPICK_BH                     1 file(s)   e.g. /var/tmp/lane-nine/cand-pace/patch-fixture.py:6
   SLOTPICK_COLD_MIN               1 file(s)   e.g. /var/tmp/lane-nine/cand-pace/patch-fixture.py:6
   SLOTPICK_COLD_MIN_WORKER_B      1 file(s)   e.g. /var/tmp/lane-nine/cand-pace/patch-fixture.py:6
   SLOTPICK_HOST_GAP_S             1 file(s)   e.g. /var/tmp/lane-nine/cand-pace/patch-fixture.py:10
   SLOTPICK_PICK_CHARGE            1 file(s)   e.g. /var/tmp/lane-nine/cand-pace/patch-fixture.py:10

 968 call line(s) in 958 file(s): ENV [SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh </dev/null 2>/dev/null]
         724 x /tmp/lane_six/postcut-rows-N.sh
          85 x /tmp/lane_six/postcut-rows-Nb.sh
          30 x /tmp/lane_six/postcut-rows-Nc.sh
          12 x /tmp/lane_six/postcut-rows-Nt.sh
          11 x /tmp/lane_six/postcut-rows-Nd.sh
           7 x /tmp/lane_six/postcut-rows-NsN.sh
        e.g. /var/tmp/example-lane/rr/lp-pick.ordered.sh:12

  69 call line(s) in 69 file(s): ENV [SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh </dev/null 2>/dev/null]
          10 x /tmp/lane_six/placer-rN-N.sh
           6 x /tmp/lane_six/placer-rN-Nr.sh
           5 x /tmp/lane_six/placer-rN-Nt.sh
           5 x /tmp/lane_six/placer-rN-Nn.sh
           4 x /tmp/lane_six/placer-rN-Nm.sh
           3 x /tmp/lane_six/placer-rN-Nb.sh
        e.g. /tmp/lane_six/placer-r37-claim.sh:26

  13 call line(s): PYTHON ["bash", f"{RR}/slotpick.sh"]
           3 x /tmp/lane_six/sm-mN.py
           2 x /tmp/lane_six/sm-mutN.py
           1 x /var/tmp/example-lane/rr/slot-mover.py
           1 x /var/tmp/example-lane/rr/bak-i3term/slot-mover.py
           1 x /tmp/lane_six/sm-test.py
           1 x /tmp/lane_six/sm-stage.py
        e.g. /var/tmp/example-lane/rr/slot-mover.py:101

   9 call line(s) in 5 file(s): ENV [SLOTPICK_TAGHINT="queue-X-l9union.sh $M $LAB" SLOTPICK_DB=0 SLOTPICK_HEAVY=0] CALL [bash $RRp/slotpick.sh $x </dev/null]
           2 x /var/tmp/lane-nine/after-cut/basefix2/union-check.new.sh
           2 x /var/tmp/lane-nine/after-cut/basefix2/union-check.base.sh
           2 x /var/tmp/lane-nine/after-cut/basefix2/stage/union-check.sh
           2 x /var/tmp/lane-nine/after-cut/stablewait/union-check.new.sh
           1 x /var/tmp/lane-nine/union-check.sh
        e.g. /var/tmp/lane-nine/union-check.sh:106

   7 call line(s) in 4 file(s): ENV [SLOTPICK_DB=0 SLOTPICK_HEAVY=0] CALL [bash $RRp/slotpick.sh $x </dev/null]
           2 x /var/tmp/lane-nine/after-cut/basefix/fixed/union-check.sh
           2 x /var/tmp/lane-nine/after-cut/basefix/live/union-check.sh
           2 x /var/tmp/lane-nine/after-cut/stablewait/union-check.base.sh
           1 x /var/tmp/lane-nine/cand-chain/union-check.sh
        e.g. /var/tmp/lane-nine/cand-chain/union-check.sh:76

   6 call line(s) in 6 file(s): ENV [SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=${3:-1} SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh </dev/null 2>/dev/null]
           6 x /tmp/lane_six/postcut-rows-N.sh
        e.g. /tmp/lane_six/postcut-rows-6.sh:6

   3 call line(s) in 3 file(s): ENV [] CALL [bash slotpick.sh $I2 2>/dev/null]
           1 x /var/tmp/example-lane/rr/launch-covers-N.sh
           1 x /var/tmp/example-lane/rr/launch-covers-Nb.sh
           1 x /var/tmp/example-lane/rr/launch-Nc.sh
        e.g. /var/tmp/example-lane/rr/launch-covers-0010.sh:10

   3 call line(s) in 3 file(s): ENV [] CALL [bash slotpick.sh $I1 2>/dev/null]
           1 x /var/tmp/example-lane/rr/launch-covers-N.sh
           1 x /var/tmp/example-lane/rr/launch-covers-Nb.sh
           1 x /var/tmp/example-lane/rr/launch-Nc.sh
        e.g. /var/tmp/example-lane/rr/launch-covers-0010.sh:11

   2 call line(s) in 1 file(s): ENV [SLOTPICK_HEAVY=1] CALL [bash slotpick.sh ${L6_PP_SLOTS:-} </dev/null]
           2 x /var/tmp/example-lane/rr/pp-loopN.sh
        e.g. /var/tmp/example-lane/rr/pp-loop2.sh:40

   2 call line(s) in 2 file(s): ENV [SLOTPICK_WAITER_ID="$wid" SLOTPICK_FASTPOLL_OK=1 SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh </dev/null 2>/dev/null]
           1 x /var/tmp/example-lane/rr/lp-pick.ordered.sh
           1 x /var/tmp/example-lane/rr/lp-pick.ordered.new.sh
        e.g. /var/tmp/example-lane/rr/lp-pick.ordered.sh:20

   2 call line(s) in 1 file(s): ENV [] CALL [bash slotpick.sh $I2 2>/dev/null </dev/null]
           2 x /var/tmp/example-lane/rr/pp-loop.sh
        e.g. /var/tmp/example-lane/rr/pp-loop.sh:19

   1 call line(s) in 1 file(s): ENV [SLOTPICK_TAGHINT="$1" SLOTPICK_DB=$2 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh </dev/null 2>/dev/null]
           1 x /tmp/lane_six/postcut-rows-N.sh
        e.g. /tmp/lane_six/postcut-rows-455.sh:35

   1 call line(s) in 1 file(s): ENV [SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh 1c 1d d b e z g p x r 1e j a i c k f s q h 1b y </dev/null 2>/dev/null]
           1 x /tmp/lane_six/postcut-rows-N.sh
        e.g. /tmp/lane_six/postcut-rows-454.sh:30

   1 call line(s) in 1 file(s): ENV [SLOTPICK_TAGHINT="l5bt15810b change-revision-41dbb0f68" SLOTPICK_DB=0 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh 4 1 2b 2f 2g 2 2c 2d 6 m 8 0 3 u 5 9 w n o l 7 2e v t </dev/null 2>/dev/null]
           1 x /tmp/lane_six/postcut-rows-N.sh
        e.g. /tmp/lane_six/postcut-rows-449.sh:32

   1 call line(s) in 1 file(s): ENV [SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HEAVY=${4:-0} SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh $I2 </dev/null 2>/dev/null]
           1 x /tmp/lane_six/postcut-heldq.sh
        e.g. /tmp/lane_six/postcut-heldq.sh:9

   1 call line(s) in 1 file(s): ENV [SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="crall-${S:0:8} $S"] CALL [bash slotpick.sh $LET </dev/null 2>/dev/null]
           1 x /tmp/lane_six/crall-when-settledN.sh
        e.g. /tmp/lane_six/crall-when-settled2.sh:8

   1 call line(s) in 1 file(s): ENV [SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh g a c b d h i p x </dev/null 2>/dev/null]
           1 x /tmp/lane_six/crall-when-settled.sh
        e.g. /tmp/lane_six/crall-when-settled.sh:8

   1 call line(s) in 1 file(s): ENV [SLOTPICK_TAGHINT="$old #$p" SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh $LET </dev/null 2>/dev/null]
           1 x /tmp/lane_six/relaunch-tN-special.sh
        e.g. /tmp/lane_six/relaunch-t21-special.sh:22

   1 call line(s) in 1 file(s): ENV [SLOTPICK_TAGHINT="$T #main" SLOTPICK_DB=0 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh </dev/null 2>/dev/null]
           1 x /tmp/lane_six/rcpt-move.sh
        e.g. /tmp/lane_six/rcpt-move.sh:10

   1 call line(s) in 1 file(s): ENV [SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh $I2 </dev/null 2>/dev/null]
           1 x /tmp/lane_six/iNrows-N.sh
        e.g. /tmp/lane_six/i2rows-0931.sh:11

   1 call line(s) in 1 file(s): ENV [SLOTPICK_TAGHINT="${TP}g$c #$p" SLOTPICK_DB=$db SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh $LET </dev/null 2>/dev/null]
           1 x /tmp/lane_six/launchlist-tN.sh
        e.g. /tmp/lane_six/launchlist-t21.sh:23

   1 call line(s) in 1 file(s): ENV [SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="crall #${S:0:20}" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh $LET </dev/null 2>/dev/null]
           1 x /tmp/lane_six/placer-rN-crall.sh
        e.g. /tmp/lane_six/placer-r37-crall.sh:38

   1 call line(s) in 1 file(s): ENV [SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_KIND=tests-lane SLOTPICK_TAGHINT="$t #$p check-tests-lane$hint" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh </dev/null 2>/dev/null]
           1 x /tmp/lane_six/tlplace/tlplace.sh
        e.g. /tmp/lane_six/tlplace/tlplace.sh:53

   1 call line(s) in 1 file(s): ENV [SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh 2>/dev/null]
           1 x /var/tmp/lane-nine/launch-when-free.sh
        e.g. /var/tmp/lane-nine/launch-when-free.sh:7

   1 call line(s) in 1 file(s): ENV [SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh "$I1" 2>/dev/null]
           1 x /var/tmp/lane-nine/bvq/tl-waves.sh
        e.g. /var/tmp/lane-nine/bvq/tl-waves.sh:74

   1 call line(s) in 1 file(s): ENV [] CALL [bash "$T/slotpick.sh" "$@" 2>"$T/err"]
           1 x /var/tmp/lane-nine/cand-pace/patch-fixture.py
        e.g. /var/tmp/lane-nine/cand-pace/patch-fixture.py:17

   1 call line(s) in 1 file(s): ENV [] CALL [bash "$T/slotpick.sh" 9 4 > "$T/pc.$i" 2>/dev/null]
           1 x /var/tmp/lane-nine/cand-pace/patch-fixture.py
        e.g. /var/tmp/lane-nine/cand-pace/patch-fixture.py:21

   1 call line(s) in 1 file(s): ENV [SLOTPICK_HOLD_OK=1] CALL [bash "$T/slotpick.sh" e 2>"$T/err"]
           1 x /var/tmp/lane-nine/cand-pace/patch-fixture.py
        e.g. /var/tmp/lane-nine/cand-pace/patch-fixture.py:32

   1 call line(s) in 1 file(s): ENV [SLOTPICK_HOLD_FALLBACK=1] CALL [bash "$T/slotpick.sh" e 2>"$T/err"]
           1 x /var/tmp/lane-nine/cand-pace/patch-fixture.py
        e.g. /var/tmp/lane-nine/cand-pace/patch-fixture.py:34
```
