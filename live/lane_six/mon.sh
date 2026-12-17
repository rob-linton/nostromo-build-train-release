#!/bin/bash
# mon.sh: watch my rows on worker_b + PR states; prints only new lines (seen file). Edit TAGS/RAWS/PRS in mon.conf.
cd /home/reviewer/src/sample_project6; S=/tmp/lane_six/mon-seen.txt; touch $S; fail=0
while true; do . /tmp/lane_six/mon.conf
 if out=$(timeout 60 bash /var/tmp/lane-fleet/bh.sh worker_b run 'cd ~/review_lane/detached; for f in $(ls | grep -E "^('"$TAGS"')-[a-z0-9]+\.log$"); do case $f in '"$QUIET"') P="^== rc=[1-9]|^DETACHED-END";; *) P="^== rc=|^DETACHED-END";; esac; grep -aE "$P" $f | sed "s/^/${f%.log} /" | cut -c1-150; done; cd ../raw/named; for f in $(ls | grep -E "^('"$RAWS"')\.out$"); do grep -aE "^error(\[|:)" $f | grep -avE "test failed|target failed|targets failed" | head -n 2 | sed "s/^/${f%.out} /" | cut -c1-150; h=$(grep -acE "HARNESS" $f); [ "$h" -gt 0 ] && echo "${f%.out} HARNESS lines"; done; echo ALIVE' 2>/dev/null) && grep -q ALIVE <<<"$out"; then fail=0; else fail=$((fail+1)); [ $fail = 5 ] && echo "worker_b not readable 5 times in a row"; fi
 pr=$(for p in $PRS; do s=$(timeout 20 gh pr view $p --json state,isDraft,headRefOid --jq '"\(.state) draft=\(.isDraft) \(.headRefOid[0:8])"' 2>/dev/null); [ -n "$s" ] && echo "#$p $s"; done)
 while IFS= read -r l; do [ -n "$l" ] && [ "$l" != ALIVE ] || continue; grep -qxF -- "$l" $S || { echo "$l"; echo "$l" >> $S; }; done <<<"$out"$'\n'"$pr"; sleep 45; done
