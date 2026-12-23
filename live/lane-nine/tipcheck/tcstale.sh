#!/bin/bash
# tcstale.sh: print TC-STALE <branch> <minutes> when a branch's NEWEST tip-check verdict is over 30 min old and the
# branch tip has moved since (optimiser ask 13 Dec 18:3xZ). Writes only refs/l9/tcstale/<key> in dryG (L9 15 Dec); exit 0 always.
# L9 14 Dec (XO/observer ask): (2) a branch counts as checked by ANY of its checkers (node_a tc2.sh or buildnode_a tc.sh),
# so main checked on buildnode_a does not read as stale; (1) the first time a branch crosses 30 min stale, ONE line goes to
# xo-outbox.log (state file .stale-alerted-<key>), re-armed when the branch reads fresh again. Delivery of the outbox
# to the XO is separate (see CHANGES).
# L9 14 Dec (XO 11:2x AEDT, display only): the stale minutes count from when the tip LANDED (its committer time:
# train merges stamp it within seconds of AUTOMERGED), not from the last verdict, which read 49 for a 1-min lag.
# The line still shows the newest verdict and its age. TCSTALE_NOW overrides the clock for the fixture only.
D=${TCSTALE_D:-/var/tmp/lane-nine/tipcheck}; G=${TCSTALE_G:-/var/tmp/lane-nine/dryG.git}   # TCSTALE_G: the fixture only
export GIT_OPTIONAL_LOCKS=0 GIT_ALTERNATE_OBJECT_DIRECTORIES=/home/reviewer/src/sample_project/.git/objects:/home/reviewer/src/sample_project2/.git/objects:/home/reviewer/src/sample_project3/.git/objects:/home/reviewer/src/sample_project4/.git/objects:/home/reviewer/src/sample_project5/.git/objects
now=${TCSTALE_NOW:-$(date +%s)}
# key|branch|refs (newest descendant wins)|checker verdict files
# L9 15 Dec (observer 12:44 AEDT): buildnode_a's tiers (main, int) are retired (Captain 00:48Z: full runs to the buildnode_a loop);
# int's fast tier is node_a-int.
for row in "main|main|refs/l9/tc2/main|node_a-main" \
           "int|integration/ExampleOrg-agents|refs/l9/tc2/int refs/l9/tc2/slow|node_a-int node_a-slow"; do
  IFS='|' read -r key br refs checkers <<<"$row"
  [ "$key" = int ] && [ -e "$D/INT-DEAD" ] && continue   # L6 23 Dec (XO): int is dead; rm $D/INT-DEAD = undo
  # L9 15 Dec (observer 13:46 AEDT, same family): the tc2 refs move only when a pass fetches, so a tip that landed after
  # the last pass started read as checked (02:50Z: main d2b66b5e missing). Read the live tip into refs/l9/tcstale/<key>
  # (newest descendant still wins). A failed fetch is named, and never lets the branch read FRESH (TC-UNREAD).
  # TCSTALE_NOFETCH / TCSTALE_FETCHFAIL: the fixture only.
  unread=
  if [ -n "${TCSTALE_FETCHFAIL:-}" ]; then unread=1
  elif [ -z "${TCSTALE_NOFETCH:-}" ]; then timeout 60 git -C "$G" fetch -q origin "+refs/heads/$br:refs/l9/tcstale/$key" 2>/dev/null || unread=1; fi
  refs="refs/l9/tcstale/$key $refs"
  tip=
  for r in $refs; do
    t=$(git -C "$G" rev-parse -q --verify "$r^{commit}" 2>/dev/null) || continue
    if [ -z "$tip" ] || git -C "$G" merge-base --is-ancestor "$tip" "$t" 2>/dev/null; then tip=$t; fi
  done
  best=; bage=; bsha=; fresh=
  for c in $checkers; do
    f="$D/last-run-$c"; [ -f "$f" ] || continue
    sha=$(cut -c1-40 "$f"); age=$(( (now - $(stat -c %Y "$f")) / 60 ))
    [ -n "$tip" ] && [ "$sha" = "$tip" ] && fresh=1
    if [ -z "$bage" ] || [ "$age" -lt "$bage" ]; then best=$c; bage=$age; bsha=$sha; fi
  done
  st="$D/.stale-alerted-$key"
  ct=; lag=; from=tip
  if [ -z "$fresh" ] && [ -n "$tip" ]; then
    # L9 15 Dec (observer 13:42 AEDT, defect): the minutes count from the landing of the FIRST commit the newest verdict
    # does not cover (first-parent after the newest checked sha that is an ancestor of the tip), not from the tip's own
    # landing: each new merge restarted the clock, and a tip 7 min old read FRESH while main went 138 min unchecked.
    # No checked sha is an ancestor of the tip (a rewrite): the tip's landing, as before, marked "(no checked ancestor)".
    first=
    for c in $checkers; do
      s0=$(cut -c1-40 "$D/last-run-$c" 2>/dev/null); [ -n "$s0" ] || continue
      git -C "$G" merge-base --is-ancestor "$s0" "$tip" 2>/dev/null || continue
      f0=$(git -C "$G" rev-list --first-parent --reverse "$s0..$tip" 2>/dev/null | head -n 1)
      [ -n "$f0" ] || continue
      # the newest covered ancestor wins (its first unchecked commit is the latest such)
      if [ -z "$first" ] || git -C "$G" merge-base --is-ancestor "$first" "$f0" 2>/dev/null; then first=$f0; fi
    done
    if [ -n "$first" ]; then ct=$(git -C "$G" log -1 --format=%ct "$first" 2>/dev/null); from="first unchecked ${first:0:8}"
    else ct=$(git -C "$G" log -1 --format=%ct "$tip" 2>/dev/null); from="tip (no checked ancestor)"; fi
    [[ "$ct" =~ ^[0-9]+$ ]] && lag=$(( (now - ct) / 60 ))
  fi
  # L9 15 Dec (observer 13:42 AEDT): a pass running for this key is named, so an unchecked tip never reads as checked.
  run=
  if [ -n "${TCSTALE_RUNNING+x}" ]; then run=$(printf '%s\n' "$TCSTALE_RUNNING" | sed -n "s/^$key://p")   # the fixture only
  else
    for c in $checkers; do
      m=${c#node_a-}
      pgrep -f "^bash $D/tc2.sh $m\$" >/dev/null 2>&1 || continue
      lg=$(ls -t "$D"/logs/node_a-"$m"-*.log 2>/dev/null | head -n 1); [ -n "$lg" ] || continue
      b=$(basename "$lg" .log)
      run="$m ${b##*-} since $(printf '%s' "$b" | sed -nE 's/.*-[0-9]{8}T([0-9]{2})([0-9]{2})([0-9]{2})Z-.*/\1:\2:\3Z/p')"; break
    done
  fi
  rn=; [ -n "$run" ] && rn=" [RUNNING $run]"
  if [ -z "$best" ]; then line="TC-STALE $br never (no verdict from: $checkers)"
  elif [ -z "$fresh" ] && [ -n "$tip" ] && [ -z "$lag" ]; then
    # fail closed: an unreadable landing time reads as stale, never as fresh
    line="TC-STALE $br ? (tip ${tip:0:8} landing time unreadable; newest $best last ${bsha:0:8}, $bage min ago)"
  elif [ -z "$fresh" ] && [ -n "$tip" ] && [ "$lag" -gt 30 ]; then
    line="TC-STALE $br $lag (tip ${tip:0:8} unchecked; $from landed $lag min ago; newest $best last ${bsha:0:8}, $bage min ago)$rn"
  elif [ -z "$fresh" ] && [ -n "$tip" ]; then
    # under 30 min: never "FRESH" while the tip is unchecked; no outbox alert (the alarm keeps its 30-min threshold)
    echo "TC-PENDING $br $lag (tip ${tip:0:8} unchecked; $from landed $lag min ago; newest $best last ${bsha:0:8}, $bage min ago)$rn"
    line=
  else line=; fi
  [ -n "$unread" ] && [ -n "$line" ] && line="$line (live tip unread: fetch failed)"
  if [ -n "$unread" ] && [ -z "$line" ]; then echo "TC-UNREAD $br (live tip fetch failed; last known tip ${tip:0:8})"; fi
  if [ -n "$line" ]; then
    echo "$line"
    if [ ! -f "$st" ]; then echo "$(date -u +%H:%M:%SZ) L9 tip check: $line" >> "$D/xo-outbox.log"; date -u +%FT%TZ > "$st"; fi
  else rm -f "$st"; fi
done
exit 0
