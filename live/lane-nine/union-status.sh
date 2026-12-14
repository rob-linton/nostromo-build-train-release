#!/bin/bash
# union-status.sh <tree40>: grade the union check of a merged tree. Prints NONE | PENDING <tag> ... | PASS <tag> | FAIL <tag> <first red step>.
# A union row that ended with no step (disk guard, cancel) never ran: its status is cleared (NONE) so the runner re-launches it.
set -u; U=${UNION_DIR:-/var/tmp/lane-nine/union}; POLL=${UNION_POLL:-/var/tmp/example-lane/rr/poll-detached.sh}; T=$1
# L9 4 Dec (XO GO, #85378 MAJOR: an already-merged member's union PASS on the same tree, with a smaller plan, merged #85378).
# UNION_FOR=<PR>: a PASS counts only for the PR it names: its " for=#N" field, else the PR in its row tag (l9union[c|tip]<N>...).
# Any other PASS prints "FOREIGN ..." (no reader takes it for a pass; the chain and the runner then launch this PR's own row).
# FAIL/HOLD/PENDING/NONE are printed as they are. Without UNION_FOR the output is unchanged.
if [ -n "${UNION_FOR:-}" ]; then o=$(UNION_FOR= bash "$0" "$@"); case "$o" in PASS*)
    f=$(grep -oE ' for=#[0-9]+' <<< "$o" | head -n 1 | tr -dc 0-9); [ -n "$f" ] || f=$(awk 'NR == 1 {print $2}' <<< "$o" | sed -nE 's/^l9union(tip|c)?([0-9]+).*/\2/p')
    [ "$f" = "$UNION_FOR" ] || { echo "FOREIGN for=#${f:-none} not #$UNION_FOR: $o"; exit 0; };;
  # L9 9 Dec (XO + observer, docs-only union carry): no PASS of its own on this tree (NONE, or a union still PENDING) and the
  # caller names the PR's head (UNION_CARRY_HEAD, automerge main only) -> union-carry.sh may credit this PR's own PASS from an
  # older merged tree when the trees differ only in paths union-check.sh drops. FAIL/HOLD/WAITING/FOREIGN never carry.
  NONE*|PENDING*) if [[ "${UNION_CARRY_HEAD:-}" =~ ^[0-9a-f]{40}$ ]] && c=$(bash "$(dirname "$0")/union-carry.sh" "$UNION_FOR" "$1" "$UNION_CARRY_HEAD" 2>/dev/null </dev/null) && [[ "$c" == "PASS l9union"*" CARRY from "* ]]; then echo "$c"; exit 0; fi;; esac; echo "$o"; exit 0; fi
st=$(cat "$U/$T" 2>/dev/null) || { echo NONE; exit 0; }
case "$st" in
  PENDING*) tag=$(echo "$st" | awk '{print $2}'); o=$(bash "$POLL" "$tag" "${UNION_POLL_LINES:-1000000}" 2>/dev/null </dev/null)   # L9 14 Dec (XO minute, observer first): the WHOLE log, not a 6000-line tail (#86447 union: 6816 lines, 2 early step lines lost, false "incomplete 24/26")
    echo "$o" | grep -q '^DETACHED-END' || { echo "$st"; exit 0; }
    steps=$(echo "$o" | grep -E '^== rc=')
    [ -n "$steps" ] || { rm -f "$U/$T"; echo NONE; exit 0; }
    # review HIGH 1: a row that died partway is not a PASS. PASS needs DETACHED-END rc=0 AND every planned step (from the
    # PENDING line's crates=/tools=/chat=/fe= plan) to have printed; an incomplete row with no red step is cleared (re-launch).
    erc=$(echo "$o" | grep -m1 -oE '^DETACHED-END rc=[0-9]+' | cut -d= -f2); want=$(echo "$st" | awk '
      { for (i=1;i<=NF;i++) { if ($i ~ /^crates=\[/) { cr=$i; j=i; while (cr !~ /\]$/ && j<NF) { j++; cr=cr" "$j } if (cr ~ /\[.+\]/ && !rs) n+=2 ; plan=1 }
          if ($i ~ /^rsteps=[0-9]+$/) { r=substr($i,8)+0; if (cr ~ /\[.+\]/) n-=2; n+=r; rs=1 }
          if ($i ~ /^tools=\[/) { tl=$i; j=i; while (tl !~ /\]$/ && j<NF) { j++; tl=tl" "$j } gsub(/^tools=\[|\]$/,"",tl); n+=split(tl,a," ") }
          if ($i ~ /^gated=\[/) { gg=$i; j=i; while (gg !~ /\]$/ && j<NF) { j++; gg=gg" "$j } gsub(/^gated=\[|\]$/,"",gg); if (gg != "") n+=split(gg,b,";") }
          if ($i ~ /^chat=1/) n++; if ($i ~ /^fe=1/) n++; if ($i ~ /^cg=[0-9]+$/) n+=substr($i,4); if ($i ~ /^cwt=1$/) n++ } }
      END { print (plan ? n : -1) }')
    got=$(echo "$steps" | grep -c '^== rc=')
    if echo "$steps" | grep -vq '^== rc=0 '; then
      # XO/Captain 2 Dec 06:24: a red step whose control is GREEN on this branch = FAIL (the change); a red step whose control
      # is not green yet = HOLD (never a pass, until the control proves the red is the change or the gate).
      br=$(echo "$st" | grep -oE 'branch=[a-z]+' | cut -d= -f2); red=$(echo "$steps" | grep -v '^== rc=0 ' | awk '{print $3}')
      fail=; hold=; for s in $red; do c=$(UNION_DIR=$U bash "$(dirname "$0")/union-ctl.sh" state "${br:-integration}" "$s" 2>/dev/null)
        if [ "$c" = GREEN ]; then fail="$fail $s"; else hold="$hold $s($c)"; fi; done
      if [ -n "$fail" ]; then echo "FAIL $tag red:${fail} (control GREEN on ${br:-?})" > "$U/$T"; else echo "HOLD $tag red:${hold} (control not green on ${br:-?}: held, never passed)" > "$U/$T"; fi
    elif [ "$erc" != 0 ] || { [ "$want" -ge 0 ] && [ "$got" -lt "$want" ]; }; then rm -f "$U/$T"; echo "NONE (incomplete $tag: end rc=${erc:-?} steps $got/$want)"; exit 0
    else echo "PASS $tag" > "$U/$T"; fi
    cat "$U/$T";;
  # L6 6 Dec (L9 review of the integration union waiter): a WAITING mark counts only while its waiter unit runs; a mark whose
  # waiter died (kill, reboot) prints NONE for every reader (chain, runner, post-poll), so the tree is relaunched and re-armed.
  WAITING*) if systemctl --user is-active -q "l9-uwait-${T:0:12}"; then echo "$st"; else echo "NONE (stale WAITING: its waiter unit l9-uwait-${T:0:12} is gone)"; fi;;
  *) echo "$st";;
esac
