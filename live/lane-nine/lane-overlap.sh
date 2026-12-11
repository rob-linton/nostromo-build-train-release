# usage (on host): S E TAG ; prints rows whose [sh mtime, log mtime] overlaps [S,E] and that used a lane the TAG used
cd ~/review_lane/detached || exit 2
T=$1; S=$(stat -c %Y "$T.sh"); E=$(stat -c %Y "$T.log")
lanes=$(grep -a -oE "\[test-lane\] lane [0-9]+" "$T.log" | awk '{print $3}' | sort -un | tr '\n' ' ')
echo "TAG $T window $(date -u -d @$S +%TZ)-$(date -u -d @$E +%TZ) lanes: $lanes"
for l in *.log; do t=${l%.log}; [ "$t" = "$T" ] && continue; [ -f "$t.sh" ] || continue
  s=$(stat -c %Y "$t.sh"); e=$(stat -c %Y "$l"); [ "$e" -lt "$S" ] && continue; [ "$s" -gt "$E" ] && continue
  ul=$(grep -a -oE "\[test-lane\] lane [0-9]+" "$l" | awk '{print $3}' | sort -un | tr '\n' ' ')
  hit=""; for x in $lanes; do case " $ul " in *" $x "*) hit="$hit $x";; esac; done
  echo "$( [ -n "$hit" ] && echo SAME-LANE:$hit || echo overlap-only) $t $(date -u -d @$s +%TZ)-$(date -u -d @$e +%TZ) lanes: $ul"
done | sort
