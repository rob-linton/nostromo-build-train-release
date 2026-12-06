#!/bin/bash
# L6 28 Nov for L5/XO: #84809 gates-only rerun (parity first, then the gate set); usage queue-D-r30ctxgates.sh <label> <sha>.
# Slot D, ec2-buildnode_a, Flutter 3.44.2. Rust: fmt, clippy (inference-engine, all targets), --lib with the feature (selector.rs is
# cfg(feature)), the 3 named test targets. Dart: chat full + frontend full. gates=1: every kernel row + every triggered row of the
# head's scripts/local-gates.tsv whose glob hits `git diff af01d8cc HEAD`. Graded NEW-only vs the base run (label redbase).
(
set -u; cd /var/tmp/example-lane/rr
M=${1:?label}; H=${2:?sha}; G=1; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slotd-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"; L6_NEED=25; L6_CAP=200
FL='export PATH=$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
TE="l6d=\$(mktemp -d /tmp/l6ctx.XXXXXX) && export TMPDIR=\$l6d && $TL"
st(){ local t=$1; shift; echo "T:$t|bash -o pipefail -c '$FL; mkdir -p \$HOME/review_lane/raw/r30ctx; R=\$HOME/review_lane/raw/r30ctx/$M-$t.out; git rev-parse HEAD^{tree}; ( $* ) > \$R 2>&1; r=\$?; echo $t-RC=\$r; grep -E \"^test result|^test .*FAILED|r30_ctx|panicked|^error|^warning|\\[E\\]|Some tests failed|All tests passed|No issues|issues found|^STEP|^Diff in|NO-DATA|VERDICT\" \$R | head -n 80; tail -n 2 \$R; exit \$r'"; }
A=("$(st pubget "cd ../chat && flutter pub get --enforce-lockfile && cd ../frontend && flutter pub get --enforce-lockfile")" \
   "$(st parity "cd .. && python3 scripts/check-local-gate-parity.py")")
GB=$(base64 -w0 < /var/tmp/example-lane/rr/r30ctx-gates.py)
[ "$G" = 1 ] && A+=("$(st gates "cd .. && g=\$(mktemp /tmp/l6g.XXXXXX.py) && echo $GB | base64 -d > \$g && python3 \$g")")
q r30ctxg-$M-${H:0:8}-d $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
)
