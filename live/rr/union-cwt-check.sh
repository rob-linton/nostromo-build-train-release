#!/bin/bash
# union-cwt-check.sh <tree40>: route B (observer ruling 3 Dec). A PR whose receipt carries
# "DEFERRED-TO-UNION: check-consumer-workspaces-test" merges only when ITS union (the merged tree's row, graded PASS by
# union-status.sh) printed "== rc=0 T:check-consumer-workspaces-test". No union, a union without that step, or the step red
# = CWT-REFUSE (exit 1). Could not read the union log = CWT-REFUSE too (never a pass).
# UNION_DIR / UNION_POLL injectable (fixture rr/test-route-b.sh).
set -u; U=${UNION_DIR:-/var/tmp/lane-nine/union}; POLL=${UNION_POLL:-/var/tmp/example-lane/rr/poll-detached.sh}; T=${1:?tree40}
st=$(cat "$U/$T" 2>/dev/null) || { echo "CWT-REFUSE no union status for tree ${T:0:8}"; exit 1; }
case "$st" in PASS\ *) tag=$(echo "$st" | awk '{print $2}');; *) echo "CWT-REFUSE union for ${T:0:8} is not PASS (${st:0:80})"; exit 1;; esac
o=$(bash "$POLL" "$tag" 6000 2>/dev/null </dev/null)
echo "$o" | grep -q '^DETACHED-END' || { echo "CWT-REFUSE cannot read the finished union log of $tag"; exit 1; }
if echo "$o" | grep -qE '^== rc=0 T:check-consumer-workspaces-test( |$)'; then echo "CWT-OK $tag == rc=0 T:check-consumer-workspaces-test"; exit 0; fi
s=$(echo "$o" | grep -m1 -E '^== rc=[0-9]+ T:check-consumer-workspaces-test( |$)')
echo "CWT-REFUSE union $tag ${s:+has red step: $s}${s:-has no T:check-consumer-workspaces-test step}"; exit 1
