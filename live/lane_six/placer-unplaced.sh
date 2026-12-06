#!/bin/bash
# prints "<placer> active|ended unplaced=<n> [tags]" for each R37 placer: rows in the script with no launched/SKIP/GATED line in its .out
for f in placer-r37m placer-r37tl placer-r37-15918 placer-r37-15914b placer-r37-15836 placer-r37-15912 placer-r37-tlfresh placer-r37-15933 placer-r37-15692 placer-r37-15896 placer-r37-15572 placer-r37-15856 placer-r37-15836n placer-r37-15572c; do s=/tmp/lane_six/$f.sh; [ "$f" = placer-r37-15896 ] && s=/tmp/lane_six/placer-r37-15896e.sh; o=/tmp/lane_six/$f.out; n=0; l=
  while read p t; do [ "$t" = '$MB' ] && t=gated; grep -qE "${t}[a-z0-9]*-[0-9a-f]{8}-[a-z0-9]+|SKIP #$p $t" $o 2>/dev/null && continue; n=$((n+1)); l="$l #$p:$t"; done < <(grep -oE '^((L6_[A-Z_]+|GATEROW_PRE)=[^ ]+ )*(gate|gated|rows|rowsr|rq) [0-9]+ [^ ]+ [^ ]+' $s | awk '{for(i=1;i<=NF;i++) if($i ~ /^(gate|gated|rows|rowsr|rq)$/){print $(i+1), $(i+3); break}}')
  echo "$f $(systemctl --user is-active l6-$f) unplaced=$n$l"; done
