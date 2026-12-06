#!/bin/bash
# L6 29 Nov for L8/XO: #84808 (named-file resolver, last path segment) pinned Dart legs; usage queue-E-r30name.sh <label> <sha>.
# 14793 14798 14801 14802) AND at main 0db30406, same host (ec2-buildnode_a slot D, Flutter 3.44.2, NO node). Usage: queue-E-r30dart.sh <base|union> <sha>.
# (a) flutter test test/llm/ + routing_eval_test + routing_eval_parity_test; (b) full chat suite; (c) analyze the 2 governed_round_shape
# files; (d) check-routing-eval-evidence.sh (NO-DATA allowed; nothing live). Grade: a failure counts only if new against main.
(
set -u; cd /var/tmp/example-lane/rr
M=${1:?base|union}; H=${2:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slote-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"; L6_NEED=10; L6_CAP=200
FL='export PATH=$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
st(){ local t=$1; shift; echo "T:$t|bash -o pipefail -c '$FL; mkdir -p \$HOME/review_lane/raw/r30name; R=\$HOME/review_lane/raw/r30name/$M-$t.out; cd .. && git rev-parse HEAD^{tree} && $* > \$R 2>&1; r=\$?; echo $t-RC=\$r; grep -E \"\\[E\\]|FAILED|error •|warning •|info •|No issues|issues found|NO-DATA|VERDICT|Some tests failed|All tests passed\" \$R | head -n 60; tail -n 2 \$R; exit \$r'"; }
A=("$(st pubget "cd chat && flutter pub get --enforce-lockfile")" \
   "$(st a-named4 "cd chat && flutter test --reporter expanded test/chat/named_file_resolve_test.dart test/chat/c2_save_replay_test.dart test/chat/answer_after_passage_test.dart test/mcp/mcp_error_code_emission_test.dart")" \
   "$(st c-full "cd chat && flutter test --reporter expanded")" \
   "$(st d-analyze "cd chat && flutter analyze --no-fatal-infos lib/features/agent/trust/named_file_resolve.dart lib/features/chat/providers/agent_loop_controller.dart test/chat/named_file_resolve_test.dart")")
q r30name-$M-${H:0:8}-e $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
)
