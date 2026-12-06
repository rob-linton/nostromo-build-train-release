#!/bin/bash
# prune-int-queue.sh: drop integration queue lines whose PR is no longer OPEN or whose head moved (the timer grades heads
# minutes before the runner merges them, so a merged PR can be re-queued). Logs each drop.
# XO 2 Dec 07:52: this used to read the queue line by line for ~15 s (one gh call per line) and then mv its own copy over
# it; a reorder during that read shifted the lines under its read offset, and the copy it wrote lost #85170 and doubled
# #84946. Now it reads a snapshot in one go, decides, and removes ONLY the exact lines it drops, each through qedit.py
# (queue lock, checked, atomic rename): any line added or moved meanwhile survives.
Q=${PRUNE_Q:-/var/tmp/example-lane/rr/automerge-queue-int.txt}; QE=${L9_QEDIT:-/var/tmp/lane-nine/qedit.py}; GH=${PRUNE_GH:-gh}
mapfile -t LINES < "$Q"
for l in "${LINES[@]}"; do read -r p h t <<< "$l"; [ -z "$p" ] && continue
  case "$p" in \#*) continue;; esac
  s=$($GH pr view $p -R ExampleOrg/sample_project --json state,headRefOid -q '.state+" "+.headRefOid' 2>/dev/null) || continue
  if [ "${s%% *}" != OPEN ] || [ "${s#* }" != "$h" ]; then
    python3 "$QE" "$Q" drop "$p" "$h" >/dev/null && echo "$(date -u +%TZ) PRUNE #$p ${h:0:8} ($s)"; fi
done
