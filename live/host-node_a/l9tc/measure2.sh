#!/bin/bash
# L9: once, by hand (the observer via the XO, 29 Dec 2026): what the server's unit tests and five small programs would add to main's check on
# this machine. Waits for main's pass to end, holds its lock, never tried again. Puts back the space it took.
set -u
T=$HOME/l9tc; W=$T/wt-main; O=$T/logs/measure-29dec; mkdir -p "$O"
export PATH=$HOME/flutter/bin:$HOME/.cargo/bin:$PATH CARGO_TARGET_DIR=$T/target-main CARGO_INCREMENTAL=0 CARGO_TERM_COLOR=never SAMPLECI_TEST_LANE_WAIT=1800
exec 7>/tmp/l9-tipcheck.lock; flock -w 9000 7 || { echo "MEASURE NO-LOCK"; exit 7; }
free_g() { df --output=avail -B1G "$HOME" | tail -n 1 | tr -dc 0-9; }
# a lane's build goes before it: wait up to 30 minutes for a quiet machine, never start after 04:30 (local time of the crew)
q=0; while [ "$(ps -eo comm | grep -cE '^(cargo|rustc)$')" -gt 0 ] && [ $q -lt 90 ]; do sleep 20 7>&-; q=$((q+1)); done
[ "$(ps -eo comm | grep -cE '^(cargo|rustc)$')" -eq 0 ] || { echo "MEASURE STOP: somebody else builds here"; exit 3; }
[ "$(TZ=Australia/Sydney date +%Y%m%d%H%M)" -lt 202612290430 ] || { echo "MEASURE STOP: too late"; exit 3; }
echo "MEASURE START $(date -u +%FT%TZ) free=$(free_g)G load=$(cut -d' ' -f1 /proc/loadavg) others=$(ps -eo comm | grep -cE '^(cargo|rustc)$')"
[ "$(free_g)" -gt 140 ] || { echo "MEASURE STOP: not more than 140 GB free"; exit 4; }
cd "$W" || exit 5; echo "MEASURE main=$(git rev-parse HEAD) dirty=$(git status --porcelain | wc -l)"
FEAT=$(bash scripts/check-tests-lane.sh --print-features --workspace 2>/dev/null | tail -n 1); [ -n "$FEAT" ] || { echo "MEASURE NO-FEATURES"; exit 6; }
MARK=$T/measure.mark; : > "$MARK"
( while :; do echo "$(date -u +%T) $(free -m | awk '/Mem/{printf "avail=%s ",$7} /Swap/{printf "swap=%s",$3}') disk=$(free_g)"; sleep 20; done ) 7>&- > "$O/mem.txt" & MP=$!; trap 'kill $MP 2>/dev/null' EXIT
run() { local n=$1 c=$2 s=$SECONDS f0; f0=$(free_g); nice -n 19 bash -c "$c" > "$O/$n.out" 2>&1 7>&- < /dev/null; local r=$?
  echo "MEASURE $n rc=$r secs=$((SECONDS - s)) took=$((f0 - $(free_g)))G passed=$(grep -aoE '^test result: .* [0-9]+ passed' "$O/$n.out" | grep -oE '[0-9]+ passed' | awk '{t+=$1} END {print t+0}') failed=$(grep -acE '^test .* \.\.\. FAILED' "$O/$n.out") errors=$(grep -acE '^error(\[|:)' "$O/$n.out")"; }
L=../scripts/test-lane.sh
run unit-build "cd backend && $L cargo test --locked --workspace --lib --no-run --features '$FEAT' -j8"
run unit-run "cd backend && $L cargo test --locked --workspace --lib --no-fail-fast --features '$FEAT' -j8 -- --test-threads=4"
run crypto-public-key "cd backend && cargo test --locked -p sample_project-crypto --test pr_2026_12_26_public_key_uses_tests -j8"
run installer-fmt "cargo fmt --manifest-path tools/sampleci-cluster-config-installer/Cargo.toml -- --check"
run installer-tests "cargo test --locked --manifest-path tools/sampleci-cluster-config-installer/Cargo.toml -j8"
run bench-vector "cargo test --locked --manifest-path tools/bench-vector/Cargo.toml -j8"
run bench-iceberg-dryrun "cargo test --locked --manifest-path tools/bench-iceberg/Cargo.toml --test dryrun -j8"
run gateway-mcp "cargo test --locked --manifest-path SampleCompany/ExampleOrg-support-gateway-mcp/Cargo.toml -j8"
run gateway-diag-verify "cargo test --locked --manifest-path SampleCompany/ExampleOrg-support-gateway-diag-verify/Cargo.toml -j8"
echo "MEASURE lowest: mem $(grep -oE 'avail=[0-9]+' "$O/mem.txt" | cut -d= -f2 | sort -n | head -1) MB, disk $(grep -oE 'disk=[0-9]+' "$O/mem.txt" | cut -d= -f2 | sort -n | head -1) GB, swap at most $(grep -oE 'swap=[0-9]+' "$O/mem.txt" | cut -d= -f2 | sort -n | tail -1) MB"
# the test programs this made go; the libraries stay, main's next pass uses them
b=$(free_g); find "$CARGO_TARGET_DIR/debug/deps" -maxdepth 1 -type f -newer "$MARK" -perm -u+x ! -name '*.so' -delete; rm -f "$MARK"
echo "MEASURE cleaned: free $b -> $(free_g) GB; tree dirty=$(git status --porcelain | wc -l)"
echo "MEASURE END $(date -u +%FT%TZ)"
