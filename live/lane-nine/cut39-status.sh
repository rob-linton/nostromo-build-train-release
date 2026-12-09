#!/bin/bash
# cut39-status.sh (L9, 9 Dec, XO via observer ruling): release-39 sign status. Prints one line per 39 PR
# (MERGED / CLOSED / SIGNED = gated-ok receipt at its CURRENT head / UNSIGNED), then a verdict:
#   PICKER-CALL-NOW  every non-shared-PC, non-optional 39 item is MERGED or SIGNED while one of #86147 #86148 #86149 #86151 is not
#   WAITING          some other required 39 item is still unsigned (or not yet numbered: PENDING)
# The 39 list = cut39-list.txt (the XO-ruled set, 9 Dec ~10:45Z; was derived from class-release.txt). Read-only.
set -u
RR=/var/tmp/example-lane/rr; GO=/var/tmp/example-lane/gated-ok; LF=/var/tmp/lane-nine/cut39-list.txt
SHARED="16147 16148 16149 16151"
other_open=0; shared_open=0; opt_open=0
while read -r a b rest; do
  case "$a" in ''|'#'*) continue;; esac
  if [ "$a" = PENDING ]; then echo "PENDING $b (no PR number yet) UNSIGNED"; other_open=$((other_open+1)); continue; fi
  if [ "$a" = PENDING-OPTIONAL ]; then echo "PENDING $b (no PR number yet) [optional]"; continue; fi
  p=$a; opt=""; [ "${b:-}" = optional ] && opt=" [optional]"
  j=$(gh pr view $p -R ExampleOrg/sample_project --json state,headRefOid -q '.state+" "+.headRefOid' 2>/dev/null </dev/null) || j="ERR -"
  st=${j%% *}; h=${j#* }
  case "$st" in
    MERGED) s=MERGED;;
    CLOSED) s=CLOSED;;
    OPEN) if [ -e "$GO/$h" ]; then s=SIGNED; else s=UNSIGNED; fi;;
    *) s="UNKNOWN($st)";;
  esac
  sh=""; case " $SHARED " in *" $p "*) sh=" [shared-PC]";; esac
  echo "#$p ${h:0:8} $s$sh$opt"
  if [ "$s" = UNSIGNED ] || [ "${s#UNKNOWN}" != "$s" ]; then
    if [ -n "$sh" ]; then shared_open=$((shared_open+1)); elif [ -n "$opt" ]; then opt_open=$((opt_open+1)); else other_open=$((other_open+1)); fi
  fi
done < "$LF"
if [ $other_open -eq 0 ] && [ $shared_open -gt 0 ]; then echo "VERDICT PICKER-CALL-NOW (all other required 39 items merged/signed; $shared_open shared-PC PR(s) unsigned; $opt_open optional unsigned)"
elif [ $other_open -eq 0 ]; then echo "VERDICT ALL-39-SIGNED (shared-PC included; $opt_open optional unsigned)"
else echo "VERDICT WAITING ($other_open other required 39 item(s) unsigned, $shared_open shared-PC unsigned, $opt_open optional unsigned)"; fi
