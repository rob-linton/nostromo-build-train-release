#!/bin/bash
# autosign-timer.sh [rounds]: XO 03:25 (Captain). Every 10 min, run autosign-l9.py --sign --queue over every READY head
# (open, non-draft PRs whose base is main or integration/ExampleOrg-agents). The bar is the signer's, unchanged; no hand-signs.
# Each verdict and every refusal reason goes to autosign-timer.log. A queued integration head starts the merge runner
# (amrun.sh, one at a time by its lock); main heads go to rr/automerge-queue.txt, which L6's automerge loop serves.
set -u; D=/var/tmp/lane-nine; LOG=$D/autosign-timer.log; N=${1:-1000000}
exec 7>/tmp/l9-autosign-timer.lock; flock -n 7 || { echo "autosign-timer already running"; exit 0; }
for ((i = 0; i < N; i++)); do
  t0=$(date +%s)
  prs=$(for b in integration/ExampleOrg-agents main; do gh pr list -R ExampleOrg/sample_project --state open --base "$b" --limit 1000 --json number,isDraft,labels -q '.[]|select(.isDraft|not)|"\(if any(.labels[]; .name=="hold") then 1 else 0 end) \(.number)"'; done | sort -u | awk -v r="$i" '$1 == 0 || $2 % 3 == r % 3 {print $2}' | tr '\n' ' ')   # optimiser 26 Dec 2026: changes without a hold label first; those on hold (they cannot merge) every third round
  # A306, optimiser 26 Dec: a change on hold still comes every third round, but a third of them in each round (by its number), not all in one: that
  # round took 616 to 882 s and every row that ended meanwhile waited for it.
  # L9 9 Dec (XO): rr/sign-first.txt's numbers (first field) go to the front, in that file's order; only the order moves
  sf=$(grep -oE '^[0-9]+' /var/tmp/example-lane/rr/sign-first.txt 2>/dev/null | tr '\n' ' ')
  [ -n "$sf" ] && prs=$({ for x in $sf; do case " $prs " in *" $x "*) echo $x;; esac; done; for x in $prs; do case " $sf " in *" $x "*) ;; *) echo $x;; esac; done; } | awk '!s[$0]++' | tr '\n' ' ')
  { echo "== $(date -u +%FT%TZ) round $i ready: $prs"
    [ -n "$prs" ] && timeout 1500 python3 $D/autosign-l9.py --sign --queue $prs 2>&1
    echo "== round $i done in $(( $(date +%s) - t0 )) s"; } >> $LOG
  bash $D/prune-int-queue.sh >> $LOG 2>&1
  bash $D/launch-missing.sh 8 >> $LOG 2>&1   # XO: launch the required gated rows nobody started (capped)   # a head graded minutes ago may have merged meanwhile
  if [ -e $D/AMRUN-STOPPED ]; then echo "$(date -u +%TZ) runner STOPPED ($(head -c 200 $D/AMRUN-STOPPED)); NOT restarting until a human removes $D/AMRUN-STOPPED" >> $LOG
  elif grep -qE '^[0-9]' /var/tmp/example-lane/rr/automerge-queue-int.txt && ! pgrep -f 'bash /var/tmp/lane-nine/amrun.sh' >/dev/null; then
    # L9 12 Dec (XO DECISION 1 via L6, review H1): amrun runs in ITS OWN unit train-merge-int.service, never setsid from here (a
    # setsid child sits in this unit's cgroup and a signer restart, KillMode=mixed, would SIGKILL an integration merge mid-round).
    if timeout 60 systemctl --user start train-merge-int 7>&- </dev/null >/dev/null 2>&1; then echo "$(date -u +%TZ) started amrun.sh (systemctl --user start train-merge-int)" >> $LOG
    else amrc=$?; amres=$(timeout 10 systemctl --user show -p Result --value train-merge-int 2>/dev/null </dev/null); echo "$(date -u +%TZ) FAILED to start amrun.sh: systemctl --user start train-merge-int rc=$amrc result=${amres:-unknown}" >> $LOG; fi; fi   # L9 13 Dec (optimiser): result=start-limit-hit names the cause without the journal
  [ $((i + 1)) -lt "$N" ] && sleep 60   # L9 12 Dec (optimiser PR-hour cut, Captain: build server idle): rounds back to back, 60 s after each ends (was a 600 s period)
done
