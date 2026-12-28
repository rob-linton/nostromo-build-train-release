import sys
stem,s8,nn=sys.argv[1:4]
feat='s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness'
m='pr_2026_12_17_g172_3c_first_day_flows_tests'
l=f"""T:first-day-flows-whole-file-one-process-one-database|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/{s8}-{stem}.out; @TL@ cargo test --locked -p sample_project-api --features {feat} --test {nn} {m}:: -- --test-threads=1 --nocapture > $R 2>&1; r=$?; echo "RAW=$R rc=$r"; grep -aE '^test .*(ok|FAILED)$|^test result:|panicked at|^error' $R | head -n 40 | cut -c1-240; n=$(grep -aoE '^test result: ok\\. [0-9]+ passed' $R | awk '{{print $4}}' | tail -n 1); echo "PASSED=${{n:-0}}"; [ $r = 0 ] && [ "${{n:-0}}" -lt 1 ] && {{ echo BAR-MISS; exit 9; }}; exit $r )"""
open(f'/tmp/lane_six/s-{stem}-{s8}.txt','w').write(l+"\n")
