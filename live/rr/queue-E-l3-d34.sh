#!/bin/bash
# L6 28 Nov for L3: D3-4 branch PR/r30-chat-which-file-says-search. Usage queue-E-l3-d34.sh <tests|dump> <label> <sha>.
# tests: flutter test llm/ vector/ + the 2 routing test files; test/chat/; flutter analyze chat/. dump: the L3SHAPE probe (probe commits never pushed).
(
set -u; cd /var/tmp/example-lane/rr
K=${1:?tests|dump}; M=${2:?label}; H=${3:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slote-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"; L6_NEED=10; L6_CAP=200
FL='export PATH=$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
st(){ local t=$1; shift; echo "T:$t|bash -o pipefail -c '$FL; mkdir -p \$HOME/review_lane/raw/l3d34; R=\$HOME/review_lane/raw/l3d34/$M-$t.out; cd .. && git rev-parse HEAD^{tree} && ( $* ) > \$R 2>&1; r=\$?; echo $t-RC=\$r; grep -E \"VERDICT|\\[E\\]|error •|warning •|info •|No issues|issues found|Some tests failed|All tests passed\" \$R | head -n 60; grep -c L3SHAPE \$R; grep L3SHAPE \$R | md5sum; tail -n 2 \$R; exit \$r'"; }
A=("$(st pubget "cd chat && flutter pub get --enforce-lockfile")")
if [ "$K" = tests ]; then
A+=("$(st a-llmvec "cd chat && flutter test --reporter expanded test/llm/ test/vector/ test/routing_eval/routing_cases_offered_test.dart test/routing_eval/routing_eval_test.dart")" \
    "$(st b-chat "cd chat && flutter test --reporter expanded test/chat/")" \
    "$(st c-analyze "cd chat && flutter analyze --no-fatal-infos")" \
    "$(st d-evidence "bash scripts/check-routing-eval-evidence.sh")")
else
A+=("$(st dump "cd chat && flutter test --reporter expanded test/routing_eval/l3_shape_dump_test.dart")")
fi
q l3d34$K-$M-${H:0:8}-e $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
)
