#!/bin/bash
# watch-ci-members.sh <pr...>: exit on the FIRST PR whose checks are all COMPLETED or any non-green conclusion.
cd /home/reviewer/src/sample_project6
for i in $(seq 1 115); do
  for p in "$@"; do
    j=$(gh pr view $p --json headRefOid,statusCheckRollup 2>/dev/null) || continue
    n=$(jq -r '[.statusCheckRollup[]|select(.status!="COMPLETED")]|length' <<<"$j")
    bad=$(jq -r '[.statusCheckRollup[]|select(.status=="COMPLETED")|.conclusion|select(.!="SUCCESS" and .!="SKIPPED" and .!="NEUTRAL")]|length' <<<"$j")
    sum=$(jq -r '"\(.headRefOid[0:8]) \([.statusCheckRollup[]|if .status=="COMPLETED" then .conclusion else .status end]|group_by(.)|map("\(.[0]):\(length)")|join(" "))"' <<<"$j")
    [ "$bad" != 0 ] && { echo "#$p CI NON-GREEN $(date -u +%TZ) $sum"; exit 0; }
    t=$(jq -r ".statusCheckRollup|length" <<<"$j"); [ "$n" = 0 ] && [ "$t" -ge 10 ] && { echo "#$p CI DONE $(date -u +%TZ) $sum"; exit 0; }
  done; sleep 60
done; echo "watch timeout"
