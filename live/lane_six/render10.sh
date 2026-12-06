L=$HOME/review_lane/detached/tagx-1234-q.log; [ -f $L ] || { echo "REFUSE no log"; exit 1; }
grep -q 'REMOTE-RUN START' $L || { echo "REFUSE not started (use ec2-cancel-queued.sh)"; exit 1; }
ENDED=0
if [ "1" = 1 ]; then grep -E '^NOT-RUN' $L | grep -vq '^NOT-RUN cancelled-while-queued' && { echo "REFUSE already ended (a NOT-RUN other than cancelled-while-queued)"; exit 1; }
  grep -q '^DETACHED-END' $L && ENDED=1
else grep -qE '^DETACHED-END|^NOT-RUN' $L && { echo "REFUSE already ended"; exit 1; }; fi
own=" "; for f in /proc/[0-9]*/fd/1; do [ "$(readlink $f 2>/dev/null)" = "$L" ] && { q=${f#/proc/}; own="$own${q%%/*} "; }; done
me=$(ps -o sid= -p $$ | tr -d ' ')
if [ $ENDED = 1 ]; then   # fix 10: a DETACHED-END row is refused only when nothing of it is alive
  W=$(for f in /proc/[0-9]*/fd/1 /proc/[0-9]*/fd/2; do [ "$(readlink $f 2>/dev/null)" = "$L" ] && { q=${f#/proc/}; echo ${q%%/*}; }; done
     for c in /proc/[0-9]*/cmdline; do [ "$(tr '\0' ' ' < $c 2>/dev/null)" = "bash ${L%.log}.sh " ] && { q=${c#/proc/}; echo ${q%%/*}; }; done)
  SS=$(for q in $W; do ps -o sid= -p $q 2>/dev/null; done | tr -d ' ')
  ds=$(grep -m1 -oE '^DETACHED-SID sid=[0-9]+ start=[0-9]+' $L); dsid=$(echo "$ds" | sed -nE 's/.*sid=([0-9]+) .*/\1/p'); dst=${ds##*start=}
  if [ -n "$dsid" ]; then if [ -e /proc/$dsid ]; then [ "$(awk '{print $22}' /proc/$dsid/stat 2>/dev/null)" = "$dst" ] && SS="$SS $dsid"
    elif [ -n "$(ps -e -o sid= | tr -d ' ' | grep -x "$dsid")" ]; then SS="$SS $dsid"; fi; fi
  SS=$(printf '%s\n' $SS | grep -E '^[0-9]+$' | grep -vxE "0|1|$me" | sort -u)
  [ -n "$SS" ] || { echo "REFUSE already ended (DETACHED-END and no live process of the row)"; exit 1; }
  set -- $SS; [ $# -eq 1 ] || { echo "REFUSE $# sessions belong to tagx-1234-q: $*"; exit 1; }
  own=" $(ps -e -o pid=,sid= | awk -v s=$1 '$2 == s {print $1}' | tr '\n' ' ')"
  echo "RACED-LIVE tagx-1234-q: DETACHED-END in the log but session $1 still has $(echo $own | wc -w) process(es): stopping it"
fi
m=""; for t in $(pgrep -x timeout); do p=$t; while [ "$p" -gt 1 ] 2>/dev/null; do case "$own" in *" $p "*) m="$m $t"; break;; esac; p=$(awk '{print $4}' /proc/$p/stat 2>/dev/null || echo 1); done; done
set -- $m; g=""
if [ $# -eq 0 ] && [ $ENDED = 1 ]; then echo "STOP tagx-1234-q: no timeout group left, stopping the session"
else [ $# -eq 1 ] || { echo "REFUSE $# timeout candidates:$m"; exit 1; }
  g=$(ps -o pgid= -p $1 | tr -d ' '); [ "$g" = "$1" ] || { echo "REFUSE timeout $1 is not its own group leader (pgid $g)"; exit 1; }
  echo "STOP tagx-1234-q timeout=$1 pgid=$g: $(tr '\0' ' ' < /proc/$1/cmdline | cut -c1-80)"; fi
# item B fix 9 (L9 #518a): the row's detached session (detached-rr.py starts it with setsid -f) can hold a waiter OUTSIDE the
# timeout group (cover15208gb5f1-2e7dfa93-8: build-vm-queue.sh, sleep 86400, load-hold loops lived on). Remember that session now.
S=$(for q in $own; do ps -o sid= -p $q 2>/dev/null; done | tr -d ' ' | grep -v '^$' | sort -u)
case "$S" in ''|0|1|*[!0-9]*|"$me") S="";; esac
mem(){ ps -e -o pid=,sid= | awk -v s="$S" '$2 == s {print $1}'; }
if [ -n "$g" ]; then
kill -TERM -- -$g; w=0; while kill -0 -- -$g 2>/dev/null && [ $w -lt 180 ]; do sleep 1; w=$((w+1)); done
if kill -0 -- -$g 2>/dev/null; then kill -KILL -- -$g; how="KILLED after ${w}s: cleanup did not finish in the 180s grace"; else how="EXITED after ${w}s: cleanup finished"; fi
else   # fix 10, no timeout group: TERM the session, wait the same grace for its EXIT traps, then KILL
  [ -n "$S" ] || { echo "REFUSE no session to stop"; exit 1; }
  kill -TERM $(mem) 2>/dev/null; w=0; while [ -n "$(mem)" ] && [ $w -lt 180 ]; do sleep 1; w=$((w+1)); done
  if [ -n "$(mem)" ]; then kill -KILL $(mem) 2>/dev/null; how="KILLED after ${w}s: session did not exit in the 180s grace"; else how="EXITED after ${w}s: session exited"; fi
fi
# fix 9: only AFTER the job's own cleanup: let the wrapper end by itself (10 s), then TERM, then KILL what is left of the session
left=na; if [ -n "$S" ]; then w2=0; while [ -n "$(mem)" ] && [ $w2 -lt 10 ]; do sleep 1; w2=$((w2+1)); done
  m=$(mem); [ -n "$m" ] && { kill -TERM $m 2>/dev/null; sleep 2; m=$(mem); [ -n "$m" ] && { kill -KILL $m 2>/dev/null; sleep 1; }; }
  left=$(mem | grep -c .); fi
how="$how; session ${S:-unknown} left=$left"
echo "NOT-RUN stopped-superseded utc=$(date -u +%FT%TZ) reason=why stop=${how%%:*}" >> $L; echo "STOPPED pgid=${g:-none} $how"
