#!/bin/bash
# Fleet-side halves of rust-overlap.sh, with a throwaway git repo and a fake host that always fails (no build host used).
# The host half is proven for real by the red-first run on #87169 (README).
set -u; S=${1:-$(dirname "$0")/rust-overlap.sh}; T=$(mktemp -d); pass=0; fail=0
ok() { if eval "$2"; then echo "PASS $1"; pass=$((pass+1)); else echo "FAIL $1"; fail=$((fail+1)); fi; }
g() { git -C $T/r "$@"; }
git init -q $T/r; g config user.email t@t; g config user.name t
mkdir -p $T/r/backend/crates/alpha/src $T/r/backend/crates/beta/src
printf '[package]\nname = "alpha-crate"\n' > $T/r/backend/crates/alpha/Cargo.toml; printf '[package]\nname = "beta"\n' > $T/r/backend/crates/beta/Cargo.toml
echo 1 > $T/r/backend/crates/alpha/src/lib.rs; echo 1 > $T/r/backend/crates/beta/src/lib.rs; g add -A; g commit -qm base; B=$(g rev-parse HEAD)
echo 2 >> $T/r/backend/crates/alpha/src/lib.rs; g commit -qam main1; TIP=$(g rev-parse HEAD)
g checkout -q $B; echo 3 >> $T/r/backend/crates/beta/src/lib.rs; g commit -qam pr-beta; HB=$(g rev-parse HEAD)
g checkout -q $B; echo 4 >> $T/r/backend/crates/alpha/src/lib.rs; g commit -qam pr-alpha; HA=$(g rev-parse HEAD)
printf '#!/bin/bash\nexit 255\n' > $T/badbh; E="RUST_OVERLAP_GIT=$T/r RUST_OVERLAP_LOG=$T/log RUST_OVERLAP_OFF_FILE=$T/OFF RUST_OVERLAP_BH=$T/badbh RUST_OVERLAP_ARMLOG=/dev/null RUST_OVERLAP_DETAIL_DIR=$T/d RUST_OVERLAP_CACHE=$T/cache"
run() { env $E bash $S "$@" 2>&1; echo "rc=$?"; }
o=$(run 1 main $TIP $HB); ok "no shared .rs file: NOT-RUN, rc 0" '[[ "$o" == *"RUST-OVERLAP NOT-RUN"* && "$o" == *"rc=0"* ]]'
o=$(run 2 main $TIP $HA); ok "shared file, host unreachable: CANNOT-RUN fails OPEN (rc 0)" '[[ "$o" == *"RUST-OVERLAP CANNOT-RUN"* && "$o" == *"rc=0"* ]]'
ok "the crate name comes from [package] name, not the dir" 'grep -q "crates=alpha-crate" $T/log'
ok "every verdict logs secs=" '[ "$(grep -c " secs=[0-9]* " $T/log)" = 2 ]'
touch $T/OFF; o=$(run 3 main $TIP $HA); ok "OFF switch: OFF, rc 0, host not contacted" '[[ "$o" == *"RUST-OVERLAP OFF"* && "$o" == *"rc=0"* ]]'; rm -f $T/OFF
o=$(run 4 main nothex $HA); ok "bad input fails OPEN (rc 0)" '[[ "$o" == *"CANNOT-RUN"* && "$o" == *"rc=0"* ]]'
# the arm base narrows: with an arm at TIP for this head, nothing changed on main since -> NOT-RUN
echo "x ARM 5 head=${HA:0:8} base=$TIP host=h" > $T/arm; g checkout -q $TIP; echo 5 >> $T/r/backend/crates/alpha/src/lib.rs; g commit -qam pr-on-tip; HM=$(g rev-parse HEAD)
echo "x ARM 5 head=${HM:0:8} base=$TIP host=h" > $T/arm
o=$(env $E RUST_OVERLAP_ARMLOG=$T/arm bash $S 5 main $TIP $HM 2>&1); ok "arm base = tip: nothing moved since the arm, NOT-RUN" '[[ "$o" == *"NOT-RUN"* && "$o" == *"arm base"* ]]'
# the verdict cache: a STOP for this exact head and tip is reused (rc 11, CACHED-STOP), with no host contact
mkdir -p $T/cache; printf 'STOP-NEW-ERRORS\tbeta\tnew_errors=1 first="x"\n' > $T/cache/$HA-$TIP
o=$(run 7 main $TIP $HA); ok "cached STOP for this head and tip: CACHED-STOP rc 11, no host" '[[ "$o" == *"RUST-OVERLAP CACHED-STOP"* && "$o" == *"rc=11"* ]]'
o=$(run 8 main $TIP $HB); ok "another head is not served from the cache" '[[ "$o" != *CACHED* ]]'
printf 'PASS\tbeta\tfiles=x\n' > $T/cache/$HA-$TIP; o=$(run 9 main $TIP $HA); ok "cached PASS: CACHED-PASS rc 0" '[[ "$o" == *"CACHED-PASS"* && "$o" == *"rc=0"* ]]'
rm -rf $T/cache
# the brake: ten checks with a median over the limit write the OFF file
: > $T/log; for i in $(seq 10); do echo "2026-12-17T00:00:00Z pr=$i branch=main tip=a head=b PASS secs=700 crates=x" >> $T/log; done
o=$(run 6 main $TIP $HA); ok "brake: median 700 s over 10 checks writes OFF, rc 0" '[[ "$o" == *"brake: median 700s"* && "$o" == *"rc=0"* ]] && grep -q "^BRAKE " $T/OFF'
rm -f $T/OFF
echo "$pass passed, $fail failed"; rm -rf $T; [ $fail = 0 ]
