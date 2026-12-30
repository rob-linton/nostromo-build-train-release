#!/bin/bash
# pkg18v.sh <N> <sha40> <artifact dir name> <version YYYY.MM.DD.HHMMSS> "<purpose>" : pkg18 with a release-form version (XO 30 Dec 06:52: every later lab package has this form)
set -eu; cd /tmp/lane_six; N=$1 S=$2 D=$3 V=$4 P=$5; [ ${#S} = 40 ] || exit 2; s=${S:0:8}; [[ "$D" == *"$s"* ]] || { echo "dir must hold $s"; exit 2; }; [[ "$V" =~ ^20[0-9]{2}\.[0-9]{2}\.[0-9]{2}\.[0-9]{6}$ ]] || exit 2
git -C /home/reviewer/src/sample_project6 cat-file -e $S^{commit}
sed -e "s/44fe5ea0ca8759e6ed85310683725089dcb99d5e/$S/g" -e "s/disk-lab-36e705f2/$D/g" -e "s/36e705f2/$s/g" -e "s/export CARGO_PROFILE_RELEASE_LTO=false;/export CARGO_PROFILE_RELEASE_LTO=false SAMPLECI_VERSION_OVERRIDE=$V;/" s-l6pkd-36e705f2.txt > s-l6pkd-$s.txt; ! grep -q 36e705f2 s-l6pkd-$s.txt; [ "$(grep -o "SAMPLECI_VERSION_OVERRIDE=$V;" s-l6pkd-$s.txt | wc -l)" = 1 ]
if [ -n "${SAMPLECI_LIC_REMOTE:-}" ]; then sed -i "s#SAMPLECI_VERSION_OVERRIDE=$V;#SAMPLECI_VERSION_OVERRIDE=$V SAMPLECI_EVAL_LICENCE_FILE=$SAMPLECI_LIC_REMOTE; [ -s $SAMPLECI_LIC_REMOTE ] || { echo NO-LICENCE-FILE; exit 6; }; trap 'shred -u $SAMPLECI_LIC_REMOTE; rmdir $(dirname $SAMPLECI_LIC_REMOTE)' EXIT;#" s-l6pkd-$s.txt; [ "$(grep -o "SAMPLECI_EVAL_LICENCE_FILE=$SAMPLECI_LIC_REMOTE;" s-l6pkd-$s.txt | wc -l)" = 1 ]; fi
if [ "${FIPSNEW:-1}" = 1 ]; then # the FIPS module is built anew in this run, so its compiler flags are read from this run's own records (XO and the optimiser, 30 Dec)
python3 - s-l6pkd-$s.txt <<'PY'
import sys
p=sys.argv[1];s=open(p).read()
a='echo "PKG-START $(date -u +%FT%TZ)";'; b='test -f chat/build/web.sampleci-stamp ||'
assert s.count(a)==1 and s.count(b)==1
s=s.replace(a,'case "${CARGO_TARGET_DIR:-}" in /home/builduser/review_lane-*/remote-target-l6) ;; *) echo "NO-SLOT-TARGET ${CARGO_TARGET_DIR:-unset}"; exit 5;; esac; fx_n(){ find "$CARGO_TARGET_DIR" tools/lakekeeper-src "${LAKEKEEPER_WORK_DIR:-/nonexistent}" \\( -path "*/build/aws-lc-fips-sys-*" -o -path "*/.fingerprint/aws-lc-fips-sys-*" \\) -prune "$@" 2>/dev/null; }; echo "FIPS-NEW folders before: $(fx_n -print | wc -l)"; fx_n -exec rm -rf -- {} +; echo "FIPS-NEW folders left: $(fx_n -print | wc -l)"; [ "$(fx_n -print | wc -l)" = 0 ] || exit 5; '+a)
s=s.replace(b,'F=$(grep -aoE "FIPS-MODULE-CFLAGS VERDICT=[A-Z]+ records=[0-9]+ checked=[0-9]+ bad=[0-9]+" $R | tail -n 1); echo "FIPS-NEW $F"; [[ "$F" =~ ^FIPS-MODULE-CFLAGS\\ VERDICT=PASS\\ records=([1-9][0-9]*)\\ checked=([0-9]+)\\ bad=0$ ]] && [ "${BASH_REMATCH[1]}" = "${BASH_REMATCH[2]}" ] && fx=0 || { echo FIPS-NEW-NOT-EQUAL; fx=8; }; '+b)
assert s.count('tee SHA256SUMS; exit 0 )')==1; s=s.replace('tee SHA256SUMS; exit 0 )','tee SHA256SUMS; exit $fx )')
open(p,'w').write(s)
PY
fi
bash locks-step.sh s-l6pkd-$s.txt; bash share-step.sh s-l6pkd-$s.txt
[ "${DRY:-}" = 1 ] && { echo DRY-OK; exit 0; }
set +eu; . ./mkf.sh; mkf $N "$P" $S l6pkd > mk.$N 2>&1; grep -hE '^slot|NO-F' mk.$N
