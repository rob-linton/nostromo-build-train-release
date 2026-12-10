#!/bin/bash
# queue-X-feit.sh <head40> <tagprefix>: the frontend/integration_test files, ONE `flutter test <file> -d flutter-tester` per
# file (Flutter 3.44.2): headless, no display and no Linux desktop build, the repo's documented per-file grading practice
# (FlutterFrontend Testing.md: "each integration_test/*_test.dart on its own with -d flutter-tester"; XO ruling (b), 10 Dec,
# over queue-X-chatit.sh's -d linux under xvfb-run, to keep 93 files inside one 6 h slot). Captain's order 2 (15:37 AEDT
# 10 Dec): from the next release the cut's full run also runs these files, beside crall and crfe-full, and only there (not on
# every change): refused here unless L6_CUT_FULL=1, as queue-X-fe.sh full is.
#
# Every file prints one line:  FEIT-FILE <PASS|FAIL|TIMEOUT|NOT-RUN> rc=<n> secs=<n> <file> <+pass ~skip -fail>
#   NOT-RUN = exit 0 with no passing test (every test skipped, or none ran): never counted as a pass. Also NOT-RUN, with
#   reason=needs-desktop-device: <the exception>, a file that fails ONLY on MissingPluginException (a platform plugin or
#   window API flutter-tester does not have; observer condition 10 Dec) with no assertion failure in it: named, never a pass.
#   A failing file prints up to 6 error lines under it. Raw output: ~/review_lane/raw/feit/<tag>/<path with / as __>.out
# Then:  FEIT-SUMMARY files= pass= fail= notrun= RAW=   and STEPSECS=. The step fails on any FAIL or TIMEOUT, and when fewer
# than L6_FEIT_FLOOR files ran (93 on main f0f7cf0f; a lower count means files went missing: FEIT-FLOOR-FAIL, rc 4).
#
# No live backend on a build host: every file gets --dart-define=SAMPLECI_IT_BASE_URL=http://127.0.0.1:9 (a closed port), so the
# two files whose default is a dev backend (block_compression_toggle :3001, which toggles a setting as admin, and
# classification_review_bulk_resolve :3004) fail fast and name themselves instead of reaching whatever listens on that port
# on a shared host.
#
# args: <head40> <tagprefix>. Tag <tagprefix>-<sha8>-<slot>. L6_RR overrides the rr directory (the test fixture uses it).
RR=${L6_RR:-/var/tmp/example-lane/rr}
[ "${L6_CUT_FULL:-0}" = 1 ] || { echo "NOFULL refused: frontend integration_test ${2:-?} ${1:0:8} (Captain 22:00 and order 2 15:37 AEDT 10 Dec: cut only)"; exit 0; }
. $RR/slotdefault.sh  # unset L6_SLOT -> slotpick.sh
(
set -u; cd $RR
H=${1:?sha}; TP=${2:?tagprefix}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
FLOOR=${L6_FEIT_FLOOR:-93}
( . ./slot${L6_SLOT}-q.sh; P="$P|FEIT-|STEPSECS"
eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 140/')"; L6_NEED=10; L6_CAP=200
T=${TP}-${H:0:8}-${L6_SLOT}
FL='export PATH=$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
q $T $H \
  "T:frontend-integration-tester|bash -c '$FL; t0=\$(date +%s); cd ../frontend && flutter pub get --enforce-lockfile > /dev/null || exit 9; RD=\$HOME/review_lane/raw/feit/$T; mkdir -p \$RD; n=0; p=0; f=0; s=0; for t in \$(find integration_test -name \"*_test.dart\" | sort); do n=\$((n+1)); o=\$RD/\$(echo \$t | sed \"s|/|__|g\").out; t1=\$(date +%s); timeout 900 flutter test \$t -d flutter-tester --reporter expanded --dart-define=SAMPLECI_IT_BASE_URL=http://127.0.0.1:9 > \$o 2>&1; r=\$?; k=\$(grep -E \"^[0-9:]+ [+]\" \$o | tail -n 1 | grep -oE \"[+][0-9]+( ~[0-9]+)?( -[0-9]+)?\" | head -n 1); np=\$(echo \"\$k\" | grep -oE \"^[+][0-9]+\" | tr -d +); v=PASS; why=; if [ \$r != 0 ] && [ \$r != 124 ] && grep -q MissingPluginException \$o && ! grep -qE \"^ *Expected:\" \$o; then v=NOT-RUN; s=\$((s+1)); why=\"reason=needs-desktop-device: \$(grep -m 1 -oE \"MissingPluginException[^)]*[)]?\" \$o | cut -c1-160)\"; elif [ \$r != 0 ]; then v=FAIL; [ \$r = 124 ] && v=TIMEOUT; f=\$((f+1)); elif [ \"\${np:-0}\" = 0 ]; then v=NOT-RUN; s=\$((s+1)); else p=\$((p+1)); fi; echo \"FEIT-FILE \$v rc=\$r secs=\$(( \$(date +%s)-t1 )) \$t \$k\${why:+ \$why}\"; if [ \$v = FAIL ] || [ \$v = TIMEOUT ]; then grep -E \"Error|EXCEPTION|Expected|Actual|Failed|\\[E\\]\" \$o | grep -v \"^ *package:\" | head -n 6 | sed \"s/^/    /\"; fi; done; echo \"FEIT-SUMMARY files=\$n pass=\$p fail=\$f notrun=\$s RAW=\$RD\"; echo STEPSECS=\$(( \$(date +%s)-t0 )); [ \$n -ge $FLOOR ] || { echo FEIT-FLOOR-FAIL files=\$n below $FLOOR; exit 4; }; [ \$f = 0 ]'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error'
)
