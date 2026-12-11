#!/bin/bash
# CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4 (L6 12 Dec, XO B second finding: moved ABOVE the slot pick, so an over-budget row never takes a pick or a PACE start). PR = L6_PLACE_PR, else L6_HEADCHECK word 1, else from the tag/hint.
. /var/tmp/example-lane/rr/overbudget.sh; _obp=${L6_HEADCHECK:-}; _obp=${L6_PLACE_PR:-${_obp%% *}}; if l6_overbudget "$_obp" "${L6_CHATTAG:-} ${SLOTPICK_TAGHINT:-}"; then exit 3; fi
# CAPTAIN ORDER 12 Dec 02:29 AEDT rule 2 (L6 12 Dec, XO): a lane HAND row on a DRAFT runs only what the change touches (rr/rule2.sh, L9). Above the slot pick, after rule 4. l6_rule2 returns 3 to refuse (|| exit 3); a missing helper refuses too (fail closed). Tokens: rr/rule2-tok.sh.
. /var/tmp/example-lane/rr/rule2-tok.sh; . /var/tmp/example-lane/rr/rule2.sh; l6_rule2 "$_obp" "${L6_CHATTAG:-${SLOTPICK_TAGHINT:-}} ${SLOTPICK_TAGHINT:-}" "all" || exit 3   # XO follow-up (c) 12 Dec: chatfull is the WHOLE chat suite, so a draft hand row is refused outright ("all" is the helper's wide token); the owner runs the touched chat tests via l1-rows
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# L6 1 Dec generic: chat sqlc-helper, analyze, lint, FULL chat suite. Tag prefix from L6_CHATTAG (required).
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot${L6_SLOT}-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"; L6_NEED=10; L6_CAP=200
FL='export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; node --version; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
q ${L6_CHATTAG:?L6_CHATTAG}${L6_TAGSFX:-}-${H:0:8}-${L6_SLOT} $H \
  "T:sqlc-helper|mkdir -p \$HOME/review_lane && echo OMITTED_EMBEDDED_PAYLOAD | base64 -d > \$HOME/review_lane/sqlc-capture.sh && echo SQLC-HELPER-OK \$(sha256sum \$HOME/review_lane/sqlc-capture.sh | cut -c1-12)" \
  "T:analyze|bash -o pipefail -c '$FL; cd ../chat && git rev-parse HEAD && flutter pub get --enforce-lockfile > /dev/null && flutter analyze lib test integration_test 2>&1 | tail -n 15'" \
  "T:lint|bash -c '$FL; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; LG=\$(mktemp /tmp/l6lint.XXXXXX); flutter test --reporter expanded test/design_docs_lint_test.dart test/lint/ > \$LG 2>&1; r=\$?; echo flutter-test-rc=\$r lines=\$(wc -l < \$LG); grep -E \"G0[0-9]+|Some tests|All tests|FAILED|^[0-9:]+ \\+[0-9]+.*-[0-9]+\" \$LG | tail -n 20; [ \$r = 0 ] || tail -n 40 \$LG; rm -f \$LG; exit \$r'" \
  "T:chat-suite|bash -o pipefail -c '$FL; mkdir -p \$HOME/review_lane/raw/uc1-${H:0:8}-${L6_SLOT}; R=\$HOME/review_lane/raw/uc1-${H:0:8}-${L6_SLOT}/suite.out; cd .. && CHAT_TESTS_FLUTTER=\$HOME/flutter/bin/flutter python3 scripts/check-chat-tests.py > \$R 2>&1; r=\$?; [ \$r != 0 ] && bash \$HOME/review_lane/sqlc-capture.sh uc1-${H:0:8}-${L6_SLOT} \$PWD \$R; echo suite-RC=\$r; grep -E \"VERDICT|check-chat-tests:\" \$R | tail -n 8; grep -E \"FAILED\" \$R | head -n 40; exit \$r'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error'
)
