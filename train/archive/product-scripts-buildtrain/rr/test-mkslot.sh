#!/bin/bash
# test-mkslot.sh: mkslot.sh renders every slot lean by default (2 Dec 2026 XO disk ruling), --lean is the same, --full-debug
# opts out, and no rendering ever exports RUSTFLAGS (it would REPLACE config rustflags: XO directive 3, 1 Dec).
set -u; D=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
printf 'BT_ROOT=%s\nBT_DIR=%s\nBT_SLOTS_DIR=%s\n' "$T/root" "$D" "$T/out" > "$T/env"
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=1; fi; }
r() { BT_ENV=$T/env bash "$D/mkslot.sh" "$@" --out "$T/o-$1" >/dev/null && cat "$T/o-$1/slot$1-q.sh"; }
lean='CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0; unset RUSTFLAGS; export CARGO_PROFILE_DEV_STRIP=symbols CARGO_PROFILE_TEST_STRIP=symbols'
a=$(r p worker_a); b=$(r q worker_a --lean); c=$(r t worker_b --full-debug)
ok 'default render is lean (debug-off + STRIP, RUSTFLAGS unset)' '[[ "$a" == *"$lean"* ]]'
ok '--lean renders the same cargo env as the default' '[ "$(grep -o "export CARGO_INCREMENTAL=0[^;]*;[^;]*;[^\"]*symbols" <<<"$a")" = "$(grep -o "export CARGO_INCREMENTAL=0[^;]*;[^;]*;[^\"]*symbols" <<<"$b")" ]'
ok '--full-debug drops the lean flags (CARGO_INCREMENTAL=0 only)' '[[ "$c" == *"export CARGO_INCREMENTAL=0;"* && "$c" != *"_DEBUG=0"* && "$c" != *"STRIP"* ]]'
ok 'no rendering exports RUSTFLAGS' '! grep -q "export RUSTFLAGS\|RUSTFLAGS=" <<<"$a$b$c"'
ok 'every slot gets its own band: DB prefix, redis port, cargo/pending/FSL locks, rustc cap' '[[ "$a" == *"LC_DB_PREFIX=sample_project_ci_p "* && "$a" == *"FSL_DB_PREFIX=sample_project_fsl_p "* && "$a" == *"slot-redis.sh 6415;"* && "$a" == *"REDIS_URL=redis://localhost:6415;"* && "$a" == *"NOSTROMO_CARGO_LOCK=/home/builduser/locks/cargo-p.lock"* && "$a" == *"BUILD_TRAIN_PENDING=/home/builduser/locks/pending-p "* && "$a" == *"FSL_LANE_LOCK=/home/builduser/locks/fsl-p.lock"* && "$a" == *"RUSTC_WRAPPER=/home/builduser/locks/rustc-sem.sh"* ]]'
ok 'no placeholder is left unrendered' '! grep -q "@[A-Z_]*@" <<<"$a$b$c"'
ok 'redis ports are unique across every 1- and 2-char slot id' '[ "$(for x in {a..z} {0..9}; do echo $x; for y in {a..z} {0..9}; do echo $x$y; done; done | while read i; do BT_ENV=$T/env bash "$D/mkslot.sh" "$i" worker_a --out "$T/u" >/dev/null && grep -o "slot-redis.sh [0-9]*" "$T/u/slot$i-q.sh"; done | sort | uniq -d | wc -l)" = 0 ]'
ok 'every row exports test lanes 10-33 with an 1800 s wait and one test thread, outside any branch' '[[ "$a" == *": XO-SLOT-BAND; export SAMPLECI_TEST_LANES=10-33 SAMPLECI_TEST_LANE_WAIT=1800 RUST_TEST_THREADS=1; l6fr="* && "$c" == *": XO-SLOT-BAND; export SAMPLECI_TEST_LANES=10-33 SAMPLECI_TEST_LANE_WAIT=1800 RUST_TEST_THREADS=1; l6fr="* ]]'
tb='-ge 200 ]; then export CHECK_TESTS_LANE_BATCH=100; echo'
ok 'batch 100 only when the host has at least 200G free; one RUST_TEST_THREADS export in total' '[[ "$a" == *"$tb"* && "$c" == *"$tb"* ]] && [ "$(grep -o "export CHECK_TESTS_LANE_BATCH=100" <<<"$a" | wc -l)" = 1 ] && [ "$(grep -o "RUST_TEST_THREADS=1;" <<<"$a" | grep -c .)" = 1 ]'
ok 'an unknown option is still refused' '! BT_ENV=$T/env bash "$D/mkslot.sh" z worker_a --bogus --out "$T/x" 2>/dev/null'
[ $bad = 0 ] && echo TEST-MKSLOT PASS || echo TEST-MKSLOT FAIL; exit $bad
