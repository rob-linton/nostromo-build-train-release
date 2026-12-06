#!/usr/bin/env python3
# union0-waits.py <install_epoch> [log]: union start-waits from the sampler's waiters.log snapshots. A union waiter's wait = last
# snapshot its key (script + sha + tag) was seen in - the earliest enqueue time (col 4) across its pick retries; a waiter still present at the last snapshot is OPEN (wait so far). Chat unions
# (tag l9unionc*) apart from main ones. Before = enqueued in the 3 h before the install; after = enqueued at/after it.
import sys, statistics, re
T=int(sys.argv[1]); log=sys.argv[2] if len(sys.argv)>2 else '/tmp/lane_six/trial4/waiters.log'
seen={}; last=0
for l in open(log, errors='replace'):
    f=l.rstrip('\n').split('\t')
    if len(f)>=4 and f[0].isdigit(): last=max(last,int(f[0]))
    if len(f)<8 or 'queue-X-l9union.sh' not in f[1]: continue
    k=f[1].split('|')[0].strip(); t=int(f[0]); enq=int(f[3])
    s=seen.setdefault(k,[enq,t,set()]); s[0]=min(s[0],enq); s[1]=max(s[1],t); s[2].add(f[2])
rows={'before':{'chat':[],'main':[]},'after':{'chat':[],'main':[]}}
for k,(e,l,c) in seen.items():
    if e < T-10800: continue
    per='after' if e>=T else 'before'; kind='chat' if re.search(r'\bl9unionc',k) else 'main'
    rows[per][kind].append((l-e, l>=last-5, k.split()[-1], c))
for per in ('before','after'):
    for kind in ('main','chat'):
        r=rows[per][kind]; w=[x[0] for x in r]
        med=statistics.median(w) if w else None
        print(f"{per:6} {kind:4} n={len(r)} median={'%.0fs'%med if med is not None else '-'} max={'%ds'%max(w) if w else '-'} open={sum(1 for x in r if x[1])} :: " + ' '.join(f"{x[2]}={x[0]}s[cls {','.join(sorted(x[3]))}]{'(open)' if x[1] else ''}" for x in sorted(r, key=lambda x:-x[0])[:6]))
