#!/bin/bash
# pkg18v.sh <N> <sha40> <artifact dir name> <version YYYY.MM.DD.HHMMSS> "<purpose>" : pkg18 with a release-form version (XO 30 Dec 06:52: every later lab package has this form)
set -eu; cd /tmp/lane_six; N=$1 S=$2 D=$3 V=$4 P=$5; [ ${#S} = 40 ] || exit 2; s=${S:0:8}; [[ "$D" == *"$s"* ]] || { echo "dir must hold $s"; exit 2; }; [[ "$V" =~ ^20[0-9]{2}\.[0-9]{2}\.[0-9]{2}\.[0-9]{6}$ ]] || exit 2
git -C /home/reviewer/src/sample_project6 cat-file -e $S^{commit}
sed -e "s/44fe5ea0ca8759e6ed85310683725089dcb99d5e/$S/g" -e "s/disk-lab-36e705f2/$D/g" -e "s/36e705f2/$s/g" -e "s/export CARGO_PROFILE_RELEASE_LTO=false;/export CARGO_PROFILE_RELEASE_LTO=false SAMPLECI_VERSION_OVERRIDE=$V;/" s-l6pkd-36e705f2.txt > s-l6pkd-$s.txt; ! grep -q 36e705f2 s-l6pkd-$s.txt; [ "$(grep -o "SAMPLECI_VERSION_OVERRIDE=$V;" s-l6pkd-$s.txt | wc -l)" = 1 ]
[ "${DRY:-}" = 1 ] && { echo DRY-OK; exit 0; }
set +eu; . ./mkf.sh; mkf $N "$P" $S l6pkd > mk.$N 2>&1; grep -hE '^slot|NO-F' mk.$N
