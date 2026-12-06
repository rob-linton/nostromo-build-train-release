#!/bin/bash
# test-reask.sh: the XO 2 Dec UNKNOWN re-ask in automerge.sh (main path; L6 copy of L9 test-reask.sh, REASK_TARGET overrides). Runs the runner's own loop text against a stub
# merge-pinned.sh: UNKNOWN twice then MERGED -> merged after 2 re-asks; UNKNOWN 4 times -> gives up after 3; CONFLICTING or
# UNKNOWN beside another failure -> no re-ask.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
loop=$(awk '/XO 2 Dec \(#83758/{f=1} f{print} f&&/done$/{exit}' ${REASK_TARGET:-/var/tmp/example-lane/rr/automerge.sh})
[ -n "$loop" ] || { echo "FAIL: loop not found"; exit 1; }
run() { # $1 = newline-separated outputs the stub returns per call
  printf '%s\n' "$1" > $T/plan; echo 0 > $T/n
  cat > $T/merge-pinned.sh <<'S'
n=$(cat $(dirname $0)/n); n=$((n+1)); echo $n > $(dirname $0)/n; sed -n "${n}p" $(dirname $0)/plan | tr '|' '\n'
S
  ( RR=$T P=1 H=h BF=b F=f L9_REASK_SECS=0; say(){ :; }
    o=$(bash $RR/merge-pinned.sh); m=$(echo "$o" | grep -oE '^MERGED b=[0-9a-f]{40}' | cut -d= -f2)
    eval "$loop"; echo "m=${m:-none} calls=$(cat $T/n)" ) }
M='MERGED b=1111111111111111111111111111111111111111'
chk() { r=$(run "$2"); [ "$r" = "$3" ] && echo "PASS $1 ($r)" || { echo "FAIL $1: got '$r' want '$3'"; bad=1; }; }
chk 'UNKNOWN x2 then merged'       "BAR-FAIL: mergeable UNKNOWN
BAR-FAIL: mergeable UNKNOWN
checks: 3|$M" "m=1111111111111111111111111111111111111111 calls=3"
chk 'UNKNOWN x4 gives up after 3'  "BAR-FAIL: mergeable UNKNOWN
BAR-FAIL: mergeable UNKNOWN
BAR-FAIL: mergeable UNKNOWN
BAR-FAIL: mergeable UNKNOWN
$M" "m=none calls=4"
chk 'CONFLICTING stops at once'    "BAR-FAIL: mergeable CONFLICTING
$M" "m=none calls=1"
chk 'UNKNOWN + head moved stops'   "BAR-FAIL: head moved to x; mergeable UNKNOWN
$M" "m=none calls=1"
chk 'merged first time: no re-ask' "$M" "m=1111111111111111111111111111111111111111 calls=1"
[ $bad = 0 ] && echo TEST-REASK PASS || echo TEST-REASK FAIL; exit $bad
