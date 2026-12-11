#!/bin/bash
# namedcover-launch.sh <PR> <head40> (L6 11 Dec 14:4xZ; XO MAJOR): the cover loop calls this where the Captain's no-whole-crate order drops the
# tests-lane gate, so a "T: unit frontend|chat|<crate>" refusal still gets a cover: the change's NAMED programs (rr/named-cover.py, L9's
# signer rules), launched once per head as row cover<PR>g1281 through /tmp/lane_six/queue-X-l1-rows-run.sh (its own CAPTAIN and OVER-BUDGET guards
# apply). Marker launch/.namedcover-<PR>-<h8> = launched (never twice per head). AUTOCOVER_DRY=1 prints the steps and launches nothing.
# Returns at once; the slot wait runs detached (setsid). In plain English: instead of the whole test suite, run the tests for what changed.
set -u; RR=/var/tmp/example-lane/rr; G=/home/reviewer/src/sample_project6; p=${1:?pr}; H=${2:?head}; h8=${H:0:8}; now=${now:-$(date -u +%TZ)}
mk="$RR/launch/.namedcover-$p-$h8"; [ -e "$mk" ] && { echo "$now NAMED-COVER #$p $h8 already launched (marker)"; exit 0; }
. $RR/overbudget.sh; if ob=$(l6_overbudget "$p" "cover${p}g1281"); then echo "$now NAMED-COVER #$p $h8 $ob"; exit 0; fi
b=$(gh pr view "$p" -R ExampleOrg/sample_project --json baseRefName -q .baseRefName 2>/dev/null); [ -n "$b" ] || { echo "$now NAMED-COVER #$p $h8 base unread: not launched"; exit 0; }
timeout 120 git -C $G fetch -q origin "+pull/$p/head:refs/l6nc/pr$p" "+refs/heads/$b:refs/l6nc/base-$p" 2>/dev/null
git -C $G cat-file -e "$H^{commit}" 2>/dev/null || { echo "$now NAMED-COVER #$p $h8 head not fetched: not launched"; exit 0; }
st=$(python3 -I $RR/named-cover.py "$p" "$H" "refs/l6nc/base-$p" 2>&1); rc=$?
[ $rc = 0 ] || { echo "$now NAMED-COVER #$p $h8 none: $(echo "$st" | tail -n 1 | cut -c1-160)"; exit 0; }
mapfile -t S <<< "$st"; lab=$(printf '%s ' "${S[@]%%|*}")
if [ "${AUTOCOVER_DRY:-0}" = 1 ]; then echo "$now NAMED-COVER DRY #$p $h8 would launch cover${p}g1281: $lab"; printf '  %s\n' "${S[@]}" | cut -c1-300; exit 0; fi
: > "$mk"; echo "$now NAMED-COVER LAUNCH-BG #$p $h8 cover${p}g1281: $lab"
SLOTPICK_TAGHINT="cover${p}g1281 #$p" L6_ENV_U=1 setsid bash /tmp/lane_six/queue-X-l1-rows-run.sh "cover${p}g1281" "$H" "${S[@]}" >> "$RR/launch/.namedcover-$p-$h8.out" 2>&1 < /dev/null &
