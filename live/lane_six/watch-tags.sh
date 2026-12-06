#!/bin/bash
# watch-tags.sh <launcher.out> <tagprefix>... : waits until every prefix has launched (or SKIPped) and ended; prints "== rc=" lines + key result lines per tag.
O=$1; shift; I1=" 1c 1d d b e z g p x r 1e j a i c k f s q h 1b y "; host(){ case "$I1" in *" ${1##*-} "*) echo worker_a;; *) echo worker_b;; esac; }
declare -A E D; for i in $(seq 1 700); do left=0
  for p in "$@"; do [ -n "${D[$p]:-}" ] && continue
    [ -n "${E[$p]:-}" ] || E[$p]=$(grep -oE "$p-[0-9a-f]{8}-[a-z0-9]+" "$O" 2>/dev/null | head -n 1)
    if [ -z "${E[$p]}" ]; then grep -qE "SKIP #[0-9]+ $p" "$O" 2>/dev/null && { D[$p]=1; echo "SKIPPED $p: $(grep -m1 -E "SKIP #[0-9]+ $p" "$O" | cut -c1-160)"; continue; }; left=1; continue; fi
    t=${E[$p]}; r=$(timeout 60 bash /var/tmp/lane-fleet/bh.sh $(host $t) run "l=~/review_lane/detached/$t.log; grep -q DETACHED-END \$l && { grep -aE '^== rc=|SELF-TEST|^test result:|DETACHED-END' \$l | sort -u | tail -n 14; }" 2>/dev/null | grep -aE '== rc=|SELF-TEST|test result|DETACHED-END')
    if echo "$r" | grep -q DETACHED-END; then D[$p]=1; echo "== $t ($(host $t)) $(date -u +%TZ)"; echo "$r" | cut -c1-200; else left=1; fi; done
  [ $left = 0 ] && { echo ALL-ENDED; exit 0; }; sleep 30; done; echo "STILL-WAITING: $(for p in "$@"; do [ -n "${D[$p]:-}" ] || echo -n "$p "; done)"
