#!/bin/bash
# L9 copy (handover 2 Dec 13:36Z): integration queue automerge-queue-int.txt, automerge-l9.sh. Source: automerge-loop.sh
# L6 1 Dec: try each line of rr/automerge-queue.txt ("<PR> <head40> <target>") in order every 120 s with automerge.sh.
# L6 1 Dec 11:57Z: a STOP on "mergeable UNKNOWN" (right after the base moved) retries next round, not exit 2.
# Exits 0 after ONE merge (so the operator reports the sha and re-arms), 2 on any STOP/TREE-DIFF, 5 at the 115-min cap.
RR=${AML_RR:-/var/tmp/example-lane/rr}; Q=$RR/automerge-queue-int.txt; end=$(( $(date +%s) + ${AML_SECS:-6900} )); UD=${UNION_DIR:-/var/tmp/lane-nine/union}
AM=${AML_AUTOMERGE:-$RR/automerge-l9.sh}
while [ $(date +%s) -lt $end ]; do
  # L6 12 Dec (Captain: cuts apply to both branches; UNION-SKIP int): with the int union skip on (rr/UNION-SKIP-INT-OFF absent; env
  # UNION_SKIP_INT_OFF_FILE for tests; read each round) this loop tries every line each round as main's automerge-loop2.sh does: a
  # REFUSE keeps its in-order-wait record and timeout as before but never breaks the round, so one stuck PR no longer holds every
  # int PR behind it. A merge still exits 0 (amrun re-arms) and STOP/TREE-DIFF still exit 2. Flag present = the live 847be440.
  USKIP=0; [ ! -e "${UNION_SKIP_INT_OFF_FILE:-$RR/UNION-SKIP-INT-OFF}" ] && USKIP=1
  [ -e $RR/HOLD-ALL ] && { echo "HOLD-ALL present: $(head -c 100 $RR/HOLD-ALL)"; }
  while read -u 3 p h t; do [ -z "$p" ] && continue; case "$p" in \#*) continue;; esac
    oa=$(bash $AM $p $h $t 2>&1 </dev/null); o=$(tail -n 1 <<< "$oa"); echo "$o"
    # XO 2 Dec 09:0x: a merge prints AUTOMERGED and THEN the post-merge TIP-CHECK line, so the last line alone missed it and the
    # merged line stayed in the queue (queues drift). Match AUTOMERGED anywhere in the runner's output.
    grep -q " AUTOMERGED #" <<< "$oa" && o=$(grep -m1 " AUTOMERGED #" <<< "$oa")
    case "$o" in *" AUTOMERGED #"*) python3 ${L9_QEDIT:-/var/tmp/lane-nine/qedit.py} $Q drop $p $h >/dev/null; grep -v "^$p " $UD/inorder-wait.txt > $UD/inorder-wait.txt.n 2>/dev/null; mv $UD/inorder-wait.txt.n $UD/inorder-wait.txt 2>/dev/null; exit 0;; *STOP*"mergeable UNKNOWN"*) echo "RETRY-NEXT-ROUND #$p (GitHub mergeable still computing after a base move)";; *STOP*"unreadable at squash time"*) echo "RETRY-NEXT-ROUND #$p (hold re-read could not read the labels; L6 18 Dec, observer YES)";; *STOP*|*TREE-DIFF*) exit 2;;
      # XO/Captain 2 Dec 07:25 (c): merge IN QUEUE ORDER (cumulative unions assume each item lands before those behind it).
      # (review HIGH-2) only a refusal SPECIFIC TO THIS ITEM and lasting leaves it out of the chain (chain-skip.txt, 15 min) and
      # lets the loop go on to the next item; a union RED/HELD the chain reads itself. Anything else (union pending or just
      # launched, a HOLD-* file, gh/fetch/CI-pending/no-verdict blips) means WAIT here: the items behind it are not tried.
      # (review HIGH-1) a launch that failed (UNION-ERROR) is item-specific; a wait older than AML_WAIT_MAX (90 min) on the
      # same head is recorded as a skip and the loop goes on, so one stuck item never stops the queue.
      # L9 12 Dec (observer 02:13 AEDT, via XO): a DRAFT is item-specific (Captain rule 1: a draft is unfinished; the author marks it
      # ready once), so it is skipped like the rest and the items behind it are tried (#85778 draft held #85441 up to 90 min).
      *"union check launched"*UNION-ERROR*|*"no grading receipt"*|*"REFUSE #$p CI RED"*|*"REFUSE #$p CI FAILURE"*|*"anchors on result"*|*"regen on result"*|*"chain order"*|*"stack carry"*|*"vec row"*|*vecrow*|*"signer recheck: RECHECK-"*|*"sim: merge-tree rc=1"*|*"REFUSE #$p draft"*)
        echo "$p $h $(date +%s) ${o:0:160}" >> $UD/chain-skip.txt; echo "SKIP-ITEM #$p (item-specific refusal: left out of the chain 15 min)";;
      *"union check RED"*|*"union HELD"*) ;;
      *REFUSE*) w0=$(awk -v p=$p -v h=$h '$1 == p && $2 == h {print $3; exit}' $UD/inorder-wait.txt 2>/dev/null)
        [ -n "$w0" ] || { w0=$(date +%s); echo "$p $h $w0" >> $UD/inorder-wait.txt; }
        # XO 3 Dec batched train (review HIGH 3): a wait on the chain's own union row (batch tail or bisect, up to ~3 unions)
        # gets AML_WAIT_MAX_CHAIN (4 h); other waits keep AML_WAIT_MAX (90 min). A timeout clears the wait record.
        wm=${AML_WAIT_MAX:-5400}; case "$o" in *"is the chain's row"*|*"union check pending"*) wm=${AML_WAIT_MAX_CHAIN:-14400};; esac
        if [ $(( $(date +%s) - w0 )) -gt $wm ]; then echo "$p $h $(date +%s) IN-ORDER-TIMEOUT after $(( ($(date +%s) - w0) / 60 )) min: ${o:0:120}" >> $UD/chain-skip.txt
          grep -v "^$p $h " $UD/inorder-wait.txt > $UD/inorder-wait.txt.n 2>/dev/null; mv $UD/inorder-wait.txt.n $UD/inorder-wait.txt
          echo "IN-ORDER-TIMEOUT #$p (waited over $(( wm / 60 )) min): left out of the chain, the loop goes on"
        elif [ $USKIP = 1 ]; then echo "NEXT-LINE #$p refused, the loop goes on (UNION-SKIP int: no in-order wait): ${o:0:100}"   # L6 12 Dec (Captain: cuts apply to both branches; UNION-SKIP int)
        else echo "IN-ORDER-WAIT #$p: ${o:0:100}"; break; fi;; esac
  done 3< $Q
  sleep ${AML_SLEEP:-120}; done; echo AUTOMERGE-LOOP-CAP; exit 5
