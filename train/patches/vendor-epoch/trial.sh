#!/bin/bash
# A302 trial, run as ONE step of ONE row (its slot's lock is held by that row). It changes no train file. $1 = same | changed; $2 = the step's file.
# same:    three checkouts of the row's own commit, the same server tests in each: (1) step on, first; (2) step on; (3) step off = today's form, the twin.
# changed: the same commit, then a commit with a broken vendored crate, then the first again: green, RED, green; with the step on each time.
set -u; mode=$1; step=$2; T=$CARGO_TARGET_DIR; S=$(dirname "$T"); C=$S/remote-clone; H=$(git rev-parse HEAD); case $T in /home/builduser/review_lane-*/remote-target-l6) ;; *) echo "TRIAL bad folder $T"; exit 2;; esac
W=$(mktemp -d "$S/remote-wt/a302-trial.XXXXXX") || exit 2; echo all > "$W/on"; : > "$W/off"
fin(){ for d in "$W"/r*/; do [ -d "$d" ] && git -C "$C" worktree remove --force "$d" 2>/dev/null; done; rm -f "${T:?}/.l6-vendor-epoch" "$W/on" "$W/off"; mkdir -p ~/review_lane/detached/a302; mv "$W"/*.log ~/review_lane/detached/a302/ 2>/dev/null; rmdir "$W" 2>/dev/null; }
trap fin EXIT
mkdir -p ~/review_lane/detached/a302; exec > >(tee ~/review_lane/detached/a302/summary-$mode.txt) 2>&1
API="s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness"   # the pair watch's own set
run(){ # <n> <commit> <on|off> <command...>
  local n=$1 c=$2 sw=$3 l="$W/$mode-r$1.log" t0 rc; shift 3
  git -C "$C" worktree add --detach "$W/r$n" "$c" >/dev/null 2>&1 || { echo "TRIAL no checkout"; exit 2; }
  python3 -I "$step" "$W/r$n" "$T" "$W/$sw" 2>&1 | tee "$l"
  t0=$(date +%s); ( cd "$W/r$n/backend" && "$@" ) >> "$l" 2>&1 </dev/null; rc=$?
  echo "TRIAL $mode run $n step=$sw commit=${c:0:8} rc=$rc secs=$(( $(date +%s) - t0 )) outside-crates-compiled=$(grep -aE "^ *Compiling " "$l" | grep -vc "(/") vendored-compiled=$(grep -aE "^ *Compiling .*/backend/vendor/" "$l" | wc -l) own-compiled=$(grep -aE "^ *Compiling .*/backend/crates/" "$l" | wc -l)"
  grep -aE "^test .* \.\.\. |^ +(PASS|FAIL) " "$l" | sed -E 's/\[ *[0-9.]+s\]//; s/\( *[0-9]+\/[0-9]+\)//; s/ +/ /g' | sort > "$l.tests"
  echo "TRIAL $mode run $n tests=$(wc -l < "$l.tests") passed=$(grep -cE "ok$|PASS" "$l.tests") names-and-results=$(sha256sum < "$l.tests" | cut -c1-12)"; rm -f "$l.tests"
  grep -aE "^error|A302 trial" "$l" | head -3; return 0; }
if [ "$mode" = same ]; then
  tests(){ bash ../scripts/api-fold-ci-run.sh --locked --features "$API" --stems "pr_2026_12_14_s13_7_describe_floor_deployed_run_tests pr_2026_12_17_g172_3c_first_day_flows_tests"; }
  run 1 "$H" on tests; run 2 "$H" on tests; run 3 "$H" off tests
else
  small(){ cargo test --locked -p sample_project-arrow-flight --features engine --lib; }
  git -C "$C" worktree add --detach "$W/rv" "$H" >/dev/null 2>&1 && printf '\ncompile_error!("A302 trial: a changed vendored crate");\n' >> "$W/rv/backend/vendor/arrow-ipc/src/lib.rs" || exit 2
  V=$(cd "$W/rv" && GIT_AUTHOR_DATE=2026-12-20T00:00:00Z GIT_COMMITTER_DATE=2026-12-20T00:00:00Z git -c user.name=trial -c user.email=trial@localhost commit -qam "trial, never pushed" && git rev-parse HEAD) || exit 2
  run 1 "$H" on small; run 2 "$H" on small; run 3 "$V" on small; run 4 "$H" on small; run 5 "$H" on small
fi
echo "TRIAL $mode done"
