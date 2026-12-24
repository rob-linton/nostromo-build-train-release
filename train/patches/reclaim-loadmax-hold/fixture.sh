#!/usr/bin/env bash
# fixture.sh <l6-reclaim-loop.sh>: runs one pass of a copy with a fake bh.sh, log and LOAD-HOLD. Touches no host.
set -u; S=$1; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
printf '#!/bin/bash\nprintf "%%s|%%s\\n" "$1" "$3" >> %s/calls\necho "RECLAIM DONE free/pct:1400G 65%%"\n' "$T" > "$T/bh.sh"
sed -e "s#/var/tmp/lane-fleet/bh.sh#$T/bh.sh#; s#^LOG=.*#LOG=$T/log#; s#^LHF=.*#LHF=$T/hold#; s#^  sleep 120#  exit 0#" "$S" > "$T/loop.sh"
grep -q '/var/tmp/lane-fleet\|/tmp/lane_six/l6-reclaim-loop.log"' "$T/loop.sh" && { echo "FIXTURE UNSAFE: a live path is left"; exit 2; }
t() { # name, hold content ("-" = no file), expected limit
  rm -f "$T/calls" "$T/hold" "$T/log"; [ "$2" = - ] || printf "$2" > "$T/hold"; timeout 20 bash "$T/loop.sh" >/dev/null 2>&1
  w="worker_b|LOADMAX=$3 MODE=delete MIN_G=40 timeout 600 bash ~/l6-reclaim-idle.sh"
  if grep -qxF "$w" "$T/calls" 2>/dev/null; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1: $(grep worker_b "$T/calls")"; fi; }
t "hold 240 is passed on" '240\n' 240
t "a new hold is followed" '120\n' 120
t "only line 1 counts" '240\n999\n' 240
t "no file means 80" - 80
t "a bad word means 80" 'abc; rm x\n' 80
t "zero means 80" '0\n' 80
grep -q 'PASS worker_b free=1400G' "$T/log" && { ok=$((ok+1)); echo "ok   the free figure is still logged"; } || { bad=$((bad+1)); echo "FAIL free figure"; }
echo "fixture: $ok passed, $bad failed"; [ "$bad" = 0 ]
