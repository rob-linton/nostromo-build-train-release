#!/bin/bash
. /var/tmp/example-lane/rr/slotdefault.sh  # unset L6_SLOT -> slotpick.sh
# L6 1 Dec (XO): the 40 chat/integration_test files on a Linux desktop build under xvfb-run (interim hosts: ninja-build,
# libgtk-3-dev, libwebkit2gtk-4.1-dev, libsecret-1-dev installed 1 Dec; clang 18, g++ 13, cmake 3.28, pkg-config, xvfb present).
# L6 1 Dec 20:1xZ: ONE flutter test per file, each under its own xvfb-run. In one `flutter test integration_test -d linux`
# only the first app attached; every later launch died with "Error waiting for a debug connection: The log reader stopped
# unexpectedly" (chatit-287668ce-8: +1 -39). Per-file raw output in ~/review_lane/raw/chatit/<tag>/<file>.out.
# Prints CHATIT-FILE rc=<n> <file> per file and CHATIT-SUMMARY files= pass= fail=; rc 1 on any failing file. args: <head40> <tagprefix>.
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; TP=${2:?tagprefix}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot${L6_SLOT}-q.sh; P="$P|CHATIT-|STEPSECS"
eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 60/')"; L6_NEED=10; L6_CAP=200
T=${TP}-${H:0:8}-${L6_SLOT}
FL='export PATH=$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
q $T $H \
  "T:chat-integration-linux|bash -c '$FL; t0=\$(date +%s); cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter config --enable-linux-desktop > /dev/null; RD=\$HOME/review_lane/raw/chatit/$T; mkdir -p \$RD; n=0; p=0; f=0; for t in \$(find integration_test -name \"*_test.dart\" | sort); do n=\$((n+1)); o=\$RD/\$(basename \$t .dart).out; timeout 900 xvfb-run -a -s \"-screen 0 1920x1080x24\" flutter test \$t -d linux --reporter expanded > \$o 2>&1; r=\$?; echo \"CHATIT-FILE rc=\$r \$t \$(grep -E \"^[0-9:]+ [+]\" \$o | tail -n 1 | grep -oE \"[+][0-9]+( -[0-9]+)?\" | head -n 1)\"; if [ \$r = 0 ]; then p=\$((p+1)); else f=\$((f+1)); grep -E \"Error|EXCEPTION|Expected|Actual|Failed|\\[E\\]\" \$o | grep -v \"^ *package:\" | head -n 6 | sed \"s/^/    /\"; fi; done; echo \"CHATIT-SUMMARY files=\$n pass=\$p fail=\$f RAW=\$RD\"; echo STEPSECS=\$(( \$(date +%s)-t0 )); [ \$n -ge 40 ] || { echo CHATIT-FLOOR-FAIL files=\$n below 40; exit 4; }; [ \$f = 0 ]'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error'
)
