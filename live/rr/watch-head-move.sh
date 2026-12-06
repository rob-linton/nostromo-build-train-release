#!/bin/bash
# Wait until PR <n>'s head is no longer <sha8> (60 s polls, ~115 min). Prints MOVED <new head> or TIMEOUT.
cd /home/reviewer/src/sample_project6 || exit 2; P=${1:?pr}; S=${2:?sha8}
for i in $(seq 1 115); do h=$(gh pr view $P --json headRefOid -q .headRefOid 2>/dev/null)
  [ -n "$h" ] && [ "${h:0:8}" != "$S" ] && { echo "MOVED $h"; exit 0; }; timeout 60 tail -f /dev/null; done; echo "TIMEOUT"
