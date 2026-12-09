#!/bin/bash
# test-load-sampler.sh: the load sampler as a service. `forever` has no end, one sampler runs at a time, a host that does
# not answer writes no line, and the lines keep the form the charge watch and the measure tools read. A fake host helper,
# temporary folders only: no build host is reached.
set -u; H=$(cd "$(dirname "$0")/../bin/measure" && pwd); fail=0
ok() { echo "PASS $1"; }; bad() { echo "FAIL $1"; fail=1; }
T=$(mktemp -d); trap 'kill $P1 2>/dev/null; rm -rf "$T"' EXIT; P1=
cat > $T/bh.sh <<'EOS'
#!/bin/bash
# fake of lane 9's bh.sh: <host> run '<cmd>'
[ "$1" = worker_b ] && [ -e "$FAKE_DOWN" ] && exit 255
echo "LOAD 51.20 48.10 40.00 PSI 0.50 0.25 READS ls=0 vmstat=0 ssh=1"; echo "NOISE not a line the sampler keeps"; echo "CPU busy=40 nice=3 iowait=1"
EOS
# in the background the sampler must BE the job's process (exec), or a kill of the job leaves the sampler running
bg() { export LOAD_SAMPLER_OUT=$T/out.log LOAD_SAMPLER_BH=$T/bh.sh LOAD_SAMPLER_LOCK=$T/lock LOAD_SAMPLER_EVERY=1 FAKE_DOWN=$T/down; exec bash $H/load-sampler.sh "$@"; }
run() { LOAD_SAMPLER_OUT=$T/out.log LOAD_SAMPLER_BH=$T/bh.sh LOAD_SAMPLER_LOCK=$T/lock LOAD_SAMPLER_EVERY=1 FAKE_DOWN=$T/down bash $H/load-sampler.sh "$@"; }
bg forever > $T/first.out 2>&1 & P1=$!
: >> $T/out.log
for i in $(seq 1 40); do [ "$(wc -l < $T/out.log)" -ge 4 ] && break; sleep 0.25; done
[ "$(wc -l < $T/out.log)" -ge 4 ] && kill -0 $P1 2>/dev/null && ok "forever: it samples both hosts and keeps going" || bad "forever ($(cat $T/first.out 2>/dev/null | tail -n 2))"
grep -q -E '^20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9:]{8}Z worker_a LOAD 51\.20 48\.10 40\.00 PSI 0\.50 0\.25 READS ls=0 vmstat=0 ssh=1 CPU busy=40 nice=3 iowait=1 $' $T/out.log && ! grep -q NOISE $T/out.log \
  && ok "the line keeps its form: time, host, LOAD three figures, PSI two, then the kept parts" || bad "line form ($(head -n 1 $T/out.log))"
timeout 15 bash -c "$(declare -f run); H=$H T=$T; run forever" > $T/second.out 2>&1; rc=$?   # with no lock it would run for ever: 124
[ $rc = 75 ] && grep -q "another one holds the lock" $T/second.out && ok "a second sampler does not start (exit 75) while the first runs" || bad "second sampler rc=$rc ($(tail -n 1 $T/second.out))"
n1=$(grep -c ' worker_a ' $T/out.log); n2=$(grep -c ' worker_b ' $T/out.log); d=$((n1 - n2)); [ $n1 -ge 2 ] && [ ${d#-} -le 1 ] && ok "the refused second wrote no line (hosts stay in step: $n1 and $n2)" || bad "hosts out of step $n1 $n2"
touch $T/down; sleep 2.5; a=$(grep -c ' worker_b ' $T/out.log); sleep 2.5; b=$(grep -c ' worker_b ' $T/out.log); c=$(grep -c ' worker_a ' $T/out.log)
[ $b -le $((a + 1)) ] && [ $c -gt $((n1 + 2)) ] && ok "a host that does not answer writes no line; the other host goes on" || bad "host down a=$a b=$b worker_a=$c"
kill $P1; wait $P1 2>/dev/null; P1=
bg forever > $T/third.out 2>&1 & P1=$!; sleep 1.5
kill -0 $P1 2>/dev/null && ok "after the first ends, the next one takes the lock and runs" || bad "third did not run ($(tail -n 1 $T/third.out))"
kill $P1 2>/dev/null; wait $P1 2>/dev/null; P1=
sleep 1.2; a=$(wc -l < $T/out.log); sleep 2.2; [ "$(wc -l < $T/out.log)" = "$a" ] && ok "nothing is left running by this test" || bad "a sampler is still writing after its kill"
LOAD_SAMPLER_OUT=$T/out2.log LOAD_SAMPLER_BH=$T/bh.sh LOAD_SAMPLER_LOCK=$T/lock2 LOAD_SAMPLER_EVERY=1 timeout 20 bash $H/load-sampler.sh 0 > $T/zero.out 2>&1; rc=$?
[ $rc = 0 ] && grep -q "load sampler ended" $T/zero.out && ok "a number of hours still ends by itself (0 hours: at once)" || bad "hours form rc=$rc"
exit $fail
