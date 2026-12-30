#!/bin/bash
# pkgs44.sh <40 digits> <V> <first number> [LIC] : the cut's packages on the build machine, all at once: server, file server pair, gateway + OCR, engine.
# LIC=1: the server package carries the evaluation licence (3 January and the rehearsal of the 2nd). When all four rows have ended: pkgs44.sh offline <40> <V> <number>
set -eu; cd /tmp/lane_six
if [ "$1" = offline ]; then S=$2 V=$3 N=$4; bash mksrc.sh $S $V; timeout 50 bash -c '. ./mkf.sh; mkf "$@"' _ $N "the two offline parts with their sources" $S l6src > mk.$N 2>&1; grep -hE '^slot|NO-F' mk.$N; exit; fi
S=$1 V=$2 N=$3 s=${1:0:8}; [ ${#S} = 40 ]; [[ "$V" =~ ^20[0-9]{2}\.[0-9]{2}\.[0-9]{2}\.[0-9]{6}$ ]]
G44=$(git ls-remote https://git.example.invalid/ExampleOrg/sample_project refs/heads/PR/release-claim-ExampleOrg-44 | cut -f1); [ "$G44" = "$S" ] || [ "${NOTMAIN:-}" = 1 ] || { echo "STOP: the open claim on GitHub is ${G44:-not there}, not $S"; exit 3; }
if [ "${LIC:-}" = 1 ]; then   # the licence goes as a file through a pipe, never on a command line; it is wiped after the build
  L=/dev/shm/l6-lic-$s; bash /var/tmp/l6-reh/claim/scripts/release/fetch-eval.sh --dir $L | cut -c1-120
  bash rsend.sh $L/eval.lic /dev/shm/l6-lic-$s/eval.lic; bash /var/tmp/l6-reh/claim/scripts/release/fetch-eval.sh --dir $L --shred
  export SAMPLECI_LIC_REMOTE=/dev/shm/l6-lic-$s/eval.lic
fi
bash pkg18v.sh $N $S l6-pkg-$s $V "44's server package"
bash pkgnas.sh $((N+1)) $S $V
. ./addons.sh; mk $S $V; bash locks-step.sh s-l6gwo-$s.txt; bash share-step.sh s-l6gwo-$s.txt; timeout 50 bash -c '. ./mkf.sh; mkf "$@"' _ $((N+2)) "gateway and OCR add-on" $S l6gwo > mk.$((N+2)) 2>&1; grep -hE '^slot|NO-F' mk.$((N+2))
sed -e "s/4148fcae2feb1bb210d1a54d0057fa5728e526f0/$S/g; s/2026\.12\.30\.071000/$V/g; s/5947b3fe/$s/g" s-l6llm-5947b3fe.txt | grep '^T:sampleci-llm-deb' > s-l6llm-$s.txt; bash share-step.sh s-l6llm-$s.txt; timeout 50 bash -c '. ./mkf.sh; mkf "$@"' _ $((N+3)) "engine add-on" $S l6llm > mk.$((N+3)) 2>&1; grep -hE '^slot|NO-F' mk.$((N+3))
