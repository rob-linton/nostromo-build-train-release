#!/bin/bash
# L6 26 Dec: stripepr.sh <head40>: one commit on top that puts EndpointReference.md back to its merge-base text (the signer refuses a feature PR that edits it); prints the new sha
set -eu; cd /home/reviewer/src/sample_project6; H=$1; P=${2:-.claude/skills/sample_projectApi/EndpointReference.md}; M=$(git merge-base $H refs/l2sim/main-now); export GIT_INDEX_FILE=$(mktemp -u /tmp/lane_six/idx.XXXX)
git read-tree $H; b=$(git rev-parse $M:$P); git update-index --cacheinfo 100644,$b,$P; T=$(git write-tree); rm -f $GIT_INDEX_FILE
git commit-tree $T -p $H -m "docs(skill): leave the catalogue page to the daily docs change" 
