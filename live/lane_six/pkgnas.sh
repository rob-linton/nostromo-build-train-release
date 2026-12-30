#!/bin/bash
# pkgnas.sh <N> <sha40> <version> : sampleci-appliance-core + sampleci-nas of one commit, artifacts/nasdeb-<sha8>
set -eu; cd /tmp/lane_six; N=$1 S=$2 V=$3; [ ${#S} = 40 ]; s=${S:0:8}
sed -e "s/4fd97bf8eef3ce33acf53c0c9cd089eafbc8960a/$S/g" -e "s/2026\.12\.27\.091600/$V/g" -e "s/noon-nasdeb-71f4cec9/nasdeb-$s/g" -e "s/71f4cec9/$s/g" s-l9n2-71f4cec9.txt > s-l6nas-$s.txt; ! grep -q 71f4cec9 s-l6nas-$s.txt
bash locks-step.sh s-l6nas-$s.txt; bash share-step.sh s-l6nas-$s.txt
set +eu; . ./mkf.sh; mkf $N "file server's half (sampleci-appliance-core, sampleci-nas)" $S l6nas > mk.$N 2>&1; grep -hE '^slot|NO-F' mk.$N
