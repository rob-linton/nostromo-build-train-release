#!/bin/bash
# test-feit.sh: fixture for queue-X-feit.sh (beside this file). No live file, no slot pick, no launch, no Flutter: the rr
# directory is a temp copy with a stub slotdefault.sh and a stub slot q that only records the step; the recorded step then
# runs against a fake checkout with a stub flutter binary on PATH, and an xvfb-run stub that records any use (there must be none). Prints PASS/FAIL per case, exits 1 on FAIL.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; fails=0
ok() { if [ "$2" = 1 ]; then echo "PASS $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
H=9d570c945c765a2b2c5a5339a0c9f88d151556b8
RR=$T/rr; mkdir -p $RR $T/bin $T/home
printf '%s\n' 'L6_SLOT=${L6_SLOT:-z}' > $RR/slotdefault.sh
cat > $RR/slotz-q.sh <<'EOF'
P="ROW"
q() { local tag=$1 head=$2; shift 2; echo "DETACHED-LAUNCH $tag $head"; for a in "$@"; do printf '%s' "$a" > "$FIXTURE_STEP"; done; }
EOF
# stub flutter: version, pub get, config, and `test <file> ...` driven by the file's name (pass, skip, fail, hang). Logs argv.
cat > $T/bin/flutter <<'EOF'
#!/bin/bash
echo "$*" >> "$FIXTURE_ARGS"
case "$1" in
  --version) echo "Flutter ${STUB_FLUTTER_VERSION:-3.44.2} • channel stable"; exit 0;;
  pub|config) exit 0;;
  test) f=$2
    case "$f" in
      *pass*) echo "00:01 +1: first"; echo "00:02 +2: All tests passed!"; exit 0;;
      *skip*) echo "00:01 +0 ~1: All tests skipped."; exit 0;;
      *fail*) echo "00:01 +1: one"; echo "Expected: true"; echo "  Actual: false"; echo "00:02 +1 -1: Some tests failed."; exit 1;;
      *hang*) echo "00:01 +0: loading"; exit 124;;
      *plugin*) echo "00:01 +0: loading"; echo "MissingPluginException(No implementation found for method getApplicationDocumentsDirectory on channel plugins.flutter.io/path_provider)"; echo "00:02 +0 -1: Some tests failed."; exit 1;;
      *mixed*) echo "MissingPluginException(No implementation found for method x on channel y)"; echo "Expected: true"; echo "  Actual: false"; echo "00:02 +0 -1: Some tests failed."; exit 1;;
    esac;;
esac
exit 3
EOF
# stub xvfb-run: records that it was called (the flutter-tester row needs no display), then runs the command.
cat > $T/bin/xvfb-run <<'EOF'
#!/bin/bash
echo "xvfb-run $*" >> "$FIXTURE_ARGS"
while [ $# -gt 0 ]; do case "$1" in -a) shift;; -s) shift 2;; *) break;; esac; done
exec "$@"
EOF
chmod +x $T/bin/flutter $T/bin/xvfb-run
launch() { ( cd /tmp && env -u L6_SLOT L6_RR=$RR FIXTURE_STEP=$T/step "$@" bash "$HERE/queue-X-feit.sh" $H crfi 2>&1 ); }
mkco() { rm -rf $T/co; mkdir -p $T/co/backend $T/co/frontend/integration_test/sub; for f in "$@"; do : > "$T/co/frontend/integration_test/$f"; done; }
step() { cut -d'|' -f2- < $T/step; }
runstep() { : > $T/args; ( cd $T/co/backend && env HOME=$T/home PATH=$T/bin:/usr/bin:/bin FIXTURE_ARGS=$T/args "$@" bash -c "$(step)" 2>&1 ); echo "rc=$?"; }

o=$(launch); r=$?
ok "no L6_CUT_FULL: one NOFULL line, rc 0, nothing launched" "$([[ "$o" == "NOFULL refused: frontend integration_test crfi 01234567"* ]] && [ $r = 0 ] && [ ! -e $T/step ] && echo 1)"
o=$( (cd /tmp && env -u L6_SLOT L6_RR=$RR L6_CUT_FULL=1 FIXTURE_STEP=$T/step bash "$HERE/queue-X-feit.sh" 0123 crfi 2>&1) )
ok "short sha: NEED-FULL-SHA, nothing launched" "$([[ "$o" == *NEED-FULL-SHA* ]] && [ ! -e $T/step ] && echo 1)"
o=$(launch L6_CUT_FULL=1 L6_FEIT_FLOOR=1)   # floor 1 for the small fixtures below; the default 93 has its own case
ok "L6_CUT_FULL=1: launches tag crfi-<sha8>-<slot> at the head" "$([[ "$o" == "DETACHED-LAUNCH crfi-01234567-z $H" ]] && [ -s $T/step ] && echo 1)"
ok "the step is named T:frontend-integration-tester" "$([[ "$(cat $T/step)" == "T:frontend-integration-tester|"* ]] && echo 1)"

mkco a_pass_test.dart b_skip_test.dart c_fail_test.dart sub/d_pass_test.dart notatest.dart
o=$(runstep)
ok "one FEIT-FILE line per *_test.dart file (4; notatest.dart not run)" "$([ "$(echo "$o" | grep -c '^FEIT-FILE ')" = 4 ] && echo 1)"
ok "a passing file: PASS rc=0 with its counter" "$(echo "$o" | grep -qE '^FEIT-FILE PASS rc=0 secs=[0-9]+ integration_test/a_pass_test.dart \+2$' && echo 1)"
ok "an all-skipped file: NOT-RUN, never a pass" "$(echo "$o" | grep -qE '^FEIT-FILE NOT-RUN rc=0 secs=[0-9]+ integration_test/b_skip_test.dart \+0 ~1$' && echo 1)"
ok "a failing file: FAIL rc=1 with +1 -1 and its error lines under it" "$(echo "$o" | grep -qE '^FEIT-FILE FAIL rc=1 secs=[0-9]+ integration_test/c_fail_test.dart \+1 -1$' && echo "$o" | grep -q '^    Expected: true' && echo 1)"
ok "a file in a subdirectory is run and named by its path" "$(echo "$o" | grep -qE '^FEIT-FILE PASS rc=0 .* integration_test/sub/d_pass_test.dart \+2$' && echo 1)"
ok "summary counts: files=4 pass=2 fail=1 notrun=1" "$(echo "$o" | grep -q '^FEIT-SUMMARY files=4 pass=2 fail=1 notrun=1 RAW=' && echo 1)"
ok "STEPSECS printed" "$(echo "$o" | grep -qE '^STEPSECS=[0-9]+$' && echo 1)"
ok "a failing file fails the step (rc 1)" "$([[ "$o" == *"rc=1" ]] && echo 1)"
ok "every flutter test call is -d flutter-tester with the closed-port SAMPLECI_IT_BASE_URL" "$([ "$(grep -c '^test ' $T/args)" = 4 ] && [ "$(grep '^test ' $T/args | grep -c -- '-d flutter-tester --reporter expanded --dart-define=SAMPLECI_IT_BASE_URL=http://127.0.0.1:9$')" = 4 ] && echo 1)"
ok "headless: no xvfb-run, no Linux desktop config" "$(! grep -q '^xvfb-run' $T/args && ! grep -q '^config' $T/args && echo 1)"
ok "pub get runs with --enforce-lockfile, before the first test" "$(head -n 3 $T/args | grep -q '^pub get --enforce-lockfile$' && echo 1)"
ok "raw output per file, a subdirectory's / written as __" "$(ls $T/home/demo/raw/feit/crfi-01234567-z/ | grep -qx 'integration_test__sub__d_pass_test.dart.out' && echo 1)"

mkco a_pass_test.dart b_skip_test.dart
o=$(runstep)
ok "pass + NOT-RUN only: the step passes (rc 0) and still lists the NOT-RUN file" "$([[ "$o" == *"rc=0" ]] && echo "$o" | grep -q '^FEIT-FILE NOT-RUN' && echo "$o" | grep -q 'files=2 pass=1 fail=0 notrun=1' && echo 1)"

mkco e_hang_test.dart a_pass_test.dart
o=$(runstep)
ok "a file killed by the 900 s timeout: TIMEOUT, counted as a fail, rc 1" "$(echo "$o" | grep -qE '^FEIT-FILE TIMEOUT rc=124 .* integration_test/e_hang_test.dart' && echo "$o" | grep -q 'pass=1 fail=1 notrun=0' && [[ "$o" == *"rc=1" ]] && echo 1)"

rm -f $T/step; o=$(launch L6_CUT_FULL=1 L6_FEIT_FLOOR=5); mkco a_pass_test.dart sub/d_pass_test.dart
o=$(runstep)
ok "fewer files than the floor: FEIT-FLOOR-FAIL, rc 4, even with every file passing" "$(echo "$o" | grep -q '^FEIT-FLOOR-FAIL files=2 below 5$' && [[ "$o" == *"rc=4" ]] && echo 1)"
rm -f $T/step; o=$(launch L6_CUT_FULL=1)
ok "the default floor is 93 (main f0f7cf0f's count)" "$(grep -q 'below 93' $T/step && echo 1)"

mkco a_pass_test.dart
o=$(runstep STUB_FLUTTER_VERSION=3.41.0)
ok "a host without Flutter 3.44.2: NO-FLUTTER-3.44.2, rc 7, no test run" "$(echo "$o" | grep -q '^NO-FLUTTER-3.44.2$' && [[ "$o" == *"rc=7" ]] && ! grep -q '^test ' $T/args && echo 1)"
rm -f $T/step; o=$(launch L6_CUT_FULL=1 L6_FEIT_FLOOR=1); mkco g_plugin_test.dart h_mixed_test.dart a_pass_test.dart
o=$(runstep)
ok "a file failing only on MissingPluginException: NOT-RUN with its reason, not a fail" "$(echo "$o" | grep -qE '^FEIT-FILE NOT-RUN rc=1 .* integration_test/g_plugin_test.dart \+0 -1 reason=needs-desktop-device: MissingPluginException\(No implementation found for method getApplicationDocumentsDirectory' && echo 1)"
ok "MissingPluginException plus an assertion failure stays a FAIL" "$(echo "$o" | grep -qE '^FEIT-FILE FAIL rc=1 .* integration_test/h_mixed_test.dart' && echo "$o" | grep -q 'files=3 pass=1 fail=1 notrun=1' && [[ "$o" == *"rc=1" ]] && echo 1)"
echo "FAILS $fails"; [ $fails = 0 ]
