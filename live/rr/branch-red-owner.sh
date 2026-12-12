#!/bin/bash
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34): branch-red-owner.sh [--branch main|int] <red-sha> [<last-green-sha>] (NEW, from main-red-owner.sh 5b17462b;
# Captain: "make sure everything applies to both branches"). --branch main (the default) is main-red-owner.sh exactly: same
# inputs, same MAIN-RED-OWNER line. --branch int reads integration/ExampleOrg-agents: merges from rr/automerge-l9.log
# ("<utc> AUTOMERGED #<PR> <head8> -> integration/ExampleOrg-agents <sha40> ...", automerge-l9.sh say()), the last green from
# rr/int-last-green.txt (INT_LAST_GREEN_FILE overrides; MRO_LOG still overrides the log), fetch from origin
# integration/ExampleOrg-agents, and the line is INT-RED-OWNER. In plain English: name the merge that most likely broke a branch.
# main-red-owner.sh <red-sha> [<last-green-sha>]: L6 12 Dec (optimiser, with the Captain's UNION-SKIP order ~08:1xZ). A safety
# net, NOT a gate: when a scheduled or cut compile of main goes red, name the FIRST merge after the last green main sha that is
# on the red sha's first-parent line, so the XO can assign it (revert or fix within 2 h). It only prints; it changes nothing.
# Inputs: the red sha; the last green sha as argument 2, else the LAST 40-hex line of $MAIN_LAST_GREEN_FILE
# (default rr/main-last-green.txt, one sha per line, newest last; nothing writes it yet: whoever grades a main compile green
# appends the sha). Reads rr/automerge.log ("<utc> AUTOMERGED #<PR> <head8> -> main <sha40> ...") and git first-parent
# history in $MRO_GIT (default the sample_project6 dev clone). A red sha not in the clone is fetched from origin main once
# (MRO_NOFETCH=1: never fetch).
# Prints ONE line:
#   MAIN-RED-OWNER red=<sha8> first_merge=#<PR> <merge8> merged=<utc> revert_due=<merged+2h utc> head=<head8>
#   MAIN-RED-OWNER red=<sha8> first_merge=hand <merge8> merged=<utc> revert_due=<merged+2h utc> subject=<subject>   (no AUTOMERGED line)
#   MAIN-RED-OWNER red=<sha8> first_merge=none (no merge after green <sha8> on the red first-parent line)
#   MAIN-RED-OWNER COULD-NOT-LOOK <why>
# merged= is the AUTOMERGED log line's time; a hand merge uses the commit's committer time in UTC.
# Exit: 0 owner named, 1 no owner, 3 could not look.
set -u
BR=main; [ "${1:-}" = --branch ] && { BR=${2:-}; shift 2; }
case "$BR" in main) BN=main; TAG=MAIN-RED-OWNER;; int) BN=integration/ExampleOrg-agents; TAG=INT-RED-OWNER;; *) echo "BRANCH-RED-OWNER COULD-NOT-LOOK --branch must be main or int"; exit 3;; esac
G=${MRO_GIT:-/home/reviewer/src/sample_project6}
if [ "$BR" = int ]; then LOG=${MRO_LOG:-/var/tmp/example-lane/rr/automerge-l9.log}; else LOG=${MRO_LOG:-/var/tmp/example-lane/rr/automerge.log}; fi
if [ "$BR" = int ]; then GF=${INT_LAST_GREEN_FILE:-/var/tmp/example-lane/rr/int-last-green.txt}; else GF=${MAIN_LAST_GREEN_FILE:-/var/tmp/example-lane/rr/main-last-green.txt}; fi
cnl() { echo "$TAG COULD-NOT-LOOK $*"; exit 3; }
red=${1:-}; green=${2:-}
[ -n "$red" ] || cnl "usage: main-red-owner.sh <red-sha> [<last-green-sha>]"
if [ -z "$green" ]; then green=$(grep -E '^[0-9a-f]{40}$' "$GF" 2>/dev/null | tail -n 1); [ -n "$green" ] || cnl "no last green sha (argument 2 or a 40-hex line in $GF)"; fi
have() { git -C "$G" cat-file -e "$1^{commit}" 2>/dev/null; }
if ! have "$red" || ! have "$green"; then [ "${MRO_NOFETCH:-0}" = 1 ] || timeout 120 git -C "$G" fetch -q origin "$BN" 2>/dev/null; fi
have "$red" || cnl "red ${red:0:12} is not a commit in $G"
have "$green" || cnl "green ${green:0:12} is not a commit in $G"
R=$(git -C "$G" rev-parse "$red^{commit}") && GR=$(git -C "$G" rev-parse "$green^{commit}") || cnl "rev-parse failed"
git -C "$G" merge-base --is-ancestor "$GR" "$R" || cnl "green ${GR:0:8} is not an ancestor of red ${R:0:8} (rewrite, or the wrong branch)"
first=$(git -C "$G" rev-list --first-parent --reverse "$GR..$R" | head -n 1)
[ -n "$first" ] || { echo "$TAG red=${R:0:8} first_merge=none (no merge after green ${GR:0:8} on the red first-parent line)"; exit 1; }
due() { local e; e=$(date -u -d "$1" +%s) || return 1; date -u -d "@$((e + 7200))" +%Y-%m-%dT%H:%M:%SZ; }
am=$(grep -E "^[0-9TZ:-]+ AUTOMERGED #[0-9]+ [0-9a-f]+ -> $BN $first( |$)" "$LOG" 2>/dev/null | head -n 1)
if [ -n "$am" ]; then
  read -r t _ pr h8 _ <<< "$am"
  echo "$TAG red=${R:0:8} first_merge=$pr ${first:0:8} merged=$t revert_due=$(due "$t") head=$h8"
else
  t=$(TZ=UTC git -C "$G" log -1 --format=%cd --date=format-local:%Y-%m-%dT%H:%M:%SZ "$first")
  s=$(git -C "$G" log -1 --format=%s "$first" | tr -d '\r\n' | cut -c1-160)
  echo "$TAG red=${R:0:8} first_merge=hand ${first:0:8} merged=$t revert_due=$(due "$t") subject=$s"
fi
exit 0
