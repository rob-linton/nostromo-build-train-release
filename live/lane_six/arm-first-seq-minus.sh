#!/bin/bash
# arm-first-seq-minus.sh <PR:head40> ...: one at a time, each on the first host (worker_a, then worker_b) with load5 < 90; skip a moved head or the exact `hold` label.
set -u; cd /home/reviewer/src/sample_project6
for a in "$@"; do p=${a%%:*}; H=${a#*:}; end=$(( $(date +%s) + 7000 ))
  info=$(gh pr view $p --json headRefOid,labels -q '.headRefOid+" ,"+([.labels[].name]|join(","))+","' 2>/dev/null)
  case "$info" in "$H "*) ;; *) echo "FS-SKIP #$p head moved ($info)"; continue;; esac
  case "$info" in *",hold,"*) echo "FS-SKIP #$p hold"; continue;; esac
  while [ $(date +%s) -lt $end ]; do hit=; for h in worker_a worker_b; do l=$(timeout 40 bash /var/tmp/lane-fleet/bh.sh $h run 'cut -d" " -f2 /proc/loadavg' 2>/dev/null | tail -n1)
      if awk -v l="$l" 'BEGIN{exit !(l+0>0 && l+0<90)}'; then hit=$h; break; fi; done
    [ -n "$hit" ] && break; sleep 30; done
  [ -n "$hit" ] || { echo "FS-GIVEUP #$p"; continue; }
  echo "FS-ARM #$p ${H:0:8} on $hit load5=$l $(date -u +%TZ)"
  bash /tmp/lane_six/arm-cover-minus.sh $hit $p $H > /tmp/lane_six/arm$p.out 2>&1
  echo "FS-DONE #$p $(grep -m1 SUMMARY /tmp/lane_six/arm$p.out | cut -c1-90) $(date -u +%TZ)"
done; echo FS-END
