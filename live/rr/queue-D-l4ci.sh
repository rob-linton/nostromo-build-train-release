#!/bin/bash
# L6 28 Nov for L4/XO: crates CI never compiled/tested. Usage queue-D-l4ci.sh <09|12> <sha>.
# 09 = #84809 sampleci-inference with inference-engine,test-license-injection; 12 = #84812 sample_project-inference default features.
(
set -u; cd /var/tmp/example-lane/rr
K=${1:?09|12}; H=${2:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slotd-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"; L6_NEED=25; L6_CAP=200
TE="l6d=\$(mktemp -d /tmp/l6ci.XXXXXX) && export TMPDIR=\$l6d && $TL"
st(){ local t=$1; shift; echo "T:$t|bash -o pipefail -c 'mkdir -p \$HOME/review_lane/raw/l4ci; R=\$HOME/review_lane/raw/l4ci/$K-${H:0:8}-$t.out; ( $* ) > \$R 2>&1; r=\$?; echo $t-RC=\$r; grep -E \"Running |^test result|^test .*FAILED|panicked at|^(error|warning)|could not compile|SELF-SKIP|OPT-IN\" \$R | cut -c1-240 | head -n 140; exit \$r'"; }
if [ "$K" = 09 ]; then L6CR="-p sampleci-inference --features inference-engine,test-license-injection"; else L6CR="-p sample_project-inference"; fi
A=("$(st check "cargo check --locked --message-format short $L6CR --all-targets")" \
   "$(st test "$TE cargo test --locked --no-fail-fast $L6CR -- --test-threads=1")")
q l4ci$K-${H:0:8}-d $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
)
