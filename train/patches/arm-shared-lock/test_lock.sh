#!/bin/bash
# test_lock.sh <runner> : a made-up tree; another arm holds the host-wide lock for 8 s. Uses its own lock file, never the real one.
set -u; X=$(readlink -f "$1"); W=$(mktemp -d); mkdir -p "$W/wt/scripts"; f=0
sed "s#/tmp/l6-arm-serial-gates.lock#$W/serial.lock#" "$X" > "$W/x.py"
cat > "$W/wt/scripts/check-vector-security-suites.sh" <<'G'
# case "$1" in --plan) PLAN=1
m=$(cat scripts/mode); [ "${1-}" = --plan ] && p=1 || p=0; echo "called plan=$p" >> scripts/calls
case $m in none) echo "check-vector-security-suites: nothing in scope: x"; echo "every run row ran, passed, kept its ignored count and reported its named proofs"; exit 0;; bad) exit 2;; esac
[ $p = 1 ] && { echo "vector-security-suites: PLAN only: 3 row(s) selected; no lane, lock or cargo was used."; exit 0; }
echo "L6-CARGO-BLOCKED: test"; exit 2
G
echo 'exit 0' > "$W/wt/scripts/governance-safety-battery.sh"; echo 'exit 0' > "$W/wt/scripts/plain.sh"
run(){ # <mode> <gates json> -> "<seconds> rc..."
  echo "$1" > "$W/wt/scripts/mode"; echo "{\"gates\":[$2]}" > "$W/sel.json"; flock "$W/serial.lock" sleep 8 & sleep 0.5; t=$(date +%s)
  python3 "$W/x.py" "$W/wt" "$W/sel.json" "$W/res.json" >/dev/null 2>&1; s=$(( $(date +%s)-t )); wait
  echo "$([ $s -lt 5 ] && echo quick || echo waited) $(python3 -c "import json;print(' '.join(str(r['rc']) for r in json.load(open('$W/res.json'))), 'cb', sum(r['cargo_blocked'] for r in json.load(open('$W/res.json'))))")"; }
ok(){ [ "$2" = "$3" ] && echo "ok   $1: $2" || { echo "FAIL $1: got '$2', want '$3'"; f=1; }; }
V='{"key":"scripts/check-vector-security-suites.sh","script":"scripts/check-vector-security-suites.sh","args":[]}'; P='{"key":"scripts/plain.sh","script":"scripts/plain.sh","args":[]}'
ok "rows in scope" "$(run some "$V,$P")" "quick NOT-RUN 0 cb 1"
ok "nothing in scope" "$(run none "$V")" "quick 0 cb 0"
ok "could not look" "$(run bad "$V")" "quick NOT-RUN cb 0"
ok "skipped by train2" "$(run none '{"key":"scripts/check-tests-lane.sh","script":"scripts/check-tests-lane.sh","args":[],"skipped":"cargo"}')" "quick NOT-RUN cb 0"
ok "a gate that runs still waits its turn" "$(run none '{"key":"scripts/governance-safety-battery.sh","script":"scripts/governance-safety-battery.sh","args":[]}')" "waited 0 cb 0"
sed -i '/--plan) PLAN=1/d; s/--plan/--planx/' "$W/wt/scripts/check-vector-security-suites.sh"
ok "an older head without the flag runs as before" "$(run some "$V")" "waited NOT-RUN cb 1"
rm -rf "${W:?}"; [ $f = 0 ] && echo OK || echo "NOT OK"
