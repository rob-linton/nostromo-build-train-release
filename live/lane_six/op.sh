#!/bin/bash
# L6 24 Dec: op.sh <head40> <bundle> <base> <branch> <title> <body> <hold words>: import, open ready, hold FILE and LABEL in one step; prints N=.
cd /home/reviewer/src/sample_project6; H=$1; git fetch -q --no-write-fetch-head "$2" "+refs/heads/*:refs/l2sim/op-${H:0:8}/*" || exit 1
READY=1 bash /tmp/lane_six/open-draft.sh "$H" "$2" "$3" "$4" "$5" "$6" | grep -E 'merge-tree|FAIL|https|EM|CLOS|AI-|BRANCH'
N=$(gh pr list -R ExampleOrg/sample_project --head $4 --json number -q '.[0].number'); [ -n "$N" ] || { echo "NOT-OPENED $4"; exit 1; }
gh pr edit $N -R ExampleOrg/sample_project --add-label hold >/dev/null && echo "HOLD #$N at ${H:0:8} ($(date -u +%FT%TZ), L6, XO GO): $7 reader: L9" > /var/tmp/example-lane/rr/HOLD-$N.txt; echo "N=$N ${H:0:8}"
