# Who calls the slot picker, and how

Made 6 Dec 2026 14:39Z by `python3 train/bin/callers.py` over the live script folders (/var/tmp/example-lane/rr,
/var/tmp/lane_six, /tmp/lane_six, /var/tmp/lane-fleet, /var/tmp/lane-nine), plus two forms the search cannot see, added by hand.
**Lane 6 is asked to check this list against its own knowledge of who calls the picker: a caller missing here is the
failure the list exists to prevent.** `train/sched/tests/callers-test.sh` runs every form below with the engine deciding
through the real hand-over lines, hosts stubbed.

Why it exists: the first hand-over lines (in the live picker revision-171324feb since 6 Dec 12:10Z, inert without the flag)
accepted a slot from the engine only when it was among the call's arguments. Nearly every caller gives no arguments. With
the engine switched on, 12 of the 17 forms would have set it aside at their first pick, each leaving two pick lines in
the ledger. Found before any switch-on, by reading that line against these callers.

## Added by hand (the search does not match a picker path that holds a command substitution)

- `rr/slotdefault.sh` lines 16 and 26, sourced by 609 of the 628 `rr/queue-X-*.sh` scripts (the union launch
  `queue-X-l9union.sh`, the cover launches and every lane row that names no slot):
  `SLOTPICK_TAGHINT="$_sd_hint" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=$_sd_db SLOTPICK_HEAVY=$_sd_heavy bash "$(dirname "${BASH_SOURCE[0]}")/slotpick.sh" </dev/null`
  (no slot letters; DB 0 for the union queue, else 1; HEAVY 1 for cut pre-proofs and `--all` gated runs).
- The 19 `queue-X` scripts that do not source it take their slot from `L6_SLOT` set by their caller, or call another
  `queue-X` script; none calls the picker itself (checked by the search below).
- `rr/slot-mover.py` line 101 is found by the search as a Python call; its environment is set on lines 97 to 100:
  `SLOTPICK_HEAVY` 0 or 1, `SLOTPICK_LEDGER=/tmp/l6-slotmover-ledger.txt`, `SLOTPICK_HOLD_OK=1`, `SLOTPICK_DB=0` for a
  union row, `SLOTPICK_TAGHINT` for a priority row; no slot letters.

## Found by the search

```
files read that name slotpick.sh (scripts only; backups, tests, logs and staged copies left out): 1675

 767 call line(s) in 757 file(s): ENV [SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh </dev/null 2>/dev/null]
         530 x /tmp/lane_six/postcut-rows-N.sh
          80 x /tmp/lane_six/postcut-rows-Nb.sh
          29 x /tmp/lane_six/postcut-rows-Nc.sh
          12 x /tmp/lane_six/postcut-rows-Nt.sh
          11 x /tmp/lane_six/postcut-rows-Nd.sh
           7 x /tmp/lane_six/postcut-rows-NsN.sh
        e.g. /var/tmp/example-lane/rr/lp-pick.ordered.sh:12

  41 call line(s) in 41 file(s): ENV [SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh </dev/null 2>/dev/null]
           8 x /tmp/lane_six/placer-rN-N.sh
           4 x /tmp/lane_six/placer-rN-Nr.sh
           4 x /tmp/lane_six/placer-rN-Nn.sh
           3 x /tmp/lane_six/placer-rN-gapsN.sh
           2 x /tmp/lane_six/placer-rN-Nb.sh
           2 x /tmp/lane_six/placer-rN-Nt.sh
        e.g. /tmp/lane_six/placer-r37-15912.sh:26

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

   1 call line(s) in 1 file(s): ENV [SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh $LET </dev/null 2>/dev/null]
           1 x /tmp/lane_six/crall-when-settledN.sh
        e.g. /tmp/lane_six/crall-when-settled2.sh:8

   1 call line(s) in 1 file(s): ENV [SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh g a c b d h i p x </dev/null 2>/dev/null]
           1 x /tmp/lane_six/crall-when-settled.sh
        e.g. /tmp/lane_six/crall-when-settled.sh:8

   1 call line(s) in 1 file(s): ENV [SLOTPICK_TAGHINT="$old #$p" SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh $LET </dev/null 2>/dev/null]
           1 x /tmp/lane_six/relaunch-tN-special.sh
        e.g. /tmp/lane_six/relaunch-t21-special.sh:22

   1 call line(s) in 1 file(s): ENV [SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh $I2 </dev/null 2>/dev/null]
           1 x /tmp/lane_six/iNrows-N.sh
        e.g. /tmp/lane_six/i2rows-0931.sh:11

   1 call line(s) in 1 file(s): ENV [SLOTPICK_TAGHINT="${TP}g$c #$p" SLOTPICK_DB=$db SLOTPICK_HOLD_OK=1] CALL [bash slotpick.sh $LET </dev/null 2>/dev/null]
           1 x /tmp/lane_six/launchlist-tN.sh
        e.g. /tmp/lane_six/launchlist-t21.sh:23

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

## What the test covers (17 forms), on today's live picker file and on the fixed hand-over lines

```
===== today's live picker file (hand-over lines as installed 12:10Z) =====
/tmp/lane_six/lp.sh:10, 757 launcher files, lp-pick.ordered.sh:12 | SLOTPICK_TAGHINT=[private quotation omitted] SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
rr/lp-pick.ordered.sh:20 (the ordered launcher poll)       | SLOTPICK_WAITER_ID=[private quotation omitted] SLOTPICK_FASTPOLL_OK=1 SLOTPICK_TAGHINT=[private quotation omitted] SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
/tmp/lane_six/placer-r37-*.sh:26 (41 placers)                   | SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="l5tl15915m change-revision-c67283f2e" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'l'  exit 0 | bash alone: 'e'  exit 0 | SET ASIDE (reason=its answer 'e' is not one this picker gives to this call hint=l) | pick lines in the ledger: 2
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

picker under test: revision-171324feb (slotpick.sh.handover-on-revision-5e8767c58); engine revision-df0b4f376; 17 forms
CALLERS-TEST: FAIL

===== the fixed hand-over lines =====
/tmp/lane_six/lp.sh:10, 757 launcher files, lp-pick.ordered.sh:12 | SLOTPICK_TAGHINT=[private quotation omitted] SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
rr/lp-pick.ordered.sh:20 (the ordered launcher poll)       | SLOTPICK_WAITER_ID=[private quotation omitted] SLOTPICK_FASTPOLL_OK=1 SLOTPICK_TAGHINT=[private quotation omitted] SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/tmp/lane_six/placer-r37-*.sh:26 (41 placers)                   | SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="l5tl15915m change-revision-c67283f2e" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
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
/var/tmp/lane-nine/launch-when-free.sh:7 (bare, no hint)      | SLOTPICK_HOLD_OK=1 bash slotpick.sh
    answer 'e'  exit 0 | bash alone: 'e'  exit 0 | ACCEPTED | pick lines in the ledger: 1
/var/tmp/lane-nine/bvq/tl-waves.sh:74 (the letters as ONE quoted word) | SLOTPICK_HOLD_OK=1 bash slotpick.sh "h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e"
    answer 'j'  exit 0 | bash alone: 'j'  exit 0 | ACCEPTED | pick lines in the ledger: 1

picker under test: revision-ea3d55279 (slotpick.sh.handover2-on-revision-5e8767c58); engine revision-df0b4f376; 17 forms
CALLERS-TEST: PASS (every form accepted, one pick line each)
```
