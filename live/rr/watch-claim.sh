#!/bin/bash
# L6: ONE waiter for a claim merge (XO token economy 28 Nov). Usage: watch-claim.sh <pr> <sha8> <binding tag> [info tag]
# Exits on: binding step red, GH red, head moved, or BOTH binding ended and GH all complete.
pr=$1; sha8=$2; btag=$3; itag=${4:-}
cd /var/tmp/example-lane/rr || exit 2
jqf='.headRefOid[:8]+" "+([.statusCheckRollup[]|((.name//.context)+"="+(if ((.conclusion//"")!="") then .conclusion else ((.status//.state//"PENDING")|tostring) end))]|join(" "))'
sumr(){ bash /var/tmp/example-lane/rr/poll-detached.sh "$1" 900 2>/dev/null | grep -aE '^== rc=|CLIPPY|test result|FAILED|panicked|-RC=|DETACHED-END|^DF ' | grep -v '^test .* ok$' | cut -c1-200 | tail -n 70; }
fin(){ echo "$1 $(date -u +%FT%TZ)"; echo "GH $ghr" | cut -c1-900; echo "## $btag"; sumr "$btag"; [ -n "$itag" ] && { echo "## $itag"; sumr "$itag"; }; exit 0; }
bdone=0; gdone=0; ghr=
for i in $(seq 1 115); do
  if [ $bdone = 0 ]; then
    bout=$(bash /var/tmp/example-lane/rr/poll-detached.sh "$btag" 900 2>/dev/null)
    echo "$bout" | grep -aE '^== rc=' | grep -qavE '^== rc=0 ' && fin BIND-RED
    echo "$bout" | grep -qa '^DETACHED-END' && bdone=1
  fi
  if [ $gdone = 0 ]; then
    if g=$(cd /home/reviewer/src/sample_project6 && gh pr view "$pr" --json headRefOid,statusCheckRollup -q "$jqf" 2>/dev/null); then ghr=$g
      [ "${g%% *}" != "$sha8" ] && fin HEAD-MOVED
      echo "$g" | grep -qE "=(FAILURE|CANCELLED|TIMED_OUT|ACTION_REQUIRED|STARTUP_FAILURE|ERROR)( |$)" && fin GH-RED
      echo "$g" | grep -qE "=(IN_PROGRESS|QUEUED|PENDING|WAITING|REQUESTED|EXPECTED)( |$)" || gdone=1
    fi
  fi
  [ $bdone = 1 ] && [ $gdone = 1 ] && fin BOTH-DONE
  sleep 60
done
fin TIMEOUT
