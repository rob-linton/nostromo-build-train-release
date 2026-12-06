#!/bin/bash
# Wait until GitHub Actions run <id> has status=completed (60 s polls, ~115 min). Prints DONE <conclusion> or TIMEOUT.
cd /home/reviewer/src/sample_project6 || exit 2; R=${1:?run id}
for i in $(seq 1 115); do s=$(gh run view $R --json status,conclusion -q '.status+" "+.conclusion' 2>/dev/null)
  [ "${s%% *}" = completed ] && { echo "DONE $s"; exit 0; }; timeout 60 tail -f /dev/null; done; echo "TIMEOUT $s"
