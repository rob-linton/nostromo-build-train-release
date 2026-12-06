#!/bin/bash
# L6 29 Nov for L3: PR/r30-inference-engine-last-error (frontend-only release-30 draft) Flutter 3.44.2 receipt, slot E, from frontend/.
# Usage: queue-E-l3-fe.sh <label> <sha>. Run at the head AND at main (format/analyze/i18n can differ on this host; graded new-vs-main).
(
set -u; cd /var/tmp/example-lane/rr
M=${1:?label}; H=${2:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slote-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"; L6_NEED=10; L6_CAP=200
FL='export PATH=$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
st(){ local t=$1; shift; echo "T:$t|bash -o pipefail -c '$FL; mkdir -p \$HOME/review_lane/raw/l3fe; R=\$HOME/review_lane/raw/l3fe/$M-$t.out; cd ../frontend && git rev-parse HEAD^{tree} && $* > \$R 2>&1; r=\$?; echo $t-RC=\$r; grep -E \"\\[E\\]|Changed|Formatted|error •|warning •|info •|No issues|issues found|Some tests failed|All tests passed|FAIL|PASS|missing|MISSING\" \$R | head -n 80; tail -n 3 \$R; exit \$r'"; }
A=("$(st pubget "flutter pub get --enforce-lockfile")" \
   "$(st 1format "dart format --output=none --set-exit-if-changed lib/features/admin/inference test/features/admin/inference")" \
   "$(st 2analyze "flutter analyze")" \
   "$(st 3tests "flutter test --reporter expanded test/features/admin/inference/")" \
   "$(st 4i18n "bash tool/i18n_audit.sh")")
q l3fe-$M-${H:0:8}-e $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
)
