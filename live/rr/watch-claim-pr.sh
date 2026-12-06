#!/bin/bash
# L6: wait for L1's cut-29 claim PR (branch PR/release-claim-ExampleOrg-29) to be out of draft with every check complete. Read-only.
cd /home/reviewer/src/sample_project6 || exit 2
for i in $(seq 1 230); do
  r=$(gh pr list --head PR/release-claim-ExampleOrg-29 --state open --json number,isDraft,headRefOid,statusCheckRollup -q '.[0] | "\(.number) draft=\(.isDraft) head=\(.headRefOid) " + ([.statusCheckRollup[]|(.conclusion//.state//"PENDING")]|group_by(.)|map("\(.[0])=\(length)")|join(","))' 2>/dev/null)
  if [ -n "$r" ] && [ "$r" != "null" ]; then
    echo "$r" | grep -q 'draft=false' && ! echo "$r" | grep -qE '(^| |,)(PENDING|IN_PROGRESS|QUEUED|EXPECTED|WAITING)=' && echo "$r" | grep -qE '=[0-9]' && { echo "READY $(date -u +%T) $r"; exit 0; }
    echo "$r" | grep -qE '(FAILURE|CANCELLED|TIMED_OUT|ERROR)=' && { echo "RED $(date -u +%T) $r"; exit 0; }
  fi
  sleep 30
done; echo "TIMEOUT $r"
