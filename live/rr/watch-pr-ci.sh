#!/bin/bash
# Wait until every check on PR <n> at head <sha8> is terminal. Prints DONE/RED/HEAD MOVED/TIMEOUT + the rollup.
# Empty conclusion maps to status (never to "done"); no empty regex alternatives (ugrep rejects them).
cd /home/reviewer/src/sample_project6 || { echo "NO REPO DIR"; exit 2; }   # gh needs a git checkout; from rr every call failed and it printed TIMEOUT (28 Nov)
PR=$1; S=$2; Q='.headRefOid[:8]+" "+([.statusCheckRollup[]|((.name//.context)+"="+(if ((.conclusion//"")!="") then .conclusion else ((.status//.state//"PENDING")|tostring) end))]|join(" "))'
for i in $(seq 1 115); do r=$(gh pr view $PR --json headRefOid,statusCheckRollup -q "$Q" 2>/dev/null) || { sleep 60; continue; }
  h=${r%% *}; [ "$h" != "$S" ] && { echo "HEAD MOVED $r"; exit 0; }
  echo "$r" | grep -qE "=(FAILURE|CANCELLED|TIMED_OUT|ACTION_REQUIRED|STARTUP_FAILURE|ERROR)( |$)" && { echo "RED $r"; exit 0; }
  echo "$r" | grep -qE "=(IN_PROGRESS|QUEUED|PENDING|WAITING|REQUESTED|EXPECTED)( |$)" || { echo "DONE $r"; exit 0; }
  sleep 60; done; echo "TIMEOUT $r"
