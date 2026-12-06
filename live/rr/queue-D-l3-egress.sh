#!/bin/bash
# L6 29 Nov for L3: PR/r30-external-engine-egress (release-30 draft, XO-ordered) compile receipt on ec2-buildnode_a slot D.
# Usage: queue-D-l3-egress.sh <full head>. L3's 8 steps verbatim (from backend/, --message-format short, every error) + fmt --check; v2 (29 Nov) adds sampleci-ctl fmt + L3 steps 9-10.
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?full head}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slotd-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"; L6_NEED=60; L6_CAP=200
I='--manifest-path ../tools/sampleci-cluster-config-installer/Cargo.toml'; G='--manifest-path ../tools/sampleci-config-install-delegate/Cargo.toml'; C='--manifest-path ../tools/sampleci-ctl/Cargo.toml'
TE="l6d=\$(mktemp -d /tmp/l6egr.XXXXXX) && export TMPDIR=\$l6d PGHOSTADDR=\${SAMPLECI_TEST_PG_HOST:-127.0.0.2} && $TL"
st(){ local t=$1; shift; echo "T:$t|bash -o pipefail -c 'mkdir -p \$HOME/review_lane/raw/l3egress; R=\$HOME/review_lane/raw/l3egress/${H:0:8}-$t.out; $* > \$R 2>&1; r=\$?; echo $t-RC=\$r; grep -E \"^test result|FAILED|panicked|^error|^warning|: error|: warning|^ *--> |Diff in\" \$R | head -n 300; grep -A2 panicked \$R | head -n 40; exit \$r'"; }
A=("$(st fmt "( cargo fmt -p sample_project-api -- --check; a=\$?; cargo fmt $I -- --check; b=\$?; cargo fmt $G -- --check; c=\$?; cargo fmt $C -- --check; d=\$?; exit \$((a|b|c|d)) )")" \
   "$(st 1check "cargo check --locked -p sample_project-api --all-targets --message-format short")" \
   "$(st 2clippy "cargo clippy --locked -p sample_project-api --all-targets --message-format short -- -D warnings")" \
   "$(st 3egress "$TL cargo test --locked --no-fail-fast -p sample_project-api --lib inference_egress")" \
   "$(st 4ccr "$TL cargo test --locked --no-fail-fast -p sample_project-api --lib cluster_config_runtime")" \
   "$(st 5clipinst "cargo clippy --locked $I --all-targets --message-format short -- -D warnings")" \
   "$(st 6testinst "$TL cargo test --locked $I --bins --no-fail-fast")" \
   "$(st 7clipdel "cargo clippy --locked $G --all-targets --message-format short -- -D warnings")" \
   "$(st 8testdel "$TL cargo test --locked $G --bins --no-fail-fast")" \
   "$(st 9cliphc "cargo clippy --locked $C --all-targets --message-format short -- -D warnings")" \
   "$(st 10sandbox "$TE cargo test --locked $C --bins sandbox_fabric --no-fail-fast")")
q l3egress${L6_TAGSFX:-}-${H:0:8}-d $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
)
