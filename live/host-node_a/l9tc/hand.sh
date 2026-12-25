#!/bin/bash
# L9: one run by hand (XO 26 Dec 09:16/09:18 AEDT): every program as the package script builds it, on one commit.
# usage: hand.sh <red40> <green40>. Own worktree, own target; stops under 120 GB free.
set -u
T=$HOME/l9tc; R=$T/repo.git; W=$T/wt-hand; export CARGO_TARGET_DIR=$T/target-hand CARGO_INCREMENTAL=0 CARGO_TERM_COLOR=never PATH=$HOME/.cargo/bin:$PATH
free_gb() { echo $(( $(df --output=avail -B1 "$HOME" | tail -n 1 | tr -dc 0-9) / 1073741824 )); }
git -C "$R" fetch -q origin "+refs/heads/main:refs/tc/hand-main" "+refs/pull/90342/head:refs/tc/hand-cure" || { echo HAND-FETCH-FAIL; exit 5; }
[ -d "$W" ] || git -C "$R" worktree add -q --detach "$W" "$1" || exit 5
at() { git -C "$W" reset -q --hard HEAD && git -C "$W" checkout -q --detach "$1" && [ "$(git -C "$W" rev-parse HEAD)" = "$1" ] || { echo "HAND-CHECKOUT-FAIL $1"; exit 5; }; cd "$W" || exit 5; }
[ "$(free_gb)" -ge 135 ] || { echo "HAND-DISK $(free_gb) GB free"; exit 4; }
echo "HAND-START $(date -u +%FT%TZ) free=$(free_gb)GB load=$(cut -d' ' -f1 /proc/loadavg)"
at "$1"; mkdir -p frontend/build/web && cp -rn frontend/web/. frontend/build/web/
s=$SECONDS; (cd backend && cargo check --locked -j8 --features embedded-frontend,monoio-storage,cluster-mode) > "$T/logs/hand-red.out" 2>&1; echo "HAND-RED-PROOF tip=${1:0:8} rc=$? secs=$((SECONDS - s))"; grep -aE '^error' -A3 "$T/logs/hand-red.out" | head -12
at "$2"
for round in 1 2; do
  cmd=$(python3 "$T/hand-gen.py" scripts/build-sampleci-package.sh) || { echo "HAND-GEN-FAIL"; exit 6; }
  s=$SECONDS; bash -c "$cmd" > "$T/logs/hand-$round.out" 2>&1; echo "HAND-ROUND $round tip=${2:0:8} rc=$? secs=$((SECONDS - s)) free=$(free_gb)GB"
  grep -aE '^PACKAGE-CRATE ' "$T/logs/hand-$round.out"; grep -aE '^error' -A3 "$T/logs/hand-$round.out" | head -20
done
echo "HAND-END $(date -u +%FT%TZ)"
