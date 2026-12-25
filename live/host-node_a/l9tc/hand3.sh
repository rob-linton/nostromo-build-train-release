#!/bin/bash
# L9: third round by hand: the cure joined with main as it stands, on the warm target (one pass to the next).
set -u
T=$HOME/l9tc; R=$T/repo.git; W=$T/wt-hand; export CARGO_TARGET_DIR=$T/target-hand CARGO_INCREMENTAL=0 CARGO_TERM_COLOR=never PATH=$HOME/.cargo/bin:$PATH
git -C "$R" fetch -q origin "+refs/heads/main:refs/tc/hand-main" || { echo HAND-FETCH-FAIL; exit 5; }
M=$(git -C "$R" rev-parse refs/tc/hand-main); TREE=$(git -C "$R" merge-tree --write-tree "$1" "$M") || { echo HAND-CONFLICT; exit 5; }
N=$(git -C "$R" -c user.name=l9 -c user.email=l9@localhost commit-tree "$TREE" -p "$M" -m "l9 hand: cure on main") || exit 5
git -C "$W" reset -q --hard HEAD && git -C "$W" checkout -q --detach "$N" || { echo HAND-CHECKOUT-FAIL; exit 5; }
cd "$W" || exit 5; mkdir -p frontend/build/web && cp -rn frontend/web/. frontend/build/web/ 2>/dev/null
echo "HAND3-START $(date -u +%FT%TZ) main=$M tree=$TREE load=$(cut -d' ' -f1 /proc/loadavg)"
cmd=$(python3 "$T/hand-gen.py" scripts/build-sampleci-package.sh) || { echo HAND-GEN-FAIL; exit 6; }
s=$SECONDS; bash -c "$cmd" > "$T/logs/hand-3.out" 2>&1; echo "HAND-ROUND 3 rc=$? secs=$((SECONDS - s)) load=$(cut -d' ' -f1 /proc/loadavg)"
grep -aE '^PACKAGE-CRATE ' "$T/logs/hand-3.out"; grep -aE '^error' -A3 "$T/logs/hand-3.out" | head -20
echo "HAND3-END $(date -u +%FT%TZ)"
