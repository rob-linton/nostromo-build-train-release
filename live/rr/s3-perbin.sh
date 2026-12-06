# usage (inside test-lane): bash s3-perbin.sh <bin>...  ; builds all, then runs each in order with a 600 s timeout
F='s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness'
A=(); for b in "$@"; do A+=(--test "$b"); done
cargo test -p sample_project-api --features "$F" --no-run "${A[@]}" 2>&1 | tail -n 3
for b in "$@"; do s=$(date +%s); timeout -k 30 600 cargo test -p sample_project-api --features "$F" --test "$b" -- --test-threads=1 > /tmp/s3pb-$b.log 2>&1; r=$?; e=$(( $(date +%s)-s )); echo "BIN $b rc=$r secs=$e $(grep -E '^test result' /tmp/s3pb-$b.log | tail -n1)"; if [ $r = 124 ] || [ $r = 137 ]; then echo "TIMEOUT $b last-started:"; grep -E '^test .* \.\.\. *$|^test [a-z0-9_:]+ \.\.\.' /tmp/s3pb-$b.log | tail -n 3; fi; [ $r != 0 ] && grep -E 'panicked at' /tmp/s3pb-$b.log | head -n 3; done
