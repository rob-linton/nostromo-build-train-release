#!/bin/bash
# ci-batch.sh <replica-script> "<shards>" "<lanes>" [sample_storage-lane]
# L6 (17 Nov): run ci.yml's sample_project-api shards on ec2-buildnode_a, as many at once as lanes given (one lane each), from
# backend/ in a remote-run worktree. ci-shard-replica.sh does the per-shard work (CI's cksum partition, full feature
# set, two passes, --test-threads=1, assert-tests-ran floor, main-baseline grade) and prints SHARD-RESULT. With a
# sample_storage lane, ci.yml's sample_storage-api job runs alongside: the same features and floor (135 binaries, 899 passed) and
# the main-baseline grade; one known difference: ec2-buildnode_a's Redis runs appendonly=no where CI sets yes.
set -u
R=$1; read -r -a SH <<< "$2"; read -r -a LN <<< "$3"; SDL=${4:-}
L=$HOME/review_lane/ci-shard-logs; mkdir -p "$L"; H=$(git rev-parse HEAD)
declare -A busy=()   # lane -> pid
rc_all=0
# L6 17 Nov 14:2xZ: a shard the disk check never started must not print a stale SHARD-RESULT from an earlier run.
for s in "${SH[@]}"; do rm -f "$L/run-$H-s$s.out"; done; [ -n "$SDL" ] && rm -f "$L/run-$H-sample_storage.out"
# L6 17 Nov (XO): ENOSPC on ec2-buildnode_a took PostgreSQL down twice. Never start a shard or sample_storage below 30 GiB free.
avail_g() { df --output=avail -BG / | tail -n 1 | tr -dc 0-9; }
disk_ok() { local a; a=$(avail_g); echo "DISK avail=${a}G before $1"; [ "$a" -ge 30 ] || { echo "DISK-ABORT avail=${a}G below 30G before $1"; return 1; }; }
run_sd() {
  local lg=$L/$H-sample_storage.log
  env SAMPLECI_TEST_LANES="$SDL-$SDL" ../scripts/test-lane.sh cargo test -p sample_storage-api \
    --features "s3,azure,monoio-storage,block_compression_zstd,parquet-select,test-hooks" --lib --tests --no-fail-fast \
    -- --test-threads=1 > "$lg" 2>&1; local c=$?
  (cd .. && python3 scripts/assert-tests-ran.py --log "$lg" --min-binaries 135 --min-passed 899 --selected 135) > "$lg.floor" 2>&1; local f=$?
  (cd .. && python3 scripts/ci-test-baseline-grade.py --log "$lg" --baseline scripts/ci-baselines/sample_storage-api-failing.tsv) > "$lg.grade" 2>&1; local g=$?
  local p q i; p=$(grep -h '^test result' "$lg" | awk '{s+=$4} END{print s+0}'); q=$(grep -h '^test result' "$lg" | awk '{s+=$6} END{print s+0}')
  i=$(grep -h '^test result' "$lg" | awk '{s+=$8} END{print s+0}')
  echo "SAMPLE_STORAGE-RESULT head=$H cargo_rc=$c floor_rc=$f grade_rc=$g passed/failed/ignored=$p $q $i log=$lg"
  [ $f -eq 0 ] && [ $g -eq 0 ]
}
sdpid=""
if [ -n "$SDL" ] && disk_ok sample_storage; then run_sd > "$L/run-$H-sample_storage.out" 2>&1 & sdpid=$!; fi
for s in "${SH[@]}"; do
  while :; do   # wait for a free lane
    for ln in "${LN[@]}"; do
      p=${busy[$ln]:-}
      if [ -z "$p" ] || ! kill -0 "$p" 2>/dev/null; then
        [ -n "$p" ] && { wait "$p" || rc_all=1; }
        disk_ok "shard $s" || { rc_all=3; break 3; }
        bash "$R" "$s" "$ln-$ln" > "$L/run-$H-s$s.out" 2>&1 & busy[$ln]=$!
        sleep 60   # stagger: the first shard's compile takes the target dir lock first
        continue 3
      fi
    done
    sleep 20
  done
done
for ln in "${LN[@]}"; do p=${busy[$ln]:-}; [ -n "$p" ] && { wait "$p" || rc_all=1; }; done
[ -n "$sdpid" ] && { wait "$sdpid" || rc_all=1; }
for s in "${SH[@]}"; do if [ -f "$L/run-$H-s$s.out" ]; then grep -h -E '^(REPLICA |SHARD-RESULT)' "$L/run-$H-s$s.out" | tail -n 2; else echo "SHARD-NOT-RUN shard=$s head=$H (disk check stopped the batch first)"; rc_all=3; fi; done
[ -n "$SDL" ] && grep -h '^SAMPLE_STORAGE-RESULT' "$L/run-$H-sample_storage.out"
echo "DISK avail=$(avail_g)G at end"
echo "CI-BATCH head=$H shards=${SH[*]} sample_storage=${SDL:-none} rc=$rc_all"
exit $rc_all
