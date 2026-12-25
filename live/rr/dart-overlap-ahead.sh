#!/bin/bash
# dart-overlap-ahead.sh (A275, optimiser 25 Dec 2026; lane 6 installs as rr/dart-overlap-ahead.sh, unit train-dartov-ahead.service)
# In plain English: while changes wait in main's merge queue, run the Dart overlap check for them early, so the merge loop finds the answer ready and does
# not hold the whole queue for it (25 Dec: 22 of 60 minutes). It never merges, never edits the queue and never stops a change: a red here is only logged,
# and the merge step runs the check itself at the change's turn.
# Each round (DAA_SLEEP, 15 s): main's tip; the first DAA_DEPTH (8) main lines of the queue; for each head not yet asked at this tip, dart-overlap.sh in
# the background, at most DAA_PAR (3) at once. A head whose app did not change on main answers from its receipt in under a second.
# Off: rr/DARTOV-AHEAD-OFF (the loop idles). DAA_ONCE=1: one round, wait for its runs, exit (tests).
set -u
RR=${DAA_RR:-/var/tmp/example-lane/rr}; Q=${DAA_QUEUE:-$RR/automerge-queue.txt}; S=${DAA_CHECK:-$RR/dart-overlap.sh}
G=${DART_OVERLAP_GIT:-/home/reviewer/src/sample_project6}; export DART_OVERLAP_LOG=${DAA_LOG:-$RR/dart-overlap-ahead.log}
declare -A asked; last=
while :; do
  if [ ! -e "$RR/DARTOV-AHEAD-OFF" ] && [ -s "$Q" ]; then
    tip=$(timeout 30 git -C "$G" ls-remote origin refs/heads/main 2>/dev/null | cut -f1)
    if [[ "$tip" =~ ^[0-9a-f]{40}$ ]]; then
      [ "$tip" = "$last" ] || { asked=(); last=$tip; }
      while read -r p h b _; do
        [[ "$p" =~ ^[0-9]+$ && "$h" =~ ^[0-9a-f]{40}$ && "$b" = main ]] || continue
        [ -z "${asked[$h]:-}" ] || continue
        [ "$(jobs -rp | wc -l)" -lt "${DAA_PAR:-3}" ] || break
        asked[$h]=1; bash "$S" "$p" main "$tip" "$h" </dev/null >/dev/null 2>&1 &
      done < <(grep -v '^#' "$Q" | head -n "${DAA_DEPTH:-8}")
    fi
    find "${DART_OVERLAP_RECEIPTS:-/var/tmp/example-lane/dartov-receipts}" -maxdepth 1 -type f -mmin +1440 -delete 2>/dev/null
  fi
  [ -z "${DAA_ONCE:-}" ] || { wait; exit 0; }
  sleep "${DAA_SLEEP:-15}"
done
