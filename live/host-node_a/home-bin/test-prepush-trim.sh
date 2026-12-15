#!/usr/bin/env bash
# test-prepush-trim.sh: red-first proof for prepush-trim.py (owner L7, XO order 16 Dec 2026), on a stand-in folder.
#   bash test-prepush-trim.sh [path/to/prepush-trim.py]
# Arms: (1) trims the oldest build artefacts until the (fake) disk has the floor free, keeps the newest, never removes
# target/ or its profile folder; (2) refuses (exit 3, nothing deleted) while another process holds the lock;
# (3) never touches the lane checkouts, and never follows a symlink out of target/; (4) --held-fd: trims when the
# caller's fd holds the lock, refuses when that fd does not; (5) refuses a --target that is not <root>/target;
# (6) does nothing when the disk is already above the floor.
set -u
TRIM="${1:-$(dirname "$0")/prepush-trim.py}"
T="$(mktemp -d)"; trap 'rm -rf -- "$T"' EXIT
pass=0; fail=0
ok() { echo "PASS $*"; pass=$((pass+1)); }
bad() { echo "FAIL $*"; fail=$((fail+1)); }
MB=$((1024*1024))

# A stand-in ~/prepush: three lane checkouts and a cargo target with 10 artefact groups of 1 MB each, oldest first.
fixture() {
  local r="$T/$1"; rm -rf -- "$r"; mkdir -p "$r/L2/src" "$r/L3/src" "$r/L7/src" "$r/target/debug/deps" \
    "$r/target/debug/build" "$r/target/debug/incremental" "$r/target/debug/.fingerprint" "$r/target/tmp"
  for l in L2 L3 L7; do printf 'keep\n' > "$r/$l/src/lib.rs"; done
  local i; for i in 0 1 2 3 4 5 6 7 8 9; do
    head -c $((MB/2)) /dev/zero > "$r/target/debug/deps/libcrate$i-000$i.rlib"
    head -c $((MB/2)) /dev/zero > "$r/target/debug/deps/libcrate$i-000$i.rmeta"
    touch -d "2026-12-1$i 00:00" "$r/target/debug/deps/libcrate$i-000$i.rlib" "$r/target/debug/deps/libcrate$i-000$i.rmeta"
  done
  : > "$r/.prepush.lock"
  echo "$r"
}
# Fake disk: total and the bytes used outside target/, so avail = total - outside - size(target) moves as files go.
run() { PREPUSH_TRIM_FAKE_DISK="$2" python3 "$TRIM" --root "$1" --lock "$1/.prepush.lock" --min-free-gb "$3" "${@:4}"; }

[ -f "$TRIM" ] || { bad "no trim script at $TRIM"; echo "test-prepush-trim: passed=$pass failed=$fail"; exit 1; }

# (1) total 30 MB, outside 14 MB, target 10 MB: avail ~6 MB; floor 10.5 MB, so each removed 1 MB group adds 1 MB and
#     it stops after the 5th oldest (4 would leave ~10 MB): the 5 oldest groups go, the 5 newest stay.
r=$(fixture a1); out=$(run "$r" $((30*MB)):$((14*MB)) 0.01025390625 2>&1); rc=$?
left=$(ls "$r/target/debug/deps" | wc -l)
if [ "$rc" = 0 ] && [ ! -e "$r/target/debug/deps/libcrate0-0000.rlib" ] && [ ! -e "$r/target/debug/deps/libcrate4-0004.rmeta" ] \
   && [ -e "$r/target/debug/deps/libcrate5-0005.rlib" ] && [ -e "$r/target/debug/deps/libcrate9-0009.rmeta" ] && [ "$left" = 10 ] \
   && [ -d "$r/target" ] && [ -d "$r/target/debug/deps" ]; then ok "trims the 5 oldest groups to the floor, keeps the 5 newest and the folders"
else bad "trim: rc=$rc left=$left: $(tail -n 2 <<<"$out")"; fi
grep -q '^TRIMMED ' <<<"$out" && ok "says TRIMMED with sizes" || bad "no TRIMMED line: $(tail -n 1 <<<"$out")"

# (2) lock held by another process: exit 3, nothing deleted.
r=$(fixture a2); flock "$r/.prepush.lock" sleep 20 & hp=$!; sleep 0.5
out=$(run "$r" $((30*MB)):$((14*MB)) 0.01025390625 2>&1); rc=$?; kill "$hp" 2>/dev/null; wait "$hp" 2>/dev/null
[ "$rc" = 3 ] && [ "$(ls "$r/target/debug/deps" | wc -l)" = 20 ] && grep -q BUSY <<<"$out" \
  && ok "refuses while another process holds the lock (exit 3, nothing deleted)" || bad "busy lock: rc=$rc $(tail -n 1 <<<"$out")"

# (3) checkouts and symlinks: a floor that would empty the target; a symlink in deps points into a checkout.
r=$(fixture a3); ln -s "$r/L2/src/lib.rs" "$r/target/debug/deps/zz-link-0000.rlib"; ln -s "$r/L3" "$r/target/debug/build/zz-dir-0000"
out=$(run "$r" $((20*MB)):$((14*MB)) 1 2>&1); rc=$?
if [ "$(cat "$r/L2/src/lib.rs" "$r/L3/src/lib.rs" "$r/L7/src/lib.rs" | tr -d '\n')" = keepkeepkeep ] && [ -d "$r/L3/src" ] \
   && [ -d "$r/target/debug/deps" ] && [ -d "$r/target" ]; then ok "never touches the L2, L3 or L7 checkouts; never follows a symlink; keeps target/"
else bad "checkouts: rc=$rc $(tail -n 2 <<<"$out")"; fi
[ "$rc" = 4 ] && grep -q 'FLOOR-NOT-MET' <<<"$out" && ok "says FLOOR-NOT-MET (exit 4) when everything it may remove is gone" \
  || bad "floor-not-met: rc=$rc $(tail -n 1 <<<"$out")"

# (4) --held-fd: the caller holds the lock on fd 9 -> trims; fd 9 open on the lock but another process holds it -> 3.
r=$(fixture a4)
out=$( exec 9<>"$r/.prepush.lock"; flock -n 9 && PREPUSH_TRIM_FAKE_DISK=$((30*MB)):$((14*MB)) python3 "$TRIM" --root "$r" \
       --lock "$r/.prepush.lock" --min-free-gb 0.01025390625 --held-fd 9 2>&1 ); rc=$?
[ "$rc" = 0 ] && [ ! -e "$r/target/debug/deps/libcrate0-0000.rlib" ] && ok "--held-fd: trims under the caller's lock" || bad "held-fd: rc=$rc $(tail -n 1 <<<"$out")"
r=$(fixture a4b); flock "$r/.prepush.lock" sleep 20 & hp=$!; sleep 0.5
out=$( exec 9<>"$r/.prepush.lock"; PREPUSH_TRIM_FAKE_DISK=$((30*MB)):$((14*MB)) python3 "$TRIM" --root "$r" \
       --lock "$r/.prepush.lock" --min-free-gb 0.01025390625 --held-fd 9 2>&1 ); rc=$?; kill "$hp" 2>/dev/null; wait "$hp" 2>/dev/null
[ "$rc" = 3 ] && [ "$(ls "$r/target/debug/deps" | wc -l)" = 20 ] && ok "--held-fd: refuses when the fd does not hold the lock" || bad "held-fd foreign: rc=$rc $(tail -n 1 <<<"$out")"

# (5) a --root whose target is a symlink, or missing: exit 2, nothing deleted.
r=$(fixture a5); mv "$r/target" "$r/real-target"; ln -s "$r/real-target" "$r/target"
out=$(run "$r" $((30*MB)):$((14*MB)) 0.01025390625 2>&1); rc=$?
[ "$rc" = 2 ] && [ "$(ls "$r/real-target/debug/deps" | wc -l)" = 20 ] && ok "refuses a target that is a symlink (exit 2)" || bad "symlink target: rc=$rc $(tail -n 1 <<<"$out")"

# (6) already above the floor: nothing deleted, exit 0.
r=$(fixture a6); out=$(run "$r" $((100*MB)):$((14*MB)) 0.004 2>&1); rc=$?
[ "$rc" = 0 ] && [ "$(ls "$r/target/debug/deps" | wc -l)" = 20 ] && grep -q '^OK ' <<<"$out" && ok "does nothing above the floor" || bad "above floor: rc=$rc $(tail -n 1 <<<"$out")"

echo "test-prepush-trim: passed=$pass failed=$fail"
[ "$fail" = 0 ]
