#!/bin/bash
# office24.sh <sha40>: sampleci-nas, sample_project-api, sample_storage-api release programs from one sha, on buildnode_a (Ubuntu 24.04), for L8's lab servers.
# Same feature sets as the package build (the api: defaults; the S3 side: the package's own list). Nothing is installed or published.
H=$1; h=${H:0:8}; W=/var/tmp/l6-office-$h; OUT=/tmp/lane_six/office24-$h
[ -d $W ] || git -C /home/reviewer/src/sample_project6 worktree add -q --detach $W $H || exit 2
cd $W/backend || exit 2; [ "$(git rev-parse HEAD)" = "$H" ] || exit 2
for i in $(seq 1 60); do
  /var/tmp/lane-nine/offload/vmrun.sh --lane L6 --vm buildnode_a --minutes 90 -- bash -c 'set -e; export CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 SAMPLECI_BUILD_VERSION=lab-'$h'
date -u +START-%T
cargo build --locked -j 12 --release -p sampleci-nas --bin sampleci-nas
cargo build --locked -j 12 --release -p sample_project-api --bin sample_project-api
cargo build --locked -j 12 --release -p sample_storage-api --no-default-features --features s3,azure,monoio-storage,block_compression_zstd,parquet-select
T=$(cargo metadata --format-version 1 --no-deps | python3 -c "import json,sys; print(json.load(sys.stdin)[\"target_directory\"])")
O=$HOME/l6-office/'$h'; mkdir -p $O
for p in sampleci-nas sample_project-api sample_storage-api; do f=$T/release/$p; [ -x $f ] || f=$(ls $T/release/*sample_storage* | grep -v "\.d$" | head -n 1); cp $f $O/$p; echo "PROGRAM $p sha256=$(sha256sum $O/$p | cut -c1-64) size=$(stat -c %s $O/$p) needs=$(objdump -T $O/$p | grep -oE "GLIBC_[0-9.]+" | sort -Vu | tail -n 1)"; done
date -u +END-%T' > $OUT.out 2>&1; r=$?
  [ $r = 3 ] || { echo "ended rc=$r try=$i $(date -u +%T)"; exit $r; }; sleep 60
done; echo "never free"; exit 3
