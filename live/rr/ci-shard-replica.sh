#!/bin/bash
# L6: replica of ci.yml's "sample_project-api tests (shard N)" job, run from backend/ in a remote-run worktree.
# Usage: ci-shard-replica.sh <shard> <test-lane range>. Same selection (cksum of the file stem mod SHARDS), same
# features, same two passes with per-pass binary deletion, same env (debuginfo 0, strip, CARGO_INCREMENTAL 0), the
# L6 17 Nov 19:5xZ: the per-pass delete now follows CARGO_TARGET_DIR (the slot target); it used target/ and freed nothing.
# same non-vacuity floor (min_passed read from this tree's ci.yml) and the same baseline grade. Only the job count
# differs (the slot's BUILD_TRAIN_JOBS, not CI's 1), which changes parallelism, not what is built or run.
set -uo pipefail
SHARD=$1; LANES=$2
SHARDS=$(grep -m1 -E "^\s+SHARDS: '[0-9]+'" ../.github/workflows/ci.yml | grep -o '[0-9]\+')
MIN=$(grep -E "\{ shard: $SHARD, min_passed: [0-9]+ \}" ../.github/workflows/ci.yml | grep -o 'min_passed: [0-9]*' | grep -o '[0-9]*$')
FEATURES=$(grep -m1 -o 'FEATURES="s3,azure,iceberg,s3-api[^"]*"' ../.github/workflows/ci.yml | sed 's/^FEATURES="//; s/"$//')
unset RUSTFLAGS; export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0 CARGO_PROFILE_DEV_STRIP=symbols CARGO_PROFILE_TEST_STRIP=symbols CARGO_INCREMENTAL=0
HEAD=$(git rev-parse HEAD)
LOGDIR=$HOME/review_lane/ci-shard-logs; mkdir -p "$LOGDIR"
LOG=$LOGDIR/$HEAD-shard$SHARD.log; : > "$LOG"
ARGS=$(mktemp)
echo "REPLICA shard=$SHARD shards=$SHARDS min_passed=$MIN lanes=$LANES head=$HEAD features=$FEATURES log=$LOG"
[ -n "$SHARDS" ] && [ -n "$MIN" ] && [ -n "$FEATURES" ] || { echo "REPLICA ERROR: could not read SHARDS/min_passed/FEATURES from ci.yml"; exit 2; }
echo "redis appendonly (read-only): $(redis-cli CONFIG GET appendonly 2>&1 | tail -n 1)"
mapfile -t ALL < <(ls crates/sample_project-api/tests/*.rs | xargs -n1 basename | sed 's/\.rs$//' | LC_ALL=C sort)
declare -a COUNT; for ((i=0;i<SHARDS;i++)); do COUNT[$i]=0; done
for n in "${ALL[@]}"; do
  b=$(( $(printf '%s' "$n" | cksum | cut -d' ' -f1) % SHARDS ))
  COUNT[$b]=$(( COUNT[$b] + 1 ))
  if [ "$b" -eq "$SHARD" ]; then printf -- '--test\n%s\n' "$n" >> "$ARGS"; fi
done
sum=0; for ((i=0;i<SHARDS;i++)); do sum=$(( sum + COUNT[$i] )); [ "${COUNT[$i]}" -gt 0 ] || { echo "REPLICA ERROR: empty shard $i"; exit 1; }; done
[ "$sum" -eq "${#ALL[@]}" ] || { echo "REPLICA ERROR: partition $sum of ${#ALL[@]}"; exit 1; }
sel=$(( $(wc -l < "$ARGS") / 2 )); [ "$SHARD" -eq 0 ] && bins=$(( sel + 1 )) || bins=$sel
echo "shard $SHARD of $SHARDS: $sel test files; per-shard counts: ${COUNT[*]}; total ${#ALL[@]}"
mapfile -t SEL < "$ARGS"; rm -f "$ARGS"
LIB=(); [ "$SHARD" -eq 0 ] && LIB=(--lib)
n=$(( ${#SEL[@]} / 2 )); half=$(( (n + 1) / 2 * 2 ))
rc=0
for pass in 1 2; do
  if [ "$pass" -eq 1 ]; then PART=("${SEL[@]:0:half}"); else PART=("${SEL[@]:half}"); LIB=(); fi
  [ "${#PART[@]}" -gt 0 ] || [ "${#LIB[@]}" -gt 0 ] || continue
  echo "=== pass $pass: $(( ${#PART[@]} / 2 )) test files ${LIB[*]} ===" | tee -a "$LOG"
  env SAMPLECI_TEST_LANES="$LANES" ../scripts/test-lane.sh cargo test -p sample_project-api --features "$FEATURES" --no-fail-fast "${LIB[@]}" "${PART[@]}" -- --test-threads=1 >> "$LOG" 2>&1
  r=$?; [ "$r" -ne 0 ] && [ "$rc" -eq 0 ] && rc=$r
  echo "=== pass $pass: cargo exit=$r ===" | tee -a "$LOG"; df -h / | tail -n 1
  for ((i=1; i<${#PART[@]}; i+=2)); do find "${CARGO_TARGET_DIR:-target}/debug/deps" -maxdepth 1 -type f -name "${PART[$i]}-*" ! -name '*.d' -delete; done
done
python3 ../scripts/assert-tests-ran.py --log "$LOG" --min-binaries "$bins" --min-passed "$MIN" --selected "$bins"; floor=$?
python3 ../scripts/ci-test-baseline-grade.py --log "$LOG" --baseline ../scripts/ci-baselines/sample_project-api-failing.tsv; grade=$?
P=$(grep -E '^test result' "$LOG" | sed -E 's/.* ([0-9]+) passed; ([0-9]+) failed; ([0-9]+) ignored.*/\1 \2 \3/' | awk '{p+=$1;f+=$2;i+=$3} END {print p+0, f+0, i+0}')
grep -E '^failures:$' -A40 "$LOG" | grep -E '^    ' | sort -u | head -n 40
echo "SHARD-RESULT shard=$SHARD head=$HEAD cargo_rc=$rc floor_rc=$floor grade_rc=$grade passed/failed/ignored=$P binaries=$bins log=$LOG"
[ "$floor" -eq 0 ] && [ "$grade" -eq 0 ]
