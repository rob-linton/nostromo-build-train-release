#!/bin/bash
# union-prune.sh [--dry]: XO/Captain 2 Dec 07:25 (a). When a branch tip moves, a union row whose tree is no longer ANY queued
# change's merge result is cancelled: a waiting row at once (ec2-cancel-queued.sh), a running one too (ec2-stop-started.sh); its
# status file becomes "CANCELLED <tag> <M> ... tree-not-queued" (a later need of that tree relaunches it, as for any non-PASS).
# Kept: every finished row (its tree-keyed result stays), every post-merge TIP-CHECK (l9uniontip*: all of them, not only the
# current tip's: a landed tree's check is never dropped), and every row whose tree IS a queued merge result: for each queue line
# "<PR> <head40> <target>" the tree of `git merge-tree --write-tree origin/<target> <head>` (the runners' sim tree).
# Every cancel is logged in union/prune.log with its tree. --dry prints the decisions and changes nothing.
set -u; exec </dev/null
G=${UNION_G:-/home/reviewer/src/sample_project}; U=${UNION_DIR:-/var/tmp/lane-nine/union}; RR=${UNION_RR:-/var/tmp/example-lane/rr}
DRY=0; [ "${1:-}" = --dry ] && DRY=1; LOG=$U/prune.log; now=$(date -u +%FT%TZ)
exec 8>"$U/.prune.lock"; flock -n 8 || { echo "PRUNE-BUSY"; exit 0; }
# (review MED-3) never prune while union-chain.sh is launching: its new rows are written to chain-integration.txt only at its end
exec 9>"$U/.chain.lock"; flock -w 900 9 || { echo "PRUNE-WAIT chain busy 900 s: nothing cancelled"; exit 0; }
cd "$G" || exit 2; git fetch -q origin main integration/ExampleOrg-agents || { echo "PRUNE-ERROR fetch: nothing cancelled"; exit 2; }
declare -A keep; nq=0
for q in "$RR/automerge-queue.txt" "$RR/automerge-queue-int.txt"; do [ -f "$q" ] || continue
  while read -r p h t _; do [[ "$p" =~ ^[0-9]+$ && "$h" =~ ^[0-9a-f]{40}$ && -n "${t:-}" ]] || continue
    tip=$(git rev-parse -q --verify "origin/$t^{commit}") || { echo "PRUNE-ERROR no origin/$t: nothing cancelled"; exit 2; }
    git cat-file -e "$h^{commit}" 2>/dev/null || git fetch -q origin "+refs/pull/$p/head:refs/l9/pr$p" </dev/null 2>/dev/null   # XO 3 Dec (MAJOR): no helper in a `while read ... < file` loop may read its stdin
    git cat-file -e "$h^{commit}" 2>/dev/null || { echo "PRUNE-ERROR cannot read #$p head ${h:0:8}: nothing cancelled"; exit 2; }
    # XO 2 Dec 08:01 (2): one live union row per queued change per tip. A change the chain covers keeps only its chained
    # tree (added below); its per-change tree is not kept (for the chain's first member the two are the same tree).
    cat "$U/chain-integration.txt" "$U/chain-main.txt" 2>/dev/null | awk -v p="$p" -v h="$h" '$1 == p && $2 == h {f=1} END {exit !f}' && { nq=$((nq + 1)); continue; }   # XO 3 Dec 01:5x: main is chained too
    tr=$(git merge-tree --write-tree "$tip" "$h" 2>/dev/null | head -n 1); [[ "$tr" =~ ^[0-9a-f]{40}$ ]] && { keep[$tr]=$p; nq=$((nq + 1)); }
  done < "$q"; done
# XO 2 Dec 07:25 (c): the cumulative (chained) trees of union-chain.sh are queued merge results too
for cf in "$U/chain-integration.txt" "$U/chain-main.txt"; do [ -s "$cf" ] || continue   # XO 3 Dec 01:5x: main's chain file too
  while read -r p h tr sim; do [[ "$tr" =~ ^[0-9a-f]{40}$ ]] && keep[$tr]=$p; done < "$cf"; done
n=0; c=0
for f in "$U"/*; do b=${f##*/}; [[ "$b" =~ ^[0-9a-f]{40}$ ]] || continue
  read -r st tag M rest < "$f" || continue; [ "$st" = PENDING ] || continue
  case "$tag" in l9uniontip*|l9unionforeign*) continue;; esac
  [ -n "${keep[$b]:-}" ] && continue
  n=$((n + 1)); o=$(bash "$RR/poll-detached.sh" "$tag" 400 2>/dev/null)
  if grep -q '^DETACHED-END' <<< "$o"; then echo "KEEP-FINISHED $b $tag (ended; union-status grades it)"; continue; fi
  if [ $DRY = 1 ]; then echo "WOULD-CANCEL $b $tag $(grep -q 'REMOTE-RUN START' <<< "$o" && echo running || echo waiting)"; continue; fi
  if grep -q 'REMOTE-RUN START' <<< "$o"; then how=stopped; r=$(bash "$RR/ec2-stop-started.sh" "$tag" union-tree-not-queued 2>&1 | tail -n 1)
  else how=cancelled; r=$(L6_CANCEL_REASON=union-tree-not-queued bash "$RR/ec2-cancel-queued.sh" "$tag" 2>&1 | tail -n 1)
    # XO 2 Dec 08:01 (1): a row that waited in its slot queue and started between the poll and the cancel is refused
    # "already started" by the cancel tool: stop it the same way as any running row
    case "$r" in *"already started"*) how=stopped; r=$(bash "$RR/ec2-stop-started.sh" "$tag" union-tree-not-queued 2>&1 | tail -n 1);; esac; fi
  case "$r" in *REFUSE*|*rror*|'') echo "$now CANCEL-FAILED $b $tag $how: ${r:0:120}" | tee -a "$LOG"; continue;; esac
  echo "CANCELLED $tag $M $rest tree-not-queued $now" > "$f"; c=$((c + 1)); echo "$now CANCEL $b $tag $how (tree not a queued merge result)" | tee -a "$LOG"
done
# XO 2 Dec 08:25 (3a): a cancel can lose the race to the start (l9unionc15120-b8a26f94-s held S 26 min after its CANCELLED).
# Re-check every row CANCELLED in the last 3 h: one that started and has not ended is stopped.
rs=0; for f in $(find "$U" -maxdepth 1 -regextype posix-extended -regex '.*/[0-9a-f]{40}' -mmin -180 2>/dev/null); do
  read -r st tag rest < "$f" || continue; [ "$st" = CANCELLED ] || continue; case "$tag" in l9uniontip*|l9unionforeign*) continue;; esac
  grep -qx "$tag" "$U/.restopped" 2>/dev/null && continue   # (review LOW-4) one try per tag
  # (review HIGH-2) the raced shape is START, then the cancel tool's NOT-RUN stamp, and no DETACHED-END: still running
  o=$(bash "$RR/poll-detached.sh" "$tag" 100000 2>/dev/null); grep -q 'REMOTE-RUN START' <<< "$o" || continue; grep -q '^DETACHED-END' <<< "$o" && continue
  [ $DRY = 1 ] && { echo "WOULD-STOP cancelled-but-started $tag"; continue; }
  r=$(L6_STOP_RACED=1 bash "$RR/ec2-stop-started.sh" "$tag" cancelled-but-started 2>&1 | tail -n 1); echo "$tag" >> "$U/.restopped"
  case "$r" in STOPPED*) rs=$((rs + 1)); echo "$now STOP-CANCELLED-STARTED ${f##*/} $tag: ${r:0:100}" | tee -a "$LOG";;
    *) echo "$now STOP-FAILED ${f##*/} $tag: ${r:0:120}" | tee -a "$LOG";; esac; done
echo "PRUNE $now queued-trees=$nq stale-pending=$n cancelled=$c restopped=$rs$([ $DRY = 1 ] && echo ' (dry)')"
