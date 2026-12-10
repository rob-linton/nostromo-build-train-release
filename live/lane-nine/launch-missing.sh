#!/bin/bash
# launch-missing.sh [max]: XO (signer round 3): a head must never be refused for a REQUIRED row nobody started. Reads the LAST
# signer-timer round, and for every "G: gated row <label> has no rc-0 step at this head (missing)" on an open, non-draft head
# launches exactly that gated row (L6_GATED_ONLY=<label>, scoped: v4 dropped --all), once per (PR, head, label): tag suffix <PR>g<4-hex of label>.
# A head with any row still running/queued is skipped (that row may be the missing one). At most [max] launches per call (default 8; the hosts are full). Prints one line per launch or skip.
# L9 4 Dec (XO, Program C plan check: on 1 Dec this launched 7 gated rows on guest #5746 at prio tier, above integration fleet
# rows): until C-A1 intake is live, a PR whose author is not the fleet login (LM_FLEET, default demo-maintainer) gets NO launch; an
# unreadable author is not the fleet login. LM_LOG / LM_RR / LM_G are fixture hooks (test-launch-missing-author.sh).
set -u; L=${LM_LOG:-/var/tmp/lane-nine/autosign-timer.log}; RR=${LM_RR:-/var/tmp/example-lane/rr}; G=${LM_G:-/home/reviewer/src/sample_project}; MAX=${1:-8}; n=0
# v3 6 Dec (XO MAJOR, L9's finding): held labels counted toward the cap, so the same front 8 were held every round and rounds
# 153 and 154 launched nothing; no later label was ever tried. Now ONLY a real launch costs a cap slot. To keep the round short
# a separate limit, LM_MAX_TRIES (default 2 x the cap: lane 9, the cycle is the chain's clock), bounds how many labels are tried in one round, and the list starts at a
# different label each round (rotated by the round number), so labels behind a held front are reached.
# v5 10 Dec (observer YES, XO minute): at most 4 tries a round by default (was 2 x the cap). A held label costs ~58 s inline in the
# signer timer; round 117 tried 16 and stretched the signer cycle from ~10 to ~20 min. Every try counts, a launch included,
# so a round launches at most 4; the rotation still reaches every label over the rounds.
TRIES=${LM_MAX_TRIES:-4}; tr=0
PG=${LM_PAGE:-/var/tmp/lane-nine/lm-pages.log}   # v4: one line per failed launch (deduped); L9 relays it
s=$(grep -n '^== .* round .* ready' $L | tail -n 1 | cut -d: -f1); [ -n "$s" ] || exit 0
tail -n +$s $L | awk '/^#[0-9]+ [0-9a-f]{8} /{p=$1; h=$2} /^   R: still running\/queued/{busy[p]=1} /^   G: gated row .* \(missing\)/{if (busy[p]) next; sub(/^   G: gated row /,""); sub(/ has no rc-0 step.*/,""); print substr(p,2), h, $0}' | sort -u |
awk -v r="$(sed -n "${s}p" "$L" | sed -nE 's/.* round ([0-9]+) ready.*/\1/p')" -v t="$TRIES" '{a[NR] = $0} END {if (!NR) exit; o = ((r + 0) * t) % NR; for (i = 0; i < NR; i++) print a[(o + i) % NR + 1]}' |
while read -r P h8 lab; do
  [ $n -lt $MAX ] || { echo "CAP $MAX reached; the rest next round"; break; }
  [ $tr -lt $TRIES ] || { echo "TRIES $TRIES reached ($n launched); the rest next round, starting further on"; break; }
  [ -e /tmp/lane_six/rule3-hold ] && ! grep -qE "^$P( |\$)" "$RR/PRIO-PRS.txt" 2>/dev/null && { echo "SKIP #$P not in PRIO-PRS.txt while /tmp/lane_six/rule3-hold exists (rule 3: no non-35 rows before the cut)"; continue; }
  k=$(printf '%s' "$lab" | md5sum | cut -c1-4); sfx="${P}g$k"
  ls $RR | grep -qE "^gated${sfx}-${h8}-[a-z0-9]{1,2}\.launch\.out$" && continue
  j=$(gh pr view $P -R ExampleOrg/sample_project --json headRefOid,baseRefName,state,isDraft,author -q '.state+" "+(.isDraft|tostring)+" "+.baseRefName+" "+.headRefOid+" "+(.author.login // "")') || continue
  set -- $j; [ "$1" = OPEN ] && [ "$2" = false ] || { echo "SKIP #$P $1 draft=$2"; continue; }; H=$4
  [ "${5:-}" = "${LM_FLEET:-demo-maintainer}" ] || { echo "SKIP #$P author ${5:-unreadable} is not the fleet login (Program C: guest PRs wait for C-A1 intake)"; continue; }
  [ "${H:0:8}" = "$h8" ] || { echo "SKIP #$P head moved ${h8} -> ${H:0:8}"; continue; }
  git -C $G fetch -q origin "$3" "+pull/$P/head:refs/l9m/pr$P" 2>/dev/null; mb=$(git -C $G merge-base "origin/$3" "$H") || { echo "SKIP #$P no merge-base"; continue; }
  re=$(printf '%s' "$lab" | sed 's/[][\.*^$]/\\&/g')
  # v3 6 Dec, v2 (operator's order; evidence: 233 of the last 400 LAUNCH lines were "no output", each a 180 s timeout spent in the
  # picker's HOLD loop inside the signer's cycle, so a 10-minute timer ran a 37-minute cycle). Each label now gets TWO tries
  # 15 s apart (SLOTPICK_HOLD_WAIT_S=LM_HOLD_WAIT_S, default 45; SLOTPICK_HOLD_SLEEP_S=LM_HOLD_SLEEP_S, default 15) instead of
  # three tries over 180 s, and a held label prints one HELD line and the loop GOES ON to the next label (a later label may be
  # of a class the ordered picker starts first). Every label is still tried every round, as before; a row with no launch
  # record is tried again next round, as before. Worst case for 8 held labels: about 3 minutes, not 24.
  # v4 10 Dec (XO; -54's finding, L6 confirmed): L6_GATED_MODE=--all is gone. Since 6 Dec 11:24Z (22:24 AEDT) queue-X-gated.sh refuses --all
  # ("NOFULL refused", exit 0) and the old filter dropped that line, so 3,734 rounds logged "no output" and launched nothing.
  # L6_GATED_ONLY alone runs the scoped (diff-selected) row of that label, or answers GATED-NONE.
  o=$(cd $RR && env -u L6_SLOT -u L6_GATED_MODE L6_TAGSFX=$sfx L6_GATED_ONLY="^T:$re" SLOTPICK_HOLD_WAIT_S=${LM_HOLD_WAIT_S:-45} SLOTPICK_HOLD_SLEEP_S=${LM_HOLD_SLEEP_S:-15} timeout 180 bash queue-X-gated.sh $H $mb 2>&1 | grep -oE 'DETACHED-LAUNCH rc=[0-9]+ tag=[^ ]+|GATED-NONE.*|ERROR.*|HELD-NOT-LAUNCHED|.*refused.*' | head -1)
  tr=$((tr + 1))
  case "$o" in HELD-NOT-LAUNCHED*) echo "HELD #$P ${h8} $lab: the picker held it for two tries; it goes again next round"; continue;; esac
  # v4: a launch that printed nothing we know, a "refused" line, an ERROR, GATED-NONE (the signer names the label missing but
  # the scoped launcher selects no such row: the two disagree and nothing runs) or a DETACHED-LAUNCH with a non-zero rc
  # launched NOTHING (observer 10 Dec): an ERROR line, no cap slot, and one page per (PR, head, label, reason) to $PG (the
  # page log is the lasting record; L9 relays each new line to L6 and the XO only while L9 is up).
  case "$o" in ""|*refused*|ERROR*|GATED-NONE*|"DETACHED-LAUNCH rc="[1-9]*) why=${o:-no output}; echo "ERROR LAUNCH #$P ${h8} $lab: nothing launched: $why"
    k2="#$P $h8 $lab :: ${why%% *}"; grep -qF -- "$k2" "$PG" 2>/dev/null || echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) LM-PAGE $k2 :: $why" >> "$PG"; continue;; esac
  echo "LAUNCH #$P ${h8} $lab: ${o:-no output}"; n=$((n + 1))
done
