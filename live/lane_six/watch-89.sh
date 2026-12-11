# report placement lines and row ends for launchers 2762-2768 (read-only state.db poll)
tags="l6dl16058 l6nr16242d l6gw16242d l6gw15036d l6nr15036e l6fs16290 l6nr16225f l6gw16225f l6gw16290b l6dg16058b l6gw16284 l4sgr16225 l6r40bffb l6r40p3b l6nr2x16284 l6nr16283d gated86283nd l6gw16283d l6rl16283d"
declare -A seen
for i in $(seq 1 1400); do
  for n in 2769 2770 2771 2772 2773 2774 2775 2776; do f=/tmp/lane_six/postcut-rows-$n.sh.out; [ -f $f ] || continue
    while IFS= read -r l; do k="P$n$l"; [ -n "${seen[$k]:-}" ] && continue; seen[$k]=1; echo "PLACE $n: ${l:0:200}"; done < <(grep -aE 'DETACHED-LAUNCH|NOT-LAUNCHED|REFUSE|SKIP|ERROR' $f); done
  out=$(python3 - $tags <<'P'
import sqlite3,sys
c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
for t in sys.argv[1:]:
  for r in c.execute("select tag,host,slot,state,rc,steps from rows where stem=? and started_at>1797028000",(t,)):
    if r[3]=='ended': print(f"END {r[0]} {r[1]}/{r[2]} rc={r[4]} steps={(r[5] or '')[:300]}")
P
)
  while IFS= read -r l; do [ -z "$l" ] && continue; k="E${l%% rc=*}"; [ -n "${seen[$k]:-}" ] && continue; seen[$k]=1; echo "$l"; done <<< "$out"
  sleep 30
done
echo WATCH89-TIMEOUT
