#!/bin/bash
# watch-run.sh <run-id> <known-red-regex>: wait until the run completes OR a job other than the known red fails; print job states.
R=ExampleOrg/sample_project; id=$1; known="$2"
for i in $(seq 1 150); do
  j=$(gh run view $id -R $R --json status,jobs -q '.status+"\n"+([.jobs[]|"\(.name)=\(.conclusion // .status)"]|join("\n"))' 2>/dev/null)
  st=$(echo "$j" | head -1); newred=$(echo "$j" | tail -n +2 | grep -E "=(failure|cancelled|timed_out)$" | grep -v -E "$known")
  if [ -n "$newred" ] || [ "$st" = completed ]; then echo "$(date -u +%TZ) status=$st"; echo "$j" | tail -n +2; [ -n "$newred" ] && { echo "NEW-RED:"; echo "$newred"; exit 2; }; exit 0; fi
  sleep 60
done; echo DEADLINE; exit 5
