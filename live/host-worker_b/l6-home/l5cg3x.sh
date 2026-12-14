#!/bin/bash
# l5cg.sh SCRIPT BASE_SHA: one cargo gate row the train's way (L5, 29 Nov; XO task; runs on ec2-buildnode_a only).
# At this tree's root: CARGO_TARGET_DIR = the slot's own target (L6 disk ruling, 29 Nov), REQUIRED_CONTEXTS_JSON_FILE = main's required list, stdin closed,
# its own session, timeout RUN_TIMEOUT 3600 (train2_host.py:36, the cargo-gate limit; 900 is the shell-gate limit).
# Red (rc != 0): re-run ONCE at BASE in its own worktree on the same slot target, then remove the worktree.
# L6 30 Nov 16:4xZ (XO two-strike on gate 5): raw output kept in ~/review_lane/raw/l5cg, PG connection counts around each run, panicked-at lines on red.
# Prints: ROW <script> HEAD-RC=<n> ... and, when red, ROW <script> BASE-RC=<n>.
set -u
S=$1; BASE=$2; ROOT=$(git rev-parse --show-toplevel); T0=${CARGO_TARGET_DIR:?}
RCF=$HOME/review_lane/l5cg-required.json; printf '%s\n' '["Detect Rust changes","Rustfmt","Flutter analyze"]' > "$RCF"
I=bash; case $S in *.py) I=python3;; esac
RD=$HOME/review_lane/raw/l5cg; mkdir -p "$RD"; RB=$RD/$(basename "$S")-$(git -C "$ROOT" rev-parse --short=8 HEAD)-$(date -u +%m%dT%H%M%S)
pgc(){ echo "PGCONN $1 count=$(psql -h 127.0.0.2 -U postgres -Atc 'select count(*) from pg_stat_activity' postgres 2>/dev/null || echo NA)"; }
TO=3600; case $S in *check-vector-security-suites.sh) TO=21600;; esac   # L6 2 Dec XO: 3x cap for the vec both-ways proof (real duration sets the next cap). L6 30 Nov: 8 legs reach only 4/8 in 3600 s on a shared slot (#84902); slot capacity, not a lighter gate
run(){ ( cd "$1" && CARGO_TARGET_DIR="$2" REQUIRED_CONTEXTS_JSON_FILE="$RCF" setsid timeout -k 60 $TO $I "$S" < /dev/null ); }
pgc head-before; t0=$(date +%s); run "$ROOT" "$T0" > /tmp/l5cg.$$ 2>&1; r=$?; pgc head-after; cp /tmp/l5cg.$$ "$RB.head.out"; echo "RAW=$RB.head.out"
echo "ROW $S HEAD-RC=$r secs=$(( $(date +%s) - t0 ))"
grep -E 'NO DATA|NO-DATA|HARNESS UNHEALTHY|FAIL|VERDICT|could not compile|^error' /tmp/l5cg.$$ | tail -n 15 | cut -c1-220
tail -n 4 /tmp/l5cg.$$ | cut -c1-220
[ "$r" != 0 ] && grep -A8 'panicked at' /tmp/l5cg.$$ | head -n 24 | cut -c1-220 | sed 's/^/PANIC| /'
if [ "$r" = 124 ]; then echo "ROW $S HEAD TIMEOUT after ${TO}s = NO DATA (base not re-run)";
elif [ "$r" != 0 ]; then
  W=/tmp/l5cgbase.$$
  if git -C "$ROOT" worktree add -q --detach "$W" "$BASE"; then
    pgc base-before; t0=$(date +%s); run "$W" "$T0" > /tmp/l5cgb.$$ 2>&1; b=$?; pgc base-after; cp /tmp/l5cgb.$$ "$RB.base.out"; echo "RAW=$RB.base.out"
    echo "ROW $S BASE-RC=$b base=${BASE:0:8} secs=$(( $(date +%s) - t0 ))"
    grep -E 'NO DATA|HARNESS UNHEALTHY|FAIL|VERDICT|could not compile' /tmp/l5cgb.$$ | tail -n 8 | cut -c1-220
    git -C "$ROOT" worktree remove --force "$W"
  else echo "ROW $S BASE-RC=NA (base $BASE not checkable)"; fi
fi
rm -f /tmp/l5cg.$$ /tmp/l5cgb.$$; exit "$r"
