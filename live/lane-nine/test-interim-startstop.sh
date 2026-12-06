#!/bin/bash
# test-interim-startstop.sh: fixture for interim-start.sh / interim-stop.sh with stub aws + bh.sh (no AWS or host change).
set -u; F=/var/tmp/lane-fleet; SS=${ISS_START:-$F/interim-start.sh}; ST=${ISS_STOP:-$F/interim-stop.sh}; T=$(mktemp -d /var/tmp/lane-nine/iss.XXXX); pass=0; fail=0
ok(){ if eval "$2"; then echo "PASS $1"; pass=$((pass+1)); else echo "FAIL $1"; fail=$((fail+1)); fi; }
mkdir -p $T/rr $T/fl/worker_a $T/bin; echo worker_a > $T/rr/SLOTPICK-AVOID; printf 'h worker_a-stopping-20261202T0100Z\ni l4owner-row alone\nzz other\n' > $T/rr/SLOT-EXCLUSIVE
echo 192.0.2.167 > $T/fl/worker_a/ip; echo '192.0.2.167 ssh-0720c8b PINNEDKEY' > $T/fl/worker_a/known_hosts; echo 'IP=192.0.2.167' > $T/l9own-hostselchain-par-l9.sh; cp $T/l9own-hostselchain-par-l9.sh $T/hostselchain-par-l9.sh; printf 'H=contact-9203cb@example.invalid\nX=192.0.2.139 Y=198.51.100.171 Z=192.0.2.167\n' > $T/l6file.sh; echo '192.0.2.167 ssh-0720c8b AAAAKEYBYTES' > $T/known_hosts-interim
printf '#!/bin/bash\necho "probe $*" >> %s/probe.log; [ ! -e %s/probe-fail ]\n' $T $T > $T/bin/probe
echo stopped > $T/state; echo "eipalloc-x None 127.0.0.1" > $T/eip
cat > $T/bin/aws <<A
#!/bin/bash
echo "aws \$*" >> $T/aws.log
case "\$*" in
  *describe-addresses*) cat $T/eip;;
  *associate-address*) echo "eipalloc-x i-00000000000000000 127.0.0.1" > $T/eip;;
  *start-instances*) echo running > $T/state;; *stop-instances*) echo stopped > $T/state;;
  *"wait instance-running"*|*"wait instance-stopped"*) ;;
  *PublicIpAddress*) echo 127.0.0.1;;
  *"State.Name,StateTransitionReason"*) echo "\$(cat $T/state) User initiated (2026-12-02 03:31:00 GMT)";;
  *State.Name*) cat $T/state;;
esac
A
cat > $T/bin/bh <<B
#!/bin/bash
echo "bh \$*" >> $T/bh.log
case "\$2" in pin) echo "\$3" > /dev/null; echo 127.0.0.1 > $T/fl/\$1/ip; echo "PIN ok";;
  run) case "\$3" in *setup-rampg*) printf 'rampg: RAMPG started\ndiskpg: started\nguard: started\nrampg-ready: yes\n';; *DETACHED-END*) cat $T/live 2>/dev/null; echo LIVE-READ-OK;; *SSH-OK*) [ -e $T/nossh ] || echo SSH-OK;; esac;; esac
B
printf '#!/bin/bash\necho "GREEN worker_a top=755 gw=0"\n' > $T/bin/check; chmod +x $T/bin/*
mkdir -p $T/sm; E="ISTART_SM=$T/sm ISTART_AWS=$T/bin/aws ISTART_BH=$T/bin/bh ISTART_RR=$T/rr ISTART_FL=$T/fl ISTART_CHECK=$T/bin/check ISTART_FILES='$T/hostselchain-par-l9.sh $T/l6file.sh $T/known_hosts-interim' ISTART_PROBE=$T/bin/probe ISTART_L6_CHANGES=$T/l6changes.md"
# A: dry run changes nothing
eval "$E bash $SS worker_a --dry-run" > $T/A 2>&1
ok "A dry: no start-instances, AVOID kept, files kept" '! grep -q start-instances $T/aws.log && grep -qx worker_a $T/rr/SLOTPICK-AVOID && grep -q 192.0.2.167 $T/hostselchain-par-l9.sh && grep -q "DRY would rewrite" $T/A'
# B: real run, IP changed, L6 file present -> pins, rewrites the L9 file, lists the L6 file, does NOT take rows
eval "ISTART_REWRITE=l9 $E bash $SS worker_a" > $T/B 2>&1; rcB=$?
ok "B starts the instance" 'grep -q start-instances $T/aws.log'
ok "B associates the Elastic IP BEFORE the start (while stopped)" '[ $(grep -n associate-address $T/aws.log | cut -d: -f1 | head -1) -lt $(grep -n start-instances $T/aws.log | cut -d: -f1 | head -1) ]'
ok "B moves the pinned key to the new IP (no console re-pin), strict probe, ip file updated (MED a)" '! grep -q " pin " $T/bh.log && grep -qx "127.0.0.1 ssh-0720c8b PINNEDKEY" $T/fl/worker_a/known_hosts && grep -q "probe $T/fl/worker_a/known_hosts 127.0.0.1" $T/probe.log && grep -qx 127.0.0.1 $T/fl/worker_a/ip'
ok "B rewrites the L9-owned file only" 'grep -q 127.0.0.1 $T/hostselchain-par-l9.sh && grep -q 192.0.2.167 $T/l6file.sh'
ok "B refuses to take rows while an L6 file names the old IP" '[ $rcB = 1 ] && grep -qx worker_a $T/rr/SLOTPICK-AVOID && grep -q "NOT REWRITTEN" $T/B'
# C (review HIGH 1): the RE-RUN after B's refusal: B's pin already wrote the new IP to the ip file, so only the pending marker
# makes this run still rewrite the L6 files (no reset of the ip file here: the real two-step flow)
ok "C pre: B left the ipmove-pending marker with the old IP and the ip file already new" 'grep -qx 192.0.2.167 $T/fl/worker_a/ipmove-pending && grep -qx 127.0.0.1 $T/fl/worker_a/ip'
echo stopped > $T/state
eval "ISTART_REWRITE=all $E bash $SS worker_a" > $T/C 2>&1; rcC=$?
ok "C rewrites the L6 file (default all, L6 OK)" 'grep -q 127.0.0.1 $T/l6file.sh && ls $T/l6file.sh.bak-ip-* >/dev/null'
ok "C whole-token only: 192.0.2.139 and 198.51.100.171 untouched, both 192.0.2.167 tokens moved" 'grep -q "X=192.0.2.139 Y=198.51.100.171 Z=127.0.0.1" $T/l6file.sh && grep -q "H=contact-584ba2@example.invalid" $T/l6file.sh'
ok "C known_hosts: host field moved, key bytes kept, strict probe run" 'grep -qx "127.0.0.1 ssh-0720c8b AAAAKEYBYTES" $T/known_hosts-interim && grep -q "probe $T/known_hosts-interim 127.0.0.1" $T/probe.log'
ok "C one line in L6 CHANGES naming files and counts" 'grep -q "one-time IP move worker_a 192.0.2.167 -> 127.0.0.1: .*l6file.sh:2 known_hosts-interim:1" $T/l6changes.md'
ok "C takes rows: AVOID and its stopping row cleared; another lane's exclusive row on its slot i kept (HIGH 4)" '[ $rcC = 0 ] && ! grep -qx worker_a $T/rr/SLOTPICK-AVOID && ! grep -q "^h " $T/rr/SLOT-EXCLUSIVE && grep -q "^i l4owner-row" $T/rr/SLOT-EXCLUSIVE && grep -q "^zz " $T/rr/SLOT-EXCLUSIVE'
ok "C clears the pending marker once every file is done" '[ ! -e $T/fl/worker_a/ipmove-pending ]'
ok "C prints minutes start->rows and a stamp per stage" 'grep -q "TAKING ROWS worker_a: [0-9]* min" $T/C && [ $(grep -c "^\[..:..:..Z\]" $T/C) -ge 8 ]'
# P: a failed strict probe restores every rewritten file and refuses rows
cp $T/l6file.sh.bak-ip-* $T/l6file.sh 2>/dev/null; echo '192.0.2.167 ssh-0720c8b PINNEDKEY' > $T/fl/worker_a/known_hosts; printf 'H=contact-9203cb@example.invalid\n' > $T/l6file.sh; echo '192.0.2.167 ssh-0720c8b AAAAKEYBYTES' > $T/known_hosts-interim; echo 'IP=192.0.2.167' > $T/hostselchain-par-l9.sh
echo 192.0.2.167 > $T/fl/worker_a/ip; echo stopped > $T/state; echo worker_a >> $T/rr/SLOTPICK-AVOID; touch $T/probe-fail
eval "$E bash $SS worker_a" > $T/P 2>&1; rcP=$?; rm -f $T/probe-fail
ok "P probe fail: files restored to the old IP, rows refused" '[ $rcP = 1 ] && grep -q 192.0.2.167 $T/l6file.sh && grep -q "^192.0.2.167 " $T/known_hosts-interim && grep -qx worker_a $T/rr/SLOTPICK-AVOID'
# D: an unhealthy RAM PG stops before taking rows
sed -i 's/rampg-ready: yes/rampg-ready: NO/' $T/bin/bh; echo worker_a >> $T/rr/SLOTPICK-AVOID
eval "$E bash $SS worker_a" > $T/D 2>&1; rcD=$?
ok "D unhealthy RAM PG: not taking rows" '[ $rcD = 1 ] && grep -qx worker_a $T/rr/SLOTPICK-AVOID'
# E: stop, dry: lists live rows, no stop-instances
echo row-a-h > $T/live; : > $T/aws.log
S="ISTOP_SM=$T/sm ISTOP_FL=$T/fl ISTOP_AWS=$T/bin/aws ISTOP_BH=$T/bin/bh ISTOP_RR=$T/rr ISTOP_POLL_S=1"
grep -v worker_a $T/rr/SLOTPICK-AVOID > $T/x; mv $T/x $T/rr/SLOTPICK-AVOID
eval "$S bash $ST worker_a --dry-run" > $T/E 2>&1
ok "E dry stop: lists the live row, no avoid, no stop-instances" 'grep -q "live rows: 1 (row-a-h)" $T/E && ! grep -qx worker_a $T/rr/SLOTPICK-AVOID && ! grep -q stop-instances $T/aws.log'
# F: real stop, idle host -> avoid first, then stop, state read back
: > $T/live; echo running > $T/state
eval "$S bash $ST worker_a" > $T/F 2>&1; rcF=$?
ok "F avoids first, then stops (never terminate), reads back state + time" '[ $rcF = 0 ] && grep -qx worker_a $T/rr/SLOTPICK-AVOID && grep -q "^h " $T/rr/SLOT-EXCLUSIVE && grep -q stop-instances $T/aws.log && ! grep -q terminate $T/aws.log && grep -q "stopped User initiated" $T/F'
# G: a RUNNING host without its EIP is never associated (would drop live ssh): WARN only
echo running > $T/state; echo "eipalloc-x None 127.0.0.1" > $T/eip; : > $T/aws.log; sed -i 's/rampg-ready: NO/rampg-ready: yes/' $T/bin/bh
eval "$E bash $SS worker_a" > $T/G 2>&1
ok "G running host: no associate-address, WARN printed" '! grep -q associate-address $T/aws.log && grep -q "WARN: Elastic IP 127.0.0.1 not associated" $T/G'
# H: the stop associates the EIP after the instance is stopped
echo running > $T/state; echo "eipalloc-x None 127.0.0.1" > $T/eip; : > $T/aws.log; : > $T/live
eval "$S bash $ST worker_a" > $T/H 2>&1
ok "H stop associates the EIP after stop-instances" '[ $(grep -n associate-address $T/aws.log | cut -d: -f1 | head -1) -gt $(grep -n stop-instances $T/aws.log | cut -d: -f1 | head -1) ] && grep -q "associated while stopped" $T/H'
# K (review HIGH 2): the script's real guard line, run under bash -c (as ssh runs it) with a stand-in guard: first "started"
# (no self-match on the bash -c text), then "already running" (it really finds the guard)
mkdir -p $T/tools; printf '#!/bin/bash\nsleep 30\n' > $T/tools/rampg-guard.sh
gl=$(sed -n '/GS=rampg-guard.sh/,/START FAILED/p' $SS | sed 's/   # review HIGH 2.*//')
k1=$(T=$T/tools bash -c "T=$T/tools; $gl" 2>&1); k2=$(bash -c "T=$T/tools; $gl" 2>&1); pkill -f "$T/tools/rampg-guard.sh" 2>/dev/null
ok "K guard: starts when absent (no self-match), then reports already running" '[ "$k1" = "guard: started" ] && [ "$k2" = "guard: already running" ]'
# L (review HIGH 3): rows that ec2-stop-started.sh refuses: one stop round at the cap, then a final verdict, never a stop-instances
echo running > $T/state; echo row-q-h > $T/live; : > $T/aws.log; printf '#!/bin/bash\necho "REFUSE not started"\n' > $T/rr/ec2-stop-started.sh
eval "$S ISTOP_GRACE_S=1 timeout 60 bash $ST worker_a --cap-min 0" > $T/L 2>&1; rcL=$?
ok "L cap: one stop round, then STOP verdict, no stop-instances, no endless loop" '[ $rcL = 1 ] && grep -q "rows still live after the cap stop" $T/L && ! grep -q stop-instances $T/aws.log && [ $(grep -c "REFUSE not started" $T/L) = 1 ]'
# M (MED b): a failed EIP lookup dies before any start
echo stopped > $T/state; cp $T/bin/aws $T/bin/aws.ok; sed -i 's#\*describe-addresses\*) cat#*describe-addresses*) echo "An error occurred (RequestLimitExceeded)" >\&2; exit 255; cat#' $T/bin/aws; : > $T/aws.log
eval "$E bash $SS worker_a" > $T/M 2>&1; rcM=$?; cp $T/bin/aws.ok $T/bin/aws
ok "M failed EIP lookup: STOP, no start-instances" '[ $rcM = 1 ] && grep -q "describe-addresses failed" $T/M && ! grep -q start-instances $T/aws.log'
# N (MED c): a second start/stop of the same host while one holds the lock is refused
exec 7>$T/fl/worker_a/.startstop.lock; flock -n 7; : > $T/aws.log
eval "$E bash $SS worker_a" > $T/N 2>&1; rcN=$?; exec 7>&-
ok "N concurrent run on the same host refused, no AWS change" '[ $rcN = 1 ] && grep -q "holds .*startstop.lock" $T/N && ! grep -qE "start-instances|associate-address" $T/aws.log'
# Q (XO 3 Dec): a verified stop writes HOST-STOPPED-<host>; a start removes it only once the host answers ssh; dry run keeps it
rm -f $T/sm/*; : > $T/live; echo running > $T/state; echo "eipalloc-x i-00000000000000000 127.0.0.1" > $T/eip; : > $T/aws.log
eval "$S bash $ST worker_a" > $T/Q1 2>&1
ok "Q1 stop writes HOST-STOPPED-worker_a after the stopped read-back" '[ -s $T/sm/HOST-STOPPED-worker_a ] && grep -q "wrote $T/sm/HOST-STOPPED-worker_a" $T/Q1'
eval "$E bash $SS worker_a --dry-run" > $T/Q2 2>&1
ok "Q2 dry start keeps the marker (prints what it would do)" '[ -e $T/sm/HOST-STOPPED-worker_a ] && grep -q "3b DRY would remove" $T/Q2'
touch $T/nossh; echo running > $T/state; eval "$E bash $SS worker_a" > $T/Q3 2>&1; rm -f $T/nossh
ok "Q3 start with no ssh answer keeps the marker (WARN)" '[ -e $T/sm/HOST-STOPPED-worker_a ] && grep -q "3b WARN" $T/Q3'
echo running > $T/state; eval "$E bash $SS worker_a" > $T/Q4 2>&1
ok "Q4 start removes the marker once the host answers ssh" '[ ! -e $T/sm/HOST-STOPPED-worker_a ] && grep -q "3b worker_a answers ssh: removed" $T/Q4'
echo "RESULT pass=$pass fail=$fail ($T)"; [ $fail = 0 ]
