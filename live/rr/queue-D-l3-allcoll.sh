#!/bin/bash
# L6 28 Nov for L3/XO (P1 all-collections search, base 9758460f = union-30a+1). Usage queue-D-l3-allcoll.sh <base|head> <sha>.
# head: cargo check, fmt, clippy, sampleci-mcp full tests (mcp-server), chat pubget/analyze/touched/full. base: sampleci-mcp full tests (mcp-server) only;
# chat* label: chat legs only (Rust carries). chat base = +1 u30ap-plus1b-9758460f-e chat leg. NEW-only by name.
(
set -u; cd /var/tmp/example-lane/rr
M=${1:?base|head}; H=${2:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slotd-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"; L6_NEED=60; L6_CAP=200
FL='export PATH=$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
TE="l6d=\$(mktemp -d /tmp/l6ac.XXXXXX) && export TMPDIR=\$l6d PGHOSTADDR=\${SAMPLECI_TEST_PG_HOST:-127.0.0.2} && $TL"
st(){ local t=$1; shift; echo "T:$t|bash -o pipefail -c '$FL; mkdir -p \$HOME/review_lane/raw/l3allcoll; R=\$HOME/review_lane/raw/l3allcoll/$M-${H:0:8}-$t.out; ( $* ) > \$R 2>&1; r=\$?; echo $t-RC=\$r; grep -E \"^test result|^test .* FAILED\$|panicked at|^error|could not compile|Some tests failed|All tests passed|issues found|No issues|SELF-SKIP|^Diff in\" \$R | cut -c1-220 | head -n 120; exit \$r'"; }
MCPT="$TE cargo test --locked --no-fail-fast -p sampleci-mcp --features mcp-server"
if [ "$M" = head ]; then
A=("$(st check "cargo check --locked --message-format short -p sampleci-mcp --features mcp-server --tests")" \
   "$(st fmt "cargo fmt -p sampleci-mcp -- --check")" \
   "$(st clippy "cargo clippy --locked --message-format short -p sampleci-mcp --features mcp-server --all-targets -- -D warnings")" \
   "$(st mcptest "$MCPT")" \
   "$(st pubget "cd ../chat && flutter pub get --enforce-lockfile")" \
   "$(st analyze "cd ../chat && flutter analyze --no-fatal-infos")" \
   "$(st touched "cd ../chat && flutter test --reporter expanded test/vector/vector_search_every_collection_test.dart test/vector/collection_context_test.dart test/vector/vector_tools_test.dart test/routing_eval/routing_eval_tool_text_test.dart test/mcp/")" \
   "$(st full "cd ../chat && flutter test --reporter expanded")")
elif [ "${M#chat}" != "$M" ]; then
A=("$(st pubget "cd ../chat && flutter pub get --enforce-lockfile")" \
   "$(st analyze "cd ../chat && flutter analyze --no-fatal-infos")" \
   "$(st touched "cd ../chat && flutter test --reporter expanded test/vector/vector_search_every_collection_test.dart test/vector/collection_context_test.dart test/vector/vector_tools_test.dart test/routing_eval/routing_eval_tool_text_test.dart test/mcp/")" \
   "$(st full "cd ../chat && flutter test --reporter expanded")")
else
A=("$(st mcptest "$MCPT")")
fi
q l3allcoll-$M${L6_TAGSFX:-}-${H:0:8}-d $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
)
