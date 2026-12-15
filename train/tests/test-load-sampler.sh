#!/bin/bash
# test-load-sampler.sh: the load sampler as a service. `forever` has no end, one sampler runs at a time, a host that does
# not answer writes no line, and the lines keep the form the charge watch and the measure tools read. A fake host helper,
# temporary folders only: no build host is reached.
# 10 Dec 2026: the memory log (mem-samples.log) beside it: the load lines stay byte for byte, the memory lines carry the
# host's fields, the running peaks and the per-pass deltas; worker_b's memory part runs the real shipped memscan program
# against a made-up /proc with no memory pressure file.
export LOAD_SAMPLER_HOSTS="worker_a worker_b"   # the fixtures use both hosts; the default (worker_b only) is checked below
set -u; H=$(cd "$(dirname "$0")/../bin/measure" && pwd); fail=0
ok() { echo "PASS $1"; }; bad() { echo "FAIL $1"; fail=1; }
T=$(mktemp -d); trap 'kill $P1 2>/dev/null; rm -rf "$T"' EXIT; P1=
cat > $T/bh.sh <<'EOS'
#!/bin/bash
# fake of lane 9's bh.sh: <host> run '<cmd>'
[ "$1" = worker_b ] && [ -e "$FAKE_DOWN" ] && exit 255
echo "LOAD 51.20 48.10 40.00 PSI 0.50 0.25 READS ls=0 vmstat=0 ssh=1"; echo "NOISE not a line the sampler keeps"; echo "CPU busy=40 nice=3 iowait=1"
case "$3" in *"; : MEMSCAN; "*) ;; *) exit 0;; esac
if [ "$1" = worker_b ]; then   # the real memory part of the command, on the made-up host
  MEMSCAN_PROC=$FAKE_PROC MEMSCAN_DETACHED=$FAKE_DET MEMSCAN_CGROUP=$FAKE_PROC/nocg MEMSCAN_SHM_KB="1000 600" bash -c "${3#*; : MEMSCAN; }"; exit 0
fi
n=$(( $(cat "$FAKE_N" 2>/dev/null || echo 0) + 1 )); echo $n > "$FAKE_N"
case $n in   # worker_a: canned answers, pass by pass
  1) echo "MEMH mem_total_kb=100 mem_avail_kb=50 oom_kill=12 rows=2"
     echo "MEMR tag=rowa-11111111-a run=1 procs=3 cg_cur_kb=9000 cg_peak_kb=9500 cg_anon_kb=1000 memwait=0 memwait_s=0"
     echo "MEMR tag=rowb-22222222-b run=1 procs=2 pss_kb=500 memwait=1 memwait_s=15" ;;
  2) echo "MEMH mem_total_kb=100 mem_avail_kb=40 oom_kill=14 rows=2"
     echo "MEMR tag=rowa-11111111-a run=1 procs=3 cg_cur_kb=9000 cg_peak_kb=9900 cg_anon_kb=3000 memwait=2 memwait_s=45"
     echo "MEMR tag=rowb-22222222-b run=1 procs=2 pss_kb=200 memwait=1 memwait_s=15" ;;
  4) echo "NOISE the memory part ran out of time" ;;
  *) echo "MEMH mem_total_kb=100 mem_avail_kb=60 oom_kill=14 rows=2"
     echo "MEMR tag=rowa-11111111-a run=1 procs=3 cg_cur_kb=8000 cg_peak_kb=9900 cg_anon_kb=2000 memwait=2 memwait_s=45"
     echo "MEMR tag=rowc-33333333-c run=0 procs=1 pss_kb=10 memwait=1 memwait_s=30" ;;
esac
EOS
mkdir -p $T/proc $T/det; printf 'MemTotal:       194696028 kB\nMemFree: 1 kB\nMemAvailable:   20971520 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n' > $T/proc/meminfo
printf 'pgfault 5\noom_kill 3\n' > $T/proc/vmstat; export FAKE_PROC=$T/proc FAKE_DET=$T/det FAKE_N=$T/n0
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
# ---- the memory log, on a sampler of its own: 6 passes of worker_a at least
LOAD_SAMPLER_OUT=$T/m/load.log LOAD_SAMPLER_BH=$T/bh.sh LOAD_SAMPLER_LOCK=$T/lock3 LOAD_SAMPLER_EVERY=1 FAKE_DOWN=$T/down-never FAKE_N=$T/n1 \
  bash -c 'mkdir -p $(dirname $LOAD_SAMPLER_OUT); exec bash '"$H"'/load-sampler.sh forever' > $T/mem.out 2>&1 & P1=$!
ML=$T/m/mem-samples.log
for i in $(seq 1 80); do c=$(grep -c ' worker_a HOST ' $ML 2>/dev/null); [ "${c:-0}" -ge 5 ] && break; sleep 0.25; done
kill $P1 2>/dev/null; wait $P1 2>/dev/null; P1=
L=$T/m/load.log
want='LOAD 51.20 48.10 40.00 PSI 0.50 0.25 READS ls=0 vmstat=0 ssh=1 CPU busy=40 nice=3 iowait=1 '
bad_lines=$(awk -v w="$want" '{t = $1; h = $2; sub(/^[^ ]+ [^ ]+ /, ""); if ($0 != w || t !~ /^20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9:]{8}Z$/ || (h != "worker_a" && h != "worker_b")) n++} END {print n + 0}' $L)
[ -s $L ] && [ "$bad_lines" = 0 ] && ! grep -q 'MEM' $L && ok "with the memory part, every load line is byte for byte the old form (no memory text in it)" || bad "load lines changed: $bad_lines ($(head -n 1 $L))"
h1=$(grep ' worker_a HOST ' $ML | head -n 3); r1=$(grep ' worker_a ROW ' $ML | head -n 6)
s1=$(echo "$h1" | sed -n 1p | cut -d' ' -f1); s2=$(echo "$h1" | sed -n 2p | cut -d' ' -f1)
[ "$(echo "$h1" | sed -n 1p | cut -d' ' -f2-)" = "worker_a HOST mem_total_kb=100 mem_avail_kb=50 oom_kill=12 rows=2 oom_new=? memwait_new=? pass_s=$(echo "$h1" | sed -n 1p | sed 's/.*pass_s=//')" ] \
  && echo "$h1" | sed -n 1p | grep -qE ' pass_s=[0-9]+\.[0-9]$' && ok "first pass: the host's fields, then oom_new and memwait_new unknown (?), and the pass time" || bad "pass 1 host line ($(echo "$h1" | sed -n 1p))"
echo "$h1" | sed -n 2p | grep -q ' oom_kill=14 rows=2 oom_new=2 memwait_new=2 pass_s=' && ok "second pass: 2 new OOM kills; 2 new MEM-WAIT lines (row a 0 to 2, row b 1 to 1)" || bad "pass 2 host ($(echo "$h1" | sed -n 2p))"
echo "$h1" | sed -n 3p | grep -q ' oom_kill=14 rows=2 oom_new=0 memwait_new=1 pass_s=' && ok "third pass: no new kill; a new row's MEM-WAIT line counts, a gone row's do not" || bad "pass 3 host ($(echo "$h1" | sed -n 3p))"
[ "$(echo "$r1" | sed -n 1p | cut -d' ' -f2-)" = "worker_a ROW tag=rowa-11111111-a run=1 procs=3 cg_cur_kb=9000 cg_peak_kb=9500 cg_anon_kb=1000 memwait=0 memwait_s=0 peak_anon_kb=1000 peak_from=$s1" ] \
  && echo "$r1" | sed -n 2p | grep -q "tag=rowb-22222222-b .* peak_pss_kb=500 peak_from=$s1\$" && ok "a row line: the host's row fields, then the running peak (anon, or Pss for a row without its own cgroup) and since when" || bad "row lines pass 1 ($(echo "$r1" | head -n 2))"
echo "$r1" | sed -n 3p | grep -q "tag=rowa-.* cg_anon_kb=3000 .* peak_anon_kb=3000 peak_from=$s1\$" && echo "$r1" | sed -n 4p | grep -q "tag=rowb-.* pss_kb=200 .* peak_pss_kb=500 peak_from=$s1\$" \
  && echo "$r1" | sed -n 5p | grep -q "tag=rowa-.* cg_anon_kb=2000 .* peak_anon_kb=3000 " && echo "$r1" | sed -n 6p | grep -q "tag=rowc-.* peak_pss_kb=10 peak_from=" \
  && ok "the peak is the highest seen: it rises, then holds when the figure falls" || bad "peaks ($r1)"
n4=$(grep -c ' worker_a LOAD ' $L); m4=$(grep -c ' worker_a HOST ' $ML); [ $n4 -gt $m4 ] && [ "$(grep -c 'NOISE' $ML)" = 0 ] && ok "a pass whose memory part does not answer still writes its load line, and no memory line ($n4 load, $m4 memory)" || bad "missing memory part n4=$n4 m4=$m4"
h2=$(grep ' worker_b HOST ' $ML | head -n 1)
echo "$h2" | grep -qE ' worker_b HOST mem_total_kb=194696028 mem_avail_kb=20971520 swap_used_kb=0 shm_size_kb=1000 shm_free_kb=600 avail_eff_g=19 oom_kill=3 klog=[01] rows=0 memwait_lines=0 memwait_s=0 scan_s=[0-9.]+ oom_new=\? memwait_new=\? pass_s=' \
  && ! grep -q ' worker_b HOST .*psi_' $ML && ! grep -q ' worker_b ROW ' $ML && ok "the real shipped memory part on a host without memory pressure: the fields it has, no psi field, no error" || bad "worker_b real memscan ($h2; $(head -c 300 $T/mem.out))"
nd=$(grep -c ' worker_b HOST ' $ML 2>/dev/null); grep -q ' worker_b HOST ' $T/mem-samples.log && d1=$(grep -c ' worker_b HOST ' $T/mem-samples.log) || d1=0
nb=$(grep -c ' worker_b ' $T/out.log); [ "$d1" -le "$nb" ] && [ "$nd" -ge 2 ] && ok "the down host of the first sampler wrote no memory line either ($d1 memory, $nb load lines for worker_b)" || bad "down host memory lines d1=$d1 nb=$nb nd=$nd"
exit $fail
