#!/bin/bash
# test-runner-onerow.sh: XO 2 Dec 08:01 (2). The runner launches no per-change union row for a change the chain covers;
# a change the chain does not cover still gets one. Runs automerge-l9.sh's own union block with stub status/launch tools.
set -u; AM=${AM:-/var/tmp/example-lane/rr/automerge-l9.sh}; TD=$(mktemp -d); trap 'rm -rf "$TD"' EXIT; pass=0; fail=0
ok() { pass=$((pass+1)); echo "PASS $1"; }; no() { fail=$((fail+1)); echo "FAIL $1"; }
echo 'echo NONE' > $TD/status.sh; echo 'echo "LAUNCHED $4" >> '"$TD"'/launched; echo "UNION-TREE x TAG l9union$4"' > $TD/check.sh
awk '/^if \[ "\$HT" != "\$CT" \]; then/{f=1} f{print} f&&/^else say "TREE-EQ/{exit}' $AM | sed "s#/var/tmp/lane-nine/union-status.sh#$TD/status.sh#; s#/var/tmp/lane-nine/union-check.sh#$TD/check.sh#" > $TD/block.sh
[ -s $TD/block.sh ] || { echo "FAIL union block not found"; exit 1; }
blk() { ( say() { echo "$*"; }; git() { echo c0ffee; }; P=15170 H=h HT=t1 CT=t2 C=c BF=b T=integration/ExampleOrg-agents pl=$1; source $TD/block.sh; echo "fi" >/dev/null ) 2>&1; }
: > $TD/launched; o=$(blk "$(printf 'a%.0s' $(seq 40))")
grep -q "chain's row" <<< "$o" && [ ! -s $TD/launched ] && ok "chain covers it: no per-change launch, waits" || no "covered: $o / $(cat $TD/launched)"
: > $TD/launched; o=$(blk ""); grep -q 'LAUNCHED 15170' $TD/launched && ok "not in the chain: one per-change row launched" || no "uncovered: $o"
# XO 08:25 (1) sync-first: a conflict-skipped member neither merges nor launches while the chain head is PENDING
awk '/^# XO 2 Dec 08:25 \(1\) SYNC-FIRST/{f=1} f{print} /^# SYNC-FIRST-END/{exit}' $AM | sed "s#/var/tmp/lane-nine/union/#$TD/#g; s#/var/tmp/lane-nine/union-status.sh#$TD/hs.sh#" > $TD/sf.sh
[ -s $TD/sf.sh ] || no "sync-first block not found"
HT40=$(printf "e%.0s" $(seq 40)); echo "15170 h0 $HT40 sim" > $TD/chain-integration.txt; echo "15021 h1" > $TD/chain-conflict.txt
sf() { ( say() { echo "$*"; }; P=$1 H=$2; source $TD/sf.sh; echo THROUGH ) 2>&1; }
echo 'echo PENDING x' > $TD/hs.sh; o=$(sf 15021 h1); grep -q 'sync first' <<< "$o" && ! grep -q THROUGH <<< "$o" && ok "conflict member, head PENDING: refused" || no "sf pending: $o"
o=$(sf 15078 h2); grep -q THROUGH <<< "$o" && ok "non-conflict member goes through" || no "sf other: $o"
echo 'echo PASS x' > $TD/hs.sh; o=$(sf 15021 h1); grep -q THROUGH <<< "$o" && ok "conflict member, head PASS: goes through" || no "sf pass: $o"
echo 'echo NONE' > $TD/hs.sh; o=$(sf 15021 h1); grep -q 'sync first' <<< "$o" && ! grep -q THROUGH <<< "$o" && ok "conflict member, head NONE: refused" || no "sf none: $o"
echo 'echo "CANCELLED x"' > $TD/hs.sh; o=$(sf 15021 h1); ! grep -q THROUGH <<< "$o" && ok "conflict member, head CANCELLED (relaunching): refused" || no "sf cancelled: $o"
: > $TD/chain-integration.txt; echo 'echo PASS x' > $TD/hs.sh; o=$(sf 15021 h1); grep -q 'fail closed' <<< "$o" && ok "chain file unreadable: refused (fail closed)" || no "sf empty chain: $o"
echo "test-runner-onerow: $pass passed, $fail failed"; [ $fail = 0 ]
