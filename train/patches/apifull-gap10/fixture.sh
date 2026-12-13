G=$(cat /tmp/lane_six/gap10/gapline.txt); d=$(mktemp -d); export L6_APIFULL_STAMP=$d/st L6_APIFULL_GAP_S=3 S=abc L6_PPTAG=t; fails=0
run() { local t0=$(date +%s); ( eval "$G" ); echo $(( $(date +%s) - t0 )); }
a=$(run); [ $a -le 1 ] && echo "PASS first start: no wait ($a s)" || { echo "FAIL first waited $a"; fails=$((fails+1)); }
b=$(run); [ $b -ge 2 ] && echo "PASS second within gap waits ($b s)" || { echo "FAIL second waited $b"; fails=$((fails+1)); }
sleep 4; c=$(run); [ $c -le 1 ] && echo "PASS after gap: no wait ($c s)" || { echo "FAIL after gap waited $c"; fails=$((fails+1)); }
n=$(wc -l < $d/st); L6_PP_SKIP_API=1 run >/dev/null; [ $(wc -l < $d/st) = $n ] && echo "PASS SKIP_API: no stamp, no wait" || { echo "FAIL skip wrote"; fails=$((fails+1)); }
( run >/dev/null & run >/dev/null & wait ); x=$(tail -n 2 $d/st | cut -d' ' -f1 | paste -sd' '); set -- $x; [ $(( $2 - $1 )) -ge 2 ] && echo "PASS two concurrent: serialised ($(( $2 - $1 )) s apart)" || { echo "FAIL concurrent $x"; fails=$((fails+1)); }
echo "== stamp:"; cat $d/st; rm -rf $d; echo "$fails failed"; [ $fails = 0 ]
