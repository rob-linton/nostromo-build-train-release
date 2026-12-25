#!/bin/bash
# arm-slow.sh <head40> <note>: arm-mint-any.sh for a loaded box: one gate run at a time (flock), 15 min for the gates, then waits for an open PR at that head and files CLEAN.
HC=${PR_HEADS:-/var/tmp/example-lane/rr/pr-heads.tsv}   # A278 (25 Dec 2026): the open PRs and their heads, written each minute by train-headcache: no GitHub call per round
cd /var/tmp/l9-review; H=$1; N=$2; L=/tmp/cg-am-${H:0:8}.log
[[ $H =~ ^[0-9a-f]{40}$ ]] && [ ${#N} -le 300 ] || { echo "REFUSED note=${#N}"; exit 2; }
grep -q '^CLEANGATES .* PASS' "$L" 2>/dev/null || ( flock 8; timeout 900 bash cleangates.sh "$H" >"$L" 2>&1 </dev/null ) 8>/tmp/arm-slow.lock
red=$(grep -E '^rc=[1-9]' "$L" | grep -v 'structlit2'); miss=$(grep MISSING "$L" | grep -v 'MISSING MintRequest\.app_card ')
grep -q '^CLEANGATES ' "$L" && [ -z "$red" ] && [ -z "$miss" ] || { echo "NOT ARMED: gates: $red $miss"; exit 1; }
echo "GATES OK ${H:0:8}"
for i in $(seq 1 150); do
  P=$(awk -F'\t' -v h="$H" '$2==h{print $1; exit}' "$HC" 2>/dev/null)
  [ -n "$P" ] && { cd /var/tmp/lane-nine; python3 verdict.py "$P" "$H" CLEAN "$N" </dev/null; exit; }
  sleep 45
done; echo "EXPIRED $H"
