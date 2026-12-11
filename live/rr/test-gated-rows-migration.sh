#!/bin/bash
# test-gated-rows-migration.sh [gated-rows.py to test]  (L6 12 Dec; XO ruling 12 Dec 14:40Z (a), the migration rule narrowed; XO 14:5xZ,
# the Cargo.lock walk narrowed for a workspace-only lock change)
# A change under backend/migrations/ gets the gated rows of the crates it touches, never every DB-backed ($TL) row. A Cargo.lock change
# whose every changed entry is a workspace member (no source) adds just those members; any external package added, removed or moved,
# alone or mixed with member edits, keeps the full reverse-dependency walk.
# Hermetic: a throwaway git repo (three workspace crates, a Cargo.lock) and a throwaway gated-rows.tsv beside a COPY of the script; no cargo, no
# network, nothing in rr/ is written. Fails on the old rule (every $TL row for any migration): run it against
# gated-rows.py.bak-pre-mignarrow to see FAIL. In plain English: proves a migration-only change no longer drags in other crates' suites.
set -u
SRC=${1:-/var/tmp/example-lane/rr/gated-rows.py}
W=$(mktemp -d /tmp/l6-gr-test.XXXXXX); trap 'rm -rf "$W"' EXIT
cp "$SRC" "$W/gated-rows.py"
printf '# crate(s)\tlabel\tcommand\n' > "$W/gated-rows.tsv"
printf 'crate-a\tcrate-a[db]\t$TL cargo test --locked -p crate-a --features db\n' >> "$W/gated-rows.tsv"
printf 'crate-a\tcrate-a[plain]\tcargo test --locked -p crate-a --features plain\n' >> "$W/gated-rows.tsv"
printf 'crate-b\tcrate-b[db]\t$TL cargo test --locked -p crate-b --features db\n' >> "$W/gated-rows.tsv"
printf 'crate-c\tcrate-c[db]\t$TL cargo test --locked -p crate-c --features db\n' >> "$W/gated-rows.tsv"
R=$W/repo; mkdir -p $R/backend/crates/crate-a/src $R/backend/crates/crate-b/src $R/backend/crates/crate-c/src $R/backend/migrations
g() { git -C $R -c user.name=t -c user.email=t@t -c commit.gpgsign=false "$@" >/dev/null; }
g init -q -b main
printf '[workspace]\nmembers = ["crates/*"]\n' > $R/backend/Cargo.toml
for c in a b c; do printf '[package]\nname = "crate-%s"\nversion = "0.1.0"\n' $c > $R/backend/crates/crate-$c/Cargo.toml; echo "// $c" > $R/backend/crates/crate-$c/src/lib.rs; done
printf '[dependencies]\ncrate-a = { path = "../crate-a" }\n' >> $R/backend/crates/crate-b/Cargo.toml   # b path-depends on a (for --transitive)
echo 'select 1;' > $R/backend/migrations/20261201000000_base.sql
lockf() { # <crate-a deps> <crate-c deps> <serde version> <serde checksum> [extra package block]
  printf 'version = 3\n\n[[package]]\nname = "crate-a"\nversion = "0.1.0"\ndependencies = [%s]\n\n' "$1"
  printf '[[package]]\nname = "crate-b"\nversion = "0.1.0"\ndependencies = ["crate-a"]\n\n'
  printf '[[package]]\nname = "crate-c"\nversion = "0.1.0"\ndependencies = [%s]\n\n' "$2"
  printf '[[package]]\nname = "serde"\nversion = "%s"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\nchecksum = "%s"\n\n' "$3" "$4"
  printf '%b' "${5:-}"; }
lockf '' '"serde"' 1.0.0 aaaa > $R/backend/Cargo.lock
g add -A; g commit -q -m base; BASE=$(git -C $R rev-parse HEAD)
pass=0; fail=0
chk() { # <name> <expected labels, space-separated, sorted> <head> [flags...]
  local n=$1 want=$2 h=$3; shift 3
  local got; got=$(cd $W && python3 -I gated-rows.py $R $BASE $h "$@" 2>/dev/null | sed -n 's/^T:\([^|]*\)|.*/\1/p' | sort | tr '\n' ' ' | sed 's/ $//')
  if [ "$got" = "$want" ]; then echo "PASS $n: [$got]"; pass=$((pass+1)); else echo "FAIL $n: want [$want] got [$got]"; fail=$((fail+1)); fi; }
# 1. migration only: no crate touched -> no gated row (old rule: crate-a[db] crate-b[db] crate-c[db])
g checkout -q -b m1 $BASE; echo 'select 2;' > $R/backend/migrations/20261212000000_x.sql; g add -A; g commit -q -m m1; M1=$(git -C $R rev-parse HEAD)
chk migration-only "" $M1
# 2. migration + crate-a's src -> crate-a's rows only, not crate-b[db] or crate-c[db]
g checkout -q -b m2 $M1; echo '// a2' >> $R/backend/crates/crate-a/src/lib.rs; g add -A; g commit -q -m m2; M2=$(git -C $R rev-parse HEAD)
chk migration-plus-crate-a "crate-a[db] crate-a[plain]" $M2
# 3. PRESERVE: a crate-c change without a migration still gets crate-c's row
g checkout -q -b c3 $BASE; echo '// c3' >> $R/backend/crates/crate-c/src/lib.rs; g add -A; g commit -q -m c3; C3=$(git -C $R rev-parse HEAD)
chk crate-c-only "crate-c[db]" $C3
# 4. PRESERVE: --transitive still walks path dependants (a -> b)
chk migration-plus-crate-a-transitive "crate-a[db] crate-a[plain] crate-b[db]" $M2 --transitive
# 5. PRESERVE: --all (the sweep) still gives every row
chk all-rows "crate-a[db] crate-a[plain] crate-b[db] crate-c[db]" $M1 --all
# 6. the old rule stays reachable only on request (--mig-all), for a sweep
chk mig-all-opt-in "crate-a[db] crate-b[db] crate-c[db]" $M1 --mig-all
# Cargo.lock cases (only backend/Cargo.lock changes; crate-b path-depends on crate-a; crate-c uses serde)
lk() { g checkout -q -b $1 $BASE; shift; lockf "$@" > $R/backend/Cargo.lock; g add -A; g commit -q -m lk; git -C $R rev-parse HEAD; }
# 7. (1) workspace-only: crate-a's own lock deps gain crate-c -> crate-a only, no walk to crate-b (old rule: + crate-b[db])
L1=$(lk l1 '"crate-c"' '"serde"' 1.0.0 aaaa); chk lock-member-only "crate-a[db] crate-a[plain]" $L1
# 8. (2) external moved: serde 1.0.0 -> 1.0.1 (version + checksum) -> full walk: serde -> crate-c
L2=$(lk l2 '' '"serde"' 1.0.1 bbbb); chk lock-external-moved "crate-c[db]" $L2
# 9. (3) mixed: crate-a gains crate-c AND serde moves -> full walk: crate-a -> crate-b, serde -> crate-c
L3=$(lk l3 '"crate-c"' '"serde"' 1.0.1 bbbb); chk lock-mixed "crate-a[db] crate-a[plain] crate-b[db] crate-c[db]" $L3
# 10. (4) a NEW external package pulled in by crate-a's new dependency counts as (2) -> full walk: crate-a -> crate-b
L4=$(lk l4 '"tokio"' '"serde"' 1.0.0 aaaa '[[package]]\nname = "tokio"\nversion = "1.0.0"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\nchecksum = "cccc"\n\n')
chk lock-new-external "crate-a[db] crate-a[plain] crate-b[db]" $L4
echo "GATED-ROWS-MIGRATION-TEST pass=$pass fail=$fail ($SRC)"; [ $fail = 0 ]
