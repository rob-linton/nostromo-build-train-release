# emits: first pick on 2h-2o; MEM-LOW (<40G); LOAD5-HIGH 10 consecutive >90; DISK <1000G; sampler errors
seen=""; hi=0; dw=0
while true; do
  SEEN=/tmp/lane_six/watch-slots8.seen; touch $SEEN
  python3 - <<'P' 2>&1 | while read -r l; do grep -qxF -- "${l%% *}" $SEEN || { echo "PICK $l"; echo "${l%% *}" >> $SEEN; }; done
import sqlite3
c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
for t,s,st,q in c.execute("select tag,slot,state,coalesce(launched_at,queued_at) from rows where slot in ('2h','2i','2j','2k','2l','2m','2n','2o') and tag!='l6s2h-876d6430-2h'"): print(t,s,st,q)
P
  l=$(tail -n 1 /tmp/lane_six/memsample-2h.out)
  case "$l" in *memavail_kB=*) m=$(sed -E 's/.*memavail_kB=([0-9]+).*/\1/' <<<"$l"); l5=$(sed -E 's/.*load5=([0-9.]+).*/\1/' <<<"$l"); d=$(sed -E 's/.*free_root=([0-9]+)G.*/\1/' <<<"$l")
    [ "$m" -lt 41943040 ] && echo "MEM-LOW $l"
    if awk -v x="$l5" 'BEGIN{exit !(x>90)}'; then hi=$((hi+1)); else hi=0; fi; [ $hi -ge 10 ] && { echo "LOAD5-HIGH 10min $l"; hi=0; }
    [ "$d" -lt 1000 ] && [ $dw = 0 ] && { echo "DISK-UNDER-1T $l"; dw=1; } ;;
  *) echo "SAMPLER-ERR $l";; esac
  sleep 60
done
