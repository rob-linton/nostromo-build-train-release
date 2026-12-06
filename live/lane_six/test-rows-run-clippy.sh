#!/bin/bash
# test-rows-run-clippy.sh [runner] (L6 5 Dec 19:1xZ, XO): the rowsr runner launches every cargo clippy call with --all-targets.
# The runner runs in a temp copy: slotdefault removed, cd to a temp dir whose slotzz-q.sh q() writes the launched steps to a file.
set -u; R=${1:-/tmp/lane_six/queue-X-l1-rows-run.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=$((bad+1)); fi; }
printf 'P=DETACHED; TL=TLWRAP; q() { shift 2; printf "%%s\\n" "$@" > "%s/steps"; echo "DETACHED-LAUNCH rc=0 tag=dry"; }\n' "$T" > $T/slotzz-q.sh
cp /var/tmp/example-lane/rr/cluster-mode-off.py /var/tmp/example-lane/rr/gated-rows.py $T/ 2>/dev/null
sed -e "s|^set -u; cd /var/tmp/example-lane/rr\$|set -u; cd $T|" -e 's|^\. /var/tmp/example-lane/rr/slotdefault.sh.*|: slotdefault removed|' "$R" > $T/run.sh
grep -qE 'slotpick|^\. /var/tmp/example-lane/rr/slot|cd /var/tmp/example-lane/rr$' $T/run.sh && { echo "REFUSE: the copy still reaches a live slot"; exit 3; }
H=$(printf 'a%.0s' $(seq 40))
run() { : > $T/steps; L6_SLOT=zz bash $T/run.sh tst $H "$@" 2>&1; }
o=$(run 'T:clippy-api|cargo clippy --locked -p sample_project-api -- -D warnings' 'T:t|(@TL@ cargo test --locked -p a --lib)' 'T:clippy-ok|cargo clippy --locked -p b --all-targets -- -D warnings')
ok "1 a clippy step without --all-targets launches WITH it" 'grep -qx "T:clippy-api|cargo clippy --all-targets --locked -p sample_project-api -- -D warnings" $T/steps'
ok "1 the caller is told (CLIPPY-ALL-TARGETS added: T:clippy-api)" 'grep -q "^CLIPPY-ALL-TARGETS added: T:clippy-api" <<< "$o"'
ok "1 a test step is untouched (@TL@ expanded as before)" 'grep -qx "T:t|(TLWRAP cargo test --locked -p a --lib)" $T/steps'
ok "1 a clippy step that has --all-targets is untouched, and not reported" 'grep -qx "T:clippy-ok|cargo clippy --locked -p b --all-targets -- -D warnings" $T/steps && ! grep -q "added: T:clippy-ok" <<< "$o"'
ok "1 every launched clippy call carries --all-targets" '! grep -E "cargo clippy" $T/steps | grep -v -- "--all-targets" | grep -q .'
o=$(run 'T:fmt|cargo fmt --all --check'); ok "2 a row with no clippy: steps unchanged, nothing reported" 'grep -qx "T:fmt|cargo fmt --all --check" $T/steps && ! grep -q CLIPPY <<< "$o"'
echo "TEST-ROWS-RUN-CLIPPY $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad)")"; exit $bad
