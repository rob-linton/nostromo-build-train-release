#!/bin/bash
# L6 28 Nov for L3/XO (#84789 http1_only, XO GO 08:2x AEDT). Usage queue-E-l3-h2.sh <green|red> <sha>.
# green: sampleci-ctl fmt --check, check --all-targets, clippy -D warnings, full tests (test-lane). red: the one ALPN test only (expect 1 FAILED).
(
set -u; cd /var/tmp/example-lane/rr
M=${1:?green|red}; H=${2:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slote-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"; L6_NEED=40; L6_CAP=200
TE="l6d=\$(mktemp -d /tmp/l6h2.XXXXXX) && export TMPDIR=\$l6d PGHOSTADDR=\${SAMPLECI_TEST_PG_HOST:-127.0.0.2} && $TL"
MC='--manifest-path ../tools/sampleci-ctl/Cargo.toml'
st(){ local t=$1; shift; echo "T:$t|bash -o pipefail -c 'mkdir -p \$HOME/review_lane/raw/l3h2; R=\$HOME/review_lane/raw/l3h2/$M-${H:0:8}-$t.out; ( $* ) > \$R 2>&1; r=\$?; echo $t-RC=\$r; grep -E \"^test result|^test .* FAILED\$|panicked at|^error|could not compile|SELF-SKIP|OPT-IN|^Diff in|left:|right:|the_download_client_never_offers_h2|control client sent\" \$R | cut -c1-260 | head -n 120; exit \$r'"; }
if [ "$M" = green ]; then
A=("$(st fmt "cargo fmt $MC -- --check")" \
   "$(st check "cargo check --locked --message-format short $MC --all-targets")" \
   "$(st clippy "cargo clippy --locked --message-format short $MC --all-targets -- -D warnings")" \
   "$(st tests "$TE cargo test --locked --no-fail-fast $MC")")
else
A=("$(st alpn "$TE cargo test --locked --no-fail-fast $MC portal::tests::the_download_client_never_offers_h2")")
fi
q l3h2-$M${L6_TAGSFX:-}-${H:0:8}-e $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
)
