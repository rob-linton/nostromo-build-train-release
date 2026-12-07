#!/bin/bash
# callers-test.sh [patched picker file]: every form in which the live scripts call rr/slotpick.sh, run with the engine
# DECIDING through the real hand-over lines (rr/SCHED-V3-ON present), hosts stubbed. One line per form: the call, the
# answer, whether the hand-over lines ACCEPTED the engine's answer or SET THE ENGINE ASIDE, and how many pick lines the
# call left in the ledger (two would mean the engine and the bash picker both started a row).
# The forms are copied from the callers' own lines (file and line in each case; the census is docs/CALLERS.md, made by
# train/bin/callers.py). A caller missing from this list is the failure this test exists to prevent: lane 6 checks it.
# Default picker: the fixed hand-over lines (slotpick.sh.install2-on-000000000000). Give slotpick.sh.handover-on-97b3c0d2 to
# see today's live file (598d9a4ecd1a): its bare forms are set aside. Exit 0 = every form accepted with the bash picker's own
# answer, and every `refuse` row (an engine answering a slot outside what the caller may be given) refused.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
PICKER=${1:-$HERE/../slotpick.sh.install2-on-000000000000}; ENG=${SCHED_V3_ENGINE:-$HERE/../pick.py}; bad=0; n=0
I1="h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e"; I2="l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g"; LET="b c d"
fresh() { D=$T/$1; mkfix "$D"; for x in $I1; do mk "$D" worker_a $x none; done; for x in $I2; do mk "$D" worker_b $x none; done
  cp "$PICKER" "$D/slotpick.sh"; : > "$D/SCHED-V3-TESTMODE"; : > "$D/PICKER-ORDERED"; export SCHED_V3_ENGINE=$ENG
  sha256sum "$ENG" | cut -d' ' -f1 > "$D/SCHED-V3-ON"; unset SLOTPICK_HOLD_OK SLOTPICK_TAGHINT SLOTPICK_DB SLOTPICK_HEAVY SLOTPICK_WAITER_ID SLOTPICK_FASTPOLL_OK SLOTPICK_KIND; }
# form '<who: file:line>' '<the call as written>' [ledger file name, when the caller names its own]: the call is run by
# `eval` in the fixture dir, twice: in one fixture with the flag removed (the bash picker alone: the expected answer),
# and in a fresh twin with the engine deciding.
# SETUP (optional): shell text run inside each fresh fixture dir before the call (control files, host loads); cleared after use.
# WANT (optional): the number of pick lines expected (default 1; 0 for a form whose right answer is a hold).
SETUP=; WANT=1
form() { local who=$1 call=$2 lname=${3:-ledger} out rc verdict picks ref refrc; n=$((n + 1))
  fresh ref$n; rm -f "$D/SCHED-V3-ON"; [ -z "$SETUP" ] || (cd "$D" && eval "$SETUP"); ref=$(cd "$D" && eval "$call" 2> "$D/err"); refrc=$?
  fresh f$n; [ -z "$SETUP" ] || (cd "$D" && eval "$SETUP"); out=$(cd "$D" && eval "$call" 2> "$D/err"); rc=$?
  if [ -e "$D/SCHED-V3-ON" ] && [ ! -e "$D/sched-v3-fallback.log" ]; then verdict=ACCEPTED; else verdict="SET ASIDE ($(cut -d' ' -f3- "$D/sched-v3-fallback.log" 2>/dev/null | cut -c1-70))"; bad=1; fi
  picks=$(grep -cE '^[a-z0-9]{1,2} [0-9]{10}$' "$D/$lname" 2>/dev/null); [ "${picks:-0}" = "$WANT" ] || bad=1
  [ "$verdict" != ACCEPTED ] || { [ "$out" = "$ref" ] && [ "$rc" = "$refrc" ]; } || { verdict="$verdict BUT NOT THE BASH PICKER'S ANSWER"; bad=1; }
  printf '%-58s | %s\n    answer %-4s exit %s | bash alone: %-4s exit %s | %s | pick lines in the ledger: %s\n' "$who" "$call" "'${out}'" "$rc" "'${ref}'" "$refrc" "$verdict" "${picks:-0}"; SETUP=; WANT=1; }
# refuse '<who>' '<the call>' '<a slot OUTSIDE what this caller may be given>': the same call with an engine that answers that
# slot. The hand-over lines must set the engine aside and the bash picker must answer, with one pick line (the bash picker's).
refuse() { local who=$1 call=$2 wrong=$3 out rc ref verdict picks; n=$((n + 1))
  fresh ref$n; rm -f "$D/SCHED-V3-ON"; [ -z "$SETUP" ] || (cd "$D" && eval "$SETUP"); ref=$(cd "$D" && eval "$call" 2> "$D/err")
  fresh f$n; [ -z "$SETUP" ] || (cd "$D" && eval "$SETUP"); printf 'print("%s")\n' "$wrong" > "$D/fake.py"; sha256sum "$D/fake.py" | cut -d' ' -f1 > "$D/SCHED-V3-ON"
  out=$(cd "$D" && SCHED_V3_ENGINE="$D/fake.py" eval "$call" 2> "$D/err"); rc=$?; picks=$(grep -cE '^[a-z0-9]{1,2} [0-9]{10}$' "$D/ledger" 2>/dev/null)
  if [ ! -e "$D/SCHED-V3-ON" ] && grep -q "is not one this picker gives" "$D/sched-v3-fallback.log" 2>/dev/null && [ "$out" = "$ref" ] && [ "$out" != "$wrong" ] && [ "${picks:-0}" = 1 ]; then verdict="REFUSED, as it must be: the engine is set aside, the bash picker answers"
  else verdict="NOT REFUSED: a slot outside the caller's set got through"; bad=1; fi
  printf '%-58s | %s\n    an engine answering %-4s -> answer %-4s exit %s | bash alone: %-4s | %s | pick lines: %s\n' "$who" "$call" "'$wrong'" "'${out}'" "$rc" "'${ref}'" "$verdict" "${picks:-0}"; SETUP=; }
RRp=.    # the callers run in rr/ or name it by an absolute path; here the fixture dir stands for rr/
form '/tmp/lane_six/lp.sh:10, 757 launcher files, lp-pick.ordered.sh:12' 'SLOTPICK_TAGHINT="l5t15000 #85000" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
form 'rr/lp-pick.ordered.sh:20 (the ordered launcher poll)' 'SLOTPICK_WAITER_ID="l5t15000 #85000|4242" SLOTPICK_FASTPOLL_OK=1 SLOTPICK_TAGHINT="l5t15000 #85000" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
form '/tmp/lane_six/placer-r37-*.sh:26 (41 placers)' 'SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="l5tl15915m #85915" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
# two forms that appeared after the census of 6 Dec (callers.py, 7 Dec 21:51Z): lane 6's tests-lane placer and a placer with letters
form '/tmp/lane_six/tlplace/tlplace.sh:22 (the tests-lane placer of 7 Dec: outside the ordered list, kind tests-lane)' 'SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_KIND=tests-lane SLOTPICK_TAGHINT="l5tl15915m #85915 check-tests-lane" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
# named forms lane 6 asked for when it re-checked the tables (7 Dec 04:04Z): each calls through a form above, but its
# class comes from a tag line written today, so each runs with that line present and a class-5 waiter already listed.
SETUP='echo tag:crcon > class-release.txt; printf "l5t15000 #85000|$$\\t5\\t%s\\t%s\\t$$\\t0\\tl5t15000 #85000\\n" "$(( $(date +%s) - 600 ))" "$(date +%s)" > w.tsv'
form '/tmp/lane_six/cutready-nonbackend.sh via slotdefault.sh (a pre-cut non-backend group, class 1 by tag:crcon)' 'SLOTPICK_TAGHINT="queue-X-gaterow.sh 9d570c945c765a2b2c5a5339a0c9f88d151556b8 crcon scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null'
SETUP='echo tag:crfe > class-release.txt; printf "l5t15000 #85000|$$\\t5\\t%s\\t%s\\t$$\\t0\\tl5t15000 #85000\\n" "$(( $(date +%s) - 600 ))" "$(date +%s)" > w.tsv'
form '/tmp/lane_six/cutready-nonbackend.sh:49 (the pre-cut frontend row: crfe in the hint through L6_TAGSFX, class 1 by tag:crfe)' 'SLOTPICK_TAGHINT="queue-X-fe.sh full 9d570c945c765a2b2c5a5339a0c9f88d151556b8 crfe  " SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null'
SETUP='echo tag:l9lic15423 > class-onething.txt; printf "l5t15000 #85000|$$\\t5\\t%s\\t%s\\t$$\\t0\\tl5t15000 #85000\\n" "$(( $(date +%s) - 600 ))" "$(date +%s)" > w.tsv'
form '/tmp/lane_six/lp.sh pick for the licence row (hint "l9lic15423 #85423", class 3 by tag:l9lic15423)' 'SLOTPICK_TAGHINT="l9lic15423 #85423" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
SETUP='echo tag:cover15972g > class-release.txt; printf "l5t15000 #85000|$$\\t5\\t%s\\t%s\\t$$\\t0\\tl5t15000 #85000\\n" "$(( $(date +%s) - 600 ))" "$(date +%s)" > w.tsv'
form 'rr/autocover.sh via slotdefault.sh for #85972 (class 1 by tag:cover15972g)' 'SLOTPICK_TAGHINT="queue-X-gaterow.sh 9d570c945c765a2b2c5a5339a0c9f88d151556b8 cover15972g0dac scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null'
# two more forms from the census of the install day (callers.py, 7 Dec 03:13Z):
form '/tmp/lane_six/tlplace/tlplace.sh:53 once the whole-crate switch is on (the hint gains the word wcready)' 'SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_KIND=tests-lane SLOTPICK_TAGHINT="l5tl15915m #85915 check-tests-lane wcready" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
form '/tmp/lane_six/rcpt-move.sh:10 (a one-gate row on main: hint "<tag> #main", no database)' 'SLOTPICK_TAGHINT="l6rcpt #main" SLOTPICK_DB=0 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
form '/tmp/lane_six/placer-r37-crall.sh:38 (a placer that names its letters)' "SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT=\"crall #6728874e3d31d8e4bec2\" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh $LET </dev/null"
form 'rr/slotdefault.sh:16,26 (609 queue-X scripts), light row' 'SLOTPICK_TAGHINT="queue-X-gaterow.sh 9d570c945c765a2b2c5a5339a0c9f88d151556b8 cover15000g0dac scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null'
form 'rr/slotdefault.sh:16,26, heavy row (cut pre-proof, --all)' 'SLOTPICK_TAGHINT="queue-X-cut33pp.sh abc" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 bash "$PWD/slotpick.sh" </dev/null'
form 'rr/slotdefault.sh via queue-X-l9union.sh (the union launch)' 'SLOTPICK_TAGHINT="queue-X-l9union.sh 15000 abc" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null'
form 'rr/slot-mover.py:101, light row, its own ledger' 'SLOTPICK_HEAVY=0 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 bash "$PWD/slotpick.sh" </dev/null' mover-ledger
form 'rr/slot-mover.py:101, heavy row' 'SLOTPICK_HEAVY=1 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 bash "$PWD/slotpick.sh" </dev/null' mover-ledger
form 'rr/slot-mover.py:99-101, a union row with its hint' 'SLOTPICK_HEAVY=0 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=0 SLOTPICK_TAGHINT="l9unionc15000-5643b53b" bash "$PWD/slotpick.sh" </dev/null' mover-ledger
form '/var/tmp/lane-nine/union-check.sh:106 (the union probe, letters given)' 'SLOTPICK_TAGHINT="queue-X-l9union.sh 15000 lab" SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash $RRp/slotpick.sh 1b 1c m u </dev/null'
form 'rr/launch-covers-*.sh:10-11, rr/pp-loop.sh:19 (one host'"'"'s letters)' "bash slotpick.sh $I2 </dev/null"
form 'rr/pp-loop2.sh:40 (heavy, L6_PP_SLOTS unset)' 'SLOTPICK_HEAVY=1 bash slotpick.sh ${L6_PP_SLOTS:-} </dev/null'
form '/tmp/lane_six/postcut-rows-454.sh:30 (a letter list)' 'SLOTPICK_TAGHINT="l5t15000 #85000" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh 1c 1d d b e z g p x r 1e j a i c k f s q h 1b y </dev/null'
form '/tmp/lane_six/postcut-heldq.sh:9 (heavy flag, one host)' "SLOTPICK_TAGHINT=\"l5t15000 #85000\" SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh $I2 </dev/null"
form '/tmp/lane_six/crall-when-settled2.sh:8, relaunch-t21-special.sh:22, launchlist-t21.sh:23' "SLOTPICK_HOLD_OK=1 bash slotpick.sh $LET </dev/null"
# the pre-cut whole-suite launcher as lane 6 changed it on 7 Dec 03:06:04Z (crall-when-settled2.sh 72ad8da4): a hint
# "crall-<sha8> <sha40>" that the class file line "tag:crall-" makes a class-1 waiter; it polls once a minute, holds no
# waiter id between polls and sets no SLOTPICK_FASTPOLL_OK. Run with that class line present, and behind another waiter.
SETUP='echo tag:crall- > class-release.txt'
form '/tmp/lane_six/crall-when-settled2.sh:8 since 7 Dec (class 1 by tag:crall-, letters given)' "SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT=\"crall-5643b53b 1869ed32b4826275fd9c50351484619414dac3e0\" bash slotpick.sh $LET </dev/null"
SETUP='echo tag:crall- > class-release.txt; printf "l5t15000 #85000|$$\t5\t%s\t%s\t$$\t0\tl5t15000 #85000\n" "$(( $(date +%s) - 600 ))" "$(date +%s)" > w.tsv'
form '  the same call with a class-5 waiter already in the list (class 1 goes first)' "SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT=\"crall-5643b53b 1869ed32b4826275fd9c50351484619414dac3e0\" bash slotpick.sh $LET </dev/null"
SETUP='echo tag:crall- > class-release.txt; printf "queue-X-l9union.sh 15000 abc|$$\t0\t%s\t%s\t$$\t0\tqueue-X-l9union.sh 15000 abc\n" "$(( $(date +%s) - 60 ))" "$(date +%s)" > w.tsv'; WANT=0
form '  the same call behind a class-0 union waiter (it must wait: HOLD, no pick)' "SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT=\"crall-5643b53b 1869ed32b4826275fd9c50351484619414dac3e0\" bash slotpick.sh $LET </dev/null"
form '/var/tmp/lane-nine/launch-when-free.sh:7 (bare, no hint)' 'SLOTPICK_HOLD_OK=1 bash slotpick.sh'
form '/var/tmp/lane-nine/bvq/tl-waves.sh:74 (the letters as ONE quoted word)' "SLOTPICK_HOLD_OK=1 bash slotpick.sh \"$I1\""
# ---- forms that restrict the slots through the ENVIRONMENT, not through letters (lane 6's check of the census, 7 Dec) ----
BI1="j k q r s y z e f"; BI2="l m o t u v w 3 4 5 6 7 8 9 2b 2d 2e 2f"
form '/tmp/lane_six/launch-bat277.sh:5, rerun-bat277-i1.sh:4, launch-c4g.sh:5 (a proof for worker_a: its slots as BOTH heavy lists)' "SLOTPICK_TAGHINT=\"queue-X-bat277.sh bat277 x\" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS=\"$BI1\" SLOTPICK_HEAVY_OK=\"$BI1\" bash \"\$PWD/slotpick.sh\" </dev/null"
refuse '  the same call, an engine that answers a slot on the OTHER host' "SLOTPICK_TAGHINT=\"queue-X-bat277.sh bat277 x\" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS=\"$BI1\" SLOTPICK_HEAVY_OK=\"$BI1\" bash \"\$PWD/slotpick.sh\" </dev/null" l
form '/tmp/lane_six/launch-bat277.sh:5, launch-c4g.sh:6 (the proof for worker_b)' "SLOTPICK_TAGHINT=\"queue-X-gaterow.sh c4g 15625\" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS=\"$BI2\" SLOTPICK_HEAVY_OK=\"$BI2\" bash \"\$PWD/slotpick.sh\" </dev/null"
refuse '  the same call, an engine that answers a slot on the OTHER host' "SLOTPICK_TAGHINT=\"queue-X-gaterow.sh c4g 15625\" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS=\"$BI2\" SLOTPICK_HEAVY_OK=\"$BI2\" bash \"\$PWD/slotpick.sh\" </dev/null" j
form '/tmp/lane_six/launch-lkheal15643b.sh:7 (the heavy split: a FIPS build on the heavy slots)' "SLOTPICK_TAGHINT=\"queue-X-gaterow.sh abc cover15643lkh2 scripts/x.sh\" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS='h i p x a b c d g' SLOTPICK_HEAVY_OK='j k q r s y z e f' bash \"\$PWD/slotpick.sh\" </dev/null"
refuse '  the same call, an engine that answers a light slot outside both lists' "SLOTPICK_TAGHINT=\"queue-X-gaterow.sh abc cover15643lkh2 scripts/x.sh\" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS='h i p x a b c d g' SLOTPICK_HEAVY_OK='j k q r s y z e f' bash \"\$PWD/slotpick.sh\" </dev/null" m
# ---- rr/SLOT-EXCLUSIVE: a reserved slot is never handed out, letters or no letters (1e, 2e, 2f are retired; the 3x slots are the terminated third host) ----
SETUP='printf "1e retired\n2e retired\n2f retired\n3a worker_c\n" > SLOT-EXCLUSIVE'
form 'any bare caller while rr/SLOT-EXCLUSIVE names 1e 2e 2f 3a' 'SLOTPICK_TAGHINT="l5t15000 #85000" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
SETUP='printf "1e retired\n2e retired\n2f retired\n3a worker_c\n" > SLOT-EXCLUSIVE'
refuse '  the same call, an engine that answers the retired slot' 'SLOTPICK_TAGHINT="l5t15000 #85000" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null' 2e
SETUP='printf "1e retired\n2e retired\n2f retired\n3a worker_c\n" > SLOT-EXCLUSIVE'
refuse '  a caller that NAMES the retired slot among its letters, same engine' 'SLOTPICK_HOLD_OK=1 bash slotpick.sh 2e 2d 9 </dev/null' 2e
# ---- rr/SLOTPICK-AVOID-DB.d/rampg-<host> (written by rr/rampg-avoid-sync.sh): honoured for a row with SLOTPICK_DB=1, not for DB=0 ----
SETUP='mkdir -p SLOTPICK-AVOID-DB.d; echo worker_a > SLOTPICK-AVOID-DB.d/rampg-worker_a'
form 'a DB row (SLOTPICK_DB=1) while worker_a is flagged by the database guard' 'SLOTPICK_TAGHINT="l5t15000 #85000" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
SETUP='mkdir -p SLOTPICK-AVOID-DB.d; echo worker_a > SLOTPICK-AVOID-DB.d/rampg-worker_a'
refuse '  the same call, an engine that answers a slot on the flagged host' 'SLOTPICK_TAGHINT="l5t15000 #85000" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null' b
SETUP='mkdir -p SLOTPICK-AVOID-DB.d; echo worker_a > SLOTPICK-AVOID-DB.d/rampg-worker_a'
form 'a union row (SLOTPICK_DB=0) under the same flag: the flag does not apply' 'SLOTPICK_TAGHINT="queue-X-l9union.sh 15000 abc" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null'
# ---- holds: the answer is HOLD (or nothing), and it must be accepted as that, with no pick line ----
SETUP='hl "$PWD" worker_a 95.0; hl "$PWD" worker_b 96.0'; WANT=0
form 'rr/slotdefault.sh:16 while every host is over the load hold (the launcher then waits SLOTPICK_HOLD_SLEEP_S and asks again)' 'SLOTPICK_TAGHINT="queue-X-gaterow.sh abc cover15000g0dac scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null'
SETUP='hl "$PWD" worker_a 95.0; hl "$PWD" worker_b 96.0'; WANT=0
form 'a caller that does not ask for the word HOLD (no SLOTPICK_HOLD_OK), same state' "bash slotpick.sh $I2 </dev/null"
SETUP='hl "$PWD" worker_a 95.0; hl "$PWD" worker_b 96.0'
form 'a caller with SLOTPICK_HOLD_FALLBACK=1 over the hold (it is given a slot anyway)' "SLOTPICK_HOLD_FALLBACK=1 bash slotpick.sh $LET </dev/null"
# ---- the other settings callers pass by environment ----
form 'rr/guest-intake.py:222, lane-nine/launch-missing.sh:36, union-wait-child.sh (SLOTPICK_HOLD_WAIT_S and HOLD_SLEEP_S are read by slotdefault.sh, not by the picker; the picker call is the same)' 'SLOTPICK_HOLD_WAIT_S=0 SLOTPICK_HOLD_SLEEP_S=5 SLOTPICK_TAGHINT="queue-X-gaterow.sh abc guest15000 scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null'
form 'a caller that sets the pacing and scoring knobs and its own waiter pid and kind' 'SLOTPICK_COLD_MIN=30 SLOTPICK_COLD_MIN_WORKER_B=5 SLOTPICK_JOB_MIN=10 SLOTPICK_HOST_GAP_S=60 SLOTPICK_PICK_CHARGE=5 SLOTPICK_LOCK_WAIT=30 SLOTPICK_WAITER_PID=$$ SLOTPICK_KIND=tests-lane SLOTPICK_TAGHINT="l5tl15000 #85000" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
form 'a caller that names the host helper itself (SLOTPICK_BH)' 'SLOTPICK_BH="$PWD/bh.sh" SLOTPICK_TAGHINT="l5t15000 #85000" SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
# ---- the same pick many times (the observer, 7 Dec: a check that fails 1 time in 10 passes a table that asks once) ----
# The per-host proof form again, with the REAL engine: its answer (j) is the FIRST slot of that caller's list, the position
# at which the hand-over check of 15:02Z (a pipe into grep -q under pipefail) failed. CALLERS_REPEAT fresh fixtures.
rep=${CALLERS_REPEAT:-100}; okc=0; n=$((n + 1))
for i in $(seq 1 "$rep"); do fresh rep$i; o=$(cd "$D" && SLOTPICK_TAGHINT="queue-X-bat277.sh bat277 x" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="$BI1" SLOTPICK_HEAVY_OK="$BI1" bash "$D/slotpick.sh" </dev/null 2>/dev/null)
  [ "$o" = j ] && [ -e "$D/SCHED-V3-ON" ] && [ ! -e "$D/sched-v3-fallback.log" ] && okc=$((okc + 1)); rm -rf "$D"; done
[ "$okc" = "$rep" ] || bad=1
printf '%-58s | %s\n    %s of %s accepted with answer j (the first slot of the list), the engine never set aside\n' 'the per-host proof form, repeated in fresh fixtures' "the launch-bat277.sh:5 call, $rep times" "$okc" "$rep"
echo; echo "picker under test: $(sha256sum "$PICKER" | cut -c1-12) ($(basename "$PICKER")); engine $(sha256sum "$ENG" | cut -c1-12); $n forms"
[ $bad = 0 ] && echo "CALLERS-TEST: PASS (every form accepted with the bash picker's own answer; every out-of-set answer refused)" || echo "CALLERS-TEST: FAIL"; exit $bad
