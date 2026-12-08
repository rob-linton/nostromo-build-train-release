#!/bin/bash
# cutready-nonbackend.sh <main40>  (XO / observer 04:20 AEDT, Captain): the cut-ready proof's NON-BACKEND rows, all at the
# SAME cut-ready main <main40>, beside `scripts/check-tests-lane.sh --all` (launched separately). One row per group:
#   crcon  T:test-sampleci-console                               (tools/sampleci-console: #85579 #85649 #85584 #85657 #85679 #85693)
#   cr3bin T:doclinks-inproduct, T:doclinks-preflight, T:node-fingerprint (+cluster-mode)  (the 3-binary row; fingerprint graded by the main oracle)
#   crctl  T:fmt-ctl, T:clippy-ctl, T:ctl-tests              (tools/sampleci-ctl: #85582 #85679 #85643)
#   crks   T:fmt-keyservice, T:keyservice-api-tests          (keyservice-api: #85580 #85582)
#   crimg  gate row: 7 image/deploy scripts                  (#85579 #85708 #85643)
#   crscr  gate row: build-nocloud-iso-site-options, pipe-grep-sweep, bootstrap-lakekeeper-sa-clearance (#85584 #85643)
#          (test-release-ledger is NOT here: scripts/release/claim.sh:24 already runs it on the cut main and refuses the claim unless it passes)
#   crlkh  T:build-lakekeeper + T:test-lakekeeper-warehouse-heal with the built binary and the F6 capture hook (lkh shape)
#   crfe   frontend full: pub get --enforce-lockfile, flutter analyze --no-fatal-infos, the whole flutter test (#85531 #85697)
# Machine rule (observer 16:56Z): each row is pinned to a FREE worker_b slot while i2 load5 < 90; otherwise L6_SLOT stays
# unset and slotpick decides (LOAD-HOLD applies). Tags cr<group>-<sha8>-<slot>: no PR number, so the mover's stale-head
# check never cancels them and they are rule-3 safe (35 cut work, not a PR row). DRY=1 prints every planned tag and
# command and launches NOTHING.
set -u; RR=/var/tmp/example-lane/rr; cd $RR
M=${1:?main40}; [ ${#M} = 40 ] || { echo NEED-FULL-SHA; exit 2; }; M8=${M:0:8}; DRY=${DRY:-0}
# L6 8 Dec 18:0xZ (XO): crtools is a MUST-39 row; a changed steps file stops the WHOLE cut launch here, before any row, never a quiet skip.
CS=/var/tmp/l1-rel39/crtools-steps.sh; CSH=$(sha256sum < $CS 2>/dev/null | cut -c1-8); [ "$CSH" = 840f5a75 ] || { echo "FAIL crtools steps file $CS sha=${CSH:-unreadable}, want 840f5a75: cut launch STOPPED, nothing launched $(date -u +%TZ)"; exit 3; }
F="--features s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
I2FREE=""; I2LOAD=""
i2state() { local o; o=$(timeout 60 bash ssh-interim.sh worker_b < /tmp/lane_six/free-i2.sh 2>/dev/null); I2LOAD=$(echo "$o" | head -n 1); I2FREE=$(echo "$o" | tail -n 1); }
pick() {   # sets PS to a free i2 letter (consumed from I2FREE) while i2 load5 < 90, else empty; runs in THIS shell
  PS=""; awk -v l="$I2LOAD" 'BEGIN{exit !(l+0>0 && l+0<90)}' || return 0
  PS=$(echo $I2FREE | awk '{print $1}'); [ -n "$PS" ] || return 0
  I2FREE=$(echo " $I2FREE " | sed "s/ $PS / /"); }
run() {   # run <tag-prefix> <cmd...>: launch (or print in DRY) with an i2 pin if one is free
  local pfx=$1; shift; pick; local s=$PS
  if [ "$DRY" = 1 ]; then echo "DRY $pfx-$M8-${s:-<slotpick>}  L6_SLOT=${s:-unset} :: $*" | cut -c1-260; return 0; fi
  ( [ -n "$s" ] && export L6_SLOT=$s || unset L6_SLOT; "$@" 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|HELD-NOT-LAUNCHED|NOFULL' | cut -c1-140 ) }
if [ "$DRY" = 1 ]; then for f in scripts/test-sampleci-console.sh scripts/test-bake-nas-provision.sh scripts/test-first-start-console.sh scripts/test-check-nas-appliance-image.sh scripts/test-console-banner-no-login.sh scripts/test-sampleci-appliance-arm.sh scripts/test-appliance-image-vmware.sh scripts/test-postinst-catalog-account-adopt.sh scripts/test-build-nocloud-iso-site-options.sh scripts/test-pipe-grep-sweep.sh scripts/test-bootstrap-lakekeeper-sa-clearance.sh scripts/test-lakekeeper-warehouse-heal.sh scripts/build-lakekeeper.sh backend/crates/sample_project-api/tests/pr_2026_11_21_in_product_doc_links_tests.rs backend/crates/sample_project-api/tests/pr_2026_11_21_preflight_doc_links_tests.rs backend/crates/sample_project-api/tests/pr_2026_07_27_node_fingerprint_single_implementation_tests.rs keyservice/Cargo.toml tools/sampleci-ctl/Cargo.toml; do git -C /home/reviewer/src/sample_project6 cat-file -e $M:$f 2>/dev/null || echo "DRY-ABSENT-AT-${M8} $f"; done; fi
i2state; echo "CUTREADY-NB main $M8 i2 load5=$I2LOAD free=[$I2FREE] dry=$DRY $(date -u +%TZ)"
run crcon bash queue-X-gaterow.sh $M crcon scripts/test-sampleci-console.sh
run cr3bin bash queue-X-l1-rows.sh cr3bin $M \
  "T:doclinks-inproduct|@TL@ cargo test --locked -p sample_project-api $F --test pr_2026_11_21_in_product_doc_links_tests" \
  "T:doclinks-preflight|@TL@ cargo test --locked -p sample_project-api $F --test pr_2026_11_21_preflight_doc_links_tests" \
  "T:node-fingerprint|@TL@ cargo test --locked -p sample_project-api $F,cluster-mode --test pr_2026_07_27_node_fingerprint_single_implementation_tests"
run crctl bash queue-X-l1-rows.sh crctl $M \
  "T:fmt-ctl|(cd ../tools/sampleci-ctl && cargo fmt --check && echo FMT-OK)" \
  "T:clippy-ctl|cargo clippy --locked --manifest-path ../tools/sampleci-ctl/Cargo.toml --all-targets -- -D warnings && echo CLIPPY-OK" \
  "T:ctl-tests|cargo test --locked --manifest-path ../tools/sampleci-ctl/Cargo.toml --no-fail-fast -- --test-threads=1"
run crks bash queue-X-l1-rows.sh crks $M \
  "T:fmt-keyservice|(cd ../keyservice && cargo fmt --check -p keyservice-api && echo FMT-OK)" \
  "T:keyservice-api-tests|@TL@ cargo test --locked --manifest-path ../keyservice/Cargo.toml -p keyservice-api --no-fail-fast"
run crimg bash queue-X-gaterow.sh $M crimg 'scripts/test-bake-nas-provision.sh scripts/test-first-start-console.sh scripts/test-check-nas-appliance-image.sh scripts/test-console-banner-no-login.sh scripts/test-sampleci-appliance-arm.sh scripts/test-appliance-image-vmware.sh scripts/test-postinst-catalog-account-adopt.sh'
run crscr bash queue-X-gaterow.sh $M crscr 'scripts/test-build-nocloud-iso-site-options.sh scripts/test-pipe-grep-sweep.sh scripts/test-bootstrap-lakekeeper-sa-clearance.sh'
run crlkh bash queue-X-l1-rows.sh crlkh $M \
  "T:build-lakekeeper|(cd .. && bash scripts/build-lakekeeper.sh --arch x86_64 && ln -sf lakekeeper-bin-x86_64 dist/lakekeeper-bin-native && ls -la dist/lakekeeper-bin-native)" \
  "T:test-lakekeeper-warehouse-heal|$(sed "s/@KEEP@/crlkh-$M8/" /tmp/lane_six/heal-keep-step.txt)"
# L6 8 Dec 17:5xZ (XO word pending; observer 00:39:27 AEDT 9 Dec item C; MUST-39 line /var/tmp/l1-rel39/RUNSHEET-39.md:16): crtools, L1's 9 steps
# (/var/tmp/l1-rel39/crtools-steps.sh; its sha is checked BEFORE any row launches, see the CS line after M=). No ci.yml line runs these tools; grading /var/tmp/l1-rel39/CUT-39-TOOLS-ROW.md.
run crtools bash $CS $M launch
run crfe env L6_CUT_FULL=1 L6_FETAG=crfe L6_TAGSFX=crfe bash queue-X-fe.sh full $M   # L6 7 Dec (XO): NOFULL's own pre-cut exemption + crfe in the picker hint (tag:crfe); R37 needed a hand relaunch
[ "$DRY" = 1 ] || echo "$(date -u +%FT%TZ) L6 CUT-READY non-backend rows launched at main $M8 (crcon cr3bin crctl crks crimg crscr crlkh crfe; observer 04:20 AEDT)" >> $RR/CHANGES.md
echo "CUTREADY-NB-END $(date -u +%TZ)"
