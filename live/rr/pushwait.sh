#!/bin/bash
# L6 1 Dec: pushwait.sh PR HEADPREFIX ARMHOST CMDFILE: wait (<=90 min, 60 s polls) until the PR head starts with HEADPREFIX
# (a lane's announced push), then exec wait-gen3.sh with the full sha. Exit 6 if it never shows.
set -u; P=$1 HP=$2 AH=$3 CF=$4
for i in $(seq 1 90); do cur=$(gh pr view $P --json headRefOid --jq .headRefOid 2>/dev/null); case "$cur" in "$HP"*) echo "PUSH-SEEN #$P $cur $(date -u +%H:%M:%SZ)"; exec bash /var/tmp/example-lane/rr/wait-gen3.sh $P $cur $AH $CF;; esac; sleep 60; done
echo "PUSH-NEVER-SEEN #$P want $HP have ${cur:-?}"; exit 6
