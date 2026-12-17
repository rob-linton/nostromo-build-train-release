#!/bin/bash
# nas24.sh <sha40>: sampleci-nas release program only (L4 zeros acceptance) from one sha, on buildnode_a (Ubuntu 24.04), for L8's lab servers.
# Same feature sets as the package build (the api: defaults; the S3 side: the package's own list). Nothing is installed or published.
H=$1; h=${H:0:8}; W=/var/tmp/l6-nas24-$h; OUT=/tmp/lane_six/nas24-$h
[ -d $W ] || git -C /home/reviewer/src/sample_project6 worktree add -q --detach $W $H || exit 2
cd $W/backend || exit 2; [ "$(git rev-parse HEAD)" = "$H" ] || exit 2
for i in $(seq 1 60); do
  /var/tmp/lane-nine/offload/vmrun.sh --lane L6 --vm buildnode_a --minutes 90 -- bash -c 'set -e; export CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 SAMPLECI_BUILD_VERSION=lab-'$h'
date -u +START-%T
cargo build --locked -j 12 --release -p sampleci-nas --bin sampleci-nas
T=$(cargo metadata --format-version 1 --no-deps | python3 -c "import json,sys; print(json.load(sys.stdin)[\"target_directory\"])")
O=$HOME/l6-nas24/'$h'; mkdir -p $O
for p in sampleci-nas; do f=$T/release/$p; [ -x $f ] || f=$(ls $T/release/*sample_storage* | grep -v "\.d$" | head -n 1); cp $f $O/$p; echo "PROGRAM $p sha256=$(sha256sum $O/$p | cut -c1-64) size=$(stat -c %s $O/$p) needs=$(objdump -T $O/$p | grep -oE "GLIBC_[0-9.]+" | sort -Vu | tail -n 1)"; done
date -u +END-%T' > $OUT.out 2>&1; r=$?
  [ $r = 3 ] || { echo "ended rc=$r try=$i $(date -u +%T)"; exit $r; }; sleep 60
done; echo "never free"; exit 3
