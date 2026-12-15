#!/bin/bash
# test-load-sampler-pickread.sh: the load sampler's picker read (LOAD_SAMPLER_PICKREAD_EVERY, 11 Dec 2026). A fake host
# helper RUNS the real command locally against a made-up home folder per host (lock files, build folders, detached row
# scripts), so the command the sampler sends is executed, not matched. The oracle for "same meaning": the picker's own
# read (train/sched/pick.py RCMD) run on the same made-up home: every count equal, the holder's age equal to
# (now - since) / 60, the other lines byte for byte. No build host is reached; temporary folders only.
export LOAD_SAMPLER_HOSTS="worker_a worker_b"   # the fixtures use both hosts; the default (worker_b only) is checked below
set -u; H=$(cd "$(dirname "$0")/../bin/measure" && pwd); SCHED=$(cd "$(dirname "$0")/../sched" && pwd); fail=0
ok() { echo "PASS $1"; }; bad() { echo "FAIL $1"; fail=1; }
T=$(mktemp -d); P1=; trap 'kill $P1 2>/dev/null; rm -rf "$T"' EXIT
cat > $T/bh.sh <<'EOS'
#!/bin/bash
# fake of lane 9's bh.sh: <host> run '<cmd>'. The picker read runs for real under the host's made-up home; the sampler's
# own load command gets canned lines.
[ "$1" = worker_b ] && [ -e "$FAKE_DOWN2" ] && exit 255
case "$3" in
  "for x in "*"echo SLOT "*)
    [ -e "$FAKE_TRUNC" ] && { HOME=$FAKE_HOMES/$1 bash -c "$3" | grep -v SLOTPICK-READ-OK; exit 0; }
    HOME=$FAKE_HOMES/$1 TLWIN= bash -c "$3" ;;
  *) echo "LOAD 51.20 48.10 40.00 PSI 0.50 0.25 READS ls=0 vmstat=0 ssh=1"; echo "CPU busy=40 nice=3 iowait=1" ;;
esac
EOS
for h in worker_a worker_b; do mkdir -p $T/homes/$h/locks $T/homes/$h/review_lane/detached; done
H1=$T/homes/worker_a; H2=$T/homes/worker_b
printf 'HOLDER {"pid":1,"since_utc":"2026-12-11T00:00:00Z"}\nWAITING {"pid":2}\nNOTE not counted\n' > $H1/locks/BUILD-VM-IN-USE-B.lock
mkdir -p $H1/review_lane-b/remote-target-l6/debug/deps && touch $H1/review_lane-b/remote-target-l6/debug/deps/{x1,x2,x3}
printf 'WAITING {"pid":3}\n' > $H1/locks/BUILD-VM-IN-USE-C.lock                  # a waiter, no holder
printf 'HOLDER {"pid":4,"since_utc":"not a date"}\n' > $H2/locks/BUILD-VM-IN-USE-L.lock   # unparsable since: the host's own now
printf 'HOSTLOAD 33.5 96 4 31.25\n' > $H1/.slotpick-hostload                         # worker_a: the cached-load branch
for i in 1 2 3; do printf 'bash scripts/check-tests-lane.sh\n' > $H2/review_lane/detached/r$i.sh; done
echo DETACHED-END > $H2/review_lane/detached/r3.log; printf 'other row\n' > $H2/review_lane/detached/r4.sh   # worker_b: TLCOUNT 2, real vmstat
export FAKE_HOMES=$T/homes FAKE_DOWN2=$T/down2 FAKE_TRUNC=$T/trunc
start() { LOAD_SAMPLER_OUT=$T/$1/load.log LOAD_SAMPLER_BH=$T/bh.sh LOAD_SAMPLER_LOCK=$T/$1.lock LOAD_SAMPLER_EVERY=1 \
  LOAD_SAMPLER_SLOTS_worker_a="b c" LOAD_SAMPLER_SLOTS_worker_b="2 l" bash -c 'mkdir -p "$(dirname "$LOAD_SAMPLER_OUT")"; exec bash '"$H"'/load-sampler.sh forever' > $T/$1.out 2>&1 & P1=$!; }
waitf() { local i; for i in $(seq 1 60); do [ -s "$1" ] && return 0; sleep 0.25; done; return 1; }
# ---- off by default: no file, the load lines as before
start off; for i in $(seq 1 40); do [ "$(cat $T/off/load.log 2>/dev/null | grep -c .)" -ge 4 ] && break; sleep 0.25; done
kill $P1; wait $P1 2>/dev/null; P1=
[ "$(grep -c . $T/off/load.log)" -ge 4 ] && [ -z "$(ls $T/off | grep picker-read)" ] && ok "unset: the sampler writes no picker file (as before)" || bad "off: $(ls $T/off)"
# ---- on
t0=$(date +%s); touch $T/down2
LOAD_SAMPLER_PICKREAD_EVERY=1 start on; F1=$T/on/picker-read-worker_a.latest; F2=$T/on/picker-read-worker_b.latest
waitf $F1 && ok "on: worker_a's file appears" || bad "no worker_a file ($(cat $T/on.out))"
sleep 1.5; [ ! -e $F2 ] && ok "a host that does not answer gets no file" || bad "down host got a file"
rm $T/down2; waitf $F2 && ok "and gets one once it answers" || bad "no worker_b file after the host came back"
f1=$(cat $F1); t1=$(sed -n '1s/^SAMPLE v=1 host=worker_a t=\([0-9]*\)$/\1/p' $F1)
[ -n "$t1" ] && [ "$t1" -ge "$t0" ] && [ "$t1" -le "$(date +%s)" ] && ok "first line: SAMPLE v=1 host=<host> t=<epoch before the read>" || bad "header ($(head -n 1 $F1))"
sb=$(date -d 2026-12-11T00:00:00Z +%s)
[ "$(sed -n 2,3p $F1)" = "SLOT b 2 3 $sb"$'\n'"SLOT c 1 0 -" ] && ok "slot lines in the sampler's order: HOLDER+WAITING count, deps entries, since as an epoch (- with no holder)" || bad "slot lines ($(sed -n 2,3p $F1))"
[ "$(sed -n '4,$p' $F1)" = "HOSTLOAD 33.5 96 4 31.25"$'\n'"TLCOUNT 0"$'\n'"SLOTPICK-READ-OK" ] && ok "the rest verbatim: the cached load file, TLCOUNT, the closing line" || bad "rest ($(sed -n '4,$p' $F1))"
sed -n 2,3p $F2 | { read -r _ x c w s; read -r _ y d v u; [ "$x $c $w $s" = "2 0 0 -" ] && [ "$y $d $v" = "l 1 0" ] && [[ "$u" =~ ^[0-9]+$ ]] && [ "$u" -ge "$t0" ]; } \
  && ok "no lock file: count 0, no holder; an unparsable since: the host's own now, as the picker's read" || bad "worker_b slots ($(sed -n 2,3p $F2))"
grep -qE '^HOSTLOAD [0-9.]+ [0-9]+ [0-9]+ [0-9.]+$' $F2 && grep -qx 'TLCOUNT 2' $F2 && ok "the live branch: HOSTLOAD from /proc and vmstat, TLCOUNT of unfinished check-tests-lane rows (2)" || bad "worker_b rest ($(sed -n '4,$p' $F2))"
# ---- the oracle: the picker's own read on the same made-up home means the same
RC=$(python3 -I -c "
import importlib.util, sys
s = importlib.util.spec_from_file_location('p', '$SCHED/pick.py'); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
print(m.RCMD % 'b c')")
o=$(HOME=$H1 TLWIN= bash -c "$RC"); now=$(date +%s); f1=$(cat $F1)
exp="b 2 3 $(( (now - sb) / 60 ))"$'\n'"c 1 0 -1"$'\n'"$(sed -n '4,$p' $F1)"
[ "$o" = "$exp" ] && ok "the picker's own read (pick.py RCMD) on the same host: counts, deps, age (now - since) / 60 and the other lines all equal" || bad "oracle: picker read [$o] vs sample-derived [$exp]"
# ---- atomic: every read of the file while it is rewritten every second is a whole file
n=0; for i in $(seq 1 40); do x=$(cat $F1); [ "${x##*$'\n'}" = SLOTPICK-READ-OK ] && [ "${x%%$'\n'*}" != "$x" ] || n=$((n+1)); sleep 0.05; done
[ $n = 0 ] && ok "40 reads while the sampler rewrites it: every one a whole file" || bad "$n partial reads"
t2=$(sed -n '1s/.*t=//p' $F1); [ "$t2" -gt "$t1" ] && ok "the file is renewed (t $t1 then $t2)" || bad "not renewed ($t1 $t2)"
[ -z "$(ls -A $T/on | grep '\.tmp$')" ] || sleep 0.3; [ -z "$(ls -A $T/on | grep '\.tmp$')" ] && ok "no temporary file left between writes" || bad "temp files: $(ls -A $T/on)"
# ---- a read without the closing line writes nothing
touch $T/trunc; sleep 2.5; ta=$(sed -n '1s/.*t=//p' $F1); sleep 2.5; tb=$(sed -n '1s/.*t=//p' $F1); rm $T/trunc
[ "$ta" = "$tb" ] && [ "$(tail -n 1 $F1)" = SLOTPICK-READ-OK ] && ok "a read that does not end with SLOTPICK-READ-OK leaves the last good file (it then ages out at the picker)" || bad "truncated read wrote ($ta $tb)"
# ---- the load lines are unchanged with the picker read on
want='LOAD 51.20 48.10 40.00 PSI 0.50 0.25 READS ls=0 vmstat=0 ssh=1 CPU busy=40 nice=3 iowait=1 '
bl=$(awk -v w="$want" '{sub(/^[^ ]+ [^ ]+ /, ""); if ($0 != w) n++} END {print n + 0}' $T/on/load.log)
[ -s $T/on/load.log ] && [ "$bl" = 0 ] && ok "with the picker read on, every load line is the old form" || bad "load lines changed ($bl)"
# ---- after a kill the loops end themselves
kill $P1; wait $P1 2>/dev/null; P1=; sleep 3; m1=$(stat -c %Y.%s $F1 $F2 | tr '\n' ' '); a1=$(sed -n '1p' $F1 $F2 | tr '\n' ' '); sleep 3
[ "$(sed -n '1p' $F1 $F2 | tr '\n' ' ')" = "$a1" ] && ! pgrep -f "$T/bh.sh" >/dev/null && ok "after the sampler is killed its picker loops stop (no new file, no helper running)" || bad "loops still writing"
LOAD_SAMPLER_PICKREAD_EVERY=1 LOAD_SAMPLER_OUT=$T/z/load.log LOAD_SAMPLER_BH=$T/bh.sh LOAD_SAMPLER_LOCK=$T/z.lock LOAD_SAMPLER_EVERY=1 \
  bash -c 'mkdir -p '"$T"'/z; timeout 20 bash '"$H"'/load-sampler.sh 0' > $T/z.out 2>&1; rc=$?
[ $rc = 0 ] && grep -q "load sampler ended" $T/z.out && ok "a number of hours still ends by itself with the picker read on" || bad "hours form rc=$rc ($(cat $T/z.out))"
exit $fail
