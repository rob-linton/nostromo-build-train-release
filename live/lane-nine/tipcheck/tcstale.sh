#!/bin/bash
# tcstale.sh: print TC-STALE <branch> <minutes> when a branch's NEWEST tip-check verdict is over 30 min old and the
# branch tip has moved since (optimiser ask 13 Dec 18:3xZ). Read-only on dryG; exit 0 always.
# L9 14 Dec (XO/observer ask): (2) a branch counts as checked by ANY of its checkers (node_a tc2.sh or buildnode_a tc.sh),
# so main checked on buildnode_a does not read as stale; (1) the first time a branch crosses 30 min stale, ONE line goes to
# xo-outbox.log (state file .stale-alerted-<key>), re-armed when the branch reads fresh again. Delivery of the outbox
# to the XO is separate (see CHANGES).
# L9 14 Dec (XO 11:2x AEDT, display only): the stale minutes count from when the tip LANDED (its committer time:
# train merges stamp it within seconds of AUTOMERGED), not from the last verdict, which read 49 for a 1-min lag.
# The line still shows the newest verdict and its age. TCSTALE_NOW overrides the clock for the fixture only.
D=${TCSTALE_D:-/var/tmp/lane-nine/tipcheck}; G=/var/tmp/lane-nine/dryG.git
export GIT_OPTIONAL_LOCKS=0 GIT_ALTERNATE_OBJECT_DIRECTORIES=/home/reviewer/src/sample_project/.git/objects:/home/reviewer/src/sample_project2/.git/objects:/home/reviewer/src/sample_project3/.git/objects:/home/reviewer/src/sample_project4/.git/objects:/home/reviewer/src/sample_project5/.git/objects
now=${TCSTALE_NOW:-$(date +%s)}
# key|branch|refs (newest descendant wins)|checker verdict files
# L9 15 Dec (observer 12:44 AEDT): buildnode_a's tiers (main, int) are retired (Captain 00:48Z: full runs to the buildnode_a loop);
# int's fast tier is node_a-int.
for row in "main|main|refs/l9/tc2/main|node_a-main" \
           "int|integration/ExampleOrg-agents|refs/l9/tc2/int refs/l9/tc2/slow|node_a-int node_a-slow"; do
  IFS='|' read -r key br refs checkers <<<"$row"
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
  ct=; lag=
  if [ -z "$fresh" ] && [ -n "$tip" ]; then
    ct=$(git -C "$G" log -1 --format=%ct "$tip" 2>/dev/null)
    [[ "$ct" =~ ^[0-9]+$ ]] && lag=$(( (now - ct) / 60 ))
  fi
  if [ -z "$best" ]; then line="TC-STALE $br never (no verdict from: $checkers)"
  elif [ -z "$fresh" ] && [ -n "$tip" ] && [ -z "$lag" ]; then
    # fail closed: an unreadable landing time reads as stale, never as fresh
    line="TC-STALE $br ? (tip ${tip:0:8} landing time unreadable; newest $best last ${bsha:0:8}, $bage min ago)"
  elif [ -z "$fresh" ] && [ -n "$tip" ] && [ "$lag" -gt 30 ]; then
    line="TC-STALE $br $lag (tip ${tip:0:8} landed $lag min ago, unchecked; newest $best last ${bsha:0:8}, $bage min ago)"
  else line=; fi
  if [ -n "$line" ]; then
    echo "$line"
    if [ ! -f "$st" ]; then echo "$(date -u +%H:%M:%SZ) L9 tip check: $line" >> "$D/xo-outbox.log"; date -u +%FT%TZ > "$st"; fi
  else rm -f "$st"; fi
done
exit 0
