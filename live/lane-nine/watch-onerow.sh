#!/bin/bash
# watch-onerow.sh: print each row of the listed PRs that ENDS GREEN after start; exits after the first batch of new greens
PRS="16110 16129 11839 15799 15963 15755 15838 15849 15934 15976 15988 15045 16112 15927 16083 15031 16092 15921 15002 16080"
T0=$(date -u +%Y-%m-%dT%H:%M:%SZ)
while :; do
  hits=""
  for p in $PRS; do
    hits+=$(python3 /home/reviewer/src/build-train/train/bin/rows.py $p 2>/dev/null </dev/null | awk -v t0="$T0" -v p="$p" '$4=="GREEN" && $9=="ended" && $10>t0 {print "#" p " " $1 " ended " $10 "\n"}')
  done
  [ -n "$hits" ] && { date -u +%TZ; printf '%s' "$hits"; exit 0; }
  sleep 90
done
