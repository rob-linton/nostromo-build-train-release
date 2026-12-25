#!/bin/bash
# L6 26 Dec: opn.sh <head40> <branch> "<title>" <body>: open a PR WITHOUT a hold (XO 26 Dec: a hold only for a named reason). Same checks as op.sh, which it runs in a copy with the hold parts out
set -u; cd /home/reviewer/src/sample_project6; H=$1 B=$2 T=$3 F=$4; [ ${#H} = 40 ] && [ $# = 4 ] || exit 2
sed -E 's/^if \[ "\$\{6:-\}" = draft.*$/N=$(gh api repos\/ExampleOrg\/sample_project\/pulls -f title="$T" -f head=$B -f base=main -F body=@$O -q .number) \&\& echo "OPEN-NOHOLD ${H:0:8}=$N"; exit/' /tmp/lane_six/op.sh > /tmp/lane_six/opn-run.sh; bash /tmp/lane_six/opn-run.sh "$H" "$B" "$T" "$F" x 2>&1 | tail -2
