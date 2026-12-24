#!/bin/bash
# fixture.sh <rust-overlap.sh>: the features the check turns on, read from real commits (24 Dec 2026). Read-only, no compile.
F=$(readlink -f "${1:?rust-overlap.sh}"); cd /home/reviewer/src/sample_project6 || exit 2; pass=0; fail=0
chk() { if [ "$2" = "$3" ]; then pass=$((pass + 1)); echo "PASS $1"; else fail=$((fail + 1)); echo "FAIL $1 (want [$2], got [$3])"; fi; }
fn=$(awk '/^rov_feats\(\)/{on=1} on{print} on && /^}$/{exit}' "$F"); [ -n "$fn" ] || { echo "FAIL this file turns on no features: a break behind one reads PASS"; exit 1; }
eval "$fn"; M=dafbacef485a; T=5f054ba7287e
chk "sampleci-agent: the runner feature that hid #89285's break" "sampleci-agent/pg,sampleci-agent/runner" "$(rov_feats $M $T backend sampleci-agent)"
chk "sampleci-mcp"                                   "sampleci-mcp/mcp-server" "$(rov_feats $M $T backend sampleci-mcp)"
chk "two crates in one check"                    "sampleci-agent/pg,sampleci-agent/runner,sampleci-mcp/mcp-server" "$(rov_feats $M $T backend sampleci-agent sampleci-mcp)"
chk "sample_project-api: never cluster-mode or embedded-frontend" 0 "$(rov_feats $M $T backend sample_project-api | grep -cE 'cluster-mode|embedded-frontend')"
chk "a crate with no gated file gets none"       "" "$(rov_feats $M $T backend sample_project-acl)"
chk "another workspace (tools/) gets none"       "" "$(rov_feats $M $T tools/sampleci-ctl sampleci-ctl)"
chk "an unreadable commit gives none, as before" "" "$(rov_feats 0000000000 $T backend sampleci-agent 2>/dev/null)"
chk "the list is handed to cargo"                1 "$(grep -cF '${FE:+ --features $FE}' "$F")"
echo "RESULT $pass passed, $fail failed"; [ $fail = 0 ]
