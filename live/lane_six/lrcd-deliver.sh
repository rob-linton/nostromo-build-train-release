#!/bin/bash
# L6 17 Dec: deliver lrcd-24403458-l's sampleci .deb (main 24403458, has #87136) to L8 for row d, LAB ONLY (observer condition via XO).
set -euo pipefail
S=0b6b400a25c70bfbd9ec5ce18d2e89f880351488; RO="~/review_lane/keep/rowd-main-${S:0:8}-2604/sampleci-evl"; BH=/var/tmp/example-lane/rr/bh-train.sh
line=$(bash $BH worker_b run "cd $RO && cat SHA256SUMS" 2>/dev/null | grep -E '^[0-9a-f]{64}  sampleci_[0-9.]+_amd64\.deb$' | head -1)
[ -n "$line" ] || { echo "NO-REMOTE-SUMS"; exit 2; }; want=${line:0:64}; N=${line:66}
T=$(mktemp -p /var/tmp l6-lrcd-XXXXXX.deb); bash $BH worker_b run "cat $RO/$N" > $T 2>/dev/null
got=$(sha256sum < $T | cut -c1-64); [ "$got" = "$want" ] || { echo "SHA-MISMATCH got=$got want=$want"; rm -f $T; exit 3; }
U=$(dpkg-deb -f $T X-ExampleOrg-Ubuntu); L6=$(dpkg-deb -f $T Depends | tr ',' '\n' | grep -E '^ *libc6' | tr -d ' ' | tr '\n' ' ')
x=$(mktemp -d); dpkg-deb -e $T $x/c; G=$(grep -c '^# BEGIN deb-line-guard$' $x/c/preinst || true); rm -rf $x
[ -n "$U" ] && [ -n "$L6" ] && [ "$G" -ge 1 ] || { echo "SEAL-MISSING U=$U libc6=$L6 guard=$G"; rm -f $T; exit 4; }
ej=$(dpkg-deb --fsys-tarfile $T | tar -xO ./usr/share/sampleci/licence/eval.jwt 2>/dev/null | tr -d '\n' | sha256sum | cut -c1-16)
[ "$ej" = 2dce0d419ed71da6 ] || { echo "EVAL-JWT-NOT-LIC_EC63 prefix=$ej"; rm -f $T; exit 5; }
D=/var/tmp/l8-share/rowd-${S:0:8}; mkdir -p $D; cp $T $D/$N.tmp && chmod 0444 $D/$N.tmp && mv -f $D/$N.tmp $D/$N; rm -f $T
( cd $D && sha256sum $N > SHA256SUMS.tmp && chmod 0444 SHA256SUMS.tmp && mv -f SHA256SUMS.tmp SHA256SUMS && sha256sum -c --quiet SHA256SUMS )
cat > $D/BUILD-NOTE.txt.tmp <<NOTE
LAB ONLY. For row d's re-run on the node_d lab VMs 9935/9930 only. Never publish, sign or upload (observer condition via XO 17 Dec:
no artefact built on build-2604 leaves the lab until L11's PR is merged and its three guards are seen red on row c and green on the rebuild).
package=$N sha256=$want
source sha=$S (main; contains #87136 merge c21f647e). Built by L6 row lrcd-24403458-l on nostromo-build-2604, no LTO, version unforced.
#87136 markers read from the .deb: X-ExampleOrg-Ubuntu=$U ; Depends libc6 floor=$L6; preinst "# BEGIN deb-line-guard" blocks=$G
eval licence = lic_ec63 (sha256 prefix of the token 2dce0d419ed71da6). Built on an amd64v3 host (x86-64-v3 gcc), as row c; not for real hardware.
NOTE
chmod 0444 $D/BUILD-NOTE.txt.tmp && mv -f $D/BUILD-NOTE.txt.tmp $D/BUILD-NOTE.txt
echo "DELIVERED $D/$N sha256=$want U=$U libc6=$L6 guard=$G"
