# re-place l6tls15488 #85488 from launcher 1555 (verbatim; head 56d2aecb)
( H=3062feb1125fa0b1c14e968095ba0adaefd90247
# postcut-rows-65.sh (5 Dec 04:3xZ): L4 #85764 362c0a02 zstd golden row (expect parquet golden RED; L4 wants left/right SHA-256), then L5 #85763 4f20cb2f receipts (isolated-runner self-test, check-tests-lane -p sampleci-accesscheck for the batch-order line).
# postcut-rows-64.sh (5 Dec 04:2xZ, L4): #85762 a7ee0cd1 (test-only, main): gate rows T:test-sampleci-day1-leader + T:test-sampleci-appliance-arm (ROOT_CWD).
# before its launch (moved = SKIP). Slot from slotpick over both hosts (LOAD-HOLD 90, PACE retry). A gate row stays under the
# remote arg limit (13 gates = 152448 bytes refused): at most 9 gates per row.
set -u; RR=/var/tmp/example-lane/rr; C=/home/reviewer/src/sample_project6; cd $RR
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
cur() { (cd $C && gh pr view $1 --json headRefOid,state -q '.headRefOid+" "+.state' 2>/dev/null); }
okhead() { local c; c=$(cur $1); [ "${c%% *}" = "$2" ] && [ "${c##* }" = OPEN ] || { echo "SKIP #$1 ${3:-}: head now '${c}', want ${2:0:8}"; return 1; }; }
pick() { local s i; for i in $(seq 1 480); do s=$(SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null 2>/dev/null)
  [ -n "$s" ] && [ "$s" != HOLD ] && { echo "$s"; return; }; sleep 30; done; echo ""; }
res() { echo "$1" | grep -aE 'DETACHED-LAUNCH|ERROR|could not|remote command is|NEED-|GATED-NONE|TL-NOFIX' | tail -n 2 | tr '\n' ' ' | cut -c1-200; }
gate() { local p=$1 H=$2 TP=$3 db=$4 G=$5; okhead $p $H $TP || return; local s; s=$(pick $TP $p $db); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 timeout 200 bash queue-X-gaterow.sh $H $TP "$G" 2>&1)")"; }
gated() { local p=$1 H=$2 B=$3 only=$4 sfx=$5; okhead $p $H gated$sfx || return; local s; s=$(pick gated$sfx $p 1); [ -n "$s" ] || { echo "SKIP #$p gated$sfx: no pick"; return; }
  echo "#$p gated$sfx-${H:0:8}-$s :: $(res "$(L6_GATED_ONLY="$only" L6_TAGSFX=$sfx L6_SLOT=$s L6_ENV_U=1 timeout 300 bash queue-X-gated.sh $H $B 2>&1)")"; }
rows() { local p=$1 H=$2 TP=$3 db=$4; shift 4; okhead $p $H $TP || return; local s; s=$(pick $TP $p $db); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 timeout 200 bash queue-X-l1-rows.sh $TP $H "$@" 2>&1)")"; }
chat() { local p=$1 H=$2 TP=$3; okhead $p $H $TP || return; echo "#$p $TP-${H:0:8} :: $(res "$(L6_CHATTAG=$TP-${H:0:8} L6_ENV_U=1 timeout 600 bash queue-X-chatfull.sh $H 2>&1)")"; }
TL="awk '{print} /^test .* \\.\\.\\. (ok|FAILED|ignored)/{print \"TLINE(passed-scan) \" \$0}'"
tl() { echo "$1 2>&1 | $TL; exit \${PIPESTATUS[0]}"; }
EF='^T:sample_project-api\[embedded-frontend\]$'
rowsr() { local p=$1 H=$2 TP=$3 db=$4; shift 4; okhead $p $H $TP || return; local s; s=$(pick $TP $p $db); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 timeout 200 bash /tmp/lane_six/queue-X-l1-rows-run.sh $TP $H "$@" 2>&1)")"; }
. /tmp/lane_six/lp.sh
chat() { local p=$1 H=$2 TP=$3 o; okhead $p $H $TP || return; o=$(SLOTPICK_TAGHINT="$TP #$p" L6_CHATTAG=$TP-${H:0:8} L6_ENV_U=1 timeout 14400 bash queue-X-chatfull.sh $H 2>&1); r=$(res "$o"); [ -n "$r" ] || r="NO-LAUNCH-LINE: $(echo "$o" | tail -n 3 | tr "\n" " " | cut -c1-300)"; echo "#$p $TP-${H:0:8} :: $r"; }   # L6 5 Dec 12:3xZ (XO): PRIO hint + 4 h timeout; never silent
rq() { local p=$1 H=$2 TP=$3 db=$4 sc=$5 sfx=${6:-}; okhead $p $H $TP || return; local s; s=$(pick $TP $p $db); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 L6_TAGSFX=$sfx timeout 200 bash $( case "$sc" in /*) echo "$sc";; *) echo /var/tmp/example-lane/rr/$sc;; esac ) $H 2>&1)")"; }
chat() { local p=$1 H=$2 TP=$3 o; okhead $p $H $TP || return; o=$(SLOTPICK_TAGHINT="$TP #$p" L6_CHATTAG=$TP-${H:0:8} L6_ENV_U=1 timeout 14400 bash queue-X-chatfull.sh $H 2>&1); r=$(res "$o"); [ -n "$r" ] || r="NO-LAUNCH-LINE: $(echo "$o" | tail -n 3 | tr "\n" " " | cut -c1-300)"; echo "#$p $TP-${H:0:8} :: $r"; }   # L6 5 Dec 12:3xZ (XO): PRIO hint + 4 h timeout; never silent
# postcut-rows-1555.sh (L6 9 Dec 07:06Z): the 11 rows of 1378 not yet picked (15833..15025), same order and step text, with "#<PR>" in the lpick hint so slotpick reads the class files (8 of them are class-members/onething lines; 1378 hint had no number, so all answered class 5). 1378 stopped 07:06:14Z between picks.
lpick() { local s i; for i in $(seq 1 480); do s=$(SLOTPICK_TAGHINT="$1 #$LPR check-tests-lane" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null 2>/dev/null)
  [ -n "$s" ] && [ "$s" != HOLD ] && { echo "$s"; return; }; sleep 30; done; echo ""; }
ltl() { local p=$1 H=$2 TP=$3 ST=$4; LPR=$p; okhead $p $H $TP || return; local s; s=$(lpick $TP); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=1 L6_ENV_U=1 timeout 200 bash /tmp/lane_six/queue-X-l1-rows-run.sh $TP $H "$ST" 2>&1)")"; }
ltl 15833 d0a5d15b2a35ae234a0aa36f30281194b34433ee l6tls15833 'T:check-tests-lane|( cd .. && B=74637add12592853453773c2cfcc252e491ebd6c; P=$(mktemp -d); trap "rm -rf \"$P\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )' </dev/null
ltl 15674 765b6ce1f6d1e7fa8edaceb60ab3ea3aa3a4ac81 l6tls15674 'T:check-tests-lane|( cd .. && B=3062feb1125fa0b1c14e968095ba0adaefd90247; P=$(mktemp -d); trap "rm -rf \"$P\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )' </dev/null
ltl 15610 9a9e78233a0b3cbeddf0fce54c4241f71863a7ef l6tls15610 'T:check-tests-lane|( cd .. && B=5c80a2a7e301a471f849b5a6e4d4fe9f91d4f757; P=$(mktemp -d); trap "rm -rf \"$P\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )' </dev/null
ltl 15488 3062feb1125fa0b1c14e968095ba0adaefd90247 l6tls15488 'T:check-tests-lane|( cd .. && B=1b276c3cfd006924c1631c3912fd93554f9e287c; P=$(mktemp -d); trap "rm -rf \"$P\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )' </dev/null
ltl 15478 1b276c3cfd006924c1631c3912fd93554f9e287c l6tls15478 'T:check-tests-lane|( cd .. && B=19abd84f6664af502e9affa0065cfc440ea3c64f; P=$(mktemp -d); trap "rm -rf \"$P\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )' </dev/null
ltl 15381 26c5f8648e01f87a5c921554b511d79f2ccc372a l6tls15381 'T:check-tests-lane|( cd .. && B=7c901a8ea9e8b3fbd1c3e9f9e972fdf9ecd1887f; P=$(mktemp -d); trap "rm -rf \"$P\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )' </dev/null
ltl 15271 cd907cfa2f2711b4e07ef8e8db4d8f6c806b1d17 l6tls15271 'T:check-tests-lane|( cd .. && B=2bb5af1da6785970d699c5209d4e66750380a545; P=$(mktemp -d); trap "rm -rf \"$P\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )' </dev/null
ltl 15207 4cbc8ab3272bfcf8d7fd670a097b8aa057d65ea9 l6tls15207 'T:check-tests-lane|( cd .. && B=f6aabc47e03e6a443947d4313245b31c0fe397cd; P=$(mktemp -d); trap "rm -rf \"$P\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )' </dev/null
ltl 15097 e1025dc6443f1e9ecce44b43018a2c1ed74de892 l6tls15097 'T:check-tests-lane|( cd .. && B=d2d0fc8d1a9b2a132a60f952b0dcf226ef14602e; P=$(mktemp -d); trap "rm -rf \"$P\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )' </dev/null
ltl 15036 a17e33bf59dd7956425f52a7580486957f132492 l6tls15036 'T:check-tests-lane|( cd .. && B=281f819a5108fc2ebc3a8f46af4366da6c7787e4; P=$(mktemp -d); trap "rm -rf \"$P\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )' </dev/null
ltl 15025 49f7d93c069b2a676085fd64beb841cc560c9448 l6tls15025 'T:check-tests-lane|( cd .. && B=281f819a5108fc2ebc3a8f46af4366da6c7787e4; P=$(mktemp -d); trap "rm -rf \"$P\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )' </dev/null
) &
# re-place l4t15442 #85442 from launcher 1606 (verbatim; head e4eaec56)
( H=9c4846eb2b5ad48debec06198d6fac08a9f51a2c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15442 $H l4t15442 1 \
  "T:api-preview-flag-datalake-cap|($(tl "@TL@ cargo test --locked -p sample_project-api --test pr_2026_12_03_preview_flag_datalake_cap_tests -- --test-threads=1"))" \
  "T:api-cap-fail-open-surfaces|($(tl "@TL@ cargo test --locked -p sample_project-api --test pr_2026_10_02_cap_fail_open_surfaces_tests -- --test-threads=1"))" \
  "T:iceberg-delegated-carrier|($(tl "@TL@ cargo test --locked -p sample_project-iceberg --test pr_2026_09_27_iceberg_delegated_carrier_tests -- --test-threads=1"))" </dev/null )
) &
# re-place l4tlv15690 #85690 from launcher 1606 (verbatim; head ee3adb26)
( H=f8940ca919705532d0f69316faf478988b97b77a
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15690 f8940ca919705532d0f69316faf478988b97b77a l4tlv15690 b10727245e8d98df8224f8b332a10d12e04970b1 </dev/null )
) &
# re-place l4k15442 #85442 from launcher 1606 (verbatim; head e4eaec56)
( H=9c4846eb2b5ad48debec06198d6fac08a9f51a2c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15442 $H l4k15442 0 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' </dev/null )
) &
# re-place l4tlv15442 #85442 from launcher 1606 (verbatim; head e4eaec56)
( H=9c4846eb2b5ad48debec06198d6fac08a9f51a2c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15442 $H l4tlv15442 8003d163d607bb07967668713ec9d6c56b9cedb2 </dev/null )
) &
# re-place l4k15442i #85442 from launcher 1611 (verbatim; head e4eaec56)
( H=9c4846eb2b5ad48debec06198d6fac08a9f51a2c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15442 $H l4k15442i 0 'T:clippy-sample_project-iceberg|cargo clippy --locked -p sample_project-iceberg --all-targets -- -D warnings' </dev/null )
) &
# re-place l4gw15442 #85442 from launcher 1611 (verbatim; head e4eaec56)
( H=9c4846eb2b5ad48debec06198d6fac08a9f51a2c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15442 $H l4gw15442 0 'scripts/check-bin-target-tests.sh' </dev/null )
) &
# re-place gated85442 #85442 from launcher 1611 (verbatim; head e4eaec56)
( H=9c4846eb2b5ad48debec06198d6fac08a9f51a2c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gated 85442 $H 8003d163d607bb07967668713ec9d6c56b9cedb2 '^T:sample_project-api\[embedded-frontend\]$' 15442 </dev/null )
) &
# re-place l4gw15002 #85002 from launcher 1624 (verbatim; head 1b019388)
( H=bd8a6154557172c82c944adfbeaaf56b3d8efd3d
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15002 bd8a6154557172c82c944adfbeaaf56b3d8efd3d l4gw15002 0 'scripts/governance-safety-battery.sh scripts/check-api-only-build.sh' </dev/null )
) &
# re-place gated86082 #86082 from launcher 1642 (verbatim; head 480d5b3b)
( H=b1b3032b6e76a4ecdadbb55add0fcecadf54f591
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gated 86082 $H e151cb978c98e2c5f0b9345ad0bf5084fe4c7030 '^T:sample_project-api\[embedded-frontend\]$' 16082 </dev/null )
) &
# re-place l3gw16082 #86082 from launcher 1642 (verbatim; head 480d5b3b)
( H=b1b3032b6e76a4ecdadbb55add0fcecadf54f591
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 16082 $H l3gw16082 1 'scripts/check-classification-lane-targets.sh' </dev/null )
) &
# re-place l3tlv16082 #86082 from launcher 1642 (verbatim; head 480d5b3b)
( H=b1b3032b6e76a4ecdadbb55add0fcecadf54f591
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 16082 $H l3tlv16082 e151cb978c98e2c5f0b9345ad0bf5084fe4c7030 </dev/null )
) &
# re-place l3r16082 #86082 from launcher 1642 (verbatim; head 480d5b3b)
( H=b1b3032b6e76a4ecdadbb55add0fcecadf54f591
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16082 $H l3r16082 1 'T:build|cargo test --locked -p sample_project-api --no-run' 'T:clippy-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' 'T:api-tests|../scripts/test-lane.sh cargo test --locked -p sample_project-api --no-fail-fast --test pr_2026_12_09_agent_name_level0_tests -- --test-threads=1' </dev/null )
) &
# re-place l5tlv15934 #85934 from launcher 1647 (verbatim; head bf3fcbf3)
( H=169f3c626f51d8acf24f52865531c7cb12fcbd7a
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15934 169f3c626f51d8acf24f52865531c7cb12fcbd7a l5tlv15934 ac36ae805bf30c25aaee84cbbf48cc17f47a35d7 </dev/null )
) &
# re-place l2wc15441 #85441 from launcher 1648 (verbatim; head 0acc122e)
( H=2cc3070a31000bc027be47c4cc2464d068488e40
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15441 2cc3070a31000bc027be47c4cc2464d068488e40 l2wc15441 0 'T:chat-own-tests|( set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter test test/agents/s14_6_agent_card_actions_test.dart test/chat/s13_26_level_chip_test.dart test/chat/s13_26_sidebar_level_test.dart test/chat/s13_26_sidebar_level_web_test.dart test/work/s13_20_work_test.dart 2>&1 | tail -n 25 )' </dev/null )
) &
# re-place l2tlv15441 #85441 from launcher 1648 (verbatim; head 0acc122e)
( H=2cc3070a31000bc027be47c4cc2464d068488e40
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15441 2cc3070a31000bc027be47c4cc2464d068488e40 l2tlv15441 25cadaba075536bf9e0aed88299928354ab0f594 </dev/null )
) &
# re-place l3tlv15849 #85849 from launcher 1649 (verbatim; head 08cbcb39)
( H=19abd84f6664af502e9affa0065cfc440ea3c64f
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15849 19abd84f6664af502e9affa0065cfc440ea3c64f l3tlv15849 b83bcf42bd5f66eadb5cf8a9adddbf3845a8696a </dev/null )
) &
# re-place l5s164t15989 #85989 from launcher 1670 (verbatim; head 3758c85d)
( H=54e16381f4d98aa11c14c40fa257725c2d7809ed
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15989 $H l5s164t15989 1 'T:api-s164-projects|../scripts/test-lane.sh cargo test --locked -p sample_project-api --features s3,azure,test-license-injection,dev-mock-storage --test pr_2026_12_03_s164_projects_tests -- --test-threads=1' 'T:acl-lib|../scripts/test-lane.sh cargo test --locked -p sample_project-acl --lib' 'T:audit-lib|cargo test --locked -p sample_project-audit --lib' </dev/null )
) &
# re-place l5s164k15989 #85989 from launcher 1670 (verbatim; head 3758c85d)
( H=54e16381f4d98aa11c14c40fa257725c2d7809ed
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15989 $H l5s164k15989 0 'T:clippy-sample_project-acl|cargo clippy --locked -p sample_project-acl --all-targets -- -D warnings' 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' 'T:clippy-sample_project-audit|cargo clippy --locked -p sample_project-audit --all-targets -- -D warnings' </dev/null )
) &
# re-place a15097tls #85097 from launcher 1675 (verbatim; head 2500398a)
( H=e1025dc6443f1e9ecce44b43018a2c1ed74de892
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15097 e1025dc6443f1e9ecce44b43018a2c1ed74de892 a15097tls d2d0fc8d1a9b2a132a60f952b0dcf226ef14602e </dev/null )
) &
# re-place l4tlv15045 #85045 from launcher 1678 (verbatim; head 4d2b5e9a)
( H=8889ae15f90a3c1b0a483727bce0fc5292af89ae
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15045 $H l4tlv15045 8a9bb5a10cfbff70d6c7aed1906442eeb6cd0d0e </dev/null )
) &
# re-place l7rbg15654 #85654 from launcher 1685 (verbatim; head 60b8302d)
( H=bb5318d42a6380549e8bded5ad4a1c0d6ba5fefc
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15654 bb5318d42a6380549e8bded5ad4a1c0d6ba5fefc l7rbg15654 0 'keyservice/scripts/test-deploy-ec2.sh keyservice/scripts/test-licence-host-ec2.sh' </dev/null )
) &
# re-place l7cl15468 #85468 from launcher 1685 (verbatim; head 6e891fe2)
( H=b60ae9623108fc2dba02026623c26856afa061ba
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15468 b60ae9623108fc2dba02026623c26856afa061ba l7cl15468 0 'T:clippy-api-tli|cargo clippy --locked -p sample_project-api --all-targets --features test-license-injection -- -D warnings' </dev/null )
) &
# re-place l4syfa16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( echo "#86157 l4syfa16157 :: $(res "$(L6_HEADCHECK="16157 $H" SLOTPICK_TAGHINT='l4syfa16157 #86157' L6_FETAG=l4syfa16157 L6_ENV_U=1 timeout 14400 bash queue-X-fe.sh analyze $H 2>&1 </dev/null)")" )
) &
# re-place l4syfe16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( echo "#86157 l4syfe16157 :: $(res "$(L6_HEADCHECK="16157 $H" SLOTPICK_TAGHINT='l4syfe16157 #86157' L6_FETAG=l4syfe16157 L6_FETEST='test/core/i18n test/features/admin' L6_ENV_U=1 timeout 14400 bash queue-X-fe.sh file $H 2>&1 </dev/null)")" )
) &
# re-place l4sysmo16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16157 $H l4sysmo16157 1 \
  'T:smo-env|( test -n "$SAMPLECI_TEST_PG_HOST" && command -v psql pg_dump && psql -h "$SAMPLECI_TEST_PG_HOST" -d postgres -c "select 1" )' \
  'T:smo-prep|( cd "$(git rev-parse --show-toplevel)" && G="${TMPDIR:-/tmp}/l4sysmo16157-4bc99b79" && rm -rf "${G:?}" && git worktree prune && mkdir -p "$G" && git fetch -q origin +refs/heads/integration/ExampleOrg-agents:refs/remotes/origin/integration/ExampleOrg-agents +refs/l9/pr-85855:refs/l6/pr85855 || { echo FETCH-FAILED; exit 97; }; git cat-file -e 19119be01c7fa3b20c612799c5b7f33281fb913d^{commit} || { echo START-MISSING; exit 94; }; echo "START-MIGRATIONS-TREE $(git rev-parse 19119be01c7fa3b20c612799c5b7f33281fb913d:backend/migrations | cut -c1-12)"; [ "$(git rev-parse HEAD)" = 67f05b45642fae30ff68bd116095e09be4ea6306 ] || { echo "WORKTREE-NOT-AT-HEAD $(git rev-parse HEAD)"; exit 98; }; git show 0eea9a88c671f7ca034bae8c848915b4068e3346:scripts/check-sync-migration-order.sh > "$G/smo.sh" || { echo SHOW-FAILED; exit 96; }; B=$(git hash-object "$G/smo.sh"); echo "SMO-SCRIPT-BLOB $B"; case "$B" in 943c7162*) ;; *) echo "SMO-BLOB-MISMATCH $B"; exit 95;; esac; git worktree add -q --detach "$G/wt15855" 0eea9a88c671f7ca034bae8c848915b4068e3346 || { echo WT15855-FAILED; exit 91; }; ( cd "$G/wt15855/backend" && cargo build -q --locked -p sample_project-db --bin migrate_dir ) || { echo MIGRATE-DIR-BUILD-FAILED; exit 92; }; test -x "${CARGO_TARGET_DIR:?}/debug/migrate_dir" || { echo "NO-MIGRATE-DIR-BIN ${CARGO_TARGET_DIR}/debug/migrate_dir"; exit 92; }; echo "MIGRATE-DIR-BUILT from c2ba8b7a $(sha256sum "${CARGO_TARGET_DIR}/debug/migrate_dir" | cut -c1-12)"; : > "$G/PREP-OK"; echo SMO-PREP-OK )' \
  'T:sync-mo|( cd "$(git rev-parse --show-toplevel)" && G="${TMPDIR:-/tmp}/l4sysmo16157-4bc99b79"; if ! [ -e "$G/PREP-OK" ]; then echo "SMO-SKIPPED: T:smo-prep did not pass, the script did NOT run (NO DATA)"; exit 3; fi; SYNC_MO_MIGRATE_DIR_BIN="${CARGO_TARGET_DIR:?}/debug/migrate_dir" bash "$G/smo.sh" 19119be01c7fa3b20c612799c5b7f33281fb913d 67f05b45642fae30ff68bd116095e09be4ea6306; r=$?; git worktree remove --force "$G/wt15855" > /dev/null 2>&1; exit $r )' </dev/null )
) &
# re-place l4sytg16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 16157 $H l4sytg16157 0 'scripts/test-check-tests-lane.sh' </dev/null )
) &
# re-place l4sytlv16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 16157 $H l4sytlv16157 $I </dev/null )
) &
# re-place l4syk16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16157 $H l4syk16157 0 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' 'T:clippy-sample_project-audit|cargo clippy --locked -p sample_project-audit --all-targets -- -D warnings' 'T:clippy-sample_project-db|cargo clippy --locked -p sample_project-db --all-targets -- -D warnings' 'T:clippy-sample_project-iceberg|cargo clippy --locked -p sample_project-iceberg --all-targets -- -D warnings' 'T:clippy-console|cargo clippy --locked --manifest-path ../tools/sampleci-console/Cargo.toml --all-targets -- -D warnings' 'T:clippy-sampleci-ctl|cargo clippy --locked --manifest-path ../tools/sampleci-ctl/Cargo.toml --all-targets -- -D warnings' </dev/null )
) &
# re-place l4syh16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16157 $H l4syh16157 1 'T:api-lib-iceberg-proxy|../scripts/test-lane.sh cargo test --locked -p sample_project-api --lib -- routes::iceberg_proxy' 'T:api-movereplace|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_12_09_move_replace_guards_tests -- --test-threads=1' 'T:api-chatobjects|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_12_01_s13_21_chat_objects_tests -- --test-threads=1' 'T:api-lakepurge|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_12_08_s1323_5c_lake_purge_drop_tests -- --test-threads=1' 'T:api-mcpapps|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_12_09_mcp_apps_full_access_tests -- --test-threads=1' 'T:api-oaheld|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_12_08_outside_assistant_held_routes_tests -- --test-threads=1' 'T:api-oauthwd|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_12_08_oauth_grant_withdraw_ends_tokens_tests -- --test-threads=1' 'T:api-s97conf|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_11_30_s97_confirmations_tests -- --test-threads=1' 'T:api-quietlock|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_12_03_s121_quiet_lock_tests -- --test-threads=1' 'T:api-s87-sso-link|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_11_15_s87_import_api_tests -- --test-threads=1 sso_link' 'T:iceberg-oa-hold|../scripts/test-lane.sh cargo test --locked -p sample_project-iceberg --test pr_2026_12_08_ice_outside_assistant_destructive_hold_tests -- --test-threads=1' </dev/null )
) &
# re-place l4syu16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16157 $H l4syu16157 1 'T:audit-tests|../scripts/test-lane.sh cargo test --locked -p sample_project-audit -- --test-threads=1' 'T:db-lib|../scripts/test-lane.sh cargo test --locked -p sample_project-db --lib -- --test-threads=1' 'T:iceberg-lib|cargo test --locked -p sample_project-iceberg --lib' 'T:console-tests-all|cargo test --locked --manifest-path ../tools/sampleci-console/Cargo.toml --no-fail-fast -- --test-threads=1' 'T:sampleci-ctl-tests|cargo test --locked --manifest-path ../tools/sampleci-ctl/Cargo.toml --no-fail-fast -- --test-threads=1' </dev/null )
) &
# re-place l4syt16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16157 $H l4syt16157 1 'T:api-lib-sync-mods|cargo test --locked -p sample_project-api --lib -- licence_features sso_ad_import_link middleware::agent_routes' 'T:api-licensable-drift|cargo test --locked -p sample_project-api --test pr_2026_10_04_licensable_features_drift_tests' 'T:iceberg-delegated-carrier|cargo test --locked -p sample_project-iceberg --test pr_2026_09_27_iceberg_delegated_carrier_tests' </dev/null )
) &
# re-place gated86157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gated 86157 $H $I '^T:(sampleci-mcp\[mcp-server\]|sampleci-agent\[runner\]|sampleci-inference\[inference-engine,test-license-injection\]|sampleci-nas\[test-fakes\]|sample_project-arrow-flight\[engine\]|sample_project-embed-registry\[service\]|ExampleOrg-support-gateway-broker\[audit\]|vectordrop-api\[test-license-injection\]|sample_project-api\[embedded-frontend\]|sampleci-ner-sidecar\[provenance,gliner-onnx\]|sampleci-agent\[pg\])$' 16157 </dev/null )
) &
# re-place l4syc16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16157 $H l4syc16157 0 'T:clippy-workspace|cargo clippy --locked --workspace --all-targets -- -D warnings' </dev/null )
) &
# re-place l4syx16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16157 $H l4syx16157 1 'T:api-mcpapps-exact-purge-lake|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_12_09_mcp_apps_full_access_tests -- --exact permission_clearance_purge_and_lake_pairs_serve_an_admins_app_when_full_access_is_on --test-threads=1' </dev/null )
) &
# re-place l4sych16157 #86157 from launcher 1686 (verbatim; head 4bc99b79)
( H=67f05b45642fae30ff68bd116095e09be4ea6306
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16157 $H l4sych16157 0 'T:chat-sync-tests|( set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter test test/llm test/chat/agent_loop_disposed_ref_test.dart test/i18n_catalogue_override_test.dart test/i18n_catalogue_repository_test.dart test/i18n_language_resolution_test.dart test/i18n_localization_service_test.dart 2>&1 | tail -n 25 )' 'T:chat-analyze|( set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter analyze --no-fatal-infos 2>&1 | tail -n 30 )' 'T:sampleci-core-suite|( set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; ( cd ../chat && flutter pub get --enforce-lockfile > /dev/null ) || exit 9; cd ../packages/sampleci_core && flutter pub get --offline > /dev/null || exit 10; flutter test 2>&1 | tail -n 8 )' </dev/null )
) &
# re-place l2cu15775 #85775 from launcher 1687 (verbatim; head e5c245f2)
( H=309d99a639f9b5b68f93ee9837735ccc4881b598
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15775 $H l2cu15775 0 'T:chat-card-undo-tests|( set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter test test/agents/s14_15_card_changed_undo_test.dart test/agent/trust/untrusted_registry_sweep_test.dart test/agents/s14_15_agent_edit_by_asking_test.dart test/composition_completeness_test.dart test/tool_contributor_composition_test.dart test/banding_architecture_lint_test.dart test/design_docs_lint_test.dart test/no_raw_exception_text_lint_test.dart test/no_selectable_text_lint_test.dart test/provenance_no_repeat_animation_lint_test.dart 2>&1 | tail -n 25 )' 'T:chat-analyze|( set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter analyze --no-fatal-infos 2>&1 | tail -n 30 )' </dev/null )
) &
# re-place l4mt14961 #84961 from launcher 1688 (verbatim; head 8b60b286)
( H=44ce384490aea54dd571f85b490509234235eba6
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 14961 $H l4mt14961 1 'T:api-lib-licence-features|../scripts/test-lane.sh cargo test --locked -p sample_project-api --lib -- licence_features' 'T:api-licensable-drift|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_10_04_licensable_features_drift_tests -- --test-threads=1' 'T:api-contract-goldens-features|cargo test --locked -p sample_project-api --test contract_goldens -- --exact features_golden' </dev/null )
) &
# re-place l8fsc15763 #85763 from launcher 1689 (verbatim; head 5fc53fa7)
( H=7b100cdd0afecf713e56cc534ea85ab2040140f6
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15763 7b100cdd0afecf713e56cc534ea85ab2040140f6 l8fsc15763 0 'scripts/check-full-surface-classification.sh' </dev/null )
) &
# re-place l4gw15853 #85853 from launcher 1689 (verbatim; head 97978af5)
( H=b4299fec2bf8392bb299f9c9e5df022f84d05778
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15853 b4299fec2bf8392bb299f9c9e5df022f84d05778 l4gw15853 0 'scripts/check-no-ignore-allowlist.sh scripts/check-bin-target-tests.sh scripts/check-vector-security-suites.sh scripts/governance-safety-battery.sh scripts/check-api-only-build.sh' </dev/null )
) &
# re-place l4cli15850 #85850 from launcher 1689 (verbatim; head 2b7fa4ad)
( H=34a05adb9fdd1599184750a923b7ff4f2f9aef6c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15850 34a05adb9fdd1599184750a923b7ff4f2f9aef6c l4cli15850 0 'T:clippy-api-tli|cargo clippy --locked -p sample_project-api --all-targets --features test-license-injection -- -D warnings' </dev/null )
) &
# re-place gated85850 #85850 from launcher 1689 (verbatim; head 2b7fa4ad)
( H=34a05adb9fdd1599184750a923b7ff4f2f9aef6c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gated 85850 34a05adb9fdd1599184750a923b7ff4f2f9aef6c 6a0c64c6203f7c2ed5ec5c606e537b88f12acdf4 '^T:sample_project-api\[embedded-frontend\]$' 15850 </dev/null )
) &
# re-place depe15991 #85991 from launcher 1689 (verbatim; head 6ced7f33)
( H=3cda9f756e24c4b2f8c50ae679df723e4dec7885
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15991 3cda9f756e24c4b2f8c50ae679df723e4dec7885 depe15991 0 'T:e2e-npm-ci|( set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$PATH; cd ../e2e && npm ci --ignore-scripts --no-audit --no-fund 2>&1 | tail -n 5 && npx playwright --version )' </dev/null )
) &
# re-place l8fsc15364 #85364 from launcher 1689 (verbatim; head 9a2071c1)
( H=0081a217c65bcbbe7b3c2086edb9105617d5bb55
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15364 0081a217c65bcbbe7b3c2086edb9105617d5bb55 l8fsc15364 0 'scripts/check-full-surface-classification.sh' </dev/null )
) &
# re-place l4tlv15853 #85853 from launcher 1691 (verbatim; head 97978af5)
( H=b4299fec2bf8392bb299f9c9e5df022f84d05778
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15853 b4299fec2bf8392bb299f9c9e5df022f84d05778 l4tlv15853 6a0c64c6203f7c2ed5ec5c606e537b88f12acdf4 </dev/null )
) &
# re-place l7tlv15468 #85468 from launcher 1692 (verbatim; head 6e891fe2)
( H=b60ae9623108fc2dba02026623c26856afa061ba
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15468 b60ae9623108fc2dba02026623c26856afa061ba l7tlv15468 26f24915effd589525f55d66ab27572c1db9d395 </dev/null )
) &
# re-place l3dgtlv16158 #86158 from launcher 1693 (verbatim; head 95cbb00a)
( H=6b5b784147fce7f2e9fc4de4c05acc9a83960ecc
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 16158 $H l3dgtlv16158 19119be01c7fa3b20c612799c5b7f33281fb913d </dev/null )
) &
# re-place l3dgc16158 #86158 from launcher 1693 (verbatim; head 95cbb00a)
( H=6b5b784147fce7f2e9fc4de4c05acc9a83960ecc
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16158 $H l3dgc16158 0 'T:api-check|cargo check --locked -p sample_project-api --all-targets' </dev/null )
) &
# re-place l3dgk16158 #86158 from launcher 1693 (verbatim; head 95cbb00a)
( H=6b5b784147fce7f2e9fc4de4c05acc9a83960ecc
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16158 $H l3dgk16158 0 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' 'T:fmt-sample_project-api|cargo fmt -p sample_project-api -- --check' </dev/null )
) &
# re-place l3dgt16158 #86158 from launcher 1693 (verbatim; head 95cbb00a)
( H=6b5b784147fce7f2e9fc4de4c05acc9a83960ecc
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16158 $H l3dgt16158 1 'T:api-s141-idempotency|../scripts/test-lane.sh cargo test --locked -p sample_project-api --features test-license-injection --test pr_2026_12_01_s141_idempotency_tests -- --test-threads=1' 'T:api-s1417-chat-api-tool|../scripts/test-lane.sh cargo test --locked -p sample_project-api --features test-license-injection --test pr_2026_12_01_s1417_chat_api_tool_tests -- --test-threads=1' 'T:api-agents-dark-without-preview|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_12_06_agents_dark_without_preview_tests -- --test-threads=1' </dev/null )
) &
# re-place l3dgh16158 #86158 from launcher 1693 (verbatim; head 95cbb00a)
( H=6b5b784147fce7f2e9fc4de4c05acc9a83960ecc
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 16158 $H l3dgh16158 0 'scripts/collate-doc-fragments.py scripts/check-retrieval-eval.sh scripts/check-harness-env-overrides.py scripts/milvus-pymilvus-e2e.sh' </dev/null )
) &
# re-place l3dgg16158 #86158 from launcher 1693 (verbatim; head 95cbb00a)
( H=6b5b784147fce7f2e9fc4de4c05acc9a83960ecc
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 16158 $H l3dgg16158 0 'scripts/check-api-only-build.sh scripts/check-bin-target-tests.sh scripts/check-vector-security-suites.sh scripts/check-share-cap-guard.sh scripts/governance-safety-battery.sh' </dev/null )
) &
# re-place l4tlv14961 #84961 from launcher 1694 (verbatim; head 8b60b286)
( H=44ce384490aea54dd571f85b490509234235eba6
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 14961 $H l4tlv14961 $I </dev/null )
) &
# re-place gated84961 #84961 from launcher 1694 (verbatim; head 8b60b286)
( H=44ce384490aea54dd571f85b490509234235eba6
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gated 84961 $H $I '^T:(sampleci-mcp\[mcp-server\]|sampleci-agent\[runner\]|sampleci-agent\[pg\]|sampleci-inference\[inference-engine,test-license-injection\]|sampleci-nas\[test-fakes\]|sample_project-arrow-flight\[engine\]|sample_project-embed-registry\[service\]|ExampleOrg-support-gateway-broker\[audit\]|vectordrop-api\[test-license-injection\]|sample_project-api\[embedded-frontend\])$' 14961 </dev/null )
) &
# re-place l4ch14961 #84961 from launcher 1694 (verbatim; head 8b60b286)
( H=44ce384490aea54dd571f85b490509234235eba6
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 14961 $H l4ch14961 0 'T:chat-contract-tests|( set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter test test/contract_conformance_test.dart test/contract test/composition_completeness_test.dart test/chat/untrusted_envelope_golden_test.dart test/governed_render_chain_test.dart 2>&1 | tail -n 25 )' </dev/null )
) &
# re-place l4u14961 #84961 from launcher 1694 (verbatim; head 8b60b286)
( H=44ce384490aea54dd571f85b490509234235eba6
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 14961 $H l4u14961 1 'T:audit-tests|../scripts/test-lane.sh cargo test --locked -p sample_project-audit -- --test-threads=1' 'T:db-lib|../scripts/test-lane.sh cargo test --locked -p sample_project-db --lib -- --test-threads=1' 'T:vector-lib|cargo test --locked -p sample_project-vector --lib' </dev/null )
) &
# re-place l4k14961 #84961 from launcher 1694 (verbatim; head 8b60b286)
( H=44ce384490aea54dd571f85b490509234235eba6
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 14961 $H l4k14961 0 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' 'T:clippy-sample_project-audit|cargo clippy --locked -p sample_project-audit --all-targets -- -D warnings' 'T:clippy-sample_project-db|cargo clippy --locked -p sample_project-db --all-targets -- -D warnings' 'T:clippy-sample_project-vector|cargo clippy --locked -p sample_project-vector --all-targets -- -D warnings' </dev/null )
) &
# re-place l4g14961 #84961 from launcher 1694 (verbatim; head 8b60b286)
( H=44ce384490aea54dd571f85b490509234235eba6
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 14961 $H l4g14961 0 'scripts/check-bin-target-tests.sh scripts/check-vector-security-suites.sh scripts/check-share-cap-guard.sh' </dev/null )
) &
# re-place l4h14961 #84961 from launcher 1694 (verbatim; head 8b60b286)
( H=44ce384490aea54dd571f85b490509234235eba6
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 14961 $H l4h14961 0 'scripts/check-retrieval-eval.sh scripts/governance-safety-battery.sh scripts/check-api-only-build.sh' </dev/null )
) &
# re-place l1ph15863 #85863 from launcher 1696 (verbatim; head 83a66979)
( H=acc70bbc9a600dec7027140dfe7c92e058afdf1e
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15863 acc70bbc9a600dec7027140dfe7c92e058afdf1e l1ph15863 0 'scripts/check-preview-manual-hold.sh scripts/test-check-preview-manual-hold.sh' </dev/null )
) &
# re-place l4ps16161 #86161 from launcher 1698 (verbatim; head 5807e298)
( H=bf52df1629f90c698b9979cb883f207398c59ccd
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16161 $H l4ps16161 1 \
  "T:inf-t6-preview-off-golden|($(tl "@TL@ cargo test --locked -p sampleci-inference --features inference-engine --test pr_2026_12_08_t6_gateway_preview_off_golden_tests -- --test-threads=1"))" \
  "T:sinf-aws-bedrock|($(tl "@TL@ cargo test --locked -p sample_project-inference --lib adapters::aws_bedrock::tests"))" </dev/null )
) &
# re-place l4pk16161 #86161 from launcher 1698 (verbatim; head 5807e298)
( H=bf52df1629f90c698b9979cb883f207398c59ccd
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16161 $H l4pk16161 0 'T:clippy-sampleci-inference|cargo clippy --locked -p sampleci-inference --features inference-engine --all-targets -- -D warnings' 'T:clippy-sample_project-inference|cargo clippy --locked -p sample_project-inference --all-targets -- -D warnings' </dev/null )
) &
# re-place l2rla15507 #85507 from launcher 1699 (verbatim; head ccf09866)
( H=4c7c097d3d51b7f98855d6291363636faa8fcd5c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( echo "#85507 l2rla15507 :: $(res "$(L6_HEADCHECK="15507 $H" SLOTPICK_TAGHINT='l2rla15507 #85507' L6_FETAG=l2rla15507 L6_ENV_U=1 timeout 14400 bash queue-X-fe.sh analyze $H 2>&1 </dev/null)")" )
) &
# re-place l3nlk16082 #86082 from launcher 1699 (verbatim; head 480d5b3b)
( H=b1b3032b6e76a4ecdadbb55add0fcecadf54f591
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( rowsr 16082 $H l3nlk16082 0 'T:fmt-api|cargo fmt -p sample_project-api -- --check' 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' </dev/null )
) &
# re-place l2rl15507 #85507 from launcher 1699 (verbatim; head ccf09866)
( H=4c7c097d3d51b7f98855d6291363636faa8fcd5c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( rowsr 15507 $H l2rl15507 0 "T:sampleci-core-analyze|( $F; cd ../packages/sampleci_core && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter analyze --no-fatal-infos 2>&1 | tail -n 30 )" "T:sampleci-core-tests|( $F; cd ../packages/sampleci_core && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter test 2>&1 | tail -n 25 )" "T:chat-analyze|( $F; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter analyze --no-fatal-infos 2>&1 | tail -n 30 )" </dev/null )
) &
# re-place l5ch15255 #85255 from launcher 1699 (verbatim; head 023f24ea)
( H=23b9e1b97c135da5e85c106f1af79ab8177c94ef
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( chat 15255 23b9e1b97c135da5e85c106f1af79ab8177c94ef l5ch15255 </dev/null )
) &
# re-place l3nl16082 #86082 from launcher 1699 (verbatim; head 480d5b3b)
( H=b1b3032b6e76a4ecdadbb55add0fcecadf54f591
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( rowsr 16082 $H l3nl16082 1 'T:api-check|cargo check --locked -p sample_project-api' \
  "T:api-agent-name-level0|($(tl "@TL@ cargo test --locked -p sample_project-api --test pr_2026_12_09_agent_name_level0_tests -- --test-threads=1"))" </dev/null )
) &
# re-place l5egd16162 #86162 from launcher 1699 (verbatim; head 7e77e77f)
( H=338c20da28f5b3e11dc634e7f9ab08114eccccf0
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( L6_GATEROW_ROOT_CWD=1 gate 16162 $H l5egd16162 0 'Documentation/verification/check-anchors.py scripts/p4-mdbook-summary-validator.sh scripts/collate-doc-fragments.py+--check' </dev/null )
) &
# re-place l5tls15255 #85255 from launcher 1699 (verbatim; head 023f24ea)
( H=23b9e1b97c135da5e85c106f1af79ab8177c94ef
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( ltl 15255 23b9e1b97c135da5e85c106f1af79ab8177c94ef l5tls15255 14696ced6475edfdee03526e4c5b9865f6d1e27f </dev/null )
) &
# re-place l4rf15045 #85045 from launcher 1699 (verbatim; head 4d2b5e9a)
( H=8889ae15f90a3c1b0a483727bce0fc5292af89ae
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( rowsr 15045 $H l4rf15045 1 'T:hi-lib|../scripts/test-lane.sh cargo test --locked -p sampleci-inference --features inference-engine --lib -- --test-threads=1' 'T:hi-conv-store|../scripts/test-lane.sh cargo test --locked -p sampleci-inference --features inference-engine --test pr_cbr_pr4_conversation_store -- --test-threads=1' 'T:api-cbr-ledger-writers|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_10_06_cbr_ledger_writers_tests -- --test-threads=1' 'T:api-cbr-routing-mode|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test pr_2026_10_06_cbr_routing_mode_settings_tests -- --test-threads=1' 'T:db-lib|../scripts/test-lane.sh cargo test --locked -p sample_project-db --lib -- --test-threads=1' </dev/null )
) &
# re-place l4sx15985 #85985 from launcher 1699 (verbatim; head 9c42d97d)
( H=dfd099734eea554bab13a24e817eb794b72b6648
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( rowsr 15985 $H l4sx15985 1 \
  "T:api-lib-exchange-reason|($(tl "@TL@ cargo test --locked -p sample_project-api --lib exchange_failure_reason_tests"))" \
  "T:api-sso-link|($(tl "@TL@ cargo test --locked -p sample_project-api --test pr_2026_08_29_sso_link_local_account_tests --test pr_2026_11_22_sso_link_last_super_admin_tests -- --test-threads=1"))" </dev/null )
) &
# re-place l5eg16162 #86162 from launcher 1699 (verbatim; head 7e77e77f)
( H=338c20da28f5b3e11dc634e7f9ab08114eccccf0
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( rowsr 16162 $H l5eg16162 1 \
  "T:sinf-lib|($(tl "@TL@ cargo test --locked -p sample_project-inference --lib"))" \
  "T:hi-s1318|($(tl "@TL@ cargo test --locked -p sampleci-inference --features inference-engine --test pr_2026_12_03_s1318_effort_tools_refusal_tests -- --test-threads=1"))" </dev/null )
) &
# re-place l4cf15045 #85045 from launcher 1699 (verbatim; head 4d2b5e9a)
( H=8889ae15f90a3c1b0a483727bce0fc5292af89ae
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( rowsr 15045 $H l4cf15045 0 'T:clippy-sampleci-inference|cargo clippy --locked -p sampleci-inference --features inference-engine --all-targets -- -D warnings' 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' 'T:clippy-sample_project-db|cargo clippy --locked -p sample_project-db --all-targets -- -D warnings' </dev/null )
) &
# re-place l5egk16162 #86162 from launcher 1699 (verbatim; head 7e77e77f)
( H=338c20da28f5b3e11dc634e7f9ab08114eccccf0
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( rowsr 16162 $H l5egk16162 0 'T:fmt-sinf-hi|cargo fmt -p sample_project-inference -p sampleci-inference -- --check' 'T:clippy-sample_project-inference|cargo clippy --locked -p sample_project-inference --all-targets -- -D warnings' 'T:clippy-sampleci-inference|cargo clippy --locked -p sampleci-inference --features inference-engine --all-targets -- -D warnings' </dev/null )
) &
# re-place l2ue16081 #86081 from launcher 1699 (verbatim; head 26283d22)
( H=e7cd19d1ce31e3e940fdec93815efab324bcca6c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( rowsr 16081 $H l2ue16081 0 "T:chat-analyze|( $F; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter analyze --no-fatal-infos 2>&1 | tail -n 30 )" "T:chat-usual-effort-tests|( $F; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter test test/chat/usual_effort_test.dart test/web_shell_skin_test.dart test/i18n_*_test.dart test/*lint*_test.dart test/composition_completeness_test.dart 2>&1 | tail -n 25 )" </dev/null )
) &
# re-place l4sxk15985 #85985 from launcher 1699 (verbatim; head 9c42d97d)
( H=dfd099734eea554bab13a24e817eb794b72b6648
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
F='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( rowsr 15985 $H l4sxk15985 0 'T:fmt-api|cargo fmt -p sample_project-api -- --check' 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' </dev/null )
) &
# re-place l5ksd15871 #85871 from launcher 1701 (verbatim; head 475dc40b)
( H=4f57dae24811ede0873ab924fc24aab944fb2d75
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15871 $H l5ksd15871 0 'Documentation/verification/check-anchors.py scripts/p4-mdbook-summary-validator.sh scripts/collate-doc-fragments.py+--check' </dev/null )
) &
# re-place l5ksk15871 #85871 from launcher 1701 (verbatim; head 475dc40b)
( H=4f57dae24811ede0873ab924fc24aab944fb2d75
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15871 $H l5ksk15871 0 'T:fmt-agent-api-hi|cargo fmt -p sampleci-agent -p sample_project-api -p sampleci-inference -- --check' 'T:clippy-sampleci-agent|cargo clippy --locked -p sampleci-agent --features runner,pg --all-targets -- -D warnings' 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' 'T:clippy-sampleci-inference|cargo clippy --locked -p sampleci-inference --features inference-engine --all-targets -- -D warnings' </dev/null )
) &
# re-place l5ks15871 #85871 from launcher 1701 (verbatim; head 475dc40b)
( H=4f57dae24811ede0873ab924fc24aab944fb2d75
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15871 $H l5ks15871 1 \
  "T:agent-lib-engine-control-store|($(tl "@TL@ cargo test --locked -p sampleci-agent --features runner,pg --lib --test engine --test control_pg --test store_pg -- --test-threads=1"))" \
  "T:api-keystone-tests|($(tl "@TL@ cargo test --locked -p sample_project-api --features test-license-injection --test pr_2026_12_01_s132b_run_token_tests --test pr_2026_12_07_s132c_run_token_exchange_tests --test pr_2026_12_02_s136_agent_scheduler_tests --test pr_2026_12_05_s13_1_agent_save_gate_tests --test pr_2026_12_01_s13_14_phase1_route_authz_tests -- --test-threads=1"))" \
  "T:hi-s16-1-run-routing|($(tl "@TL@ cargo test --locked -p sampleci-inference --features inference-engine --test s16_1_conversation_run_routing -- --test-threads=1"))" </dev/null )
) &
# re-place l4mp15505 #85505 from launcher 1702 (verbatim; head 788d91ff)
( H=8ef35523b35b794bb3d1e4ce2c8b1bbcd5faa093
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15505 $H l4mp15505 1 \
  "T:mcp-plan-only-tools-call|($(tl "@TL@ cargo test --locked -p sampleci-mcp --features mcp-server --test pr_2026_12_03_plan_only_tools_call -- --test-threads=1"))" \
  "T:mcp-lib|($(tl "@TL@ cargo test --locked -p sampleci-mcp --features mcp-server --lib"))" </dev/null )
) &
# re-place l4mpk15505 #85505 from launcher 1702 (verbatim; head 788d91ff)
( H=8ef35523b35b794bb3d1e4ce2c8b1bbcd5faa093
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15505 $H l4mpk15505 0 'T:clippy-sampleci-mcp|cargo clippy --locked -p sampleci-mcp --features mcp-server --all-targets -- -D warnings' </dev/null )
) &
# re-place l8tbt15209 #85209 from launcher 1703 (verbatim; head 64b2e390)
( H=50c2cc211d6d014add28c562f3b4979fbd4b6459
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15209 50c2cc211d6d014add28c562f3b4979fbd4b6459 l8tbt15209 0 'scripts/test-build-train.sh' </dev/null )
) &
# re-place l8tbt15207 #85207 from launcher 1703 (verbatim; head 43244947)
( H=4cbc8ab3272bfcf8d7fd670a097b8aa057d65ea9
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15207 4cbc8ab3272bfcf8d7fd670a097b8aa057d65ea9 l8tbt15207 0 'scripts/test-build-train.sh' </dev/null )
) &
# re-place l1dn15768 #85768 from launcher 1706 (verbatim; head a540203c)
( H=df5b50f1b5309480a2ebbdb8d448d5a1f3d07fee
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15768 $H l1dn15768 0 \
  'T:deny-backend|( cd .. && cargo deny --manifest-path backend/Cargo.toml check advisories bans )' \
  'T:deny-keyservice|( cd .. && cargo deny --manifest-path keyservice/Cargo.toml check advisories bans )' \
  'T:deny-tools-each|( cd .. && f=0; n=0; for d in tools/bench-ec-comparison tools/bench-embed tools/bench-iceberg tools/bench-s3 tools/bench-vector tools/bluefield-lab-bench tools/ec-parity-test tools/sampleci-cluster-config-installer tools/sampleci-config-install-delegate tools/sampleci-console tools/sampleci-ctl tools/sampleci-delegate-peercheck tools/sampleci-embed tools/sampleci-lakekeeper-delegate tools/sampleci-ner-sidecar tools/sampleci-storaged tools/sampleci-systemctl-delegate tools/sampleci-vendor-key-delegate; do n=$((n+1)); cargo deny --manifest-path $d/Cargo.toml check advisories bans > /tmp/l1dn.$$ 2>&1; r=$?; if [ $r -eq 0 ]; then echo "DENY-OK $d"; else echo "DENY-FAIL $d rc=$r"; grep -E "^(error|warning)\[" -A4 /tmp/l1dn.$$ | head -n 16; f=$((f+1)); fi; done; rm -f /tmp/l1dn.$$; echo "DENY-FAIL-COUNT $f/$n"; [ $f -eq 0 ] )' \
  'T:audit-backend|( cd ../backend && cargo audit )' \
  'T:lockfile-only-advisories|( cd .. && python3 scripts/check-lockfile-only-advisories.py )' \
  'T:lockfile-only-advisories-selftest|( cd .. && python3 scripts/check-lockfile-only-advisories.py --self-test )' </dev/null )
) &
# re-place l8it15181 #85181 from launcher 1707 (verbatim; head a2d526c5)
( H=8ac212b534d80686c6b3437893c0c10f552a00e6
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15181 8ac212b534d80686c6b3437893c0c10f552a00e6 l8it15181 0 'T:chat-it-10d-full|( set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter config --enable-linux-desktop > /dev/null; O=$(mktemp /tmp/l8it.XXXXXX); timeout 900 xvfb-run -a -s "-screen 0 1920x1080x24" flutter test integration_test/conversation_level_e2e_test.dart -d linux --plain-name "(10d)" --reporter expanded > $O 2>&1; r=$?; echo "== EXCEPTION BLOCKS (full)"; sed -n "/EXCEPTION CAUGHT/,/The test description was/p" $O | head -n 120; echo "== RESULT LINES"; grep -E "^[0-9:]+ \+[0-9]+" $O | tail -n 8; echo "flutter-test-rc=$r lines=$(wc -l < $O)"; rm -f $O; exit $r )' </dev/null )
) &
# re-place l1en16163 #86163 from launcher 1709 (verbatim; head 89079c0d)
( H=9833e51513e19d97a5edf5bbd9ed7cb455e074d9
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 16163 9833e51513e19d97a5edf5bbd9ed7cb455e074d9 l1en16163 0 'Documentation/verification/check-anchors.py scripts/p4-mdbook-summary-validator.sh scripts/collate-doc-fragments.py+--check scripts/check-mdbook-builds.sh' </dev/null )
) &
# re-place l3ch14910 #84910 from launcher 1710 (verbatim; head cca08027)
( H=bc192767ef8aeba4754674f656a2c16545a161e0
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( chat 14910 bc192767ef8aeba4754674f656a2c16545a161e0 l3ch14910 </dev/null )
) &
# re-place l4nhs15954 #85954 from launcher 1711 (verbatim; head 71ca4a10)
( H=6205fc7053326b2fb007d0570a5a45dd47c03b2d
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15954 6205fc7053326b2fb007d0570a5a45dd47c03b2d l4nhs15954 0 'T:shellcheck-launch-nas-backend|( cd .. && shellcheck scripts/launch-nas-backend.sh && echo SHELLCHECK-OK )' </dev/null )
) &
# re-place l4nh15954 #85954 from launcher 1711 (verbatim; head 71ca4a10)
( H=6205fc7053326b2fb007d0570a5a45dd47c03b2d
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15954 6205fc7053326b2fb007d0570a5a45dd47c03b2d l4nh15954 0 'scripts/test-g025-script-licence-wiring.sh scripts/test-secrets-off-argv-s13y.sh' </dev/null )
) &
# re-place l3tlv15134 #85134 from launcher 1712 (verbatim; head 657d92fb)
( H=511bc8d6a249284e43e7beb386210897b6eb1727
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15134 511bc8d6a249284e43e7beb386210897b6eb1727 l3tlv15134 e151cb978c98e2c5f0b9345ad0bf5084fe4c7030 </dev/null )
) &
# re-place l1gcf16066 #86066 from launcher 1714 (verbatim; head 40aa2f87)
( H=addd45eaeb89232b22dcb13efe14b322358b8207
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( echo "#86066 l1gcf16066 :: $(res "$(L6_HEADCHECK="16066 $H" SLOTPICK_TAGHINT='l1gcf16066 #86066' L6_FETAG=l1gcf16066 L6_FETEST='test/features/microsoft/graph_copy_move_destinations_test.dart' L6_ENV_U=1 timeout 14400 bash queue-X-fe.sh file $H 2>&1 </dev/null)")" )
) &
# re-place l1gca16066 #86066 from launcher 1714 (verbatim; head 40aa2f87)
( H=addd45eaeb89232b22dcb13efe14b322358b8207
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( echo "#86066 l1gca16066 :: $(res "$(L6_HEADCHECK="16066 $H" SLOTPICK_TAGHINT='l1gca16066 #86066' L6_FETAG=l1gca16066 L6_ENV_U=1 timeout 14400 bash queue-X-fe.sh analyze $H 2>&1 </dev/null)")" )
) &
# re-place l1rc15677 #85677 from launcher 1714 (verbatim; head d6cf05e4)
( H=d82d2c97479f5e8559438b20ffff2a43a76df6e7
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15677 d82d2c97479f5e8559438b20ffff2a43a76df6e7 l1rc15677 0 'scripts/check-required-contexts-are-produced.py' </dev/null )
) &
# re-place l2tlv16059 #86059 from launcher 1714 (verbatim; head 45663076)
( H=cdd1e2afd6967c003de358929c1c2d07723a6740
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 16059 cdd1e2afd6967c003de358929c1c2d07723a6740 l2tlv16059 f022c89e95fb23fc6e8c4abec66d8bf03c08fae8 </dev/null )
) &
# re-place l1rl15747 #85747 from launcher 1714 (verbatim; head 97598672)
( H=f0d488d3df29d774ae217c89d45fef6b25d7553e
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15747 f0d488d3df29d774ae217c89d45fef6b25d7553e l1rl15747 0 'scripts/test-release-ledger.sh' </dev/null )
) &
# re-place l2ch16029 #86029 from launcher 1716 (verbatim; head ab435bff)
( H=e7f9335d0d3085d9380717f3fc82e5efeef80111
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( chat 16029 e7f9335d0d3085d9380717f3fc82e5efeef80111 l2ch16029 </dev/null )
) &
# re-place l5aak15317 #85317 from launcher 1716 (verbatim; head adcd408d)
( H=89a430d65f348b19bd73191eccec78e90c3d83b8
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15317 $H l5aak15317 0 'T:clippy-sampleci-agent|cargo clippy --locked -p sampleci-agent --features runner,pg --all-targets -- -D warnings' 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' 'T:clippy-sampleci-inference|cargo clippy --locked -p sampleci-inference --features inference-engine --all-targets -- -D warnings' </dev/null )
) &
# re-place l5aad15317 #85317 from launcher 1716 (verbatim; head adcd408d)
( H=89a430d65f348b19bd73191eccec78e90c3d83b8
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15317 $H l5aad15317 0 'Documentation/verification/check-anchors.py scripts/p4-mdbook-summary-validator.sh scripts/collate-doc-fragments.py+--check' </dev/null )
) &
# re-place l1ab15242 #85242 from launcher 1716 (verbatim; head 438ff3a2)
( H=1e6eb4ba1debd2ea8fb1bf4617b6af7320f4465e
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15242 $H l1ab15242 1 \
  "T:agent-engine-store-pg|($(tl "@TL@ cargo test --locked -p sampleci-agent --features runner,pg --test engine --test store_pg -- --test-threads=1"))" \
  "T:api-s14-10-budget|($(tl "@TL@ cargo test --locked -p sample_project-api --features test-license-injection --test pr_2026_12_02_s14_10_agent_budget_tests -- --test-threads=1"))" </dev/null )
) &
# re-place l2ch16092c #86092 from launcher 1716 (verbatim; head 1a4c93be)
( H=2da9483191c21b28a5211378676e1d9bb8b89d08
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( chat 16092 2da9483191c21b28a5211378676e1d9bb8b89d08 l2ch16092c </dev/null )
) &
# re-place l5aa15317 #85317 from launcher 1716 (verbatim; head adcd408d)
( H=89a430d65f348b19bd73191eccec78e90c3d83b8
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15317 $H l5aa15317 1 \
  "T:agent-engine-control|($(tl "@TL@ cargo test --locked -p sampleci-agent --features runner,pg --test engine --test control_pg -- --test-threads=1"))" \
  "T:agent-wire-receipt|($(tl "@TL@ cargo test --locked -p sampleci-agent --features runner --test conversation_wire --test step_receipt -- --test-threads=1"))" \
  "T:api-s142-s145-s1316|($(tl "@TL@ cargo test --locked -p sample_project-api --features test-license-injection --test pr_2026_12_02_s142_answer_question_api_tests --test pr_2026_12_02_s145_end_state_api_tests --test pr_2026_12_02_s1316_done_when_api_tests -- --test-threads=1"))" \
  "T:hi-s16-1-run-routing|($(tl "@TL@ cargo test --locked -p sampleci-inference --features inference-engine --test s16_1_conversation_run_routing -- --test-threads=1"))" </dev/null )
) &
# re-place l1nsg16164 #86164 from launcher 1717 (verbatim; head d0f5767d)
( H=807460dbb3213e7a3285116fe0b7f417b7e7584f
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( H=807460dbb3213e7a3285116fe0b7f417b7e7584f; s=$(H= pick l1nsg16164 16164 0); [ -n "$s" ] && echo "#86164 l1nsg16164 :: $(res "$(L6_SLOT=$s SLOTPICK_DB=0 L6_ENV_U=1 timeout 200 bash queue-X-l1-rows.sh l1nsg16164 $H 'T:bake|( cd .. && bash scripts/test-bake-nas-provision.sh 2>&1 | tail -n 12; exit ${PIPESTATUS[0]} )' 2>&1)")" )
) &
# re-place l1nsr16164 #86164 from launcher 1717 (verbatim; head b722c3fc)
( H=94d8c1896bbddaa952b3f7684c67b82fba790744
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( H=94d8c1896bbddaa952b3f7684c67b82fba790744; s=$(H= pick l1nsr16164 16164 0); [ -n "$s" ] && echo "#86164 l1nsr16164 :: $(res "$(L6_SLOT=$s SLOTPICK_DB=0 L6_ENV_U=1 timeout 200 bash queue-X-l1-rows.sh l1nsr16164 $H 'T:red-bake|( cd .. && bash scripts/test-bake-nas-provision.sh > /tmp/l1n.$$ 2>&1; r=$?; tail -n 12 /tmp/l1n.$$; rm -f /tmp/l1n.$$; echo "RED-RC $r"; [ $r -ne 0 ] )' 2>&1)")" )
) &
# re-place l1ngc16164 #86164 from launcher 1717 (verbatim; head d0f5767d)
( H=807460dbb3213e7a3285116fe0b7f417b7e7584f
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 16164 807460dbb3213e7a3285116fe0b7f417b7e7584f l1ngc16164 0 'scripts/test-check-nas-appliance-image.sh' </dev/null )
) &
# re-place l8pr15813 #85813 from launcher 1717 (verbatim; head 80e9e73b)
( H=ce355e72d4f086985a9d7f057e9b886e979154ed
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( H=ce355e72d4f086985a9d7f057e9b886e979154ed; okhead 15813 $H l8pr15813 || exit 0; s=$(pick l8pr15813 15813 0); [ -n "$s" ] || { echo "SKIP #85813 l8pr15813: no pick"; exit 0; }
  echo "#85813 l8prh15813-${H:0:8}-$s :: $(res "$(L6_GATEROW_ROOT_CWD=1 L6_SLOT=$s SLOTPICK_DB=0 L6_ENV_U=1 timeout 200 bash queue-X-gaterow.sh $H l8prh15813 'scripts/test-build-train.sh scripts/build_train.py+--self-test' 2>&1)")"
  echo "#85813 l8prm15813-58edb10e-$s :: $(res "$(L6_GATEROW_ROOT_CWD=1 L6_SLOT=$s SLOTPICK_DB=0 L6_ENV_U=1 timeout 200 bash queue-X-gaterow.sh 92b2649d5e8248d3c5fe3336f59e3823ccd2b375 l8prm15813 'scripts/test-build-train.sh scripts/build_train.py+--self-test' 2>&1)")" )
) &
# re-place l3acg14946 #84946 from launcher 1718 (verbatim; head 29fd91c6)
( H=96dbe9462b806717c73822b624e8fcc43c78d62b
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 14946 $H l3acg14946 0 'scripts/build-api-catalogue.py+--check scripts/build-api-catalogue.py+--self-test' </dev/null )
) &
# re-place l3ac14946 #84946 from launcher 1718 (verbatim; head 29fd91c6)
( H=96dbe9462b806717c73822b624e8fcc43c78d62b
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 14946 $H l3ac14946 1 \
  "T:mcp-api-catalogue-call-api|($(tl "@TL@ cargo test --locked -p sampleci-mcp --features mcp-server --test api_catalogue --test call_api_tool -- --test-threads=1"))" \
  "T:api-catalogue-runtime|($(tl "@TL@ cargo test --locked -p sample_project-api --features test-license-injection,dev-mock-storage --test classification_api_catalogue_runtime_tests -- --test-threads=1"))" </dev/null )
) &
# re-place l4tlg16069 #86069 from launcher 1719 (verbatim; head f7c9cc2c)
( H=1cfe1691d014ebf3b56b954419f42544f1c38a1a
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 16069 1cfe1691d014ebf3b56b954419f42544f1c38a1a l4tlg16069 1 'scripts/check-tests-lane.sh' </dev/null )
) &
# re-place l7aed15329 #85329 from launcher 1720 (verbatim; head 673297e9)
( H=41153e6f1ef3cbf7f2f3540eb6f433926a21e42d
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15329 $H l7aed15329 0 'Documentation/verification/check-anchors.py scripts/collate-doc-fragments.py+--check' </dev/null )
) &
# re-place l7aek15329 #85329 from launcher 1720 (verbatim; head 673297e9)
( H=41153e6f1ef3cbf7f2f3540eb6f433926a21e42d
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15329 $H l7aek15329 0 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' 'T:clippy-sample_project-audit|cargo clippy --locked -p sample_project-audit --all-targets -- -D warnings' 'T:clippy-sample_project-db|cargo clippy --locked -p sample_project-db --all-targets -- -D warnings' </dev/null )
) &
# re-place l7ae15329 #85329 from launcher 1720 (verbatim; head 673297e9)
( H=41153e6f1ef3cbf7f2f3540eb6f433926a21e42d
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15329 $H l7ae15329 1 \
  "T:api-admin-export|($(tl "@TL@ cargo test --locked -p sample_project-api --features test-license-injection --test pr_2026_11_21_admin_export_tests -- --test-threads=1"))" \
  "T:api-lib|($(tl "@TL@ cargo test --locked -p sample_project-api --lib"))" \
  "T:audit-lib|($(tl "@TL@ cargo test --locked -p sample_project-audit --lib"))" \
  "T:db-lib|($(tl "@TL@ cargo test --locked -p sample_project-db --lib"))" </dev/null )
) &
# re-place l3srg15404 #85404 from launcher 1721 (verbatim; head 9342dc44)
( H=4103ed452992446e718e623d4b70dcf750626e17
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15404 $H l3srg15404 0 'scripts/build-api-catalogue.py+--check' </dev/null )
) &
# re-place l3wfb14954 #84954 from launcher 1721 (verbatim; head 261d0a65)
( H=5e7ca78c5add42660d931eda6664d599bbb5a166
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 14954 $H l3wfb14954 1 \
  "T:mcp-starters-skilltexts-catalogue|($(tl "@TL@ cargo test --locked -p sampleci-mcp --features mcp-server --test workflow_starters --test pr_2026_12_08_skill_texts_absent_tests --test api_catalogue -- --test-threads=1"))" </dev/null )
) &
# re-place l3sr15404 #85404 from launcher 1721 (verbatim; head 9342dc44)
( H=4103ed452992446e718e623d4b70dcf750626e17
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15404 $H l3sr15404 1 \
  "T:mcp-starters-catalogue|($(tl "@TL@ cargo test --locked -p sampleci-mcp --features mcp-server --test workflow_starters --test api_catalogue -- --test-threads=1"))" </dev/null )
) &
# re-place l3wfbk14954 #84954 from launcher 1721 (verbatim; head 261d0a65)
( H=5e7ca78c5add42660d931eda6664d599bbb5a166
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 14954 $H l3wfbk14954 0 'T:clippy-sampleci-mcp|cargo clippy --locked -p sampleci-mcp --features mcp-server --all-targets -- -D warnings' </dev/null )
) &
# re-place gated85036b #85036 from launcher 1722 (verbatim; head 30521602)
( H=a17e33bf59dd7956425f52a7580486957f132492
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gated 85036 $H 281f819a5108fc2ebc3a8f46af4366da6c7787e4 '^T:(sampleci-agent\[runner\]|sampleci-nas\[test-fakes\])$' 15036b </dev/null )
) &
# re-place l4tlv15027 #85027 from launcher 1722 (verbatim; head 35285733)
( H=e2a2657491d6105588e01616c5ecced4bce36984
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15027 e2a2657491d6105588e01616c5ecced4bce36984 l4tlv15027 f26cb2b5fd20cd2caaeafd2abc7da23a7238043d </dev/null )
) &
# re-place l4hu15036 #85036 from launcher 1722 (verbatim; head 30521602)
( H=a17e33bf59dd7956425f52a7580486957f132492
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15036 $H l4hu15036 1 \
  "T:hi-lib-tli|($(tl "@TL@ cargo test --locked -p sampleci-inference --features inference-engine,test-license-injection --lib -- --test-threads=1"))" \
  'T:clippy-hi-tli|cargo clippy --locked -p sampleci-inference --features inference-engine,test-license-injection --all-targets -- -D warnings' </dev/null )
) &
# re-place gated85027 #85027 from launcher 1722 (verbatim; head 35285733)
( H=e2a2657491d6105588e01616c5ecced4bce36984
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gated 85027 e2a2657491d6105588e01616c5ecced4bce36984 f26cb2b5fd20cd2caaeafd2abc7da23a7238043d '^T:(sampleci-inference\[inference-engine,test-license-injection\]|sample_project-api\[embedded-frontend\])$' 15027 </dev/null )
) &
# re-place l3tlv15988 #85988 from launcher 1723 (verbatim; head 1367dcc1)
( H=2f962c091b837ea883bb833120dd12acc129b86d
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15988 2f962c091b837ea883bb833120dd12acc129b86d l3tlv15988 281f819a5108fc2ebc3a8f46af4366da6c7787e4 </dev/null )
) &
# re-place l3nt16024 #86024 from launcher 1723 (verbatim; head 3d15f336)
( H=dd8c2a034f7e0e330c1d84f2848d066dcfd0b218
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 16024 $H l3nt16024 1 \
  "T:hi-b17-over-context-dark|($(tl "@TL@ cargo test --locked -p sampleci-inference --features inference-engine --test pr_2026_12_08_b17_over_context_dark_tests -- --test-threads=1"))" \
  "T:api-s1324-s101-a20|($(tl "@TL@ cargo test --locked -p sample_project-api --features test-license-injection --test pr_2026_12_01_s1324_chat_floor_tests --test pr_2026_11_30_s10_1_conversation_pin_archive_tests --test pr_2026_12_08_a20_conversation_patch_dark_tests -- --test-threads=1"))" </dev/null )
) &
# re-place l3tlv15948 #85948 from launcher 1723 (verbatim; head 3ca4ff38)
( H=125efe51da1cd0f101119abed09ca793e30c9991
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15948 125efe51da1cd0f101119abed09ca793e30c9991 l3tlv15948 e151cb978c98e2c5f0b9345ad0bf5084fe4c7030 </dev/null )
) &
# re-place l2ch16034b #86034 from launcher 1724 (verbatim; head 2e1345c4)
( H=6140ffbab1f75507e4b6fe92642222781cd8e3cb
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( chat 16034 6140ffbab1f75507e4b6fe92642222781cd8e3cb l2ch16034b </dev/null )
) &
# re-place l2ch16081b #86081 from launcher 1724 (verbatim; head 26283d22)
( H=e7cd19d1ce31e3e940fdec93815efab324bcca6c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( chat 16081 e7cd19d1ce31e3e940fdec93815efab324bcca6c l2ch16081b </dev/null )
) &
# re-place l7kd15555 #85555 from launcher 1725 (verbatim; head b84fb1d7)
( H=ff67b417fbeeb4c7fe99573d805cdaea71a04705
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15555 $H l7kd15555 0 "T:ks-cli-analyze|($(tl '(cd ../keyservice/cli && dart pub get --enforce-lockfile && dart analyze)'))" "T:ks-cli-test|($(tl '(cd ../keyservice/cli && dart pub get --enforce-lockfile && dart test)'))" </dev/null )
) &
# re-place l1ws15254 #85254 from launcher 1726 (verbatim; head 6ae0090b)
( H=d7fd7682831bd7097d9c9e8211bee27c747cc4a1
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15254 $H l1ws15254 0 \
  "T:mcp-workflow-starters|($(tl "cargo test --locked -p sampleci-mcp --features mcp-server --test workflow_starters -- --test-threads=1"))" \
  "T:mcp-skill-texts-absent|($(tl "cargo test --locked -p sampleci-mcp --features mcp-server --test pr_2026_12_08_skill_texts_absent_tests -- --test-threads=1"))" \
  "T:mcp-lib-workflow|($(tl "cargo test --locked -p sampleci-mcp --features mcp-server --lib workflow -- --test-threads=1"))" \
  'T:fmt-sampleci-mcp|cargo fmt -p sampleci-mcp -- --check' \
  'T:clippy-sampleci-mcp|cargo clippy --locked -p sampleci-mcp --features mcp-server --all-targets -- -D warnings' </dev/null )
) &
# re-place l3pfk15869 #85869 from launcher 1727 (verbatim; head 5c72c192)
( H=be8a846782243de8d41d78ec2b1ad0f41a3fc217
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15869 $H l3pfk15869 0 'T:clippy-sampleci-inference|cargo clippy --locked -p sampleci-inference --features inference-engine --all-targets -- -D warnings' 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' </dev/null )
) &
# re-place l3pf15869 #85869 from launcher 1727 (verbatim; head 5c72c192)
( H=be8a846782243de8d41d78ec2b1ad0f41a3fc217
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15869 $H l3pf15869 1 \
  "T:hi-level-routing|($(tl "@TL@ cargo test --locked -p sampleci-inference --features inference-engine --test pr_cbr_pr4_level_routing -- --test-threads=1"))" \
  "T:api-s1324j-sharer-reads|($(tl "@TL@ cargo test --locked -p sample_project-api --features test-license-injection --test pr_2026_12_09_s1324j_preview_off_sharer_reads_tests -- --test-threads=1"))" </dev/null )
) &
# re-place l7tlv15271b #85271 from launcher 1729 (verbatim; head 699a6ffe)
( H=64f63c16d46f4389f09b7f7aa835411a0eae8b75
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15271 64f63c16d46f4389f09b7f7aa835411a0eae8b75 l7tlv15271b 19119be01c7fa3b20c612799c5b7f33281fb913d </dev/null )
) &
# re-place l5r15546 #85546 from launcher 1730 (verbatim; head a7d2dec1)
( H=bbc586b9432055de9042e3ba4867980193c12601
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( H=bbc586b9432055de9042e3ba4867980193c12601; TP=l5r15546; s=$(H= pick l5r15546 15546 1); [ -n "$s" ] && echo "l5r15546 :: $(res "$(L6_SLOT=$s SLOTPICK_DB=1 L6_ENV_U=1 timeout 200 bash queue-X-l1-rows.sh l5r15546 $H 'T:db-lib|../scripts/test-lane.sh cargo test --locked -p sample_project-db --lib' 'T:api-tests|../scripts/test-lane.sh cargo test --locked -p sample_project-api --no-fail-fast --test pr_2026_11_20_oidc_generic_client_secret_tests -- --test-threads=1' 2>&1)")" ) </dev/null
) &
# re-place l5tlg15932 #85932 from launcher 1730 (verbatim; head 725f07c6)
( H=be5f53b2e1407783cf54b08a5c1b7d94761229c3
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gate 15932 be5f53b2e1407783cf54b08a5c1b7d94761229c3 l5tlg15932 1 'scripts/check-tests-lane.sh scripts/check-tests-lane-deps.py' </dev/null )
) &
# re-place l3gw14910 #84910 from launcher 1730 (verbatim; head cca08027)
( H=bc192767ef8aeba4754674f656a2c16545a161e0
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gate 14910 bc192767ef8aeba4754674f656a2c16545a161e0 l3gw14910 0 'scripts/build-api-catalogue.py' </dev/null )
) &
# re-place l5gw15956 #85956 from launcher 1730 (verbatim; head c0902b88)
( H=48c60aa5b80077a3a5133292ff93468d59ec2425
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gate 15956 48c60aa5b80077a3a5133292ff93468d59ec2425 l5gw15956 1 'scripts/check-full-surface-classification.sh scripts/check-api-only-build.sh' </dev/null )
) &
# re-place lngw15381 #85381 from launcher 1730 (verbatim; head b7e430c4)
( H=26c5f8648e01f87a5c921554b511d79f2ccc372a
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 15381 26c5f8648e01f87a5c921554b511d79f2ccc372a lngw15381 0 'scripts/full-surface-classification-lane.sh+--self-test' </dev/null )
) &
# re-place l4tls15080 #85080 from launcher 1730 (verbatim; head aefca3a3)
( H=3f27b4fda9d44628ba89ca9f5d1d06c4b730d8ee
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15080 3f27b4fda9d44628ba89ca9f5d1d06c4b730d8ee l4tls15080 5f57b9b1b94b54cb839ccd3dce527e375c8eca0d </dev/null )
) &
# re-place l4gw16044 #86044 from launcher 1730 (verbatim; head bd7fb53a)
( H=a1a46153f63a285be2a32753e8a7973d5fcc980d
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( L6_GATEROW_ROOT_CWD=1 gate 16044 a1a46153f63a285be2a32753e8a7973d5fcc980d l4gw16044 0 'scripts/check-tool-destructive-list.py' </dev/null )
) &
# re-place l1gw15482 #85482 from launcher 1730 (verbatim; head 807fb108)
( H=9c1f8eb53e574e041b0b0315aef11eb26ea77b12
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gate 15482 9c1f8eb53e574e041b0b0315aef11eb26ea77b12 l1gw15482 1 'scripts/check-api-only-build.sh scripts/governance-safety-battery.sh' </dev/null )
) &
# re-place lhgw15669 #85669 from launcher 1730 (verbatim; head e79d4db0)
( H=61f082777f6c9de3817e2113135e99e6d6c86006
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( gate 15669 61f082777f6c9de3817e2113135e99e6d6c86006 lhgw15669 0 'scripts/test-appliance-image-vmware.sh scripts/test-quiet-console.sh' </dev/null )
) &
# re-place l2tls16034 #86034 from launcher 1730 (verbatim; head 2e1345c4)
( H=6140ffbab1f75507e4b6fe92642222781cd8e3cb
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 16034 6140ffbab1f75507e4b6fe92642222781cd8e3cb l2tls16034 22823dfbcb95d8195be7c4de48c79bc18765da7d </dev/null )
) &
# re-place l6tls15674 #85674 from launcher 1730 (verbatim; head 528efe84)
( H=765b6ce1f6d1e7fa8edaceb60ab3ea3aa3a4ac81
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 15674 765b6ce1f6d1e7fa8edaceb60ab3ea3aa3a4ac81 l6tls15674 3062feb1125fa0b1c14e968095ba0adaefd90247 </dev/null )
) &
# re-place l4tls14942 #84942 from launcher 1730 (verbatim; head 94fb63c6)
( H=5f9074e15fc791722fcff002a4de70e21374ff2c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 14942 5f9074e15fc791722fcff002a4de70e21374ff2c l4tls14942 22823dfbcb95d8195be7c4de48c79bc18765da7d </dev/null )
) &
# re-place l4tls16044 #86044 from launcher 1730 (verbatim; head bd7fb53a)
( H=a1a46153f63a285be2a32753e8a7973d5fcc980d
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 16044 a1a46153f63a285be2a32753e8a7973d5fcc980d l4tls16044 693725f2404f6b44e7b176a1da3b5f78df73b520 </dev/null )
) &
# re-place l4cr15019 #85019 from launcher 1730 (verbatim; head 7d655482)
( H=66d84f6527feec8453adf235a365f6fc4bebdd93
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( rowsr 15019 66d84f6527feec8453adf235a365f6fc4bebdd93 l4cr15019 0 \
  'T:clippy-sampleci-inference|cargo clippy --locked -p sampleci-inference --all-targets -- -D warnings' \
  'T:clippy-sampleci-inference-feat|cargo clippy --locked -p sampleci-inference --features inference-engine,test-license-injection --all-targets -- -D warnings' \
  'T:check-api-superset|cargo check --locked -p sample_project-api --features azure,cluster-mode,dev-mock-storage,s3,test-harness,test-license-injection --lib --tests' \
  'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' \
  'T:clippy-sample_project-api-train2|cargo clippy --locked -p sample_project-api --features azure,block_compression_zstd,cluster-mode,datalake-engine,dev-mock-storage,e2e-test-aids,embedded-frontend,iceberg,monoio-storage,provenance-topology,s3,s3-api,test-harness,test-hooks,test-license-injection --all-targets -- -D warnings' \
  'T:clippy-sample_project-db|cargo clippy --locked -p sample_project-db --all-targets -- -D warnings' </dev/null )
) &
# re-place l5tls14970 #84970 from launcher 1730 (verbatim; head 8d8ba5c4)
( H=c9e8ed37a4975de3aa5a8ad78d5638908c5cdb82
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 14970 c9e8ed37a4975de3aa5a8ad78d5638908c5cdb82 l5tls14970 ac36ae805bf30c25aaee84cbbf48cc17f47a35d7 </dev/null )
) &
# re-place l2tls16081 #86081 from launcher 1730 (verbatim; head 26283d22)
( H=e7cd19d1ce31e3e940fdec93815efab324bcca6c
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
( ltl 16081 e7cd19d1ce31e3e940fdec93815efab324bcca6c l2tls16081 22823dfbcb95d8195be7c4de48c79bc18765da7d </dev/null )
) &
