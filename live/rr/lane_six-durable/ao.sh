#!/bin/bash
# L6 24 Dec: ao.sh <PR> [base]: auto-one at the PR's live head, KillMode=process so the slot waiter outlives the unit.
p=$1 b=${2:-main}; h=$(gh pr view $p -R ExampleOrg/sample_project --json headRefOid -q .headRefOid); systemd-run --user --collect -p KillMode=process --unit=l6-ao-$p-$(date +%s) bash -c "cd /home/reviewer/src/sample_project6 && bash /var/tmp/example-lane/rr/auto-one.sh $p $h $b </dev/null >>/var/tmp/l6rd/ao-$p.out 2>&1" 2>/dev/null; echo "ao $p ${h:0:8}"
