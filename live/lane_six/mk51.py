H='af4f1d09d9387fdb5565731ee7a6f4291acc8603'; s8=H[:8]; st='l6lg'; L=[]
def step(label,pre,cmd,i):
    L.append(f"""{label}|( {pre}D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/{st}-{i}-{s8}.out; {cmd} > $R 2>&1; r=$?; echo RAW=$R; grep -aE '^error' -A14 $R | head -n 60; grep -aE '^ *Running |^test result|FAILED|panicked' $R | tail -n 60; exit $r )""")
def clip(label,pre,cmd,i):
    L.append(f"""{label}|( set -o pipefail; {pre}{cmd} 2>&1 | grep -av 'generated [0-9]* warning' | grep -aE -A8 '^error|^ *--> ' | head -n 200; r=${{PIPESTATUS[0]}}; echo CLIPPY-RC=$r; exit $r )""")
ort='export ORT_LIB_LOCATION=$(bash ../scripts/fetch-pinned-onnxruntime.sh $(rustc -vV | sed -n "s/^host: //p") | tail -1) && echo ORT_LIB_LOCATION=$ORT_LIB_LOCATION || exit 7; '
clip('T:clippy-sample_project-iceberg','','cargo clippy --locked -p sample_project-iceberg --all-targets --keep-going -- -D warnings',0)
clip('T:clippy-sampleci-nas','','cargo clippy --locked -p sampleci-nas --all-targets --keep-going -- -D warnings',1)
step('T:sampleci-nas-bin-tests','','cargo test --locked --no-fail-fast -p sampleci-nas --bin sampleci-nas -- --test-threads=1',2)
step('T:sampleci-embed-tests','','cargo test --locked --no-fail-fast --manifest-path ../tools/sampleci-embed/Cargo.toml -p sampleci-embed -- --test-threads=4',3)
step('T:sampleci-ner-sidecar-tests',ort,'cargo test --locked --no-fail-fast --manifest-path ../tools/sampleci-ner-sidecar/Cargo.toml -p sampleci-ner-sidecar --features provenance -- --test-threads=1',4)
clip('T:clippy-sampleci-ner-sidecar',ort,'cargo clippy --locked --manifest-path ../tools/sampleci-ner-sidecar/Cargo.toml --features provenance,gliner-onnx --all-targets --keep-going -- -D warnings',5)
clip('T:clippy-sampleci-embed','','cargo clippy --locked --manifest-path ../tools/sampleci-embed/Cargo.toml -p sampleci-embed --all-targets --keep-going -- -D warnings',6)
step('T:sampleci-ctl-backup-units','','cargo test --locked --no-fail-fast --manifest-path ../tools/sampleci-ctl/Cargo.toml backup_unit -- --test-threads=1',7)
step('T:deploy-test-systemd-units','cd ..; ','bash deploy/test-systemd-units.sh',8)
step('T:test-release-scripts','cd ..; ','bash scripts/release/test-release-scripts.sh',9)
open(f'/tmp/lane_six/s-{st}-{s8}.txt','w').write('\n'.join(L)+'\n'); print(len(L))
