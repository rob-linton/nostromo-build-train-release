#!/bin/bash
# watch-ends.sh <statedir> <tag-regex> <launcher-out>...: for every tag matching <tag-regex> that a launcher out shows as DETACHED-LAUNCH,
# print LAUNCHED once, then END (DETACHED-END + rc/test lines) once; exit when every launched tag has ended and all launchers are DONE.
S=$1; RX=$2; shift 2; mkdir -p "$S"
while true; do
  alldone=1
  for o in "$@"; do grep -q ' DONE ' "$o" 2>/dev/null || alldone=0
    for t in $(grep -aoE "($RX)-[0-9a-f]{8}-[a-z0-9]+ DETACHED-LAUNCH" "$o" 2>/dev/null | cut -d' ' -f1 | sort -u); do
      [ -e "$S/L-$t" ] || { touch "$S/L-$t"; echo "$(date -u +%TZ) LAUNCHED $t"; }
      [ -e "$S/E-$t" ] && continue; alldone=0
      for h in worker_a worker_b; do
        r=$(printf '%s\n' "L=\$HOME/review_lane/detached/$t.log; [ -f \$L ] && grep -q DETACHED-END \$L && echo \"END \$(grep -m1 DETACHED-END \$L | cut -c1-60) | \$(grep -aE 'L6-TIMING|revoking_one_key|^test result|closed after|panicked|\[floor\]|GATEEV-VERDICT|^== rc=' \$L | tr '\n' ' ' | cut -c1-700)\"" | timeout 60 bash /var/tmp/example-lane/rr/ssh-interim.sh $h 2>/dev/null | grep '^END ')
        [ -n "$r" ] && { touch "$S/E-$t"; echo "$(date -u +%TZ) $h $t $r" | awk '{print substr($0,1,900); fflush()}'; }
      done
    done
  done
  [ $alldone = 1 ] && exit 0
  sleep 45
done
