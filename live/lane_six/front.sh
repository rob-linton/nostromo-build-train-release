#!/bin/bash
# front.sh <label> <prefix=enq> ... (L6): under the ledger lock (fd 9, 240 s), back up slotpick-waiters.tsv, then for each
# <prefix=enq> set class 1 and enq on the ONE waiter whose id starts with <prefix> (a prefix starting "cover" matches " <prefix> "
# inside a gaterow id). Missing or ambiguous prefixes are reported, never guessed. Writes only when at least one row changed;
# prints EDITED/NOEDIT. The caller writes the CHANGES line only on EDITED.
set -u; cd /var/tmp/example-lane/rr || exit 1; lab=$1; shift; ts=$(date -u +%Y%m%dT%H%M%SZ)
( flock -w 240 9 || { echo NOLOCK; exit 1; }; cp slotpick-waiters.tsv /tmp/lane_six/slotpick-waiters.tsv.bak-l6-front$lab-$ts
  python3 - "$@" <<'EOF'
import sys
p='/var/tmp/example-lane/rr/slotpick-waiters.tsv'
rows=[l.split('\t') for l in open(p).read().split('\n') if l]
done=[]; miss=[]
for a in sys.argv[1:]:
    k,e=a.rsplit('=',1)
    t=[i for i,r in enumerate(rows) if len(r)>2 and ((' '+k+' ') in r[0] if k.startswith('cover') else r[0].startswith(k))]
    if len(t)!=1: miss.append((k,len(t))); continue
    i=t[0]; o=rows[i][2]; rows[i][2]=e; rows[i][1]='1'; done.append(f"{k}:{o}->{e}")
if done: open(p,'w').write('\n'.join('\t'.join(r) for r in rows)+'\n')
print('EDITED' if done else 'NOEDIT', len(done), done, 'MISS', miss)
EOF
) 9>>slotpick-recent.txt.lock
