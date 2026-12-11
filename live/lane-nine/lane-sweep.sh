# on host: args = h8 heads; for each row log of those heads, list other rows on this host that share a lane in an overlapping window
cd ~/review_lane/detached || exit 2
declare -A LS LE LL
for l in *.log; do t=${l%.log}; [ -f "$t.sh" ] || continue; LS[$t]=$(stat -c %Y "$t.sh"); LE[$t]=$(stat -c %Y "$l"); done
lanes() { grep -a -oE "\[test-lane\] lane [0-9]+" "$1.log" | awk '{print $3}' | sort -un | tr '\n' ' '; }
for h8 in "$@"; do for l in *-"$h8"-*.log; do [ -f "$l" ] || continue; T=${l%.log}; S=${LS[$T]}; E=${LE[$T]}; my=$(lanes "$T")
  hits=""
  if [ -n "$my" ]; then for t in "${!LS[@]}"; do [ "$t" = "$T" ] && continue; [ "${LE[$t]}" -lt "$S" ] && continue; [ "${LS[$t]}" -gt "$E" ] && continue
     ul=$(lanes "$t"); for x in $my; do case " $ul " in *" $x "*) hits="$hits $t(lane$x)";; esac; done; done; fi
  echo "$(hostname | sed 's/nostromo-build-//') $T $(date -u -d @$S +%TZ)-$(date -u -d @$E +%TZ) lanes:[${my% }] $( [ -n "$hits" ] && echo "SAME-LANE:$hits" || echo clean)"
done; done
