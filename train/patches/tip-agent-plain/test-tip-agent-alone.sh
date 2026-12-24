#!/bin/bash
# test-tip-agent-alone.sh <run2.sh>: what the main check does for sampleci-agent built alone. Builds nothing: it loads only the
# A254 lines from the script, and a stub stands for step(). Exit 0 = all pass.
set -u; F=$(readlink -f "${1:?run2.sh}"); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
sed -n '/^  if .*sampleci-agent\/Cargo.toml/,/^  else echo "TC-NOTE T:check-sampleci-agent-alone/p' "$F" > "$T/part"
[ -s "$T/part" ] || { echo "FAIL the script has no sampleci-agent step"; exit 1; }
ck() { if eval "$2"; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1"; printf '%s\n' "$r" | sed 's/^/       /'; fi; }
run() { # run <M> <crate present 1|0> <rc>
  ( rm -rf "$T/w"; mkdir -p "$T/w"; cd "$T/w"; [ "$2" = 1 ] && { mkdir -p backend/crates/sampleci-agent; : > backend/crates/sampleci-agent/Cargo.toml; }
    M=$1 REDS=" clippy-workspace" RC=$3; step() { echo "STEP $1 $2"; echo "CMD $5"; [ "$RC" = 0 ] || REDS="$REDS $2"; }
    . "$T/part"; echo "REDS=[$REDS]" ); }
r=$(run main 1 0); ck "main: one rust step, no red" '[ "$(grep -c "^STEP rust check-sampleci-agent-alone" <<< "$r")" = 1 ] && [[ "$r" == *"REDS=[ clippy-workspace]"* ]]'
ck "it checks that one crate, locked, with no feature and no other crate" '[ "$(sed -n "s/^CMD //p" <<< "$r")" = "cd backend && cargo check --locked -p sampleci-agent -j8" ]'
r=$(run main 1 101); ck "a build that fails is red, and an earlier red stays" '[[ "$r" == *"REDS=[ clippy-workspace check-sampleci-agent-alone]"* ]]'
r=$(run main 0 0); ck "the crate absent on main is red, and nothing starts" '[[ "$r" == *"check-sampleci-agent-alone(absent)"* && "$r" != *STEP* ]]'
r=$(run int 1 0); ck "not main: noted, not run, no red" '[[ "$r" == *TC-NOTE* && "$r" != *STEP* && "$r" == *"REDS=[ clippy-workspace]"* ]]'
r=$(bash -n "$F" 2>&1); ck "the whole script parses" '[ -z "$r" ]'
echo "$ok ok, $bad failed"; [ $bad = 0 ]
