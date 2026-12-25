# L6 25 Dec: one-process form of one api file, N rounds. mk1p.py <sha40> <stem> <file stem> <label> <rounds> <strict 0|1> [ENV=1]
import sys
H,st,f,lab,n,strict,*env=sys.argv[1:]; s8=H[:8]
F='azure,block_compression_zstd,datalake-engine,dev-mock-storage,e2e-test-aids,iceberg,monoio-storage,provenance-topology,s3,s3-api,test-harness,test-hooks,test-license-injection'
e=('export '+' '.join(env)+'; ') if env else ''
c=f"( D=$HOME/review_lane/raw/named; mkdir -p $D; {e}bad=0; ran=0; for i in $(seq 1 {n}); do R=$D/{s8}-{st}-{lab}-$i.out; ../scripts/test-lane.sh ../scripts/api-fold-ci-run.sh --locked --features {F} --stems {f} --libtest '--nocapture --test-threads=1' > $R 2>&1; r=$?; echo ROUND $i rc=$r RAW=$R; grep -aE 'PROBE|left:|right:|test result|FAILED|^error|FOLD-ZERO' $R | cut -c1-900 | head -n 60; grep -aqE 'test result: .* [1-9][0-9]* passed' $R && ran=$((ran+1)); [ $r = 0 ] || bad=$((bad+1)); done; echo ROUNDS-RAN=$ran of {n} ROUNDS-RED=$bad; [ $ran = {n} ] || exit 9; "+("[ $bad = 0 ] )" if strict=='1' else "exit 0 )")
open(f'/tmp/lane_six/s-{st}-{s8}.txt','a').write(f'T:{lab}|{c}\n'); print(lab)
