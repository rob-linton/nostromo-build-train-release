# postcut-rows-65.sh (5 Dec 04:3xZ): L4 #85764 362c0a02 zstd golden row (expect parquet golden RED; L4 wants left/right SHA-256), then L5 #85763 4f20cb2f receipts (isolated-runner self-test, check-tests-lane -p sampleci-accesscheck for the batch-order line).
# postcut-rows-64.sh (5 Dec 04:2xZ, L4): #85762 a7ee0cd1 (test-only, main): gate rows T:test-sampleci-day1-leader + T:test-sampleci-appliance-arm (ROOT_CWD).
# before its launch (moved = SKIP). Slot from slotpick over both hosts (LOAD-HOLD 90, PACE retry). A gate row stays under the
# remote arg limit (13 gates = 152448 bytes refused): at most 9 gates per row.
set -u; RR=/var/tmp/example-lane/rr; C=/home/reviewer/src/sample_project6; cd $RR
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
cur() { (cd $C && gh pr view $1 --json headRefOid,state -q '.headRefOid+" "+.state' 2>/dev/null); }
okhead() { local c; c=$(cur $1); [ "${c%% *}" = "$2" ] && [ "${c##* }" = OPEN ] || { echo "SKIP #$1 ${3:-}: head now '${c}', want ${2:0:8}"; return 1; }; }
# XO GO 22:4x (option a): hand-place the waiting R37 rows. pick() bypasses ONLY the ordered queue (SLOTPICK_ORDERED_FLAG=/nonexistent:
# slotpick picks as before the trial, keeping PACE, LOAD-HOLD 90 and TL-CAP) and keeps >= 120 s between this placer's starts.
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
# placer pick(), AFTER lp.sh (lp.sh redefines pick): bypass ONLY the ordered queue, keep PACE/LOAD-HOLD/TL-CAP, >= 120 s between starts, head re-check kept
pick() { local s i now last; for i in $(seq 1 960); do now=$(date +%s); last=$(cat /tmp/lane_six/placer-r37.last 2>/dev/null || echo 0); if [ $((now - last)) -ge 120 ]; then s=$(SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null 2>/dev/null); [ -n "$s" ] && [ "$s" != HOLD ] && { if [ -n "${H:-}" ] && [[ "$2" =~ ^[0-9]+$ ]] && ! okhead "$2" "$H" "$1" >&2; then echo ""; return; fi; date +%s > /tmp/lane_six/placer-r37.last; echo "PLACED $1 #$2 slot=$s $(date -u +%TZ)" >> /tmp/lane_six/placer-r37.placed; echo "$s"; return; }; fi; sleep 15; done; echo ""; }
chat() { local p=$1 H=$2 TP=$3 o; okhead $p $H $TP || return; o=$(SLOTPICK_TAGHINT="$TP #$p" L6_CHATTAG=$TP-${H:0:8} L6_ENV_U=1 timeout 14400 bash queue-X-chatfull.sh $H 2>&1); r=$(res "$o"); [ -n "$r" ] || r="NO-LAUNCH-LINE: $(echo "$o" | tail -n 3 | tr "\n" " " | cut -c1-300)"; echo "#$p $TP-${H:0:8} :: $r"; }   # L6 5 Dec 12:3xZ (XO): PRIO hint + 4 h timeout; never silent
rq() { local p=$1 H=$2 TP=$3 db=$4 sc=$5 sfx=${6:-}; okhead $p $H $TP || return; local s; s=$(pick $TP $p $db); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 L6_TAGSFX=$sfx timeout 200 bash $( case "$sc" in /*) echo "$sc";; *) echo /var/tmp/example-lane/rr/$sc;; esac ) $H 2>&1)")"; }
# placer-r37.sh (6 Dec 11:5xZ, XO GO option (a)): CUTPATH order; each PR's arm right after its rows; tests-lane rows last (TL-CAP).
# --- #85916 l3ht15916
H=4d0f44aba93fb42a4ee9f5b992b3498412d1f7ae
MC=../tools/sampleci-console/Cargo.toml; MT=../tools/sampleci-ctl/Cargo.toml
rowsr 15916 $H l3ht15916 1 \
  "T:sampleci-console|cargo test --locked --manifest-path $MC --no-fail-fast" \
  "T:sampleci-ctl-changed|($(tl "@TL@ cargo test --locked --manifest-path $MT --bins --no-fail-fast -- nas_online_upgrade_e2e_tests upgrade_debs upgrade_media nas_undo"))"
# --- #85916 l3g91x15916
H=4d0f44aba93fb42a4ee9f5b992b3498412d1f7ae
MC=../tools/sampleci-console/Cargo.toml; MT=../tools/sampleci-ctl/Cargo.toml
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15916 $H l3g91x15916 0 "scripts/check-required-contexts-are-produced.py scripts/check-local-gate-parity.py scripts/check-lint-gate-parity.py scripts/check-gate-nonvacuity-floors.sh scripts/check-rcc-m8-retired-symbols.sh scripts/check-config-key-registry.sh scripts/check-config-key-registry.sh+--self-test scripts/check-config-classification.sh scripts/check-config-defaults.sh"
# --- #85916 l3g92x15916
H=4d0f44aba93fb42a4ee9f5b992b3498412d1f7ae
MC=../tools/sampleci-console/Cargo.toml; MT=../tools/sampleci-ctl/Cargo.toml
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15916 $H l3g92x15916 0 "scripts/check-claude-instructions.py Documentation/verification/check-anchors.py scripts/check-as-built-refs.sh scripts/test-postinst-privilege-guard.sh scripts/check-argv-secret-expansions.py scripts/check-no-sql-feature-flip.sh scripts/config-safety-battery.sh scripts/test-sampleci-console.sh scripts/test-provision-keeps-release-set.sh"
# --- #85916 l3g93x15916
H=4d0f44aba93fb42a4ee9f5b992b3498412d1f7ae
MC=../tools/sampleci-console/Cargo.toml; MT=../tools/sampleci-ctl/Cargo.toml
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15916 $H l3g93x15916 0 "scripts/test-build-update-iso.sh scripts/test-secrets-off-argv-s13y.sh scripts/test-admin-manual-firewall-claims.sh scripts/check-fips-claim-wording.sh scripts/check-vector-ocr-doc-claims.sh docs/tools/test_customer_scrub.py scripts/check-mdbook-builds.sh scripts/test-admin-manual-ExampleOrg-text.sh"
# --- #85916 l3tl15916g
H=4d0f44aba93fb42a4ee9f5b992b3498412d1f7ae
MC=../tools/sampleci-console/Cargo.toml; MT=../tools/sampleci-ctl/Cargo.toml
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15916 $H l3tl15916g 0 "scripts/check-bin-target-tests.sh scripts/check-integration-targets-compile.sh scripts/check-consumer-workspaces-compile.sh scripts/check-consumer-workspaces-test.sh"
# --- #85916 l3gd15916
H=4d0f44aba93fb42a4ee9f5b992b3498412d1f7ae
MC=../tools/sampleci-console/Cargo.toml; MT=../tools/sampleci-ctl/Cargo.toml
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15916 $H l3gd15916 0 "scripts/p4-mdbook-summary-validator.sh"
systemd-run --user --unit l6-arm-15916p -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/arm-first-seq-noc.sh 15916:$(git -C /home/reviewer/src/sample_project6 rev-parse 4d0f44aba93fb42a4ee9f5b992b3498412d1f7ae) > /tmp/lane_six/arm-15916p.out 2>&1" 2>&1 | tail -n 1; echo "ARM-PLACED #85916 $(date -u +%TZ)"
# --- #85788 l4hc15788
H=49c84518c0922f647ed9d7c61975349666c4e2b8
rowsr 15788 $H l4hc15788 0 \
  'T:clippy-sampleci-ctl|cargo clippy --locked --manifest-path ../tools/sampleci-ctl/Cargo.toml --all-targets -- -D warnings' \
  'T:sampleci-ctl|cargo test --locked --manifest-path ../tools/sampleci-ctl/Cargo.toml --bins --no-fail-fast'
# --- #85788 l4gx15788
H=49c84518c0922f647ed9d7c61975349666c4e2b8
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15788 $H l4gx15788 1 "scripts/test-postinst-privilege-guard.sh scripts/test-sampleci-console.sh scripts/governance-safety-battery.sh scripts/check-api-only-build.sh scripts/check-share-cap-guard.sh"
# --- #85788 l4gc15788c
H=49c84518c0922f647ed9d7c61975349666c4e2b8
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15788 $H l4gc15788c 0 "scripts/check-consumer-workspaces-test.sh"
# --- #85788 l4ct15788c
H=49c84518c0922f647ed9d7c61975349666c4e2b8
FA=""
rowsr 15788 $H l4ct15788c 0 \
  'T:sampleci-console|cargo test --locked --manifest-path ../tools/sampleci-console/Cargo.toml --no-fail-fast'
# --- #85788 l4g9z15788c
H=49c84518c0922f647ed9d7c61975349666c4e2b8
FA=""
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15788 $H l4g9z15788c 1 "deploy/test-sampleci-cluster-deploy.sh scripts/check-config-key-registry.sh scripts/test-first-start-console.sh"
# --- #85788 l4cl15788cp
H=49c84518c0922f647ed9d7c61975349666c4e2b8
rowsr 15788 $H l4cl15788cp 0 \
  'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' \
  'T:clippy-sampleci-console|cargo clippy --locked --manifest-path ../tools/sampleci-console/Cargo.toml --all-targets -- -D warnings'
systemd-run --user --unit l6-arm-15788p -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/arm-first-seq-noc.sh 15788:$(git -C /home/reviewer/src/sample_project6 rev-parse 49c84518c0922f647ed9d7c61975349666c4e2b8) > /tmp/lane_six/arm-15788p.out 2>&1" 2>&1 | tail -n 1; echo "ARM-PLACED #85788 $(date -u +%TZ)"
# --- #85572 l4gs15572
H=a78f320a8f894908f0cc379327aedb3235c8e08f
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15572 $H l4gs15572 1 "scripts/governance-safety-battery.sh scripts/check-api-only-build.sh"
# --- #85910 l1gm15910
H=3c223c084cf4da58b4e0f9f275547766240a7a8a
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15910 $H l1gm15910 1 "scripts/test-sampleci-memory-dropin.sh"
# --- #85914 l2gd15914
H=c6f6b77c29d760b84dcd708173704e0b1eb6ced4
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15914 $H l2gd15914 0 "scripts/p4-mdbook-summary-validator.sh Documentation/verification/check-anchors.py"
systemd-run --user --unit l6-arm-15914p -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/arm-first-seq-noc.sh 15914:$(git -C /home/reviewer/src/sample_project6 rev-parse c6f6b77c29d760b84dcd708173704e0b1eb6ced4) > /tmp/lane_six/arm-15914p.out 2>&1" 2>&1 | tail -n 1; echo "ARM-PLACED #85914 $(date -u +%TZ)"
# --- #85915 l5tl15915g
H=32b770cb2664d26d3feffafc110ad4cd52683112
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15915 $H l5tl15915g 0 "scripts/check-bin-target-tests.sh scripts/check-integration-targets-compile.sh scripts/check-consumer-workspaces-compile.sh scripts/check-consumer-workspaces-test.sh"
systemd-run --user --unit l6-arm-15915p -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/arm-first-seq-noc.sh 15915:$(git -C /home/reviewer/src/sample_project6 rev-parse 32b770cb2664d26d3feffafc110ad4cd52683112) > /tmp/lane_six/arm-15915p.out 2>&1" 2>&1 | tail -n 1; echo "ARM-PLACED #85915 $(date -u +%TZ)"
# --- #85917 l2g91x15917
H=cba3d77218ba94c7decf41608320215e5b31822c
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15917 $H l2g91x15917 0 "scripts/check-required-contexts-are-produced.py scripts/check-local-gate-parity.py scripts/check-lint-gate-parity.py scripts/check-gate-nonvacuity-floors.sh scripts/check-rcc-m8-retired-symbols.sh scripts/check-as-built-refs.sh scripts/check-argv-secret-expansions.py scripts/config-safety-battery.sh scripts/test-secrets-off-argv-s13y.sh"
# --- #85917 l2g92x15917
H=cba3d77218ba94c7decf41608320215e5b31822c
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15917 $H l2g92x15917 0 "scripts/test-admin-manual-firewall-claims.sh scripts/check-fips-claim-wording.sh scripts/check-vector-ocr-doc-claims.sh scripts/check-no-system-openssl.sh docs/tools/test_customer_scrub.py scripts/check-mdbook-builds.sh scripts/test-admin-manual-ExampleOrg-text.sh"
# --- #85917 l2tl15917g
H=cba3d77218ba94c7decf41608320215e5b31822c
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15917 $H l2tl15917g 0 "scripts/check-bin-target-tests.sh scripts/check-integration-targets-compile.sh scripts/check-consumer-workspaces-compile.sh scripts/check-consumer-workspaces-test.sh"
# --- #85917 l2gd15917
H=cba3d77218ba94c7decf41608320215e5b31822c
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15917 $H l2gd15917 0 "scripts/p4-mdbook-summary-validator.sh Documentation/verification/check-anchors.py"
systemd-run --user --unit l6-arm-15917p -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/arm-first-seq-noc.sh 15917:$(git -C /home/reviewer/src/sample_project6 rev-parse cba3d77218ba94c7decf41608320215e5b31822c) > /tmp/lane_six/arm-15917p.out 2>&1" 2>&1 | tail -n 1; echo "ARM-PLACED #85917 $(date -u +%TZ)"
# --- #85777 l1gd15777
H=01a14d9b66e152a9df180c5943432d8adbcea45f
L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 15777 $H l1gd15777 0 "scripts/p4-mdbook-summary-validator.sh Documentation/verification/check-anchors.py"
systemd-run --user --unit l6-arm-15777p -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/arm-first-seq-noc.sh 15777:$(git -C /home/reviewer/src/sample_project6 rev-parse 6dab44f9) > /tmp/lane_six/arm-15777p.out 2>&1" 2>&1 | tail -n 1; echo "ARM-PLACED #85777 $(date -u +%TZ)"
# --- #85916 l3tl15916 (tests-lane, last: TL-CAP)
H=4d0f44aba93fb42a4ee9f5b992b3498412d1f7ae
MC=../tools/sampleci-console/Cargo.toml; MT=../tools/sampleci-ctl/Cargo.toml
gate 15916 $H l3tl15916 1 "scripts/check-tests-lane.sh"
# --- #85788 l4tl15788c (tests-lane, last: TL-CAP)
H=49c84518c0922f647ed9d7c61975349666c4e2b8
gate 15788 $H l4tl15788c 1 "scripts/check-tests-lane.sh"
# --- #85914 l2tl15914 (tests-lane, last: TL-CAP)
H=c6f6b77c29d760b84dcd708173704e0b1eb6ced4
gate 15914 $H l2tl15914 1 "scripts/check-tests-lane.sh"
# --- #85915 l5tl15915 (tests-lane, last: TL-CAP)
H=32b770cb2664d26d3feffafc110ad4cd52683112
gate 15915 $H l5tl15915 1 "scripts/check-tests-lane.sh"
# --- #85917 l2tl15917 (tests-lane, last: TL-CAP)
H=cba3d77218ba94c7decf41608320215e5b31822c
gate 15917 $H l2tl15917 1 "scripts/check-tests-lane.sh"
# --- #85777 l1tl15777 (tests-lane, last: TL-CAP)
H=01a14d9b66e152a9df180c5943432d8adbcea45f
gate 15777 $H l1tl15777 1 "scripts/check-tests-lane.sh"
echo "PLACER-R37-END $(date -u +%TZ)"
