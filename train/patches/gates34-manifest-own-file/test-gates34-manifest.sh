#!/bin/bash
# Fixture: test-gates34-manifest.sh <gates34.py>. Read-only: runs the filter on real heads in the dev clone, no fetch.
set -u; G=${1:?gates34.py}; export GATES34_NOFETCH=1; p=0; f=0; S=scripts/check-sampleci-package-manifest.sh
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; : > "$T/on"; : > "$T/none"; export GATESC_SCHEDULED_FILE=$T/on GATES34_SCHEDULED_FILE=$T/on CUT3_KEEP_FILE=$T/none
t() { local want=$1 name=$2 got; shift 2; got=$(python3 "$G" filter "$@" | grep '^TOKENS' | sed 's, *$,,'); if [ "$got" = "$want" ]; then p=$((p+1)); echo "ok   $name"; else f=$((f+1)); echo "FAIL $name: got [$got] want [$want]"; fi; }
A=eb3a3ac9d2ab00a2887b110caba61e50acfd0357; B=a33813d0; B=$(git -C /home/reviewer/src/sample_project6 rev-parse "$B^{commit}"); C=$(git -C /home/reviewer/src/sample_project6 rev-parse "5c93ec84^{commit}")
t "TOKENS $S+--build" "#89464 edits only the manifest: kept" 19464 $A origin/main "$S+--build"
t "TOKENS $S+--build" "#89157 edits the manifest among others: kept" 19157 $B origin/main "$S+--build"
t "TOKENS" "#89499 does not touch it: still moved to the daily run" 19499 $C origin/main "$S+--build"
t "TOKENS" "#89464: another moved gate is still dropped" 19464 $A origin/main scripts/check-bin-target-tests.sh
echo "$p passed, $f failed"; [ $f = 0 ]
