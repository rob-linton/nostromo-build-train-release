#!/bin/bash
# wait-allgreen.sh <pr> <sha40> <rcpt-file> <deadline "YYYY-MM-DD HH:MM:SS">: wait until every gh pr check on <sha> is done and green, then fullbar.
# STOP on a red check, a head/state change, or all green but BLOCKED.
cd /home/reviewer/src/sample_project6; P=$1 H=$2 R=$3; DL=$(date -u -d "$4" +%s)
while [ $(date -u +%s) -lt $DL ]; do
  pv=$(gh pr view $P --json state,headRefOid,mergeStateStatus -q '.state+" "+.headRefOid+" "+.mergeStateStatus' 2>/dev/null) || { sleep 30; continue; }
  ck=$(gh pr checks $P --json name,state -q '"pending=\([.[]|select(.state!="SUCCESS" and .state!="SKIPPED" and .state!="NEUTRAL" and .state!="FAILURE" and .state!="CANCELLED" and .state!="TIMED_OUT" and .state!="ACTION_REQUIRED" and .state!="STARTUP_FAILURE")]|length) n=\(length) bad=\([.[]|select(.state=="FAILURE" or .state=="CANCELLED" or .state=="TIMED_OUT" or .state=="ACTION_REQUIRED" or .state=="STARTUP_FAILURE")|.name]|join(","))"' 2>/dev/null) || { sleep 30; continue; }
  st="$pv $ck"; echo "$(date -u +%TZ) $st"
  case "$st" in MERGED*) echo "already merged"; exit 0;; esac
  case "$st" in "OPEN $H "*) ;; *) echo "STOP: state/head changed"; exit 3;; esac
  case "$st" in *"bad="?*) echo "STOP: red check"; exit 2;; esac
  case "$st" in *" n=0 "*|*" n=1 "*|*" n=2 "*|*" n=3 "*) sleep 45; continue;; esac
  case "$st" in *" pending=0 "*) case "$st" in *" CLEAN "*|*" UNSTABLE "*|*" HAS_HOOKS "*) bash /var/tmp/example-lane/fullbar-merge.sh $P $H "$(cat $R)" 2>&1 | tail -6; exit 0;; *" BLOCKED "*) echo "STOP: all green but BLOCKED"; exit 4;; esac;; esac
  sleep 45
done; echo "DEADLINE"; exit 5
