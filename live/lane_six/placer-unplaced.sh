#!/bin/bash
# prints "<placer> active|ended unplaced=<n> [tags]" for each R37 placer: rows in the script with no launched/SKIP/GATED line in its .out
for f in placer-r37-tlfront placer-r37-15692hold placer-r37-15836r placer-r37-15572r placer-r37-15918r placer-r37-r37mr2 placer-r37-armwait placer-r37-15933s placer-r37-15836f placer-r37-15896g placer-r37-15896 placer-r37-15856; do s=/tmp/lane_six/$f.sh; [ "$f" = placer-r37-15896 ] && s=/tmp/lane_six/placer-r37-15896e.sh; o=/tmp/lane_six/$f.out; n=0; l=
  while read p t; do [ "$t" = '$MB' ] && t=gated; grep -qE "${t}[a-z0-9]*-[0-9a-f]{8}-[a-z0-9]+|SKIP #$p $t" $o 2>/dev/null && continue; n=$((n+1)); l="$l #$p:$t"; done < <(grep -oE '^((L6_[A-Z_]+|GATEROW_PRE)=[^ ]+ )*(gate|gated|rows|rowsr|rq) [0-9]+ [^ ]+ [^ ]+' $s | awk '{for(i=1;i<=NF;i++) if($i ~ /^(gate|gated|rows|rowsr|rq)$/){print $(i+1), $(i+3); break}}')
  echo "$f $(systemctl --user is-active l6-$f) unplaced=$n$l"; done
