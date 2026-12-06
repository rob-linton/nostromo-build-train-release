#!/bin/bash
# L6 28 Nov (XO 04:31): union-30a sweep. Usage queue-r30a.sh <d|e> <base|union> <sha>. base = main af01d8cc, union = L1 58f4d3d3.
# Scope = git diff af01d8cc 58f4d3d3 (12 backend crates, 4 tools, chat, frontend). sample_project-api: --lib + 98 name/changed-selected targets
# (/var/tmp/l6-r30/u30a), 3 batches in BASE order (same lane mates both trees) + 1 union-only batch; binaries deleted after each.
(
set -u; cd /var/tmp/example-lane/rr
S=${1:?d|e}; M=${2:?base|union}; H=${3:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
DD=/var/tmp/l6-r30/u30a
tl(){ sed 's/^/--test /' "$1" | tr '\n' ' '; }; rl(){ sed 's/$/-*/' "$1" | tr '\n' ' '; }
( . ./slot$S-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"; L6_NEED=80; L6_CAP=200
FL='export PATH=$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
TE="l6d=\$(mktemp -d /tmp/l6u30.XXXXXX) && export TMPDIR=\$l6d PGHOSTADDR=\${SAMPLECI_TEST_PG_HOST:-127.0.0.2} && $TL"
MC='--manifest-path ../tools/sampleci-ctl/Cargo.toml'; MO='--manifest-path ../tools/sampleci-console/Cargo.toml'
MI='--manifest-path ../tools/sampleci-cluster-config-installer/Cargo.toml'; MG='--manifest-path ../tools/sampleci-config-install-delegate/Cargo.toml'
INF='-p sampleci-inference --features inference-engine,test-license-injection'
st(){ local t=$1; shift; echo "T:$t|bash -o pipefail -c '$FL; mkdir -p \$HOME/review_lane/raw/u30a; R=\$HOME/review_lane/raw/u30a/$M${L6_TAGSFX:-}-$t.out; ( $* ) > \$R 2>&1; r=\$?; echo $t-RC=\$r; grep -E \"^test result|^test .* FAILED\$|panicked at|^error|could not compile|Some tests failed|All tests passed|issues found|No issues|SELF-SKIP\" \$R | cut -c1-220 | head -n 120; exit \$r'"; }
api(){ local t=$1 f=$2; st $t "$TE cargo test --locked --no-fail-fast $A4 $(tl $f); x=\$?; cd \${CARGO_TARGET_DIR:-target}/debug/deps && rm -f $(rl $f); exit \$x"; }
A=("$(st check "cargo check --locked --message-format short --workspace --tests")" \
   "$(st clipws "cargo clippy --locked --message-format short --workspace --all-targets -- -D warnings")" \
   "$(st clipapi "cargo clippy --locked --message-format short $A4 --all-targets -- -D warnings")" \
   "$(st clipinf "cargo clippy --locked --message-format short $INF --all-targets -- -D warnings")" \
   "$(st cliptools "cargo clippy --locked --message-format short $MC --all-targets -- -D warnings && cargo clippy --locked --message-format short $MO --all-targets -- -D warnings && cargo clippy --locked --message-format short $MI --all-targets -- -D warnings && cargo clippy --locked --message-format short $MG --all-targets -- -D warnings")" \
   "$(st small "$TE cargo test --locked --no-fail-fast -p sample_project-policy -p sample_project-audit -p sample_project-db -p sample_project-redis -p sampleci-nas-enroll -p ExampleOrg-support-gateway-broker")" \
   "$(st nas "$TE cargo test --locked --no-fail-fast -p sampleci-nas --lib")" \
   "$(st inf "$TE cargo test --locked --no-fail-fast $INF -- --test-threads=1")" \
   "$(st sinf "$TE cargo test --locked --no-fail-fast -p sample_project-inference")" \
   "$(st mcp "$TE cargo test --locked --no-fail-fast -p sampleci-mcp")" \
   "$(st s3 "$TE cargo test --locked --no-fail-fast -p sample_storage-api --lib $(tl $DD/s3-$M.txt)")" \
   "$(st apilib "$TE cargo test --locked --no-fail-fast $A4 --lib")" \
   "$(api api0 $DD/b00.txt)" "$(api api1 $DD/b01.txt)" "$(api api2 $DD/b02.txt)")
[ "$M" = union ] && A+=("$(api apix $DD/api-unionextra.txt)")
A+=("$(st samplecictl "$TE cargo test --locked --no-fail-fast $MC")" \
   "$(st console "$TE cargo test --locked --no-fail-fast $MO")" \
   "$(st inst "$TE cargo test --locked --no-fail-fast $MI --bins")" \
   "$(st deleg "$TE cargo test --locked --no-fail-fast $MG --bins")" \
   "$(st chat "cd ../chat && flutter pub get --enforce-lockfile && flutter analyze --no-fatal-infos lib test; a=\$?; flutter test --reporter expanded; t=\$?; echo ANALYZE-RC=\$a TEST-RC=\$t; exit \$((a|t))")" \
   "$(st frontend "cd ../frontend && flutter pub get --enforce-lockfile && flutter analyze --no-fatal-infos lib test; a=\$?; flutter test --reporter expanded; t=\$?; echo ANALYZE-RC=\$a TEST-RC=\$t; exit \$((a|t))")")
if [ -n "${L6_STEPS:-}" ]; then B=(); for x in "${A[@]}"; do n=${x#T:}; n=${n%%|*}; case " $L6_STEPS " in *" $n "*) B+=("$x");; esac; done; A=("${B[@]}"); fi
q u30a-$M${L6_TAGSFX:-}-${H:0:8}-$S $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
)
