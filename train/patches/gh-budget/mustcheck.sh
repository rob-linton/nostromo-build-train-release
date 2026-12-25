#!/bin/bash
# L6 24 Dec (XO): after every new main tip, merge-tree each must-contain PR head against it; prints MUST-CONFLICT / MUST-CLEAN lines. List: /tmp/lane_six/must.txt
cd /home/reviewer/src/sample_project6; last=""; declare -A gone   # gone: a merged or closed one is asked once, not at every new main
HC=${PR_HEADS:-/var/tmp/example-lane/rr/pr-heads.tsv}   # A278 (25 Dec 2026): every open PR and its head, written each minute by train-headcache; read it first, ask GitHub only for what is not in it
hc() { awk -F'\t' -v p="$1" -v n="$(date +%s)" 'NR==1{split($0,a," "); if(a[2]!="written"||n-a[3]>180) exit; ok=1; next} ok&&$1==p{print $2; exit}' "$HC" 2>/dev/null; }   # the head of an open PR, or nothing (not open, or the file is over 3 min old)
while :; do M=$(timeout 30 git ls-remote origin refs/heads/main 2>/dev/null | cut -c1-40)
 k="$M $(md5sum < /tmp/lane_six/must.txt)"
 if [ -n "$M" ] && [ "$k" != "$last" ]; then git cat-file -e $M 2>/dev/null || timeout 60 git fetch -q --no-write-fetch-head origin $M || { sleep 20; continue; }
  c=""; bad=0; for p in $(cat /tmp/lane_six/must.txt); do h=$(hc $p); if [ -n "$h" ]; then r="OPEN $h"; unset "gone[$p]"; elif [ -n "${gone[$p]:-}" ]; then r=${gone[$p]}; else
    r=$(timeout 30 gh pr view $p -R ExampleOrg/sample_project --json state,headRefOid -q '.state+" "+.headRefOid'); case "$r" in MERGED*|CLOSED*) gone[$p]=$r;; esac; fi; h=${r##* }
   [ "${r%% *}" = OPEN ] || { c="$c $p=${r%% *}"; continue; }
   git cat-file -e $h 2>/dev/null || timeout 60 git fetch -q --no-write-fetch-head origin $h; o=$(git merge-tree --write-tree --name-only $M $h 2>&1); rc=$?
   if [ $rc = 0 ]; then c="$c $p=clean"; else bad=1; echo "$(date -u +%FT%TZ) MUST-CONFLICT #$p ${h:0:8} main ${M:0:8}: $(echo "$o" | grep -oP 'Merge conflict in \K.*' | tr '\n' ' ' | cut -c1-300)"; fi; done
  echo "$(date -u +%FT%TZ) MUST-CHECK main ${M:0:8}:$c"; last="$k"; fi
 sleep 20; done
