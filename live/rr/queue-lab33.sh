#!/bin/bash
# L6 1 Dec (XO: Thu 3 Dec NAS-proof lab build for L7; DRY RUN tonight). sampleci server .deb + NAS pair (sampleci-nas + sampleci-appliance-core),
# version EXACTLY 2026.11.30.171500 (matched to 32), release profile lto=false (+ --no-lto on the NAS script), native amd64 on an interim host.
# Usage: L6_SLOT=<x> queue-lab33.sh <main sha40> <tagprefix: lab33dry|lab33>. Each step prints STEPSECS=. Out dir $LD/<tagprefix>-<sha40>.
set -u; cd /var/tmp/example-lane/rr
H=${1:?main sha40}; TP=${2:?tag prefix}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }; S=${H:0:8}; V=2026.11.30.171500; L=${L6_SLOT:?L6_SLOT}
( . ./slot${L}-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 60/')"; . ./steps-s87.sh; L6_NEED=80; L6_CAP=200
. ./b64q.inc
O=$LD/$TP-$H
T0='t0=$(date +%s)'; T1='r=$?; echo STEPSECS=$(( $(date +%s)-t0 )); exit $r'
q $TP-$S-$L $H \
  "T:serverdeb|$T0; (cd .. && set -o pipefail; O=$O; [ -e \$O ] && { echo OUT-EXISTS \$O; exit 9; }; mkdir -p \$O; if [ -n \"\${CARGO_TARGET_DIR:-}\" ] && [ ! -e backend/target ]; then ln -s \"\$CARGO_TARGET_DIR\" backend/target; fi; SAMPLECI_VERSION_OVERRIDE='$V' timeout 5400 bash scripts/build-sampleci-package.sh --deb --arch amd64 --out \$O 2>&1 | grep -v -E '^ *(Compiling|Checking|Blocking|Downloaded|Downloading)' | tail -n 30); $T1" \
  "T:nasdeb|$T0; (cd .. && set -o pipefail; bash scripts/build-sampleci-nas-deb.sh --no-lto --no-bundle --version $V --out $O 2>&1 | tail -n 8); $T1" \
  "T:samplecictl-release|$T0; (cd ../tools/sampleci-ctl && set -o pipefail; cargo build --release 2>&1 | grep -v -E '^ *(Compiling|Checking|Blocking|Downloaded|Downloading)' | tail -n 15; ls -la \${CARGO_TARGET_DIR}/release/sampleci-ctl); $T1" \
  "T:coredeb|$T0; (cd .. && set -o pipefail; SAMPLECI_CTL_BINARY=\${CARGO_TARGET_DIR}/release/sampleci-ctl bash scripts/build-sampleci-appliance-core-deb.sh --version $V --arch amd64 --out $O 2>&1 | tail -n 8); $T1" \
  "T:check|$T0; (set -o pipefail; cd $O && ls -la && for f in *.deb; do echo \"## \$f \$(dpkg-deb -f \$f Package Version Architecture Depends | tr '\n' ' ')\"; [ \"\$(dpkg-deb -f \$f Version)\" = '$V' ] && echo VERSION-OK || echo VERSION-BAD; done; N=\$(ls sampleci-nas_*.deb 2>/dev/null | head -1); [ -n \"\$N\" ] || { echo NAS-DEB-MISSING; exit 8; }; X=\$(mktemp -d); dpkg-deb -x \$N \$X && [ -s \$X/usr/bin/sampleci-nas ] || { echo NAS-BIN-MISSING; rm -rf \$X; exit 8; }; echo \"SAMPLECI-NAS-BIN-SHA256 \$(sha256sum \$X/usr/bin/sampleci-nas | cut -d' ' -f1)\"; rm -rf \$X; sha256sum *.deb > SHA256SUMS; cat SHA256SUMS; echo \"SUMS-SHA256 \$(sha256sum SHA256SUMS | cut -d' ' -f1)\"; echo SOURCE-SHA $H; echo OUT-DIR $O; echo DEBS-DONE); $T1"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
