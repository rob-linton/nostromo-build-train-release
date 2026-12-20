#!/bin/bash
# L9 15 Dec REVIEW-VERDICT watchdog: one line per PR/head that the signer has held ONLY for L9's verdict for 15+ minutes and is
# still that PR's live head. Run under L9's Monitor; L9 relays each line to the XO. Re-paged every 30 minutes while it waits.
W=${RV_WAIT:-/var/tmp/lane-nine/review-verdict-wait.tsv}; S=${RV_SEEN:-/var/tmp/l9-review/rv-paged.tsv}; touch "$S"
# XO 20 Dec (a): a PR/head listed in rv-not-waiting.txt ("<PR> <head40> <why>") is not a real wait (it waits on another PR or a
# restack, not on L9's read): never paged. Lines expire with the head (an exact head40 match only).
N=${RV_NOT_WAITING:-/var/tmp/lane-nine/rv-not-waiting.txt}
while true; do
  now=$(date -u +%s)
  if [ -r "$W" ]; then
    while IFS=$'\t' read -r -u 3 p h t e; do
      [[ "$p" =~ ^[0-9]+$ && "$h" =~ ^[0-9a-f]{40}$ && "$e" =~ ^[0-9]+$ ]] || { echo "RV-WATCHDOG malformed wait line: $p"; continue; }
      age=$(( (now - e) / 60 )); [ $age -ge 15 ] || continue
      [ -r "$N" ] && awk -v p="$p" -v h="$h" '$1==p && $2==h {f=1} END {exit !f}' "$N" && continue
      last=$(awk -F'\t' -v p="$p" -v h="$h" '$1==p && $2==h {x=$3} END {print x+0}' "$S")
      [ $(( now - last )) -ge 1800 ] || continue
      live=$(timeout 60 gh pr view "$p" -R ExampleOrg/sample_project --json headRefOid,state -q '.state+" "+.headRefOid' </dev/null 2>/dev/null)
      [ "$live" = "OPEN $h" ] || continue
      echo "RV-PAGE #$p ${h:0:8} would SIGN but for L9's verdict: waiting ${age} min (since $t)"
      printf '%s\t%s\t%s\n' "$p" "$h" "$now" >> "$S"
    done 3< "$W"
  fi
  sleep 60
done
