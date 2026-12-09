#!/bin/bash
# cut39-status.sh (L9, 9 Dec, XO via observer ruling): release-39 sign status. Prints one line per 39 PR
# (MERGED / CLOSED / SIGNED = gated-ok receipt at its CURRENT head / UNSIGNED), then a verdict:
#   PICKER-CALL-NOW  every non-shared-PC 39 item is MERGED or SIGNED while one of #86147 #86148 #86149 #86151 is not
#   WAITING          some other 39 item is still unsigned
# The 39 list = PR numbers on class-release.txt lines that mention 39, plus the four shared-PC PRs. Read-only.
set -u
RR=/var/tmp/example-lane/rr; GO=/var/tmp/example-lane/gated-ok
SHARED="16147 16148 16149 16151"
LIST=$( { grep -v '^#' $RR/class-release.txt | grep -iE '\b39\b' | grep -oE '#[0-9]{5}|^[0-9]{5}' | tr -d '#'; echo $SHARED | tr ' ' '\n'; } | sort -u)
other_open=0; shared_open=0
for p in $LIST; do
  j=$(gh pr view $p -R ExampleOrg/sample_project --json state,headRefOid -q '.state+" "+.headRefOid' 2>/dev/null </dev/null) || j="ERR -"
  st=${j%% *}; h=${j#* }
  case "$st" in
    MERGED) s=MERGED;;
    CLOSED) s=CLOSED;;
    OPEN) if [ -e "$GO/$h" ]; then s=SIGNED; else s=UNSIGNED; fi;;
    *) s="UNKNOWN($st)";;
  esac
  sh=""; case " $SHARED " in *" $p "*) sh=" [shared-PC]";; esac
  echo "#$p ${h:0:8} $s$sh"
  if [ "$s" = UNSIGNED ] || [ "${s#UNKNOWN}" != "$s" ]; then
    if [ -n "$sh" ]; then shared_open=$((shared_open+1)); else other_open=$((other_open+1)); fi
  fi
done
if [ $other_open -eq 0 ] && [ $shared_open -gt 0 ]; then echo "VERDICT PICKER-CALL-NOW (all other 39 items merged/signed; $shared_open shared-PC PR(s) unsigned)"
elif [ $other_open -eq 0 ]; then echo "VERDICT ALL-39-SIGNED (shared-PC included)"
else echo "VERDICT WAITING ($other_open other 39 item(s) unsigned, $shared_open shared-PC unsigned)"; fi
