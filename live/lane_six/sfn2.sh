. /tmp/lane_six/stepfns.sh
AF="s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness"
bar(){ a=$(git show $1:$2 | grep -cE '^\s*#\[(tokio::)?test'); i=$(git show $1:$2 | grep -cE '^\s*#\[ignore'); echo $((a-i)); }
mt(){ H=$1; out=$2; shift 2; for t in "$@"; do b=$(bar $H backend/crates/sampleci-mcp/tests/$t.rs); pstep sampleci-mcp-$t ${H:0:8}-sampleci-mcp-$t "cargo test --locked --no-fail-fast -p sampleci-mcp --features mcp-server --test $t -- --test-threads=1" $b >> $out; done; }
at(){ H=$1; out=$2; shift 2; for t in "$@"; do b=$(bar $H backend/crates/sample_project-api/tests/$t.rs); pstep api-$t ${H:0:8}-api-$t "cargo test --locked --no-fail-fast -p sample_project-api --features $AF --test $t -- --test-threads=1" $b >> $out; done; }
