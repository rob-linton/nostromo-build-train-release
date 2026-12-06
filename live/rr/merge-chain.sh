#!/bin/bash
# merge-chain.sh <order-heads-file> <start-main-40hex> [--go]
# File lines: <pr> <expected-tree> <head-sha> <base-at-register>.
# One PR at a time through merge-b1.sh (the merge bar). Before each merge: base must be main
# (waits up to 5 min for GitHub's auto-retarget of a stacked PR) and mergeable must not be UNKNOWN.
# After each merge: main's tree must equal the expected tree, or STOP. Without --go: prints the plan only.
# READY (XO 29 Nov): with --go, T2_RUN=<train2-union-...Z> is required, and every PR needs the daemon's own journal line
# "READY: #<pr> at <exact head> (green in run <T2_RUN>" before merge-b1 is called; no such line = STOP NO-READY.
# A stacked PR gets its READY only after GitHub retargets it, so the check sits inside the wait loop. MC_WAIT_N=polls (10 s).
# --ready-check <run> <pr> <head>: print READY-OK or NO-READY for one PR and exit (test hook; reads the same journal).
# The decision is ready_eval.py: anchored READY form only, and NO-READY on any later WITHDRAWN / RED / SPLIT line for the PR.
set -u
D6=/var/tmp/poc-l6-daemon-aws
journal(){ # the daemon's own journal (MC_JOURNAL_FILE: a fixture file, for tests only)
  if [ -n "${MC_JOURNAL_FILE:-}" ]; then cat "$MC_JOURNAL_FILE"; return; fi
  SSH_AUTH_SOCK=/nonexistent/review/disabled-agent timeout 60 ssh -o UserKnownHostsFile=$D6/known-hosts.pin -o BatchMode=yes \
    contact-29366a@example.invalid "journalctl --user -u train2-daemon --since '-24h' --no-pager -o cat" </dev/null 2>/dev/null; }
ready_seen(){ # $1 pr, $2 head, $3 run: 0 only if ready_eval.py says READY-OK (anchored READY line, no later WITHDRAWN/RED/SPLIT)
  local o; o=$(journal | python3 /var/tmp/example-lane/rr/ready_eval.py "$1" "$2" "$3"); RDY_WHY=$o; [ "$o" = READY-OK ]; }
if [ "${1:-}" = --ready-check ]; then ready_seen "$3" "$4" "$2" && echo "READY-OK #$3 ${4:0:12} $2" || echo "NO-READY #$3 ${4:0:12} $2: $RDY_WHY"; exit 0; fi
F=$1; M=$2; GO=${3:-}
R=ExampleOrg/sample_project; WT=/var/tmp/l6-gate-wt; RR=/var/tmp/example-lane/rr
[ ${#M} = 40 ] || { echo "STOP: start main must be 40 hex"; exit 2; }
if [ "$GO" = --go ]; then [[ "${T2_RUN:-}" =~ ^train2-union-[0-9]{8}T[0-9]{6}Z$ ]] || { echo "STOP: --go needs T2_RUN=<train2-union-YYYYMMDDTHHMMSSZ>"; exit 2; }; fi
while read -r p t h b; do
  [ -z "$p" ] && continue
  if [ "$GO" != --go ]; then echo "PLAN #$p head=${h:0:12} expect-tree=${t:0:12} on main ${M:0:12}"; M=PLAN-NEXT; continue; fi
  rd=no
  for i in $(seq 1 ${MC_WAIT_N:-30}); do
    j=$(gh pr view "$p" -R $R --json baseRefName,mergeable,headRefOid --jq '"\(.baseRefName) \(.mergeable) \(.headRefOid)"')
    set -- $j
    if [ "$1" = main ] && [ "$2" != UNKNOWN ]; then ready_seen "$p" "$h" "$T2_RUN" && { rd=yes; break; }; fi
    echo "$(date -u +%TZ) WAIT #$p base=$1 mergeable=$2 ready=$rd"; timeout 10 tail -f /dev/null 2>/dev/null
  done
  [ "$rd" = yes ] || { echo "STOP NO-READY #$p: head ${h:0:12} run $T2_RUN: ${RDY_WHY:-not checked}"; exit 6; }
  [ "$1" = main ] || { echo "STOP #$p base still $1"; exit 3; }
  [ "$2" = MERGEABLE ] || { echo "STOP #$p mergeable=$2"; exit 3; }
  [ "$3" = "$h" ] || { echo "STOP #$p head moved $3 != $h"; exit 3; }
  out=$(timeout 280 bash $RR/merge-b1.sh "$M" "$p:$h" </dev/null 2>&1); echo "$out" | tail -n 4
  nm=$(echo "$out" | sed -n 's/^DONE main=\([0-9a-f]\{40\}\).*/\1/p')
  [ ${#nm} = 40 ] && [ "$nm" != "$M" ] || { echo "STOP #$p merge-b1 did not move main"; exit 4; }
  git -C $WT fetch -q origin main
  lr=$(git ls-remote https://github.com/$R refs/heads/main | cut -f1)
  [ "$lr" = "$nm" ] || { echo "STOP #$p ls-remote main $lr != $nm"; exit 4; }
  par=$(git -C $WT rev-parse "$nm^"); [ "$par" = "$M" ] || { echo "STOP #$p parent $par != $M"; exit 4; }
  tr=$(git -C $WT rev-parse "$nm^{tree}")
  if [ "$tr" = "$t" ]; then echo "TREE-OK #$p main=${nm:0:12} tree=${tr:0:12}"; else echo "STOP TREE-DIFF #$p main=$nm tree=$tr expected=$t"; exit 5; fi
  M=$nm
done < "$F"
echo "CHAIN-DONE main=$M"
