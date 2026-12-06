#!/bin/bash
# offload-flutter.sh (L9, S8.9, XO GO 1 Dec): run a Flutter app's checks on a build host (Flutter 3.44.2, the version
# CI pins) instead of the fleet box (3.47.5).
#
#   bash offload-flutter.sh <worktree> <app-dir> [test paths... | all]
#     e.g. bash offload-flutter.sh /var/tmp/l2-x chat test/chat/a_test.dart test/chat/b_test.dart
#
# Runs, in <app-dir>: flutter pub get, flutter analyze --no-fatal-infos (as ci.yml), then flutter test on the given
# paths (none = analyze only; "all" = the whole suite). Prints one "FLUTTER <step> rc=N" line per step on stdout, after
# that step's own output. Exit: 0 if every step passed, 1 if a step failed, 75 if the offload itself could not run or
# a step result is missing (never a result: re-run, or run locally).
# Set FLUTTER_LOCAL=1 to run the same steps here instead (the MATCH proof's other arm).
# Set FLUTTER_BUILD_WEB=1 (L5 3 Dec, G-S16 red-once proof) to add, after analyze, from the worktree root:
# scripts/build-chat-appliance-bundle.sh ("FLUTTER build-web rc=N") then scripts/check-chat-appliance-bundle.sh
# ("FLUTTER bundle-check rc=N", skipped as rc=97 when the build failed). The bundle stays in the host's copy only.
set -uo pipefail
W=${1:?worktree}; APP=${2:?app dir, e.g. chat}; shift 2
case $APP in /*|*..*) echo "offload-flutter: app dir must be relative to the worktree" >&2; exit 2;; esac
for t in "$@"; do case $t in /*|*..*|-*) echo "offload-flutter: bad test path $t" >&2; exit 2;; esac; done
[ -f "$W/$APP/pubspec.yaml" ] || { echo "offload-flutter: no $APP/pubspec.yaml in $W" >&2; exit 2; }
TESTS=$(printf '%q ' "$@"); [ "$*" = all ] && TESTS=""
RCMD="R=\$PWD; cd $(printf '%q' "$APP") || exit 0
echo \"FLUTTER-VERSION \$(flutter --version 2>/dev/null | head -n 1)\"
flutter pub get > \"\${TMPDIR:-/tmp}/pubget.log\" 2>&1; r=\$?; [ \$r = 0 ] || tail -n 20 \"\${TMPDIR:-/tmp}/pubget.log\"; echo \"FLUTTER pub-get rc=\$r\"
flutter analyze --no-fatal-infos; echo \"FLUTTER analyze rc=\$?\""
if [ "${FLUTTER_BUILD_WEB:-0}" = 1 ]; then RCMD+="
( cd \"\$R\" && bash scripts/build-chat-appliance-bundle.sh ); b=\$?; echo \"FLUTTER build-web rc=\$b\"
if [ \$b = 0 ]; then ( cd \"\$R\" && bash scripts/check-chat-appliance-bundle.sh chat/build/web ); echo \"FLUTTER bundle-check rc=\$?\"; else echo \"FLUTTER bundle-check rc=97\"; fi"; fi
if [ $# -gt 0 ]; then RCMD+="
flutter test --reporter expanded $TESTS; echo \"FLUTTER test rc=\$?\""; fi
RCMD+="
exit 0"
want=2; [ $# -gt 0 ] && want=3; [ "${FLUTTER_BUILD_WEB:-0}" = 1 ] && want=$((want + 2))
OUTF=$(mktemp); trap 'rm -f "$OUTF"' EXIT
if [ "${FLUTTER_LOCAL:-0}" = 1 ]; then ( cd "$W" && TMPDIR=$(mktemp -d) bash -c "$RCMD" ) </dev/null | tee "$OUTF"; orc=0
else ( cd "$W" && bash /var/tmp/lane-nine/offload.sh run -- bash -c "$RCMD" ) </dev/null | tee "$OUTF"; orc=${PIPESTATUS[0]}; fi
got=$(grep -cE '^FLUTTER [a-z-]+ rc=[0-9]+$' "$OUTF")
if [ "$orc" != 0 ] || [ "$got" != "$want" ]; then echo "OFFLOAD-FAILED rc=$orc ($got of $want step results came back): not a result" >&2; exit 75; fi
grep -qE '^FLUTTER [a-z-]+ rc=[1-9]' "$OUTF" && exit 1
exit 0
