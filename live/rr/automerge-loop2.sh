#!/bin/bash
# L6 2 Dec (Captain 00:34 order, XO: "after a merge the automerge loop carries on down its queue"): like automerge-loop.sh,
# but a merge no longer exits. After a merge the line leaves the queue, the merge line goes to rr/automerge-merged.txt
# (the operator reports SHAs from there and automerge.log), and the queue is re-read at once (the next PR sims against
# the new tip). A STOP on one PR moves its line to rr/automerge-stopped.txt and the loop goes on with the rest; only a
# TREE-DIFF (tree != sim after a merge) exits 2. Rounds every 60 s. 115-min cap (exit 5; re-arm).
RR=${AML_RR:-/var/tmp/example-lane/rr}; UD=${UNION_DIR:-/var/tmp/lane-nine/union}; Q=$RR/automerge-queue.txt; M=$RR/automerge-merged.txt; SQ=$RR/automerge-stopped.txt
end=$(( $(date +%s) + ${AML_RUN_S:-6900} )); touch $Q
while [ $(date +%s) -lt $end ]; do
  # XO 2 Dec (Captain 07:50; #85176 hand-merged unseen): a main tip this loop did not merge = HOLD-MAIN + union steps on it
  # (rr/main-tip-guard.sh); exit 7 on a NEW foreign tip so the operator relays it to the XO; 3 = could not look (hold this round).
  g=$(bash $RR/main-tip-guard.sh 2>&1 </dev/null); grc=$?; echo "$g"; echo "$g" >> $RR/main-tip-guard.log
  [ $grc = 7 ] && { echo "FOREIGN-TIP: exiting 7 for the XO relay ($g)"; exit 7; }
  [ $grc = 3 ] && { sleep 60; continue; }
  bash $RR/qprune-merged.sh $Q   # L6 3 Dec (XO GO (b)): every round, before the hold checks
  # L6 15 Dec (Captain 15 Dec via the observer: chat window priority, once a day; staged window-priority-20261215): while
  # rr/WINDOW-PRIORITY is live, the window PR is taken first and a change whose merge would leave the window head conflicting
  # waits (rr/window-priority.py). Here, every round and before the hold checks: lapse at expiry or when the window is already in
  # main, read the main tip. In plain English: the chat branch gets the front of the line once a day until it merges, for up to 3 hours.
  timeout 300 python3 $RR/window-priority.py round </dev/null 2>&1 | tail -n 1
  [ -e $RR/HOLD-ALL ] && { echo "HOLD-ALL present: $(head -c 100 $RR/HOLD-ALL)"; sleep 60; continue; }
  [ -e $RR/HOLD-MAIN ] && { echo "HOLD-MAIN present: $(head -c 100 $RR/HOLD-MAIN)"; sleep 60; continue; }
  # L6 13 Dec (XO ~21:3xZ, install-first, observer reviews): a PR held by a hold label is polled once, then skipped until its
  # label, its rr/HOLD-<PR>.txt or a release PR named there changes (rr/merge-hold-skip.py: one gh list + one graphql per round;
  # any read failure = nothing skipped). The skip still refreshes its chain-skip line. In plain English: stop asking about a
  # held PR every minute; ask again when something about its hold changes.
  python3 $RR/merge-hold-skip.py round </dev/null 2>&1 | tail -n 1
  merged=0
  # L6 15 Dec (observer hardening iii): the window-first order goes to a temp file and is read only on rc 0; any other rc (a
  # killed or timed-out helper, no temp file) reads the plain queue, so half an order can never be followed by the whole queue.
  # L6 23 Dec (XO order, PR-hour cut: a CRIT PR that is SIGNED and QUEUED goes to the front; #89182 lost its base to 8 ordinary
  # merges): rr/crit-merge-first.py puts lines whose PR heads a rr/crit-prs.txt line first (list order), ORDER ONLY (holds, chain
  # and stack refusals still apply). Read only on rc 0, else the plain queue; window-priority then runs on that order, so a live
  # window PR stays first. Off: touch rr/CRIT-MERGE-FIRST-OFF (or L6_CRIT_MERGE_FIRST=0).
  cq=$(mktemp /tmp/l6-cm-order.XXXXXX 2>/dev/null) && timeout 30 python3 $RR/crit-merge-first.py order $Q > $cq 2>/dev/null </dev/null && qbase=$cq || qbase=$Q
  wq=$(mktemp /tmp/l6-wp-order.XXXXXX 2>/dev/null) && timeout 60 python3 $RR/window-priority.py order $qbase > $wq 2>/dev/null </dev/null && qsrc=$wq || qsrc=$qbase
  while read -u 3 p h t; do [ -z "$p" ] && continue; case "$p" in \#*) continue;; esac
    if [ "$(python3 $RR/merge-hold-skip.py check $p 2>/dev/null </dev/null)" = SKIP ]; then
      echo "$p $h $(date +%s) HOLD-SKIP: hold label, hold file and release PRs unchanged since its last hold refusal" >> $UD/chain-skip-main.txt
      echo "HOLD-SKIP #$p (hold unchanged since its last refusal: not polled)"; continue; fi
    # L6 23 Dec (XO priority, observer's train finding: a HOLD found at squash time STOPPED the head and it sat signed and green
    # until a person re-queued it; one merge 03:50-04:20 AEDT with 17-18 slots busy). HELD = SKIP, NOT STOP: a line whose
    # rr/HOLD-<PR>.txt exists keeps its queue line and is left out of the chain this round (a chain-skip line, as HOLD-SKIP
    # writes), so it neither merges nor blocks a line behind it; the round after its hold is lifted (the file moved to
    # rr/retired/) it merges as usual, with no hand re-queue. A held head still cannot merge: the squash-time re-read below
    # still refuses, and now keeps the line too. In plain English: a hold makes a change wait in the queue, it no longer
    # throws it out of the queue.
    if [ -e "$RR/HOLD-$p.txt" ]; then
      echo "$p $h $(date +%s) HELD-WAIT: rr/HOLD-$p.txt present (queue line kept)" >> $UD/chain-skip-main.txt
      echo "HELD-WAIT #$p ${h:0:8} (rr/HOLD-$p.txt present: queue line kept, looked at again next round)"; continue; fi
    # L6 23 Dec (XO PR-hour cut, install first; observer's bounds): TRANSPORT RETRY. A merge-step STOP of one of exactly three
    # transport shapes (the push's "git push rc=124", "net/http: TLS handshake timeout", DART-OVERLAP's own "reason=timeout after
    # 900s") keeps its queue line and writes rr/transport-retry/<PR>-<head12> "WAIT <epoch> <stop>"; this check skips the line for
    # AML_TRANSPORT_WAIT_S (300 s), then marks it USED and lets the same step run again. Nothing is recorded as passed. A second
    # transport STOP at that head (marker present), or any other STOP, is stopped exactly as before. In plain English: a network
    # blip gets one second try five minutes later; anything else still stops for a person.
    trf=$RR/transport-retry/$p-${h:0:12}
    if [ "$(cut -d' ' -f1 "$trf" 2>/dev/null)" = WAIT ]; then
      [ $(( $(date +%s) - $(cut -d' ' -f2 "$trf") )) -lt ${AML_TRANSPORT_WAIT_S:-300} ] && continue
      sed -i '1s/^WAIT /USED /' "$trf"; echo "TRANSPORT-RETRY-RUN #$p ${h:0:8}: the one re-run after a transport stop"; fi
    # L6 15 Dec (window priority, shaped like HOLD-SKIP): WAIT only on the exact word; any other output (GO, a crash, a timeout)
    # merges as usual (fail open). Queue line KEPT; the "waits behind window" line is logged once per P head (automerge.log).
    # Never waits: the window PR itself, a live crit=redfix line in rr/crit-prs.txt.
    wpo=$(timeout 300 python3 $RR/window-priority.py check $p $h 2>/dev/null </dev/null | tail -n 1)
    case "$wpo" in WAIT|"WAIT "*) [ "$wpo" = WAIT ] || echo "${wpo#WAIT }"; continue;; esac
    o=$(bash $RR/automerge.sh $p $h $t 2>&1 </dev/null | tail -n 1); echo "$o"
    case "$o" in
      *" AUTOMERGED #"*) python3 /var/tmp/lane-nine/qedit.py $Q drop $p $h >/dev/null; echo "$o" >> $M; timeout 120 python3 $RR/window-priority.py merged $p $h </dev/null 2>&1; grep -v "^$p " $UD/inorder-wait-main.txt > $UD/inorder-wait-main.txt.n 2>/dev/null; mv $UD/inorder-wait-main.txt.n $UD/inorder-wait-main.txt 2>/dev/null; merged=1; break;;
      *TREE-DIFF*) echo "TREE-DIFF #$p: exiting"; exit 2;;
      # L6 5 Dec (XO, option 1 with L9): a no-union change waits for its turn in queue order: no chain skip, no in-order timeout
      *"REFUSE #$p not its turn"*) ;;
      *"REFUSE #$p state MERGED"*) python3 /var/tmp/lane-nine/qedit.py $Q drop $p $h >/dev/null; echo "DROPPED #$p (already MERGED; a signer round that read it OPEN re-queued it)";;   # L6 2 Dec 09:5xZ: #85187 re-queued after its merge
      *STOP*"mergeable UNKNOWN"*) echo "RETRY-NEXT-ROUND #$p";;
      # L6 18 Dec (observer YES 21:56 AEDT via XO): the squash-time hold re-read (mp-holdcheck.sh) could not read the labels = a GitHub
      # blip, retried next round like mergeable UNKNOWN. ONLY that STOP: a real hold (file or label) still stops below.
      *STOP*"unreadable at squash time"*) echo "RETRY-NEXT-ROUND #$p (hold re-read could not read the labels)";;
      # L6 23 Dec (same cure): a hold FILE found by the squash-time re-read (written after the check above, during this step)
      # keeps the queue line like HELD-WAIT; a hold LABEL found there still stops as before.
      *STOP*"HOLD-REREAD #$p"*"HOLD-$p.txt present at s"*) echo "$p $h $(date +%s) HELD-WAIT: squash-time rr/HOLD-$p.txt (queue line kept)" >> $UD/chain-skip-main.txt
        echo "HELD-WAIT #$p ${h:0:8} (squash-time re-read found rr/HOLD-$p.txt: queue line kept, not stopped)";;
      *STOP*"(git push rc=124)"*|*STOP*"net/http: TLS handshake timeout"*|*STOP*"DART-OVERLAP STOP-CANNOT-RUN"*"reason=timeout after 900s"*)
        if [ ! -e "$RR/transport-retry/$p-${h:0:12}" ]; then mkdir -p $RR/transport-retry; echo "WAIT $(date +%s) ${o:0:200}" > "$RR/transport-retry/$p-${h:0:12}"
          echo "TRANSPORT-RETRY #$p ${h:0:8}: queue line kept, one re-run in ${AML_TRANSPORT_WAIT_S:-300} s (transport stop: ${o:0:120})"
        else python3 /var/tmp/lane-nine/qedit.py $Q drop $p $h >/dev/null; echo "$(date -u +%TZ) $p $h $t :: $o" >> $SQ; echo "STOPPED #$p -> automerge-stopped.txt (transport stop after its one retry)"; fi;;
      *STOP*) python3 /var/tmp/lane-nine/qedit.py $Q drop $p $h >/dev/null; echo "$(date -u +%TZ) $p $h $t :: $o" >> $SQ; echo "STOPPED #$p -> automerge-stopped.txt";;
      # L6 3 Dec (XO 01:5x ruling (b), L9 main-chain port, review HIGH-1): an item-specific, lasting refusal goes to
      # union/chain-skip-main.txt so union-chain.sh leaves that member out (15 min, refreshed each round) instead of chaining
      # every member behind it on it. Mirrors automerge-loop-l9.sh:17-30, plus main's own item refusals (hold label, draft,
      # base/stacked, head moved, NOT-ARM gate row). Union RED/HELD the chain reads itself. Any other REFUSE (union pending,
      # gh/CI blips) is timed: past AML_WAIT_MAX (90 min; AML_WAIT_MAX_CHAIN 4 h for a pending union) it is written as an
      # IN-ORDER-TIMEOUT skip. This loop still tries every line each round (it never stops at the first refusal).
      # L6 24 Dec (observer via XO, loop fault #88992 retried every 90 s): "sim: HEAD-MOVED" = the PR head moved after the signer
      # queued this line. DROP the line (the signer queues the new head when it signs it); never retry it each round.
      *"REFUSE #$p sim: HEAD-MOVED"*) python3 /var/tmp/lane-nine/qedit.py $Q drop $p $h >/dev/null
        echo "DROPPED-HEAD-MOVED #$p ${h:0:8} (queue line dropped; the signer re-queues the new head when it signs it)";;
      *"union check launched"*UNION-ERROR*|*"no grading receipt"*|*"REFUSE #$p CI RED"*|*"REFUSE #$p CI FAILURE"*|*"anchors on result"*|*"regen on result"*|*"chain order"*|*"stack carry"*|*"vec row"*|*vecrow*|*"signer recheck: RECHECK-"*|*"sim: merge-tree rc=1"*|*"REFUSE #$p hold label"*|*"REFUSE #$p"*draft*|*"(stacked or wrong target)"*|*"REFUSE #$p"*"head moved"*|*"NOT-ARM gate"*|*"REFUSE #$p state CLOSED"*)
        echo "$p $h $(date +%s) ${o:0:160}" >> $UD/chain-skip-main.txt; echo "SKIP-ITEM #$p (item-specific refusal: left out of the main chain 15 min)"
        case "$o" in *"REFUSE #$p hold label"*) python3 $RR/merge-hold-skip.py record $p </dev/null >/dev/null 2>&1;; esac;;
      *"union check RED"*|*"union HELD"*) ;;
      *REFUSE*) w0=$(awk -v p=$p -v h=$h '$1 == p && $2 == h {print $3; exit}' $UD/inorder-wait-main.txt 2>/dev/null)
        [ -n "$w0" ] || { w0=$(date +%s); echo "$p $h $w0" >> $UD/inorder-wait-main.txt; }
        wm=${AML_WAIT_MAX:-5400}; case "$o" in *"is the chain's row"*|*"union check pending"*) wm=${AML_WAIT_MAX_CHAIN:-14400};; esac
        if [ $(( $(date +%s) - w0 )) -gt $wm ]; then echo "$p $h $(date +%s) IN-ORDER-TIMEOUT after $(( ($(date +%s) - w0) / 60 )) min: ${o:0:120}" >> $UD/chain-skip-main.txt
          grep -v "^$p $h " $UD/inorder-wait-main.txt > $UD/inorder-wait-main.txt.n 2>/dev/null; mv $UD/inorder-wait-main.txt.n $UD/inorder-wait-main.txt
          echo "IN-ORDER-TIMEOUT #$p (waited over $(( wm / 60 )) min): left out of the main chain"; fi;;
    esac
  done 3< $qsrc; [ -n "$wq" ] && rm -f "$wq"; [ -n "$cq" ] && rm -f "$cq"   # L6 15 Dec: the window PR's line first while live; else the queue as is
  [ $merged = 1 ] && continue
  sleep ${AML_ROUND_SLEEP:-60}; done; echo AUTOMERGE-LOOP-CAP; exit 5
