#!/usr/bin/env bash
#
# test-lane-claim-race-test.sh — prove test-lane.sh never lets two runs hold one lane at once.
#
# ## In plain English
#
# `test-lane.sh` gives each test run its own database by claiming a numbered lane. It claimed with `mkdir`, and on a
# host whose /usr/bin/mkdir is uutils coreutils (Ubuntu 26.04) two runs starting together could both be told they made
# the directory, so both used one database and one dropped it under the other. These checks start several runs at the
# same instant on a single lane, many times, and fail if two of them were ever inside the lane together. They use
# logging-only stand-ins for `psql` and `redis-cli` and a private lock folder, so nothing real is created or dropped.
#
# - P0 (probe, informational): which mkdir this host has, and how often two concurrent mkdirs of one path both win.
# - C1: R rounds of K runs released together onto lane 92: no two runs ever overlap, and every run completes.
# - C2: a claim that exists but has no pid yet (a claim being written) is never taken.
# - C3: a claim naming a dead pid is reclaimed (the run goes ahead).
# - C4: an older test-lane.sh's lock directory with a LIVE pid and no claim file is respected.
# - C5: a finished run leaves neither its claim nor its lock directory behind.
# - C6: `--cleanup` leaves a lane whose claim names a dead pid while its lock directory names a LIVE one (an older
#   test-lane.sh that reclaimed it): nothing is dropped. (#9528's plan: stale only when NEITHER pid is alive.)
# - C7 (C6's twin): `--cleanup` cleans a lane whose claim and directory both name dead pids, and drops its database.
#
# Run:  ./scripts/test-lane-claim-race-test.sh [--script PATH] [--rounds R] [--runs K]
#       --script: the test-lane.sh under test (default this tree's); pass origin/main's copy to see C1/C2 go RED
#       (C6 is RED on any copy before 2026-10-12, whose --cleanup read only the claim's pid).
# Exit: 0 pass, 1 FAIL, 2 NO DATA (the harness itself did not work). No PostgreSQL or Redis needed.
#
# NIST SA-11, CM-3.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LANE="$HERE/test-lane.sh"
# This test is about lane claiming only, with stand-in psql/redis-cli: leave the lane database empty, so no run
# reaches the migration step (it would compile and run lane_migrate against a stand-in).
export SAMPLECI_TEST_LANE_EMPTY_DB=1
ROUNDS=10
RUNS=3
while [ $# -gt 0 ]; do
    case "$1" in
        --script) LANE="${2:?--script needs a path}"; shift 2 ;;
        --rounds) ROUNDS="${2:?}"; shift 2 ;;
        --runs)   RUNS="${2:?}"; shift 2 ;;
        -h|--help) sed -n '3,25p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done
[ -s "$LANE" ] || { echo "NO DATA: $LANE missing or empty" >&2; exit 2; }

WORK="$(mktemp -d)" || { echo "NO DATA: mktemp failed" >&2; exit 2; }
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/bin" "$WORK/locks"
for tool in psql redis-cli; do
    printf '#!/bin/sh\necho "%s $*" >> "%s/shim.log"\nexit 0\n' "$tool" "$WORK" > "$WORK/bin/$tool"
    chmod +x "$WORK/bin/$tool"
done
LOCKS="$WORK/locks"

PASS=0; FAIL=0; NODATA=0
ok()     { printf '  PASS     %s\n' "$1"; PASS=$((PASS + 1)); }
bad()    { printf '  FAIL     %s\n     -> %s\n' "$1" "$2"; FAIL=$((FAIL + 1)); }
nodata() { printf '  NO DATA  %s\n     -> %s\n' "$1" "$2"; NODATA=$((NODATA + 1)); }

# One test-lane run on lane 92 only: $1 = lane wait (s), $2 = payload, $3 = output file.
run() {
    env PATH="$WORK/bin:$PATH" SAMPLECI_TEST_LANE_LOCK_ROOT="$LOCKS" SAMPLECI_TEST_LANES=92-92 SAMPLECI_TEST_LANE_WAIT="$1" \
        bash "$LANE" bash -c "$2" > "$3" 2> "$3.err"
}

printf '== test-lane claim race test (%s) ==\n' "$LANE"

# P0: the host's mkdir, measured the same way as the 2026-10-07 finding (informational; never a verdict).
d="$WORK/probe"; mkdir -p "$d"; dbl=0
for r in $(seq 1 40); do
    c=$( (for _ in 1 2 3 4; do (mkdir "$d/x$r" 2>/dev/null && echo won) & done; wait) | grep -c won)
    [ "$c" -gt 1 ] && dbl=$((dbl + 1))
done
printf '  INFO     P0: mkdir is %s; 4 concurrent mkdirs of one path both won in %d of 40 rounds\n' \
    "$(readlink -f "$(command -v mkdir)")" "$dbl"

# C1: R rounds, K runs released together through a barrier onto the one lane.
TRACE="$WORK/trace"; : > "$TRACE"
payload="echo \"s \$\$\" >> '$TRACE'; sleep 0.3; echo \"e \$\$\" >> '$TRACE'"
completed=0; rcbad=0; worst=0
for r in $(seq 1 "$ROUNDS"); do
    rm -f "$WORK/go"; pids=""
    for k in $(seq 1 "$RUNS"); do
        ( while [ ! -e "$WORK/go" ]; do sleep 0.01; done; run 60 "$payload" "$WORK/c1.$r.$k" ) & pids="$pids $!"
    done
    sleep 0.2; : > "$WORK/go"
    for p in $pids; do wait "$p" || rcbad=$((rcbad + 1)); done
done
completed="$(grep -c '^e ' "$TRACE")"
worst="$(awk '$1=="s"{n++; if(n>m)m=n} $1=="e"{n--} END{print m+0}' "$TRACE")"
if [ "$completed" -ne $((ROUNDS * RUNS)) ] || [ "$rcbad" -ne 0 ]; then
    nodata "C1 contention" "completed=$completed of $((ROUNDS * RUNS)), failed runs=$rcbad (see $WORK/c1.*.err)"
elif [ "$worst" -gt 1 ]; then
    bad "C1: $ROUNDS rounds x $RUNS runs released together onto one lane" \
        "$worst runs were inside lane 92 at once: two runs shared one database"
else
    ok "C1: $ROUNDS rounds x $RUNS runs released together onto one lane, never two inside it at once ($completed runs)"
fi

# C2: a claim that exists with no pid yet (being written) is never taken.
rm -rf "$LOCKS"/92.*; : > "$LOCKS/92.claim"
run 6 'echo RAN' "$WORK/c2"; rc=$?
if [ "$rc" -ne 0 ] && grep -q 'no free lane' "$WORK/c2.err"; then
    ok "C2: a claim with no pid yet (a claim being written) is not taken"
elif grep -q RAN "$WORK/c2"; then
    bad "C2: a claim with no pid yet is not taken" "the run took lane 92 while another run was claiming it"
else
    nodata "C2" "rc=$rc and no 'no free lane' message (see $WORK/c2.err)"
fi
rm -rf "$LOCKS"/92.*

# C3: a claim naming a dead pid is reclaimed.
( exit 0 ) & dead=$!; wait "$dead"
if kill -0 "$dead" 2>/dev/null; then
    nodata "C3" "pid $dead is alive again (reused); cannot stage a dead owner"
else
    printf '%s' "$dead" > "$LOCKS/92.claim"; mkdir -p "$LOCKS/92.lock"; printf '%s' "$dead" > "$LOCKS/92.lock/pid"
    run 30 'echo RAN' "$WORK/c3"; rc=$?
    if [ "$rc" -eq 0 ] && grep -q RAN "$WORK/c3"; then
        ok "C3: a lane whose owner died is reclaimed"
    else
        bad "C3: a lane whose owner died is reclaimed" "rc=$rc (see $WORK/c3.err)"
    fi
fi
rm -rf "$LOCKS"/92.*

# C4: an older test-lane.sh's lock directory (live pid, no claim file) is respected.
sleep 30 & live=$!
mkdir -p "$LOCKS/92.lock"; printf '%s' "$live" > "$LOCKS/92.lock/pid"
run 6 'echo RAN' "$WORK/c4"; rc=$?
kill "$live" 2>/dev/null; wait "$live" 2>/dev/null
if [ "$rc" -ne 0 ] && grep -q 'no free lane' "$WORK/c4.err"; then
    ok "C4: an older run's live lock directory (no claim file) is respected"
elif grep -q RAN "$WORK/c4"; then
    bad "C4: an older run's live lock directory is respected" "the run took lane 92 from a live older run"
else
    nodata "C4" "rc=$rc and no 'no free lane' message (see $WORK/c4.err)"
fi
rm -rf "$LOCKS"/92.*

# C5: a finished run leaves nothing behind.
run 30 'echo RAN' "$WORK/c5"; rc=$?
if [ "$rc" -ne 0 ]; then
    nodata "C5" "the run failed rc=$rc (see $WORK/c5.err)"
elif [ -e "$LOCKS/92.claim" ] || [ -e "$LOCKS/92.lock" ]; then
    bad "C5: a finished run releases the lane" "left: $(ls "$LOCKS" | tr '\n' ' ')"
else
    ok "C5: a finished run leaves neither its claim nor its lock directory"
fi

# C6 / C7: --cleanup and the two pids. One `--cleanup` on lane 92, stand-ins only.
cleanup() {
    env PATH="$WORK/bin:$PATH" SAMPLECI_TEST_LANE_LOCK_ROOT="$LOCKS" SAMPLECI_TEST_LANES=92-92 \
        bash "$LANE" --cleanup > "$1" 2> "$1.err"
}
drops92() { local c; c="$(grep -c 'DROP DATABASE IF EXISTS sample_project_test_l92' "$WORK/shim.log" 2>/dev/null)"; echo "${c:-0}"; }
( exit 0 ) & dead=$!; wait "$dead"
if kill -0 "$dead" 2>/dev/null; then
    nodata "C6/C7" "pid $dead is alive again (reused); cannot stage a dead owner"
else
    sleep 30 & live=$!
    printf '%s' "$dead" > "$LOCKS/92.claim"; mkdir -p "$LOCKS/92.lock"; printf '%s' "$live" > "$LOCKS/92.lock/pid"
    before="$(drops92)"; cleanup "$WORK/c6"; rc=$?
    kill "$live" 2>/dev/null; wait "$live" 2>/dev/null
    if [ "$rc" -ne 0 ]; then
        nodata "C6" "--cleanup failed rc=$rc (see $WORK/c6.err)"
    elif [ -d "$LOCKS/92.lock" ] && [ "$(drops92)" -eq "$before" ]; then
        ok "C6: --cleanup leaves a lane whose claim is dead but whose lock directory names a live pid"
    else
        bad "C6: --cleanup leaves a lane whose lock directory names a live pid" \
            "it cleaned the lane under a live run (lock dir present: $([ -d "$LOCKS/92.lock" ] && echo yes || echo no), drops $before -> $(drops92))"
    fi
    rm -rf "$LOCKS"/92.*
    printf '%s' "$dead" > "$LOCKS/92.claim"; mkdir -p "$LOCKS/92.lock"; printf '%s' "$dead" > "$LOCKS/92.lock/pid"
    touch -d '2 minutes ago' "$LOCKS/92.claim" 2>/dev/null || true
    before="$(drops92)"; cleanup "$WORK/c7"; rc=$?
    if [ "$rc" -ne 0 ]; then
        nodata "C7" "--cleanup failed rc=$rc (see $WORK/c7.err)"
    elif [ ! -e "$LOCKS/92.lock" ] && [ ! -e "$LOCKS/92.claim" ] && [ "$(drops92)" -gt "$before" ]; then
        ok "C7: --cleanup cleans a lane whose claim and lock directory both name dead pids, and drops its database"
    else
        bad "C7: --cleanup cleans a lane whose owners are both dead" "left: $(ls "$LOCKS" | tr '\n' ' ') drops $before -> $(drops92)"
    fi
    rm -rf "$LOCKS"/92.*
fi

# Harness health: every run's teardown reached the stand-ins (nothing real was dropped).
drops="$(grep -c 'DROP DATABASE IF EXISTS sample_project_test_l92' "$WORK/shim.log" 2>/dev/null)"; drops="${drops:-0}"
if [ "$drops" -ge $((ROUNDS * RUNS)) ]; then
    ok "stand-ins received every lane-92 drop ($drops; nothing real was dropped)"
else
    nodata "stand-ins" "only $drops lane-92 drops reached the stand-ins (wanted >= $((ROUNDS * RUNS)))"
fi

printf '== %d passed, %d failed, %d no data ==\n' "$PASS" "$FAIL" "$NODATA"
[ "$FAIL" -gt 0 ] && exit 1
[ "$NODATA" -gt 0 ] && exit 2
exit 0
