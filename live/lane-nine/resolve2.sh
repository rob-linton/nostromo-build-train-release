#!/bin/bash
# resolve2.sh <tag>: print "<H40>\t<launch cmd>" for a queued row launched straight from a queue-X file (q <prefix>${L6_TAGSFX:-}-...),
# by dry-running (L6's dryq.sh) each queue-X file whose q prefix starts the tag stem, with the tag's slot and suffix. Exit 1 unless exactly one.
set -u; T=$1; cd /var/tmp/example-lane/rr
SL=${T##*-}; s8=$(echo "$T" | grep -oE -- '-[0-9a-f]{8}-[a-z0-9]{1,2}$' | cut -c2-9); stem=${T%-*-*}
H=$(git -C /home/reviewer/src/sample_project6 rev-parse "$s8" 2>/dev/null); [ ${#H} = 40 ] || { echo "NO-SHA $s8"; exit 1; }
hits=()
# review HIGH: only the LONGEST queue-X prefix that starts the stem may match (classa vs classa4), never a shorter one
best=$(grep -ohE 'q [a-z0-9]+\$\{L6_TAGSFX' queue-X-*.sh | awk '{print $2}' | sed 's/\${L6_TAGSFX//' | sort -u |
  while read -r pp; do case $stem in "$pp"*) echo "${#pp} $pp";; esac; done | sort -n | tail -n 1 | cut -d' ' -f2)
[ -n "$best" ] || { echo "MATCHES=0 for $T: no queue-X prefix"; exit 1; }
for f in queue-X-*.sh; do
  for pre in $(grep -oE 'q [a-z0-9]+\$\{L6_TAGSFX' "$f" | awk '{print $2}' | sed 's/\${L6_TAGSFX//' | sort -u); do
    [ "$pre" = "$best" ] || continue; sfx=${stem#"$pre"}
    t=$(H=$H L6_SLOT=$SL L6_TAGSFX=$sfx bash dryq.sh "$f" "$H" 2>&1 </dev/null | grep -oE 'DETACHED-LAUNCH DRYQ [^ ]+' | awk '{print $3}' | head -n 1)
    [ "$t" = "$T" ] && hits+=("$( [ -n "$sfx" ] && printf 'L6_TAGSFX=%s ' "$sfx")bash $f \$H")
  done
done
[ ${#hits[@]} = 1 ] || { echo "MATCHES=${#hits[@]} for $T: ${hits[*]:-}"; exit 1; }
printf '%s\t%s\n' "$H" "${hits[0]}"
