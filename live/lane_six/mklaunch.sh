#!/bin/bash
# L6 24 Dec: mklaunch.sh <N> "<purpose>" <r|l>:<PR or label>:<sha40>:<stem> ... : write postcut-rows-<N>.sh (header copied), dup-check each, launch as a unit.
set -uo noclobber; N=$1 P=$2; shift 2; F=/tmp/lane_six/postcut-rows-$N.sh; [ -e $F ] && { echo "EXISTS $F"; exit 1; }
{ echo "# L6 $(date -u +%FT%TZ): $P"; sed -n '2,/^export SLOTPICK_CRIT=1$/p' /tmp/lane_six/postcut-rows-11250.sh; } > $F
for x in "$@"; do k=${x%%:*}; r=${x#*:}; st=${r##*:}; r=${r%:*}; H=${r##*:}; lab=${r%:*}; f=/tmp/lane_six/s-$st-${H:0:8}.txt; [ -s $f ] || { echo "NO-STEPS $f"; exit 1; }
 n=$(wc -l < $f); bash /tmp/lane_six/tli-guard.sh $f | grep TLI-MISSING && exit 1; bash /tmp/lane_six/live-dup-check.sh $H $st | grep -qx DUP-NONE || { echo "DUP $st ${H:0:8}"; exit 1; }
 cut -d'|' -f2- $f | grep -nE '^cd ' && { echo "CD-WITHOUT-BRACKETS $f"; exit 1; }   # L6 25 Dec: such a step moves every step after it (l7ks)
 [ $k = r ] && { now=$(gh pr view $lab -R ExampleOrg/sample_project --json headRefOid -q .headRefOid); [ "$now" = "$H" ] || { echo "NOT-THE-PR-HEAD #$lab is ${now:0:8}, not ${H:0:8}: push first, or use l:"; exit 1; }; }   # L6 25 Dec: l7xj was skipped unseen
 if [ $k = r ]; then c="rowsr $lab $H $st 1"; else c="lr $H $st 1 \"$lab\""; fi
 echo "( mapfile -t S < $f; test \${#S[@]} = $n || exit 1; $c \"\${S[@]}\" </dev/null ) &" >> $F; done; echo wait >> $F
[ "${ORD:-0}" = 1 ] && sed -i "s/^export SLOTPICK_CRIT=1\$/export SLOTPICK_CRIT=0/" $F   # observer 24 Dec 16:31: expected-red rows are ordinary (ORD=1)
bash -n $F && systemd-run --user --collect --unit=l6-launch-$N bash -c "bash $F > /var/tmp/l6rd/launch-$N.log 2>&1" 2>&1 | tail -1
