#!/usr/bin/env bash
# shadow-api.sh <sha>: ON the 26.04 machine, as builder. The sample_project-api tests at <sha>, run as the GitHub full run runs
# them (train/github-full-run/runner/tests.yml: the same features, the same four passes, a fresh database per test file),
# but every program in one go, on PostgreSQL 18 on this machine. Shadow only: nothing reads its result but the comparison.
# Output: ~/shadow/<sha8>/api.log, and a last line SHADOW-API rc=<n> passed=<n> failed=<n>.
set -uo pipefail
SHA=${1:?sha}; S8=${SHA:0:8}; W=$HOME/shadow/$S8; R=$W/src; L=$W/api.log; HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$W"; exec > >(tee -a "$L") 2>&1
git -C ~/sample_project cat-file -e "$SHA^{commit}" || { echo "STOP: $SHA is not in ~/sample_project"; exit 1; }
[ -d "$R" ] || git -C ~/sample_project worktree add -q --detach "$R" "$SHA"
install -m 755 "$HERE/api-fold-ci-run.sh" "$R/scripts/api-fold-ci-run.sh"   # the runner's copy: FOLD_FRESH_DB
# shellcheck source=/dev/null
. "$HOME/.cargo/env"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0 RUSTFLAGS='-C debuginfo=0 -C strip=symbols' CARGO_INCREMENTAL=0
export CARGO_BUILD_JOBS=${JOBS:-24} SAMPLECI_TEST_REQUIRE_PREREQS=1 FOLD_FRESH_DB=1 PGHOST=localhost
export FEATURES=s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness
SKC_STEMS="pr_2026_12_14_s18_2_softhsm2_install_tests pr_2026_12_15_s18_hsm_reconnect_tests"
NOSWITCH_STEMS="storaged_real pr_2026_11_01_vector_rag_licensed_e2e_tests pr_2026_04_23_storage_containers_rest_tests"
W1=pr_2026_12_08_w1_off_is_main_tripwire_tests
redis-cli CONFIG SET appendonly yes >/dev/null
cd "$R" && eval "$(scripts/softhsm2-fixture.sh --export)"; cd "$R/backend" || exit 1
echo "SYSTEM $(. /etc/os-release; echo "$PRETTY_NAME") | $(psql -h localhost -Atc 'select version()' postgres | cut -d' ' -f1-2) | $(openssl version) | $SHA"
python3 -I ../scripts/api-test-fold.py map > "$W/map.tsv"
awk -F'\t' -v s="$W1 $SKC_STEMS $NOSWITCH_STEMS" 'BEGIN{n=split(s,a," ");for(i=1;i<=n;i++)x[a[i]]=1} !($1 in x)' "$W/map.tsv" > "$W/map-run.tsv"
LAYOUT=../scripts/ci-baselines/sample_project-api-fold-layout.tsv
# 26 test lanes (Redis db and database each): the 10 shards side by side, as GitHub's 10 machines, and the later passes
export SAMPLECI_TEST_LANES=${SAMPLECI_TEST_LANES:-10-35}
rc=0; pass() { local n=$1; shift; echo "=== pass $n $(date -u +%TZ) ==="; "$@"; local r=$?; echo "=== pass $n rc=$r $(date -u +%TZ) ==="; [ $r = 0 ] || rc=$r; }
# pass 1: build every program once, then run the 10 shards at once, one log each; their results are appended to the main log
echo "=== pass 1 build $(date -u +%TZ) ==="
cargo test --no-run --locked -p sample_project-api --features "$FEATURES" --tests --lib > "$W/build.log" 2>&1 || { echo "BUILD FAILED"; tail -30 "$W/build.log"; rc=1; }
pids=()
while IFS=$'\t' read -r sh progs _rest; do
  lib=(); [ "$sh" = 0 ] && lib=(--lib)
  ../scripts/test-lane.sh ../scripts/api-fold-ci-run.sh --features "$FEATURES" --programs "$progs" --map "$W/map-run.tsv" "${lib[@]}" > "$W/shard-$sh.log" 2>&1 &
  pids+=("$!:$sh")
done < <(grep -v '^#' "$LAYOUT")
for x in "${pids[@]}"; do wait "${x%%:*}"; r=$?; echo "=== pass 1 shard ${x#*:} rc=$r $(date -u +%TZ) ==="; [ $r = 0 ] || rc=$r; done
for f in "$W"/shard-*.log; do echo "##### $f"; cat "$f"; done
[ -f "crates/sample_project-api/tests/$W1.rs" ] && pass 2 ../scripts/test-lane.sh ../scripts/api-fold-ci-run.sh --features "$FEATURES,cluster-mode" --stems $W1 --map "$W/map.tsv"
grep -q 'test-short-key-cache' crates/sample_project-crypto/Cargo.toml && pass 3 ../scripts/test-lane.sh ../scripts/api-fold-ci-run.sh --features "$FEATURES,sample_project-crypto/test-short-key-cache" --stems "$SKC_STEMS" --map "$W/map.tsv"
pass 4 env -u SAMPLECI_TEST_REQUIRE_PREREQS ../scripts/test-lane.sh ../scripts/api-fold-ci-run.sh --features "$FEATURES" --stems "$NOSWITCH_STEMS" --map "$W/map.tsv" --libtest "--nocapture"
p=$(grep -oE 'test result: [a-zA-Z]+\. [0-9]+ passed; [0-9]+ failed' "$L" | awk '{p+=$4; f+=$6} END {print p+0, f+0}')
echo "SHADOW-API rc=$rc passed=${p% *} failed=${p#* } $(date -u +%TZ)"
