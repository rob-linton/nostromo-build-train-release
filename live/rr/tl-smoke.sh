#!/bin/bash
# tl-smoke.sh <head40> (L6 10 Dec; contract from L9 after the observer's LANE-OWN ruling): a REAL-cargo smoke run of the
# head's own scripts/check-tests-lane.sh, so a change to the lane's own files is credited only when that lane still runs
# real tests end to end.
#
# In plain English: make one harmless commit (a comment line) in a small crate, run the lane exactly as a pull request
# would, and check that it ran tests and passed.
#
# 1. A throwaway `git clone --shared` of the current checkout at <head40> (never the live worktree). In the clone,
#    refs/remotes/origin/main is set to <head40>, so the lane's diff base is the head itself and the diff is exactly
#    the one synthetic commit: a comment line appended to $FILE (a non-widen src file of a leaf crate, no DB).
# 2. The head's scripts/check-tests-lane.sh runs with REAL cargo (a stub cargo in PATH is refused) and no
#    CHECK_TESTS_LANE_BASE (unset = origin/main = the head).
# 3. Judged: rc 0; final line 'check-tests-lane: overall exit=0' or 'check-tests-lane: PASS'; ran = the sum of
#    "test result: ok. N passed" lines, > 0; mode = the one 'TL-SCOPE crate=<crate> mode=...' line when the head's lane
#    prints TL-SCOPE (exactly one required), else none.
# 4. LAST line: 'TL-SMOKE VERDICT=PASS crate=<crate> file=<path> mode=<narrow|whole|lib|none> ran=<N>' (exit 0), or
#    'TL-SMOKE VERDICT=FAIL <reason>' (exit 1). The clone is removed on exit.
set -u
CRATE=sample_project-directory-clearance
FILE=backend/crates/$CRATE/src/group.rs
fail() { echo "TL-SMOKE VERDICT=FAIL $*"; exit 1; }
H=${1:-}
[[ $H =~ ^[0-9a-f]{40}$ ]] || fail "usage: tl-smoke.sh <head40> (got '${H}')"
SRC=$(git rev-parse --show-toplevel 2>/dev/null) || fail "not inside a git checkout"
git -C "$SRC" cat-file -e "$H^{commit}" 2>/dev/null || fail "head $H is not in $SRC"
v=$(cargo --version 2>/dev/null) || fail "cargo is not runnable"
case "$v" in cargo\ [0-9]*) ;; *) fail "cargo on PATH is not a real cargo ($v)" ;; esac
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$SRC/backend/target}"
T=$(mktemp -d /tmp/tl-smoke.XXXXXX) || fail "mktemp"
trap 'rm -rf "$T"' EXIT
git clone -q --shared --no-checkout "$SRC" "$T/r" 2>/dev/null || fail "git clone --shared of $SRC"
cd "$T/r" || fail "cd clone"
git checkout -q --detach "$H" || fail "checkout $H"
git update-ref refs/remotes/origin/main "$H" || fail "set origin/main in the clone"
[ -f "$FILE" ] || fail "$FILE is absent at ${H:0:10}"
[ -f scripts/check-tests-lane.sh ] || fail "scripts/check-tests-lane.sh is absent at ${H:0:10}"
echo "// tl-smoke: one synthetic comment line (not a real change)" >> "$FILE"
git -c user.name=tl-smoke -c user.email=tl-smoke@invalid commit -q -am "tl-smoke: one comment line in $FILE" \
  || fail "synthetic commit"
echo "TL-SMOKE touched crate=$CRATE file=$FILE head=${H:0:10} smoke=$(git rev-parse --short=10 HEAD) cargo=$v target=$CARGO_TARGET_DIR"
out="$T/lane.out"
env -u CHECK_TESTS_LANE_BASE bash scripts/check-tests-lane.sh > "$out" 2>&1; rc=$?
grep -aE 'TL-SCOPE|^check-tests-lane:|test result:' "$out" | tail -n 40
echo "-- lane tail"; tail -n 15 "$out"
[ "$rc" = 0 ] || fail "lane rc=$rc"
last=$(grep -av '^[[:space:]]*$' "$out" | tail -n 1)
case "$last" in "check-tests-lane: overall exit=0"|"check-tests-lane: PASS") ;; *) fail "final line was '$last'" ;; esac
ran=$(grep -aoE 'test result: ok\. [0-9]+ passed' "$out" | awk '{s += $4} END {print s + 0}')
[ "$ran" -gt 0 ] 2>/dev/null || fail "ran=$ran: no test executed"
mode=none
if grep -q 'TL-SCOPE' scripts/check-tests-lane.sh; then
  n=$(grep -acE "TL-SCOPE crate=$CRATE mode=(narrow|whole|lib)( |\$)" "$out")
  [ "$n" = 1 ] || fail "expected exactly one TL-SCOPE line for $CRATE, found $n"
  mode=$(grep -aoE "TL-SCOPE crate=$CRATE mode=(narrow|whole|lib)" "$out" | sed 's/.*mode=//')
fi
echo "TL-SMOKE VERDICT=PASS crate=$CRATE file=$FILE mode=$mode ran=$ran"
exit 0
