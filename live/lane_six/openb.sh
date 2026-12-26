#!/bin/bash
# openb.sh <bundle> <body> "<hold words … reader: Lx>" ["<title>"]: fetch, clean the body, open on hold; title = body's first "# " line or the head's subject
set -u; cd /home/reviewer/src/sample_project6; B=$1 D=$2 W=$3; read H R < <(git bundle list-heads $B | head -1); BR=${R#refs/heads/}; [ "$BR" = HEAD ] && BR=${5:?branch}
git fetch -q --no-write-fetch-head $B "$R:refs/l6o/ob-${H:0:8}" || exit 1
T=${4:-}; [ -n "$T" ] || T=$(sed -n 's/^# //p' $D | head -1); [ -n "$T" ] || T=$(git log -1 --no-merges --format=%s refs/l6o/mainnow..$H)
case $BR in PR/*) ;; *) BR=PR/${BR##*/};; esac
python3 /tmp/lane_six/clean-body.py $D /tmp/lane_six/ob-${H:0:8}.md; echo "TITLE $T"; bash /tmp/lane_six/op.sh $H "$BR" "$T" /tmp/lane_six/ob-${H:0:8}.md "$W" 2>&1 | tail -1
