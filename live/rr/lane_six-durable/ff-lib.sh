#!/bin/bash
# L6: ff helper (24 Dec): push FF, then restore the READY state the PR had before (push-existing.sh undoes READY).
set -u; cd /home/reviewer/src/sample_project6; TS=$(date -u +%H%M%S); X=/var/tmp/xo-handoff; G=/var/tmp/l2-b28/gp
kw(){ echo "kw=$(grep -cP '\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\b[*_: \t]*#[0-9]+' $1) em=$(grep -c '—' $1)"; }
ff(){ local p=$1 b=$2 Hp=$3; local wd=$(gh pr view $1 -R ExampleOrg/sample_project --json isDraft -q .isDraft); git bundle verify -q $b >/dev/null 2>&1 || { echo "#$p BAD"; return; }
  local line=$(git bundle list-heads $b | awk -v h=$Hp 'index($1,h)==1' | head -n1); local H=${line%% *} ref=${line#* }; [ -n "$H" ] || { echo "#$p NO-HEAD"; return; }
  git fetch -q --no-write-fetch-head $b "+$ref:refs/l2sim/x6-p$p" || return
  local C=$(gh pr view $p -R ExampleOrg/sample_project --json headRefOid -q .headRefOid)
  git merge-base --is-ancestor $C $H || { echo "#$p NOT-FF ${C:0:8}->${H:0:8}"; return; }
  echo "#$p ${C:0:8}->${H:0:8} n=$(git rev-list --count $C..$H) ai=$(git log --format=%B $C..$H | grep -ciE 'co-authored|anthropic')"
  local BB=/var/tmp/l6rd/B-$p-$TS.bundle; git bundle create -q $BB refs/l2sim/x6-p$p ^$C
  timeout 280 bash /tmp/lane_six/push-existing.sh $p $H $C $BB 2>&1 | grep -E 'CONFLICT|PUSHED|FAIL' | tail -n 2
  [ "$wd" = false ] && gh pr ready $p -R ExampleOrg/sample_project >/dev/null 2>&1; gh pr view $p -R ExampleOrg/sample_project --json headRefOid,isDraft -q "[\"$p\",.headRefOid[0:8],.isDraft]|@tsv"; }
