#!/bin/bash
# L6 25 Dec: openr.sh <head40> <branch already pushed> "<title>" <body.md> "<hold words, ends reader: Lx>": open a PR on hold through GitHub's REST half
set -u; H=$1 B=$2 T=$3 F=$4 W=$5; R=repos/ExampleOrg/sample_project; [ "$(git -C /home/reviewer/src/sample_project6 ls-remote origin refs/heads/$B | cut -f1)" = "$H" ] || { echo "BRANCH-NOT-AT $B"; exit 1; }
[ -s "$F" ] || { echo "NO-BODY $F"; exit 1; }; grep -q '—' "$F" && { echo EMDASH; exit 1; }; grep -qiE '\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\b[*_: ]*#[0-9]+' "$F" && { echo CLOSING; exit 1; }
N=$(gh api $R/pulls -f title="$T" -f head=$B -f base=main -F body=@$F -q .number) || { echo "NOT-OPENED $B"; exit 1; }
echo "HOLD #$N at ${H:0:8} ($(date -u +%FT%TZ), L6): $W" > /var/tmp/example-lane/rr/HOLD-$N.txt; gh api $R/issues/$N/labels -f 'labels[]=hold' -q '.[].name' | tr '\n' ' '; echo "OPEN ${H:0:8}=$N"; echo "$(date -u +%FT%TZ) L6 opened #$N ${H:0:8} $B" >> /var/tmp/example-lane/rr/CHANGES-l6.txt
