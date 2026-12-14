#!/bin/bash
# tipcheck run.sh: runs ON the node_d build VM, inside `bvm run` (the VM's BUILD-VM-IN-USE.lock held).
# Advisory tip check (XO 14 Dec, observer YES): no merge-bar or signer input.
# Usage: bash ~/tipcheck/run.sh <branch-key> <tip40>
# Layout: ~/tipcheck/repo.git (bare; alternates to ~/sample_project's objects for the first bundle's basis),
# ~/tipcheck/wt-<br> (one fast-forward-only worktree), ~/tipcheck/target-<br> (one warm target dir, check profile only).
# Disk guard: refuses to start any step under 5 GB free, and stops a running step if free space falls under 5 GB.
set -u
B=$1; TIP=$2
T=$HOME/tipcheck; R=$T/repo.git; W=$T/wt-$B; TD=$T/target-$B; L=$T/logs
FLOOR=$((5 * 1024 * 1024 * 1024))
export PATH=$HOME/.cargo/bin:$HOME/flutter/bin:$PATH CARGO_TARGET_DIR=$TD CARGO_INCREMENTAL=0 CARGO_TERM_COLOR=never
export FLUTTER_SUPPRESS_ANALYTICS=true DART_SUPPRESS_ANALYTICS=true
mkdir -p "$L"
free_b() { df --output=avail -B1 "$HOME" | tail -n 1 | tr -dc 0-9; }
now() { date -u +%FT%TZ; }
echo "TC-START br=$B tip=$TIP utc=$(now) free=$(free_b) nproc=$(nproc)"
if [ "$(free_b)" -lt $FLOOR ]; then echo "TC-VERDICT DISK-GUARD (free $(free_b) under 5 GB before start)"; exit 4; fi

if [ ! -d "$R" ]; then
  git init -q --bare "$R" && echo "$HOME/sample_project/.git/objects" > "$R/objects/info/alternates" || { echo "TC-VERDICT SETUP-FAIL"; exit 5; }
fi
git -C "$R" fetch -q "$T/ship-$B.bundle" "+refs/l9/tc/ship-$B:refs/tc/$B" || { echo "TC-VERDICT FETCH-FAIL"; exit 5; }
[ "$(git -C "$R" rev-parse "refs/tc/$B")" = "$TIP" ] || { echo "TC-VERDICT TIP-MISMATCH"; exit 5; }
if [ ! -d "$W" ]; then
  git -C "$R" worktree add -q --detach "$W" "$TIP" || { echo "TC-VERDICT WORKTREE-FAIL"; exit 5; }
else
  ( cd "$W" && git merge -q --ff-only "$TIP" ) || { echo "TC-VERDICT NON-FF (worktree at $(git -C "$W" rev-parse HEAD))"; exit 6; }
fi
cd "$W" || exit 5
[ "$(git rev-parse HEAD)" = "$TIP" ] || { echo "TC-VERDICT HEAD-MISMATCH"; exit 6; }

# L9 14 Dec (observer 14:22 AEDT): a red clippy step whose output holds a rustc COMPILE error (an E-code, or a parse error,
# which has none) is recorded "clippy-workspace(compile)": the cut-only lint sweep (LINT-ONLY) must never hide a build break.
clippy_red_name() { local f=$1; if [ ! -r "$f" ] || [ ! -s "$f" ]; then echo "clippy-workspace(no-lint)"; elif grep -aqE '^error\[E[0-9]+\]|^error: (expected |unexpected |this file contains an unclosed delimiter|mismatched closing delimiter|unknown start of token|unterminated |cannot find macro|cannot find derive macro|cannot find attribute|no rules expected)' "$f"; then echo "clippy-workspace(compile)"; elif grep -aqE 'clippy::|implied by `-D warnings`|#!?\[deny\(' "$f"; then echo clippy-workspace; else echo "clippy-workspace(no-lint)"; fi; }   # L9 14 Dec (observer 14:26): plain name ONLY on positive lint proof
REDS=""
step() {   # step <tier> <name> <command...>: one check, its own session so the disk guard can stop all of it
  local tier=$1 name=$2; shift 2
  local s; s=$(date +%s)
  if [ "$(free_b)" -lt $FLOOR ]; then echo "== rc=DISK-GUARD T:$name tier=$tier secs=0"; REDS="$REDS $name(disk)"; return; fi
  setsid "$@" > "$L/$B-$name.out" 2>&1 &
  local p=$! g=0
  while kill -0 $p 2>/dev/null; do
    sleep 10
    if [ $g = 0 ] && [ "$(free_b)" -lt $FLOOR ]; then g=1; echo "DISK-GUARD-STOP T:$name free=$(free_b)"; kill -TERM -- -$p 2>/dev/null; fi
  done
  wait $p; local rc=$?
  [ "$g" = 1 ] && rc=DISK-GUARD
  grep -aE '^(error|warning)(\[[a-z0-9_:]+\])?: |^ *--> |FAILED|^FAIL|^PASS|VERDICT|ERROR' "$L/$B-$name.out" | grep -avE 'generated [0-9]+ warning|jobserver' | head -n 80
  [ "$rc" = 0 ] || { tail -n 15 "$L/$B-$name.out"; grep -aA300 "off is not main" "$L/$B-$name.out" | head -n 300; }   # L9 14 Dec (XO + L4): keep the whole "off is not main" failure list (tail -n 15 hid 4 of 7)
  echo "== rc=$rc T:$name tier=$tier secs=$(( $(date +%s) - s ))"
  case $rc in 0) ;; *) if [ "$name" = clippy-workspace ]; then REDS="$REDS $(clippy_red_name "$L/$B-$name.out")"; else REDS="$REDS $name"; fi ;; esac
}

# Fast tier: the static gates (no cargo build).
if [ -f scripts/build-api-catalogue.py ]; then step fast api-catalogue python3 scripts/build-api-catalogue.py --check; else echo "== rc=NOT-PRESENT T:api-catalogue tier=fast secs=0 (scripts/build-api-catalogue.py is not on this branch)"; fi   # L9 14 Dec: int-only script, not a red on main
step fast ci-shard-assign python3 scripts/test-ci-shard-assign.py
step fast route-parity python3 scripts/check-frontend-api-route-parity.py
if [ -f scripts/check-tool-destructive-list.py ]; then step fast tool-destructive-list python3 scripts/check-tool-destructive-list.py; else echo "== rc=NOT-PRESENT T:tool-destructive-list tier=fast secs=0 (scripts/check-tool-destructive-list.py is not on this branch)"; fi   # L9 14 Dec: int-only script, not a red on main
for d in frontend chat; do
  for f in "$d"/assets/i18n/*.json; do
    case $f in */en.json) continue ;; esac
    lg=$(basename "$f" .json)
    step fast "i18n-$d-$lg" python3 scripts/i18n-seed-validate.py --en "$d/assets/i18n/en.json" --target "$f" --lang "$lg"
  done
done
# Flutter tier.
step flutter flutter-analyze-chat bash -c 'cd chat && flutter pub get >/dev/null && flutter analyze --no-pub'
# L9 14 Dec (XO yes): the chat lint tests (test/*lint*_test.dart), tip only, not a per-PR row; S16.4 SelectableText slipped past analyze.
step flutter flutter-lint-tests-chat bash -c 'cd chat && ls test/*lint*_test.dart >/dev/null && flutter test --no-pub test/*lint*_test.dart'
step flutter flutter-analyze-frontend bash -c 'cd frontend && flutter pub get >/dev/null && flutter analyze --no-pub'
# Rust tier: clippy as CI's clippy-workspace, then cargo check with the shipped features (13 CI + cluster-mode).
F=s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness,cluster-mode
FQ=$(echo "$F" | tr ',' '\n' | sed 's#^#sample_project-api/#' | paste -sd, -)
step rust clippy-workspace bash -c 'cd backend && cargo clippy --locked --workspace --all-targets --keep-going -j6 -- -D warnings'
step rust check-shipped-features bash -c "cd backend && cargo check --locked --workspace --all-targets --keep-going -j6 --features $FQ"

echo "TC-DISK target=$(du -sb "$TD" 2>/dev/null | cut -f1) free=$(free_b)"
if [ -z "$REDS" ]; then echo "TC-VERDICT GREEN tip=$TIP utc=$(now)"; else echo "TC-VERDICT RED tip=$TIP utc=$(now) reds:$REDS"; fi
exit 0
