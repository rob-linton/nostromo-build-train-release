#!/usr/bin/env bash
# L6 8 Dec (XO-approved census): keep the per-folder census going on worker_a under the load rule. Every 60 s: if no census
# run is in progress and load1 <= 80, start ~/l6-census.sh (resumes, skipping folders already measured) under timeout 1200.
# New figure lines go to /tmp/lane_six/l6-census.log. Ends after a run that reaches CENSUS-END with no STOP-LOAD, or after 2 h.
set -u
LOG=/tmp/lane_six/l6-census.log; seen=$(mktemp); end=$(( $(date +%s) + 7200 ))
while [ $(date +%s) -lt $end ]; do
  out=$(timeout 60 bash /var/tmp/lane-fleet/bh.sh worker_a run '
    f=$(ls -t ~/l6-census-*.txt 2>/dev/null | head -n 1); last=$(tail -n 1 "$f" 2>/dev/null)
    case "$last" in CENSUS-END*|"") running=0;; *) running=1;; esac
    pgrep -u "$(id -u)" -f "[b]ash .*/l6-census[.]sh" | grep -qvx "$$" || running=0   # L6 11:15Z: a run killed by its timeout 1200 leaves no CENSUS-END
    complete=0; case "$last" in CENSUS-END*) tail -n 2 "$f" 2>/dev/null | grep -q STOP-LOAD || complete=1;; esac   # L6 11:15Z: complete only on a real CENSUS-END
    echo "STATE running=$running complete=$complete load1=$(cut -d" " -f1 /proc/loadavg) file=$f"
    cat ~/l6-census-*.txt 2>/dev/null | grep -vE "^CENSUS START" ' 2>/dev/null </dev/null)
  st=$(echo "$out" | grep '^STATE' | tail -n 1)
  echo "$out" | grep -v '^STATE' | while IFS= read -r l; do grep -qxF "$l" "$seen" || { echo "$l" >> "$seen"; echo "$(date -u +%TZ) $l" >> "$LOG"; }; done
  case "$st" in *"complete=1"*) echo "$(date -u +%TZ) CENSUS-COMPLETE" >> "$LOG"; exit 0;; esac
  if echo "$st" | grep -q 'running=0'; then
    l1=$(echo "$st" | sed -n 's/.*load1=\([0-9.]*\).*/\1/p')
    if awk -v a="${l1:-999}" 'BEGIN{exit !(a<=80)}'; then
      r=$(timeout 60 bash /var/tmp/lane-fleet/bh.sh worker_a run 'O=~/l6-census-$(date -u +%H%M%S).txt; setsid nohup timeout 1200 bash ~/l6-census.sh $O >/dev/null 2>&1 < /dev/null & echo STARTED $O' 2>/dev/null </dev/null | tail -n 1)
      echo "$(date -u +%TZ) $r load1=$l1" >> "$LOG"
    fi
  fi
  sleep 60
done
echo "$(date -u +%TZ) CENSUS-LOOP 2h limit" >> "$LOG"
