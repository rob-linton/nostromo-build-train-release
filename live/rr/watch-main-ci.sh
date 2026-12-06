#!/bin/bash
# watch-main-ci.sh <after-iso>: wait for the first ci.yml run on main created after <after-iso> (schedule or dispatch), then for it to finish; print every job's conclusion; exit 0 green, 2 red.
A="$1"; R=ExampleOrg/sample_project
for i in $(seq 1 120); do
  id=$(gh run list -R $R --workflow ci.yml --branch main --limit 10 --json databaseId,createdAt,event,headSha -q "[.[]|select(.createdAt > \"$A\")]|sort_by(.createdAt)|.[0]|select(. != null)|\"\(.databaseId) \(.event) \(.headSha[0:8]) \(.createdAt)\"" 2>/dev/null)
  case "$id" in [0-9]*) break;; esac; sleep 60
done
case "$id" in [0-9]*) ;; *) echo "NO RUN after $A"; exit 5;; esac
echo "RUN $id"; rid=${id%% *}
for i in $(seq 1 150); do s=$(gh run view $rid -R $R --json status -q .status); [ "$s" = completed ] && break; sleep 60; done
gh run view $rid -R $R --json conclusion,jobs -q '"CONCLUSION "+.conclusion, (.jobs[]|"  "+.name+"="+(.conclusion//.status))'
gh run view $rid -R $R --json jobs -q '[.jobs[]|select(.conclusion!="success" and .conclusion!="skipped" and .conclusion!="neutral")]|length' | grep -qx 0 && exit 0 || exit 2
