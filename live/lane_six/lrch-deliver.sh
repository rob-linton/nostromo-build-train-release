#!/bin/bash
# L6 16 Dec: deliver lrch-ee23ea3b-4's eval-licence sampleci to L8's share and the L5 handoff. Old sampleci kept as .no-eval.
set -euo pipefail
RO='~/review_lane/keep/rowc-set-main-ee23ea3b-2604/sampleci-evl'; N=sampleci_2026.12.16.161123_amd64.deb
want=$(bash /var/tmp/example-lane/rr/bh-train.sh worker_b run "cd $RO && sha256sum $N" 2>/dev/null | grep -E "^[0-9a-f]{64}  $N\$" | cut -c1-64)
[ ${#want} = 64 ] || { echo "NO-REMOTE-SHA"; exit 2; }
T=$(mktemp -p /var/tmp l6-lrch-XXXXXX.deb)
bash /var/tmp/example-lane/rr/bh-train.sh worker_b run "cat $RO/$N" > $T 2>/dev/null
got=$(sha256sum < $T | cut -c1-64); [ "$got" = "$want" ] || { echo "SHA-MISMATCH got=$got want=$want"; rm -f $T; exit 3; }
[ "$(dpkg-deb -c $T | grep -c '\./usr/share/sampleci/licence/eval\.jwt$')" = 1 ] || { echo "NO-EVAL-ENTRY"; rm -f $T; exit 4; }
# observer/XO 16 Dec 18:5xZ: the packaged licence must be release 43's lic_ec63 token (sha256 prefix 2dce0d419ed71da6), never lic_702b
ej=$(dpkg-deb --fsys-tarfile $T | tar -xO ./usr/share/sampleci/licence/eval.jwt 2>/dev/null | tr -d '\n' | sha256sum | cut -c1-16)
[ "$ej" = 2dce0d419ed71da6 ] || { echo "EVAL-JWT-NOT-LIC_EC63 prefix=$ej"; rm -f $T; exit 5; }; echo "EVAL-JWT lic_ec63 prefix=$ej"
for D in /var/tmp/l8-share/rowc-ee23ea3b /var/tmp/xo-handoff/l6-rowc-ee23ea3b; do
  [ -e $D/$N.no-eval ] || mv $D/$N $D/$N.no-eval
  cp $T $D/$N.tmp && chmod 0444 $D/$N.tmp && mv -f $D/$N.tmp $D/$N
  ( cd $D && sha256sum $(ls | grep -vE '^(SHA256SUMS|BUILD-NOTE\.txt)$|\.no-eval$') > SHA256SUMS.tmp && chmod 0444 SHA256SUMS.tmp && mv -f SHA256SUMS.tmp SHA256SUMS && sha256sum -c --quiet SHA256SUMS && echo "SUMS-OK $D" )
  { chmod u+w $D/BUILD-NOTE.txt; printf '\nhaos REBUILT %s with the evaluation licence (XO order; kit signer G034): lrch-ee23ea3b-4, same sha ee23ea3b and V 2026.12.16.161123, SAMPLECI_EVAL_LICENCE_FILE = release licence (66 days left at build). sha256 %s. The first, unlicensed sampleci (740cdb94) is kept as %s.no-eval and is not in SHA256SUMS.\n' "$(date -u +%FT%TZ)" "$want" "$N" >> $D/BUILD-NOTE.txt; chmod 0444 $D/BUILD-NOTE.txt; }
done
rm -f $T; echo "DELIVERED sha256=$want"
