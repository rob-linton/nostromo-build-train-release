#!/bin/bash
# L9: once, by hand (XO 26 Dec): what two more sampleci-mcp checks add to the scanners step. Waits for main's pass to end, holds its lock.
set -u
T=$HOME/l9tc; W=$T/wt-main; export PATH=$HOME/.cargo/bin:$PATH CARGO_TARGET_DIR=$T/target-main CARGO_INCREMENTAL=0 CARGO_TERM_COLOR=never
exec 7>/tmp/l9-tipcheck.lock; flock -w 6600 7 || { echo MCPTIME NO-LOCK; exit 7; }
[ "$(df --output=avail -B1G "$HOME" | tail -n 1 | tr -dc 0-9)" -ge 125 ] || { echo MCPTIME DISK; exit 4; }
cd "$W/backend" || exit 5
S=../scripts/check-tests-lane-scanners.tsv; p=; x=
while IFS=$'\t' read -r c b w; do [ "$w" = always ] || continue; [[ " $p " == *" -p $c "* ]] || p+=" -p $c"; x+=" --test $b"; done < $S
run(){ local s=$SECONDS; SAMPLECI_TEST_LANE_WAIT=1800 ../scripts/test-lane.sh cargo test --locked --no-fail-fast$p$x $2 -- --test-threads=4 > "$T/logs/mcptime-$1.out" 2>&1 7>&-; echo "MCPTIME $1 rc=$? secs=$((SECONDS-s)) tip=$(git rev-parse --short=8 HEAD) load=$(cut -d' ' -f1 /proc/loadavg)"; grep -aE '^test result|Running tests/(url_|pr_2026_12_15_agent)|Compiling sampleci-mcp|Finished' "$T/logs/mcptime-$1.out" | cut -c1-140; }
run as-it-is-1 ""
run as-it-is-2 ""
run two-more-first "--test url_injection --test pr_2026_12_15_agent_routes_mirror_tests"
run two-more-again "--test url_injection --test pr_2026_12_15_agent_routes_mirror_tests"
echo MCPTIME END
