#!/bin/bash
# union-prune-loop.sh: XO/Captain 2 Dec 07:25 (a). Every 2 min read the tips of main and integration/ExampleOrg-agents (ls-remote);
# when either moved since the last pass, run union-prune.sh. One instance (flock). Log: union/prune-loop.log.
# XO ruling on review M1 (2 Dec 08:4x): a stall stops merges, so the chain is ALSO rebuilt (and relaunched) when one of its rows
# is stuck: a member's union is NONE or CANCELLED (its launch failed, or a row was cleared), or PENDING for over 30 min (the
# chain then checks it is alive: union-dead.sh; at most every 10 min). The marker only advances when the chain run SUCCEEDED
# (exit 0 and a "CHAIN members=" line): a failed run (fetch error, busy, timeout) is retried on the next pass.
# UPL_ONCE=1 (tests): one pass, no sleep; UPL_* override the paths.
set -u; exec </dev/null; U=${UPL_U:-/var/tmp/lane-nine/union}; exec 7>"$U/.prune-loop.lock"; flock -n 7 || { echo already running; exit 0; }
CH=${UPL_CHAIN:-/var/tmp/lane-nine/union-chain.sh}; PR=${UPL_PRUNE:-/var/tmp/lane-nine/union-prune.sh}; ST=${UPL_STATUS:-/var/tmp/lane-nine/union-status.sh}
Q=${UPL_Q:-/var/tmp/example-lane/rr/automerge-queue-int.txt}; M=$U/.prune-loop.last; LOGF=$U/prune-loop.log
QM=${UPL_QM:-/var/tmp/example-lane/rr/automerge-queue.txt}   # XO 3 Dec 01:5x (S8.9): main's queue is chained too (UNION_CHAIN_BRANCH=main)
stuck() { local p h tr sim s; [ -s "$U/chain-integration.txt" ] || [ -s "$U/chain-main.txt" ] || return 1
  while read -r p h tr sim; do [[ "$tr" =~ ^[0-9a-f]{40}$ ]] || continue; s=$(UNION_DIR=$U bash "$ST" "$tr" 2>/dev/null | head -n 1)
    case "$s" in NONE*|CANCELLED*) echo "#$p ${s%% *}"; return 0;;
      PENDING*) [ -n "$(find "$U/$tr" -mmin +30 2>/dev/null)" ] && [ -z "$(find "$U/.prune-loop.deadchk" -mmin -10 2>/dev/null)" ] && { touch "$U/.prune-loop.deadchk"; echo "#$p PENDING over 30 min (liveness check)"; return 0; };;
    esac; done < <(cat "$U/chain-integration.txt" "$U/chain-main.txt" 2>/dev/null); return 1; }   # XO 3 Dec 01:5x: main chained too
while :; do
  if [ -n "${UPL_TIPS:-}" ]; then cur=$UPL_TIPS
  else cur=$(cd /home/reviewer/src/sample_project && timeout 60 git ls-remote origin refs/heads/main refs/heads/integration/ExampleOrg-agents 2>/dev/null | awk '{print $1}' | paste -sd' '); fi
  # XO 2 Dec 07:25 (c): the cumulative chain is rebuilt when a tip OR the integration queue changes, then the prune runs
  [ -n "$cur" ] && cur="$cur $(md5sum < "$Q" | cut -c1-12) $(md5sum < "$QM" 2>/dev/null | cut -c1-12)"; last=$(cat "$M" 2>/dev/null)
  why=; [ -n "$cur" ] && [ "$cur" != "$last" ] && why="tips/queue moved: ${last:-start} -> $cur"
  [ -n "$cur" ] && [ -z "$why" ] && sk=$(stuck) && why="chain row stuck: $sk"
  if [ -n "$why" ]; then echo "$(date -u +%TZ) $why" >> "$LOGF"
    co=$(timeout 900 bash "$CH" 2>&1); crc=$?; echo "$co" >> "$LOGF"
    # main's chain right after (same .chain.lock, so never concurrent with the integration run); before the prune, so the prune
    # keeps its trees. One union per member on main (union-chain.sh forces it). The marker advances only when BOTH succeeded.
    # XO 12 Dec 19:1x AEDT (PR-hour cut, standing ruling): main merges skip the union since rr/automerge.sh a83991d3 (08:10:01Z UNION-SKIP),
    # so main's chain runs OFF (a flag path that never exists: an EMPTY chain-main.txt, no launch). Revert: UPL_MAIN_FLAG=/var/tmp/example-lane/rr/MAIN-CHAIN-ON.
    cm=$(UNION_MAIN_FLAG=${UPL_MAIN_FLAG:-/var/tmp/lane-nine/union/MAIN-CHAIN-OFF-unionskip-NEVER-CREATE} UNION_CHAIN_BRANCH=main UNION_BATCH_N=0 timeout 900 bash "$CH" 2>&1); cmrc=$?; sed 's/^/[main] /' <<< "$cm" >> "$LOGF"
    timeout 900 bash "$PR" >> "$LOGF" 2>&1
    if [ $crc = 0 ] && grep -q '^CHAIN members=' <<< "$co" && [ $cmrc = 0 ] && grep -q '^CHAIN members=' <<< "$cm"; then echo "$cur" > "$M"
    else echo "$(date -u +%TZ) chain run FAILED (int rc=$crc: $(tail -n 1 <<< "$co" | cut -c1-80); main rc=$cmrc: $(tail -n 1 <<< "$cm" | cut -c1-80)): marker not advanced, retried next pass" >> "$LOGF"; fi; fi
  [ -n "${UPL_ONCE:-}" ] && exit 0; sleep 120; done
