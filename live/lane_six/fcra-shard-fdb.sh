#!/usr/bin/env bash
# fcra shard driver (L6 rehearsal fcr-0d9b161a, observer ruling 22:14): one sample_project-api shard of the GitHub
# Full run (tests) job, mirroring tests.yml's select + test passes + non-vacuity floor + baseline grade.
# Differences from tests.yml, on purpose: Redis AOF via test-lane.sh --aof-redis (private Redis; 6379 untouched);
# no CI debuginfo/jobs overrides (shared slot target); no symbols step. Runs from backend/ of the row checkout.
set -uo pipefail
SHARD=$1; SHARDS=10
FEATURES=s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness
NOSWITCH_STEMS="storaged_real pr_2026_11_01_vector_rag_licensed_e2e_tests pr_2026_04_23_storage_containers_rest_tests"
export SAMPLECI_TEST_REQUIRE_PREREQS=1 CARGO_INCREMENTAL=0 FOLD_FRESH_DB=1  # XO 12:3xZ: as the GitHub full run (fullrun.py --fresh-db, be687e1a)
eval "$(../scripts/softhsm2-fixture.sh --export)" || { echo "FCRA-ENV: softhsm2 fixture failed"; exit 7; }
D=$HOME/review_lane/raw/named; mkdir -p "$D"; W=$(mktemp -d /var/tmp/fcra-s$SHARD-XXXX)
LOG=$D/fcra$SHARD-fdb-0d9b161a.out; : > "$LOG"
python3 -I ../scripts/api-test-fold.py check > $W/fold-check.txt || { cat $W/fold-check.txt; echo "FCRA-SELECT: fold check failed"; exit 1; }
python3 -I ../scripts/api-test-fold.py map > $W/fold-map.tsv
W1=pr_2026_12_08_w1_off_is_main_tripwire_tests
w1=0; [ -f "crates/sample_project-api/tests/$W1.rs" ] && w1=1
SKC_STEMS=$( { grep -l 'allow_short_key_cache_for_tests' crates/sample_project-api/tests/*.rs || true; } | xargs -r -n1 basename | sed 's/\.rs$//' | LC_ALL=C sort | tr '\n' ' ')
SKC_STEMS=${SKC_STEMS% }
for s in $SKC_STEMS $NOSWITCH_STEMS; do
  awk -F'\t' -v s="$s" '$1 == s { f = 1 } END { exit !f }' $W/fold-map.tsv || { echo "FCRA-SELECT: stale stem $s"; exit 1; }
done
awk -F'\t' -v s="$W1 $SKC_STEMS $NOSWITCH_STEMS" 'BEGIN { n = split(s, a, " "); for (i = 1; i <= n; i++) x[a[i]] = 1 } !($1 in x)' $W/fold-map.tsv > $W/fold-map-run.tsv
LAYOUT=../scripts/ci-baselines/sample_project-api-fold-layout.tsv
python3 -I ../scripts/api-test-fold.py programs --features "$FEATURES" | LC_ALL=C sort > $W/fold-built.txt
grep -v '^#' "$LAYOUT" | cut -f2 | tr ' ' '\n' | sed '/^$/d' | LC_ALL=C sort > $W/fold-assigned.txt
[ -z "$(uniq -d $W/fold-assigned.txt | head -1)" ] || { echo "FCRA-SELECT: program on two shards"; exit 1; }
cmp -s $W/fold-built.txt $W/fold-assigned.txt || { echo "FCRA-SELECT: layout programs differ from built"; diff $W/fold-built.txt $W/fold-assigned.txt; exit 1; }
[ "$(grep -vc '^#' "$LAYOUT")" -eq "$SHARDS" ] || { echo "FCRA-SELECT: layout is not $SHARDS shards"; exit 1; }
row=$(awk -F'\t' -v s="$SHARD" '!/^#/ && $1 == s' "$LAYOUT")
[ -n "$row" ] || { echo "FCRA-SELECT: no layout row for shard $SHARD"; exit 1; }
programs=$(cut -f2 <<< "$row"); min_passed=$(cut -f4 <<< "$row")
files=$(awk -F'\t' -v ps=" $programs " 'index(ps, " " $2 " ")' $W/fold-map-run.tsv | wc -l)
[ "$files" -gt 0 ] || { echo "FCRA-SELECT: shard $SHARD selects no file"; exit 1; }
here() { local out="" s p; for s in $1; do p=$(awk -F'\t' -v s="$s" '$1 == s { print $2 }' $W/fold-map.tsv)
         case " $programs " in *" $p "*) out="$out $s" ;; esac; done; echo "${out# }"; }
skc=$(here "$SKC_STEMS"); nosw=$(here "$NOSWITCH_STEMS")
extra=$(( $(wc -w <<< "$skc") + $(wc -w <<< "$nosw") ))
if [ "$SHARD" -eq 0 ]; then bins=$(( files + 1 + w1 + extra )); else bins=$(( files + extra )); fi
echo "FCRA-SELECT shard $SHARD: programs $programs; files $files; w1 $w1; skc ${skc:-none}; nosw ${nosw:-none}; bins $bins; min_passed $min_passed"
LIB=(); [ "$SHARD" -eq 0 ] && LIB=(--lib)
../scripts/test-lane.sh --aof-redis ../scripts/api-fold-ci-run.sh --features "$FEATURES" --programs "$programs" --map $W/fold-map-run.tsv "${LIB[@]}" >> "$LOG" 2>&1
rc=$?; echo "=== pass 1: exit=$rc ===" | tee -a "$LOG"
fold() { local r=$1; [ "$r" -ne 0 ] && [ "$rc" -eq 0 ] && rc=$r; echo "=== $2: exit=$r ===" | tee -a "$LOG"; }
if [ "$SHARD" -eq 0 ] && [ "$w1" = 1 ]; then
  ../scripts/test-lane.sh --aof-redis ../scripts/api-fold-ci-run.sh --features "$FEATURES,cluster-mode" --stems $W1 --map $W/fold-map.tsv >> "$LOG" 2>&1; fold $? "pass 2 (W1 +cluster-mode)"
fi
if [ -n "$skc" ]; then
  SKCF=""; grep -q '^test-short-key-cache *=' crates/sample_project-crypto/Cargo.toml && SKCF=",sample_project-crypto/test-short-key-cache"
  ../scripts/test-lane.sh --aof-redis ../scripts/api-fold-ci-run.sh --features "$FEATURES$SKCF" --stems "$skc" --map $W/fold-map.tsv >> "$LOG" 2>&1; fold $? "pass 3 (SKC $skc)"
fi
if [ -n "$nosw" ]; then
  env -u SAMPLECI_TEST_REQUIRE_PREREQS ../scripts/test-lane.sh --aof-redis ../scripts/api-fold-ci-run.sh --features "$FEATURES" --stems "$nosw" --map $W/fold-map.tsv --libtest "--nocapture" >> "$LOG" 2>&1; fold $? "pass 4 (NOSWITCH $nosw)"
fi
echo "RAW=$LOG cargo_rc=$rc"
grep -aE '^test .*FAILED$' "$LOG" | head -n 40
grep -aciE 'too many clients|connection refused' "$LOG" | sed 's/^/FCRA-ENV-HITS=/'
python3 ../scripts/assert-tests-ran.py --log "$LOG" --min-binaries "$bins" --min-passed "$min_passed" --selected "$bins"; f=$?; echo "FLOOR rc=$f"
python3 ../scripts/ci-test-baseline-grade.py --log "$LOG" --baseline ../scripts/ci-baselines/sample_project-api-failing.tsv; g=$?; echo "GRADE rc=$g"
rm -rf "$W"
echo "FCRA-SUMMARY shard=$SHARD cargo_rc=$rc floor_rc=$f grade_rc=$g"
[ "$f" = 0 ] && [ "$g" = 0 ]
