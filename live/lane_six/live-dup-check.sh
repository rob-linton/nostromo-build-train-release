#!/bin/bash
# live-dup-check.sh <head40|h8> [stem-regex]: before placing, list ACTIVE l6-rows-N launchers that name this head (and stem),
# plus launch records at the head. XO 9 Dec 22:1xZ standing order after the #85849 duplicate tl. Prints DUP-NONE when clear.
h=${1:0:8}; st=${2:-.}; n=0
for u in $(systemctl --user list-units --type=service --state=active --no-legend 'l6-rows-*' | awk '{print $1}'); do
  k=${u#l6-rows-}; k=${k%.service}; f=/tmp/lane_six/postcut-rows-$k.sh; [ -f "$f" ] || continue
  grep -qE "$h" "$f" || continue
  # rows name the head as a literal sha or as $H after an H=<sha> line: report every non-comment row line matching the stem
  # in a launcher whose text holds the head (fixed 22:27Z: the stem filter dropped $H rows)
  grep -nE "$st" "$f" | grep -E '^[0-9]+:\( ' | while read -r l; do echo "LIVE $k: ${l:0:160}"; done
done | tee /tmp/lane_six/.ldc.$$; n=$(grep -c . /tmp/lane_six/.ldc.$$); rm -f /tmp/lane_six/.ldc.$$
r=$(ls /var/tmp/example-lane/rr/launch | grep -- "-$h-" | grep -E "$st" | tr '\n' ' '); [ -n "$r" ] && echo "LAUNCHED $r"
# L6 14 Dec (observer 14:19 AEDT): a row the picker holds (SCHED-HOLD) or that still waits has no unit row line and no launch record
# yet, only a first-ask entry: list entries naming this head, and (stem given) hints that start with the stem and carry no sha
fa=$(awk -F'\t' -v h="$h" -v st="$st" '{ hint=$1; if (index(hint,h)>0) print "FIRSTASK " substr(hint,1,150); else if (st!="." && hint ~ ("^" st) && hint !~ /[0-9a-f]{40}/) print "FIRSTASK(no-sha) " substr(hint,1,150) }' /var/tmp/example-lane/rr/slotpick-first-ask.tsv 2>/dev/null)
[ -n "$fa" ] && echo "$fa"
[ "$n" = 0 ] && [ -z "$r" ] && [ -z "$fa" ] && echo DUP-NONE
