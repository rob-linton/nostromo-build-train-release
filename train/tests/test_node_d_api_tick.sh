#!/usr/bin/env bash
# Tests for train/node_d/api-tick.sh's decision (APITICK_DRY=1: decides, runs nothing, writes nothing) and the loop's calls.
set -u
D=$(cd "$(dirname "$0")/../node_d" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0; ok() { echo "PASS $1"; }; bad() { echo "FAIL $1: $2"; fails=$((fails+1)); }
git init -q --bare "$T/origin.git"
git clone -q "$T/origin.git" "$T/seed" 2>/dev/null; ( cd "$T/seed" && git checkout -q -b main && git -c user.email=t@t -c user.name=t commit -q --allow-empty -m one && git push -q origin main )
R=$T/fsched; mkdir -p "$R"; git clone -q -b main "$T/origin.git" "$R/main"; git clone -q -b main "$T/origin.git" "$R/int"
tip=$(git -C "$R/main" rev-parse origin/main)
run() { APITICK_R=$R APITICK_DRY=1 APITICK_NOW=${NOW:-1797400000} bash "$D/api-tick.sh" "$@" 2>&1; }

echo 9999999999 > "$R/api-due"; o=$(run)
case "$o" in *NOT-DUE*) ok "before the mark: nothing runs";; *) bad "not due" "$o";; esac
echo 0 > "$R/api-due"; echo "$tip" > "$R/api-green"; o=$(run)
case "$o" in *"SKIP main ${tip:0:8} already green"*) ok "main's tip already green on buildnode_a: skipped";; *) bad "green skip" "$o";; esac
echo 0000000000000000000000000000000000000000 > "$R/api-green"; o=$(run)
case "$o" in *"RUN main ${tip:0:8}"*) ok "mark passed and tip not green: a tick runs";; *) bad "run" "$o";; esac
rm -f "$R/api-due" "$R/api-green"; o=$(run)
case "$o" in *"RUN main"*) ok "first ever call (no state files): a tick runs";; *) bad "first" "$o";; esac
case "$o" in *"next 2026-12-16T08:00:00Z"*) ok "the next mark is the next 4-hour boundary (NOW 2026-12-16T05:46:40Z -> 08:00Z)";; *) bad "next mark" "$o";; esac
o=$(run int); case "$o" in *"in the main clone (pass in hand: int"*) ok "during an int pass the tick uses the main clone";; *) bad "int pass clone" "$o";; esac
o=$(run main); case "$o" in *"in the int clone (pass in hand: main"*) ok "during a main pass the tick uses the int clone, never main's";; *) bad "main pass clone" "$o";; esac
o=$(run); case "$o" in *"in the main clone (pass in hand: none"*) ok "idle: the main clone";; *) bad "idle clone" "$o";; esac
! grep -qE "worktree|CARGO_TARGET_DIR" <(grep -v "^#" "$D/api-tick.sh") && ok "no worktree and no shared target dir (in place only)" || bad "in place" "-"
o=$(env -i HOME="$T" PATH=/usr/bin:/bin APITICK_R=$R APITICK_DRY=1 APITICK_NOW=1797400000 bash "$D/api-tick.sh" 2>&1)
case "$o" in *"SKIP main"*"no cargo"*) ok "run by hand without cargo: skipped, not a 0-test red";; *) bad "no cargo" "$o";; esac
mkdir -p "$T/bin"; printf '#!/bin/sh\n' > "$T/bin/cargo"; chmod +x "$T/bin/cargo"; printf 'export PATH="%s:$PATH"\nexport CARGO_PROFILE_TEST_DEBUG=false\n' "$T/bin" > "$R/sched-loop.sh"
o=$(env -i HOME="$T" PATH=/usr/bin:/bin APITICK_R=$R APITICK_DRY=1 APITICK_NOW=1797400000 bash "$D/api-tick.sh" 2>&1); rm -f "$R/sched-loop.sh"
case "$o" in *"RUN main"*) ok "run by hand: the loop's own PATH and build flags are used";; *) bad "loop env" "$o";; esac
grep -q 'OWNER \$ow main' "$D/fsched-sync.sh" && ok "a 0-test tick is the optimiser's harness fault, never the XO's red" || bad "0-test owner" "-"
[ ! -e "$R/api-due" ] && [ ! -d "$R/apiwt" ] && [ ! -d "$R/res" ] && ok "a dry decision writes nothing" || bad "dry writes" "$(ls "$R")"
( exec 8>"$R/api-tick.lock"; flock -n 8; o=$(run); case "$o" in *"SKIP another tick runs"*) echo "PASS a held lock: no second tick";; *) echo "FAIL lock: $o";; esac ) | tee "$T/l"; grep -q '^FAIL' "$T/l" && fails=$((fails+1))
# the loop: the tick is called at every step boundary (inside step()) and when idle, with stdin closed (the step list is on stdin)
grep -qE '^tick\(\) \{ .*api-tick\.sh" "\$\{1:-\}" < /dev/null' "$D/sched-loop.sh" && ok "tick() reads no stdin" || bad "tick stdin" "-"
awk '/^step\(\) \{/{f=1} f&&/tick "\$b";/{print "y"; exit}' "$D/sched-loop.sh" | grep -q y && ok "step() calls tick with the pass in hand before each step" || bad "step tick" "-"
grep -qE 'did = 0 \] && \[ ! -e "\$R/NO-NEW-PASS" \] && \{ touch "\$R/heartbeat"; tick "";' "$D/sched-loop.sh" && ok "an idle loop calls tick" || bad "idle tick" "-"
grep -qE 'echo "\$sha" > "\$R/api-green"' "$D/sched-loop.sh" && ok "a green main whole step marks the tip green" || bad "green mark" "-"
grep -q 'api-tick.sh' "$D/fsched-sync.sh" && ok "fsched-sync copies api-tick.sh to buildnode_a" || bad "sync copy" "-"
grep -q 'ow=XO;' "$D/fsched-sync.sh" && ok "a red tick writes an OWNER XO line" || bad "owner" "-"
echo "NODE_D-API-TICK-TEST: $([ $fails = 0 ] && echo PASS || echo "FAIL $fails")"; exit $([ $fails = 0 ] && echo 0 || echo 1)
