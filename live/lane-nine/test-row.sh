#!/bin/bash
# test-row.sh [row.sh] | --mutants: row.sh (the one L9 row generator) refuses today's three NOT-RUN shapes, passes their fixed forms,
# round-trips @b64 bodies, keeps RAM-PG nextest steps plain, and queue-T-l9.sh refuses a launch without the generator's token.
# Never launches: row.sh runs with --dry; the guard arms use slot "zz" (no slot file, so nothing can be queued).
R=${1:-/var/tmp/lane-nine/row.sh}; Q=${QT:-/var/tmp/example-lane/rr/queue-T-l9.sh}
if [ "${1:-}" = --mutants ]; then
  B=/var/tmp/lane-nine/row.sh; bash "$0" "$B" >/dev/null || { echo "base suite red"; exit 1; }; M=$(mktemp -d); bad=0
  mut() { python3 - "$2" "$M/$1" "$3" "$4" <<'PY' || { echo "MUTANT $1: could not apply"; exit 2; }
import sys
s = open(sys.argv[1]).read(); assert s.count(sys.argv[3]) == 1, sys.argv[3]; open(sys.argv[2], "w").write(s.replace(sys.argv[3], sys.argv[4]))
PY
    if [ "$1" = no-guard.sh ]; then QT="$M/$1" bash "$0" "$B" >/dev/null 2>&1; else bash "$0" "$M/$1" >/dev/null 2>&1; fi && { echo "MUTANT $1: PASSED (vacuous)"; bad=1; } || echo "mutant $1: caught"; }
  mut no-quote-check.sh "$B" "*'\$'*|*'\"'*|*'\`'*|*'\\'*)" "*NEVERMATCH*)"
  mut no-cargo-check.sh "$B" 'case "$seg" in *cargo\ *' 'case "$seg" in *NEVER\ *'
  mut no-grepq-check.sh "$B" "if grep -qE '\|[[:space:]]*grep" "if grep -qE 'NEVER\|[[:space:]]*grep"
  mut no-ram-pg-check.sh "$B" "grep -q '127\.0\.0\.12' <<< \"\$body\"" "false"
  mut no-origin-main-check.sh "$B" "grep -qE 'origin/(main|HEAD)" "grep -qE 'NEVERorigin/(main|HEAD)"
  mut no-guard.sh "$Q" '[ "${L9_ROWGEN:-}" = "$tok" ] ||' 'true ||'
  rm -rf "$M"; [ $bad = 0 ] && echo "mutants: all caught"; exit $bad
fi
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; fail=0; n=0; H=9d570c945c765a2b2c5a5339a0c9f88d151556b8
ok() { n=$((n + 1)); if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: got [$1] want [$2]"; fail=$((fail + 1)); fi; }
run() { printf '%s\n' "$1" > "$T/s"; bash "$R" --dry t-row "$H" "$T/s" > "$T/o" 2>&1; echo $?; }
# 1. today's three NOT-RUN rows, verbatim shapes: each refused
ok "$(run 'T:ocr|cargo test --locked -p sample_project-api --lib -- tasks::classification::ocr_stage::tests --no-fail-fast')" 3 "l9ocr: --no-fail-fast after -- refused"
ok "$(run "T:cn|bash -o pipefail -c 'flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || exit 1'")" 3 "l9cn: | grep -q under pipefail refused"
ok "$(run "T:cn2|bash -c 'v=\"\$(flutter --version 2>/dev/null)\"; grep -q 3.44.2 <<< \"\$v\"'")" 3 "l9cn2: quotes and \$( ) a plain step refused"
grep -q 'eval on node_c\|evals it on node_c' "$T/o"; ok $? 0 "  ...and it says why (the node_c eval)"
# 2. their fixed forms pass, and the printed step is the command itself
ok "$(run 'T:ocr2|cargo test --locked -p sample_project-api --lib --no-fail-fast -- tasks::classification::ocr_stage::tests')" 0 "l9ocr2 form passes"
grep -q -- '--no-fail-fast -- tasks::' "$T/o"; ok $? 0 "  ...printed as written"
printf '%s\n' "T:check-chat-design-citations|python3 ../scripts/check-chat-design-citations.py ../chat/design/a.md" \
  "T:chat-narrow|bash -o pipefail -c 'export PATH=/home/builduser/flutter/bin:/usr/bin:/bin; flutter --version > /tmp/fv.txt 2>&1; grep -q 3.44.2 /tmp/fv.txt || exit 1'" > "$T/s"
bash "$R" --dry t-row "$H" "$T/s" > "$T/o" 2>&1; ok $? 0 "l9cn3 two-step file passes"
ok "$(grep -c '^ROWGEN STEP' "$T/o")" 2 "  ...both steps printed"
# 3. $TL / $A4 expand to the slot's values, nothing else does
ok "$(run 'T:tl|$TL --all')" 0 "\$TL step passes"; grep -q 'scripts/test-lane.sh --all' "$T/o"; ok $? 0 "  ...printed with the slot's test-lane"
ok "$(run 'T:a4|cargo test --locked $A4 --test x_tests')" 0 "\$A4 step passes"; grep -q 'cargo test --locked -p sample_project-api --features' "$T/o"; ok $? 0 "  ...printed with the slot's args"
ok "$(run 'T:home|ls $HOME/x')" 3 "\$HOME refused (would be node_c's home)"
# 4. @b64: any quoting round-trips byte for byte
printf '%s\n' '#!/bin/bash' 'v="$(flutter --version 2>&1)"; grep -q 3.44.2 <<< "$v" && echo "it'"'"'s ok \\ `x`"' > "$T/body.sh"
ok "$(run "T:b|@b64 $T/body.sh")" 0 "@b64 body with quotes, \$( ), backticks and \\ passes"
b=$(grep -oE 'echo [A-Za-z0-9+/=]+ \| base64 -d' "$T/o" | awk '{print $2}'); printf '%s' "$b" | base64 -d | cmp -s - "$T/body.sh"; ok $? 0 "  ...decodes to the file exactly"
printf '%s\n' 'cargo test --locked -p x -- y --no-fail-fast' > "$T/b2.sh"; ok "$(run "T:b2|@b64 $T/b2.sh")" 3 "@b64 body still gets the cargo -- check"
printf '%s\n' 'nextest-lanes --pg 127.0.0.12 --fresh on' > "$T/b3.sh"; ok "$(run "T:b3|@b64 $T/b3.sh")" 3 "@b64 RAM-PG nextest refused (cap wrapper must see it)"
ok "$(run 'T:om|git diff --stat origin/main...HEAD')" 3 "origin/main in a step refused (pass the sha)"
ok "$(run 'T:om2|git diff --stat 2155951b5b8515e71ddda0f6ec683f3d3c164ceb...HEAD')" 0 "an explicit main sha passes"
# 5. malformed
ok "$(run 'cargo test')" 3 "no T:label| refused"; ok "$(run 'T:x|  ')" 3 "empty command refused"
# 6. queue-T-l9.sh guard (slot zz: no slot file, nothing can queue)
o=$(cd /var/tmp/example-lane/rr && env -u L9_ROWGEN bash "$Q" t-guard "$H" zz 'T:a|true' 2>&1); grep -q ROWGEN-REFUSE <<< "$o"; ok $? 0 "queue-T-l9 without a token: refused"
o=$(cd /var/tmp/example-lane/rr && L9_ROWGEN=$(printf '%s\n' 'T:b|true' | sha256sum | cut -c1-64) bash "$Q" t-guard "$H" zz 'T:a|true' 2>&1); grep -q ROWGEN-REFUSE <<< "$o"; ok $? 0 "token for other steps: refused"
o=$(cd /var/tmp/example-lane/rr && L9_ROWGEN=$(printf '%s\n' 'T:a|true' | sha256sum | cut -c1-64) bash "$Q" t-guard "$H" zz 'T:a|true' 2>&1); grep -q ROWGEN-REFUSE <<< "$o"; ok $? 1 "matching token: passes the guard (slot zz then queues nothing)"
echo "test-row: $((n - fail)) passed, $fail failed"; [ $fail = 0 ]
