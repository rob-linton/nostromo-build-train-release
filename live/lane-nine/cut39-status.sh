#!/bin/bash
# cut39-status.sh (L9, 9 Dec, XO via observer ruling): release-39 sign status. Prints one line per 39 PR
# (MERGED / CLOSED / SIGNED = gated-ok receipt at its CURRENT head / UNSIGNED), then a verdict:
#   PICKER-CALL-NOW  every non-shared-PC, non-optional 39 item is MERGED or SIGNED while one of #86147 #86148 #86149 #86151 is not
#   WAITING          some other required 39 item is still unsigned (or not yet numbered: PENDING)
# A SIGNED PR also shows QUEUED (it has a line in rr/automerge-queue.txt) or NOT-QUEUED (signed but the merge loop will not
# take it: CONFLICTING, a chain, a hold...; XO 9 Dec, -54 sweep on #86118). The verdict still counts SIGNED (observer rule).
# The 39 list = cut39-list.txt (the XO-ruled set, 9 Dec ~10:45Z; was derived from class-release.txt). Read-only.
set -u
RR=/var/tmp/example-lane/rr; GO=/var/tmp/example-lane/gated-ok; LF=/var/tmp/lane-nine/cut39-list.txt
SHARED="16147 16148 16149 16151"
other_open=0; shared_open=0; opt_open=0; notq=0; merged_main=0; folded=0
# XO 9 Dec 15:1xZ: a PR folded into another (fast-forward of its stack base) shows MERGED on GitHub but is NOT on main.
# cut39-list.txt keeps it as a comment line "# <PR> folded into #<host> ..."; print it FOLDED, never MERGED. Merge counts: main only.
QL=$(grep -v '^[[:space:]]*#' $RR/automerge-queue.txt 2>/dev/null | awk 'NF{print $1}' | tr -d '#' | sort -u)
while read -r a b rest; do
  if [ "$a" = '#' ] && [[ "${b:-}" =~ ^[0-9]+$ ]] && [[ "$rest" =~ ^folded\ into\ \#([0-9]+) ]]; then
    echo "#$b FOLDED into #${BASH_REMATCH[1]} (not merged on main; counted once as #${BASH_REMATCH[1]})"; folded=$((folded+1)); continue; fi
  case "$a" in ''|'#'*) continue;; esac
  if [ "$a" = PENDING ]; then echo "PENDING $b (no PR number yet) UNSIGNED"; other_open=$((other_open+1)); continue; fi
  if [ "$a" = PENDING-OPTIONAL ]; then echo "PENDING $b (no PR number yet) [optional]"; continue; fi
  p=$a; opt=""; [ "${b:-}" = optional ] && opt=" [optional]"
  j=$(gh pr view $p -R ExampleOrg/sample_project --json state,headRefOid,baseRefName -q '.state+" "+.headRefOid+" "+.baseRefName' 2>/dev/null </dev/null) || j="ERR -"
  st=${j%% *}; h=${j#* }; base=${h#* }; h=${h%% *}; [ "$base" = "$h" ] && base=
  case "$st" in
    MERGED) if [ "$base" = main ]; then s=MERGED; merged_main=$((merged_main+1)); else s="UNKNOWN(MERGED-INTO-${base:-?}: not on main)"; fi;;
    CLOSED) s=CLOSED;;
    OPEN) if [ -e "$GO/$h" ]; then s=SIGNED; else s=UNSIGNED; fi;;
    *) s="UNKNOWN($st)";;
  esac
  if [ "$s" = SIGNED ]; then if grep -qx "$p" <<<"$QL"; then s="SIGNED QUEUED"; else s="SIGNED NOT-QUEUED"; notq=$((notq+1)); fi; fi
  sh=""; case " $SHARED " in *" $p "*) sh=" [shared-PC]";; esac
  echo "#$p ${h:0:8} $s$sh$opt"
  if [ "$s" = UNSIGNED ] || [ "${s#UNKNOWN}" != "$s" ]; then
    if [ -n "$sh" ]; then shared_open=$((shared_open+1)); elif [ -n "$opt" ]; then opt_open=$((opt_open+1)); else other_open=$((other_open+1)); fi
  fi
done < "$LF"
echo "SIGNED-NOT-QUEUED: $notq"
echo "MERGED-ON-MAIN: $merged_main  FOLDED: $folded"
if [ $other_open -eq 0 ] && [ $shared_open -gt 0 ]; then echo "VERDICT PICKER-CALL-NOW (all other required 39 items merged/signed; $shared_open shared-PC PR(s) unsigned; $opt_open optional unsigned)"
elif [ $other_open -eq 0 ]; then echo "VERDICT ALL-39-SIGNED (shared-PC included; $opt_open optional unsigned)"
else echo "VERDICT WAITING ($other_open other required 39 item(s) unsigned, $shared_open shared-PC unsigned, $opt_open optional unsigned)"; fi
