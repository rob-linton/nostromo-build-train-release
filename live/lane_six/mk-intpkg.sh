#!/usr/bin/env bash
# mk-intpkg.sh <sha40> <INT|MAIN> <note>: one sampleci .deb package step (l6pkm-30c6 shape, step 1 only) at the sha; prints the step line.
set -eu; S=$1; K=$2; N=$3; s8=${S:0:8}
src=$(sed -n 1p /tmp/lane_six/s-l6pkm-30c6.txt | grep -oE "echo [A-Za-z0-9+/=]{100,}" | cut -d' ' -f2 | base64 -d)
src=${src//MAIN-212d8efe/$K-$s8}
src=$(printf '%s' "$src" | sed "s#printf 'MAIN PACKAGE SET sampleci .deb at main %s (W3 merged) for L8, L2, L1 (XO order 15 Dec)#printf '$K PACKAGE sampleci .deb at %s $N#")
b=$(printf '%s\n' "$src" | base64 -w0)
line=$(sed -n 1p /tmp/lane_six/s-l6pkm-30c6.txt | sed -E "s#echo [A-Za-z0-9+/=]{100,}#echo $b#; s#^T:pkg-main-sampleci-212d8efe-u2404#T:pkg-$(echo $K | tr A-Z a-z)-sampleci-$s8-u2404#; s#pkm-sampleci-f8582768#pk-$(echo $K | tr A-Z a-z)-$s8#")
printf '%s\n' "$line"
