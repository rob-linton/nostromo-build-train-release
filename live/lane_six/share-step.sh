#!/bin/bash
# share-step.sh <step file> : with SHARE=<cores> every step runs held on those cores, at the lowest priority (3 January, beside the release half; the optimiser's whole cores 36-47,84-95). Without SHARE: nothing.
[ -n "${SHARE:-}" ] || exit 0
[[ "$SHARE" =~ ^[0-9,-]+$ ]] || { echo "SHARE wrong"; exit 2; }
python3 -I - "$1" "$SHARE" <<'PY'
import sys,re
p,c=sys.argv[1:3]; out=[]
for l in open(p).read().split('\n'):
    if l.startswith('T:') and '|' in l and 'SHARE-HELD' not in l:
        n,cmd=l.split('|',1)
        l=n+'|( taskset -cp '+c+' $BASHPID >/dev/null && renice -n 19 -p $BASHPID >/dev/null && ionice -c3 -p $BASHPID || exit 9; echo "SHARE-HELD $(taskset -cp $BASHPID | sed "s/.*: //") threads=$(nproc) nice=$(nice)"; '+cmd+' )'
    out.append(l)
open(p,'w').write('\n'.join(out))
PY
[ "$(grep -c '^T:' "$1")" = "$(grep -c 'SHARE-HELD' "$1")" ] || { echo SHARE-NOT-IN-EVERY-STEP; exit 2; }
echo "SHARE $SHARE in $(grep -c SHARE-HELD "$1") steps of $1"
