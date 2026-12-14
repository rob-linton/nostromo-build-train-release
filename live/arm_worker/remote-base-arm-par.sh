#!/bin/bash
# remote-base-arm-par.sh (stdin script ON the build host; L6 14 Dec, staged): bash -s -- base-<sha8> <PR> <b64 json list of gate keys>
# Worktree at refs/l9/pr-base-<sha8> (push-refs.sh), selection = the PR arm's own /tmp/l6-<PR>-sel.json entries for exactly those
# keys (same script and args the PR arm ran); a key with no entry there gets rc ARM-FAIL (NOT RUN, never a pass). Private Redis and
# the parallel executor as remote-arm-par.sh; prints ARM / ARM-DONE and removes its own worktree.
set -u; n=$1; PR=$2; KB=$3
[[ "$n" =~ ^base-[0-9a-f]{8}$ && "$PR" =~ ^[0-9]{1,7}$ && "$KB" =~ ^[A-Za-z0-9+/=]+$ ]] || { echo "ARM-FAIL bad args"; exit 2; }
rm -f /tmp/l6-$n-res-par.json
cd ~/sample_project || exit 2; mkdir -p ~/gatearm; W=~/gatearm/wt-$n-par
if [ -d $W ]; then git -C $W checkout -q -f --detach refs/l9/pr-$n && git -C $W clean -fdq; else git worktree add -q --detach $W refs/l9/pr-$n; fi || { echo "ARM-FAIL worktree"; exit 3; }
h8=$(git -C $W rev-parse --short=8 HEAD); echo "ARM $n head=$h8 base=$h8 from=#$PR host=$(hostname) $(date -u +%TZ)"
python3 - "$n" "$PR" "$KB" <<'PY' || { echo "ARM-FAIL selection"; exit 4; }
import json,sys,base64
n,pr,kb=sys.argv[1:4]; keys=json.loads(base64.b64decode(kb))
try: sel=json.load(open(f'/tmp/l6-{pr}-sel.json'))['gates']
except Exception as e: sel=[]; print(f'BASE-ARM-NO-PR-SELECTION /tmp/l6-{pr}-sel.json ({e})')
by={g['key']:g for g in sel}; g=[by[k] for k in keys if k in by]; miss=[k for k in keys if k not in by]
for k in miss: print('BASE-ARM-GATE-NOT-FOUND', k)
json.dump({'files':[],'gates':g},open(f'/tmp/l6-{n}-sel.json','w')); json.dump(miss,open(f'/tmp/l6-{n}-miss.json','w'))
print('SELECTED', len(g), 'of', len(keys), '(the red gates of #'+pr+')')
PY
while :; do for k in 0 1 2 3 4 5 6 7; do exec 7>/tmp/l6-arm-redis-$k.lock; flock -n 7 && break 2; exec 7>&-; done; sleep 15; done
AP=$((7480 + k)); redis-cli -p $AP shutdown nosave >/dev/null 2>&1; bash /home/builduser/locks/slot-redis.sh $AP 7>&- >/dev/null 2>&1
trap 'redis-cli -p $AP shutdown nosave >/dev/null 2>&1' EXIT
redis-cli -p $AP ping >/dev/null 2>&1 || { echo "ARM-FAIL private redis $AP did not start"; exit 5; }
export REDIS_URL=redis://localhost:$AP; echo "ARM-REDIS $n port=$AP"; export NOSTROMO_CARGO_LOCK=/tmp/l6-arm-$n-cargo.lock
t0=$(date +%s); python3 /var/tmp/l6-docsgate-exec-par.py $W /tmp/l6-$n-sel.json /tmp/l6-$n-res-par.json > /tmp/l6-$n-exec-par.log 2>&1
python3 - "$n" <<'PY'
import json,sys
n=sys.argv[1]
try: r=json.load(open(f'/tmp/l6-{n}-res-par.json'))
except Exception: r=[]
for k in json.load(open(f'/tmp/l6-{n}-miss.json')): r.append({'key':k,'rc':'ARM-FAIL','secs':0,'cargo_blocked':0,'tail':'NOT RUN: no entry for this key in the PR arm selection on this host'})
json.dump(r,open(f'/tmp/l6-{n}-res-par.json','w'))
PY
echo "ARM-DONE $n secs=$(( $(date +%s)-t0 ))"; grep -E "GATE rc=|SUMMARY" /tmp/l6-$n-exec-par.log
cd ~/sample_project && { git worktree remove --force "$W" 2>/dev/null || rm -rf --one-file-system "$W"; git worktree prune 2>/dev/null; }
[ -e "$W" ] && echo "ARM-WT-KEPT $n (remove failed)" || echo "ARM-WT-REMOVED $n"
