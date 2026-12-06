#!/bin/bash
# L6 6 Dec (L5 G-S13 R4; XO ruling 00:51Z via L8: G-S13 (e) names the NAS, so the VERSION-MATCHED LAB SET): a copy of L3's
# queue-X-l3-d1labset.sh with tag l5gs13lab and out $LD/l5gs13lab-<sha40>; nothing else changed. Lab media, never published.
# L6 6 Dec 03:0xZ (XO, MINOR: set 2 sampleci-ctl lost from the shared target): T:samplecictl-release copies sampleci-ctl into OUT-DIR, and
# T:check lists it in SHA256SUMS (a missing copy fails T:check, rc 4).
# L3 6 Dec (orchestrator order: d1 lab set for L7's s82 window, WINDOW-15681B-D1.md). Version-matched lab set at the d1 head:
# sampleci server .deb (L8's queue-X-l8-s1312deb.sh recipe: env -u RUSTFLAGS, SAMPLECI_VERSION_OVERRIDE) + the NAS pair
# (queue-labpair-s87dr.sh recipe: sampleci-nas, sampleci-ctl release, sampleci-appliance-core), all at ONE version V, --no-lto.
# sampleci-nas Depends sampleci-appliance-core (= V) exactly. Lab media, never published.
# Usage: L6_SLOT=$(SLOTPICK_HEAVY=1 bash slotpick.sh 2>/dev/null </dev/null) bash queue-X-l3-d1labset.sh <sha40> <version>
# Out $LD/l3d1lab-<sha40>.
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha40}; V=${2:?version}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
[[ "$V" =~ ^20[0-9]{2}\.[01][0-9]\.[0-3][0-9]\.[0-9]{6}(\+lab\.g[0-9a-f]{7,40})?$ ]] || { echo BAD-VERSION; exit 2; }
S=${H:0:8}; L=${L6_SLOT:?L6_SLOT}; TP=l5gs13lab
( . ./slot${L}-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 60/')"; . ./steps-s87.sh; L6_NEED=80; L6_CAP=200
. ./b64q.inc
O=$LD/l5gs13lab-$H
T0='t0=$(date +%s)'; T1='r=$?; echo STEPSECS=$(( $(date +%s)-t0 )); exit $r'
q $TP-$S-$L $H \
  "T:serverdeb|$T0; (cd .. && set -o pipefail; O=$O; [ -e \$O ] && { echo OUT-EXISTS \$O; exit 9; }; mkdir -p \$O; if [ -n \"\${CARGO_TARGET_DIR:-}\" ] && [ ! -e backend/target ]; then ln -s \"\$CARGO_TARGET_DIR\" backend/target; fi; env -u RUSTFLAGS SAMPLECI_VERSION_OVERRIDE='$V' timeout 9000 bash scripts/build-sampleci-package.sh --deb --arch amd64 --out \$O 2>&1 | tee \$O/serverdeb-build.log | grep -v -E '^ *(Compiling|Checking|Blocking|Downloaded|Downloading)' | tail -n 30); $T1" \
  "T:nasdeb|$T0; (cd .. && set -o pipefail; bash scripts/build-sampleci-nas-deb.sh --no-lto --no-bundle --version '$V' --out $O 2>&1 | tail -n 6); $T1" \
  "T:samplecictl-release|$T0; (cd ../tools/sampleci-ctl && set -o pipefail; cargo build --release 2>&1 | grep -v -E '^ *(Compiling|Checking|Blocking|Downloaded|Downloading)' | tail -n 15; ls -la \${CARGO_TARGET_DIR}/release/sampleci-ctl && cp -p \${CARGO_TARGET_DIR}/release/sampleci-ctl $O/sampleci-ctl && echo SAMPLECICTL-COPIED $O/sampleci-ctl); $T1" \
  "T:coredeb|$T0; (cd .. && set -o pipefail; SAMPLECI_CTL_BINARY=\${CARGO_TARGET_DIR}/release/sampleci-ctl bash scripts/build-sampleci-appliance-core-deb.sh --version '$V' --arch amd64 --out $O 2>&1 | tail -n 8); $T1" \
  "T:check|$T0; (set -o pipefail; cd $O && ls -la && n=0; for f in *.deb; do n=\$((n+1)); echo \"## \$f \$(dpkg-deb -f \$f Package Version Architecture Depends | tr '\n' ' ')\"; [ \"\$(dpkg-deb -f \$f Version)\" = '$V' ] && echo VERSION-OK || echo VERSION-BAD; done; [ \$n -ge 3 ] || { echo DEB-COUNT-BAD \$n; exit 3; }; sha256sum *.deb sampleci-ctl > SHA256SUMS || { echo SAMPLECICTL-NOT-IN-OUT-DIR; exit 4; }; cat SHA256SUMS; echo \"SUMS-SHA256 \$(sha256sum SHA256SUMS | cut -d' ' -f1)\"; echo SOURCE-SHA $H; echo OUT-DIR $O; echo DEBS-DONE); $T1" \
  "T:chat-bundle|$T0; (set -o pipefail; cd $O && echo '## build-log chat bundle lines:'; grep -E 'chat bundle' serverdeb-build.log | head -n 10; d=\$(ls sampleci_*.deb | head -n 1); echo \"## \$d\"; x=\$(mktemp -d); dpkg-deb -x \$d \$x && f=\$x/usr/share/sampleci/chat/main.dart.js; ls -la \$f; echo CHAT-PREVIEW-COUNT=\$(grep -o chat_preview \$f | wc -l); rm -rf \"\${x:?}\"); $T1"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error'
