#!/usr/bin/env bash
# fixture-xarm.sh [staged|live] (default: staged if ./cluster_keep.py is beside it, else live): the XARM guard in cluster_keep.py (XO 13 Dec 16:3xZ). An XARM path is accepted only if the test
# sits under a cfg(feature = "cluster-mode") gate at the sha. Real-tree cases at main 34fed2fe plus a scratch git repo for the
# edge shapes (not/any/all, comment, string, doc comment, nested module, same fn name in two modules). Exit 0 only when FAIL=0.
set -u
D=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); GR=/home/reviewer/src/sample_project6; LIVE=/var/tmp/example-lane/rr/cluster-keep.tsv
# Mode: staged = ./cluster_keep.py beside this script; live = the installed /var/tmp/example-lane/rr/cluster_keep.py. With no argument it
# runs staged when a staged copy sits beside it, else live (so `bash train/patches/cluster-keep/fixture-xarm.sh` works from the repo).
MODE=${1:-}; [ -n "$MODE" ] || { [ -f "$D/cluster_keep.py" ] && MODE=staged || MODE=live; }
case "$MODE" in staged) HLP=$D/cluster_keep.py; [ -f "$HLP" ] || { echo "FIXTURE-XARM: no staged $HLP beside this script; run: fixture-xarm.sh live"; exit 2; };; live) HLP=/var/tmp/example-lane/rr/cluster_keep.py;; *) echo "usage: fixture-xarm.sh [staged|live]"; exit 2;; esac
M=70e2b92d3867aa2f825d6455163b7222f68633d9
W=$(mktemp -d /tmp/lane_six/ckx.XXXXXX); trap 'rm -rf "$W"' EXIT
P=0; F=0; ok() { P=$((P+1)); echo "PASS $*"; }; bad() { F=$((F+1)); echo "FAIL $*"; }
# run <name> <want rc> <want stderr substring> <keep> <git> <sha> [sub]
run() { local n=$1 w=$2 s=$3 k=$4 g=$5 h=$6 sub=${7:-nextest} rc
  if [ "$sub" = cmd ]; then echo '$TL cargo test --locked -p sample_project-api --features s3,cluster-mode --test x' | python3 -I "$HLP" cmd --keep "$k" --fold 1 --git "$g" --sha "$h" > $W/o 2> $W/e; rc=$?
  else python3 -I "$HLP" nextest --keep "$k" --git "$g" --sha "$h" > $W/o 2> $W/e; rc=$?; fi
  if [ $rc -eq $w ] && grep -qF -- "$s" $W/e; then ok "$n (rc=$rc)"; else bad "$n rc=$rc want $w; stderr: $(head -c 300 $W/e)"; fi; }
addx() { cp "$LIVE" "$W/$1.tsv"; printf 'XARM\t%s\t%s\n' "${2%%::*}" "$2" >> "$W/$1.tsv"; echo "$W/$1.tsv"; }
T=pr_2026_09_29_doctor_trusted_proxy_loopback_tests; FG=pr_2026_07_12_fleet_gate_tests
run r1-live-five-gated 0 "xarm=5" "$LIVE" $GR $M
run r2-ungated-real-test-refused 3 "not under a cfg(feature = \"cluster-mode\") gate" "$(addx r2 $T::health_is_unchanged_by_the_loopback_finding)" $GR $M
run r3-other-inner-cfg-not-a-gate 3 "not under a cfg" "$(addx r3 $FG::single_node_mode_not_active_skips_the_gate)" $GR $M
run r4-missing-test-refused 3 "no fn no_such_test_here" "$(addx r4 $sample::tests::case_001)" $GR $M
run r5-missing-module-refused 3 "no module nope" "$(addx r5 $sample::tests::case_002)" $GR $M
DV=$sample::tests::case_003
grep -vF "$DV" "$LIVE" > $W/r6.tsv; printf 'XARM\t%s\t%s\n' $T "$DV" >> $W/r6.tsv
run r6-gated-module-other-test-ok 0 "arm_tests=39 xarm=6" $W/r6.tsv $GR $M
run r6b-helper-fn-not-a-test 3 "has no test attribute" "$(addx r6b $sample::tests::case_004)" $GR $M
run r7-cmd-path-refuses-too 3 "not under a cfg" "$(addx r7 $T::health_is_unchanged_by_the_loopback_finding)" $GR $M cmd
run r8-cmd-path-live-ok 0 "CLUSTER-KEEP " "$LIVE" $GR $M cmd
run r9-gate-in-path-without-mod-refused 3 "no fn cluster_doctor_reports_the_row_as_warn_never_fail" "$(addx r9 $T::cluster_doctor_reports_the_row_as_warn_never_fail)" $GR $M
# ---- scratch repo: edge shapes
S=$W/repo; mkdir -p $S/backend/crates/sample_project-api/tests; git -C $S init -q
printf '[[test]]\nname = "api_cluster_0"\n[[test]]\nname = "api_cluster_1"\n' > $S/backend/crates/sample_project-api/Cargo.toml
cat > $S/backend/crates/sample_project-api/tests/fx_tests.rs <<'RS'
//! #[cfg(feature = "cluster-mode")] in a module doc comment is no gate
#[test] fn b_whole() {}
#[cfg(not(feature = "cluster-mode"))]
#[test] fn under_not() {}
#[cfg(any(feature = "cluster-mode", test))]
#[test] fn under_any() {}
#[cfg(all(feature = "cluster-mode", feature = "s3"))]
#[tokio::test(flavor = "multi_thread")]
async fn under_all() {}
#[cfg(feature = "cluster-mode")]
/// a doc comment between the gate and the fn; braces in a string: "{{{" and a char '{'
#[test]
pub(crate) async fn gate_then_doc() { let _s = "}}}"; let _c = '}'; }
// #[cfg(feature = "cluster-mode")]
#[test] fn gate_only_in_comment() {}
const GATE: &str = "#[cfg(feature = \"cluster-mode\")]";
#[test] fn after_string_const() {}
mod outer {
    #[cfg(feature = "cluster-mode")]
    pub mod inner { #[test] fn deep() { if true { } } }
    #[test] fn deep() {}
}
#[cfg(feature = "cluster-mode")]
mod gated { #[test] fn twin() {} }
mod open { #[test] fn twin() {} }
RS
printf '#[test] fn b() {}\n' > $S/backend/crates/sample_project-api/tests/b_tests.rs
printf '#[cfg(feature = "cluster-mode")]\nfn helper() {}\n' >> $S/backend/crates/sample_project-api/tests/fx_tests.rs
git -C $S add -A; git -C $S -c user.email=f@x -c user.name=f commit -qm fx; SS=$(git -C $S rev-parse HEAD)
sk() { local n=$1; shift; printf 'B\tb_tests\n' > $W/$n.tsv; for p; do printf 'XARM\tfx_tests\tfx_tests::%s\n' "$p" >> $W/$n.tsv; done; echo $W/$n.tsv; }
run s1-not-refused 3 "not under a cfg" "$(sk s1 under_not)" $S $SS
run s2-any-refused 3 "not under a cfg" "$(sk s2 under_any)" $S $SS
run s3-all-ok 0 "xarm=1" "$(sk s3 under_all)" $S $SS
run s4-gate-doc-attrs-between-ok 0 "xarm=1" "$(sk s4 gate_then_doc)" $S $SS
run s5-gate-in-comment-refused 3 "not under a cfg" "$(sk s5 gate_only_in_comment)" $S $SS
run s6-gate-in-string-refused 3 "not under a cfg" "$(sk s6 after_string_const)" $S $SS
run s7-nested-gated-mod-ok 0 "xarm=1" "$(sk s7 outer::inner::deep)" $S $SS
run s8-same-name-ungated-mod-refused 3 "not under a cfg" "$(sk s8 outer::deep)" $S $SS
run s9-twin-gated-ok 0 "xarm=1" "$(sk s9 gated::twin)" $S $SS
run s10-twin-open-refused 3 "not under a cfg" "$(sk s10 open::twin)" $S $SS
run s11-module-doc-comment-not-a-gate 3 "not under a cfg" "$(sk s11 b_whole)" $S $SS
run s13-gated-helper-not-a-test 3 "has no test attribute" "$(sk s13 helper)" $S $SS
run s12-all-bad-listed 3 "2 XARM path(s)" "$(sk s12 under_not open::twin under_all)" $S $SS
echo "FIXTURE-XARM PASS=$P FAIL=$F ($MODE)"; [ $F -eq 0 ]
