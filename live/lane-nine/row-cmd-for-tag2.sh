#!/bin/bash
# L9 copy of L6 row-cmd-for-tag.sh that ALSO reads slotpick-launched lines (their L6_SLOT=$(...) is set to the tag's slot for the dry run).
# L6 1 Dec: print "<H40>\t<launch cmd, L6_SLOT removed>" for a queued non-gated row tag, by dry-running each candidate wcmd line
# (wcmd/<PR>*.txt lines whose L6_SLOT is the tag's letter) and keeping the one whose DRYQ tag equals the tag. Exit 1 unless exactly one.
set -u; T=$1; cd /var/tmp/example-lane/rr
SL=${T##*-}; s8=$(echo "$T" | grep -oE -- '-[0-9a-f]{8}-[a-z0-9]$' | cut -c2-9); PR=$(echo "$T" | grep -oE '[0-9]{5}' | head -n 1)
H=$(git -C /home/reviewer/src/sample_project6 rev-parse "$s8" 2>/dev/null); [ ${#H} = 40 ] || { echo "NO-SHA $s8"; exit 1; }
n=0; out=
for f in wcmd/*.txt; do [ -f "$f" ] || continue
 while IFS= read -r ln; do case "$ln" in *queue-X-gated.sh*|"") continue;; esac
  ln=$(echo "$ln" | sed -E "s/L6_SLOT=\\$\\(bash slotpick\\.sh[^)]*\\)/L6_SLOT=$SL/")
  echo "$ln" | grep -qE "(^| )L6_SLOT=$SL( |$)" || continue
  d=$(echo "$ln" | sed -E 's/bash (queue-[A-Za-z0-9-]+\.sh)/bash dryq.sh \1/g')
  # 2 Dec fix (L6/XO): a line is only ever DRY-run. Refuse any line that is not exactly one `bash queue-*.sh` call
  # rewritten to dryq.sh, or that still holds another command (; & | ` $( other than $H). Never execute it.
  [ "$(grep -o 'bash dryq\.sh' <<<"$d" | wc -l)" = 1 ] || continue
  grep -qE '[;&|`]|\$\(' <<<"$d" && continue
  grep -qE '(^| )bash queue-' <<<"$d" && continue
  t=$(H=$H bash -c "H=$H; $d" 2>&1 </dev/null | grep -oE 'DETACHED-LAUNCH DRYQ [^ ]+' | awk '{print $3}' | head -n 1)
  [ "$t" = "$T" ] && { c=$(echo "$ln" | sed -E 's/(^| )L6_SLOT=[a-z0-9]+ / /'); [ "$c" != "$out" ] && { n=$((n+1)); out=$c; }; }
 done < "$f"; done
[ $n = 1 ] || { echo "MATCHES=$n for $T"; exit 1; }
printf '%s\t%s\n' "$H" "$out"
