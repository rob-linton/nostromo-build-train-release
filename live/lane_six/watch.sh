#!/bin/bash
# L6 25 Dec: watch.sh <seconds> "<stems>": return when any named row ends or reds, or a merge lands; print the state.
cd /tmp/lane_six; T=$1; st="$2"; L=/var/tmp/example-lane/rr/automerge.log; m0=$(grep -ac AUTOMERGED $L); b=$(bash rows3.sh "$st"); k(){ grep -oE '^[^ ]+\.log|DETACHED-END|== rc=[1-9][0-9]*|^none.*' <<<"$1" | grep -v '\.log$' | sort | md5sum; }; k0=$(k "$b"); e=$((SECONDS+T))
while [ $SECONDS -lt $e ]; do sleep 15; b=$(bash rows3.sh "$st"); [ "$(k "$b")" != "$k0" ] && break; [ $(grep -ac AUTOMERGED $L) != $m0 ] && break; done
date -u +%T; cut -c1-170 <<<"$b"; grep -a AUTOMERGED $L | tail -n +$((m0+1)) | cut -c1-120
