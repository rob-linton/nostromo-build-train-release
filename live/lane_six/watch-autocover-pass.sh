#!/bin/bash
# watch-autocover-pass.sh <epoch>: the first autocover pass starting at/after <epoch>; list its ls-remote calls (PR, cached or not).
set -u; RR=/var/tmp/example-lane/rr; SWE=${1:?epoch}
# watch: the first autocover.sh process that STARTS after the swap is the next pass; sample every 0.1 s for ls-remote children of it
nxt=; for i in $(seq 1 3200); do for t in $(pgrep -f '^timeout 600 bash /var/tmp/example-lane/rr/autocover.sh$'); do st=$(( $(date +%s) - $(ps -o etimes= -p $t 2>/dev/null || echo 99999) )); [ "$st" -ge "$SWE" ] || continue; p=$(pgrep -P "$t" -f '^bash /var/tmp/example-lane/rr/autocover.sh$' | head -n 1); [ -n "$p" ] && { nxt=$p; break 2; }; done; sleep 0.2; done
[ -n "$nxt" ] || { echo "NO-PASS seen in ~800 s"; exit 6; }
echo "PASS-START pid=$nxt $(date -u +%T.%3NZ)"
declare -A seen=(); van=0; while kill -0 "$nxt" 2>/dev/null; do
  for g in $(pgrep -f 'ls-remote origin refs/pull/'); do a=$(tr '\0' ' ' < /proc/$g/cmdline 2>/dev/null) || true; [ -n "$a" ] || { van=$((van+1)); continue; }; pp=$g; anc=0
    for k in 1 2 3 4 5 6; do pp=$(ps -o ppid= -p "$pp" 2>/dev/null | tr -d ' '); [ -z "$pp" ] && break; [ "$pp" = "$nxt" ] && { anc=1; break; }; done
    [ $anc = 1 ] && [ -z "${seen[$g]:-}" ] && { seen[$g]=1; pr=$(grep -oE 'refs/pull/[0-9]+' <<< "$a" | cut -d/ -f3); inc=$(awk -F'\t' -v p="$pr" '$1==p{print "cached";exit}' "$RR/pr-heads.tsv"); echo "LSREMOTE pr=$pr ${inc:-not-in-cache} $(date -u +%T.%3NZ)"; }
  done; sleep 0.1; done
echo "PASS-END pid=$nxt $(date -u +%T.%3NZ) lsremote-calls=${#seen[@]} vanished-unattributed=$van"
