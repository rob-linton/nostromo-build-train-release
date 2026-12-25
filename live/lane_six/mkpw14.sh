#!/bin/bash
# mkpw14.sh <sha40> <stem>: the pair watch's 14 files in one run, once as the pair watch does it (each file on a fresh copy of the database), once as CI does it (one database for all files, one after the other)
set -u; H=$1 S=$2; o=/tmp/lane_six/s-$S-${H:0:8}.txt; : > $o
ST=$(grep -v '^#' /tmp/lane_six/pw14.stems | paste -sd' ')
F=azure,block_compression_zstd,datalake-engine,dev-mock-storage,e2e-test-aids,iceberg,monoio-storage,provenance-topology,s3,s3-api,test-harness,test-hooks,test-license-injection
i=0; for m in "pw14-fresh-db-per-file:FOLD_FRESH_DB=1" "pw14-one-db-all-files:FOLD_FRESH_DB="; do
 echo "T:${m%%:*}|bash -o pipefail -c 'mkdir -p \$HOME/review_lane/raw/named; R=\$HOME/review_lane/raw/named/${H:0:8}-$S-$i.out; env ${m#*:} ../scripts/test-lane.sh ../scripts/api-fold-ci-run.sh --locked --features $F --stems \"$ST\" > \$R 2>&1; r=\$?; grep -aE \"^test .*FAILED|panicked at|^test result|^=== fold\" \$R | cut -c1-260 | tail -n 60; exit \$r'" >> $o; i=$((i+1)); done; wc -l $o
