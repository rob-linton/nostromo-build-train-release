#!/bin/bash
# watch-onerow.sh: print each row of the listed PRs that ENDS GREEN after start; exits after the first batch of new greens
PRS="15838 13881 14497 15560 15745 16098 15884 15921 15002 16105 16139 16146 16140 16000 15442 15736 16078 16113 16119 16145 16147 16148 15991 16082 16091 15953 16126 16123 16124 16125 16141 16109 16122 16142 16130 16128"
T0=$(date -u +%Y-%m-%dT%H:%M:%SZ)
while :; do
  hits=""
  for p in $PRS; do
    hits+=$(python3 /home/reviewer/src/build-train/train/bin/rows.py $p 2>/dev/null </dev/null | awk -v t0="$T0" -v p="$p" '$4=="GREEN" && $9=="ended" && $10>t0 {print "#" p " " $1 " ended " $10 "\n"}')
  done
  [ -n "$hits" ] && { date -u +%TZ; printf '%s' "$hits"; exit 0; }
  sleep 90
done
