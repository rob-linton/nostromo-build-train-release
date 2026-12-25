#!/usr/bin/env python3
"""hand_and_auto.py: how many merged changes had both a hand-launched row and the automatic one (A277, 25 Dec 2026).
ROWS, NOT STEPS: never call these repeats from this count. On 25 Dec 237 of 261 hand rows held a step the automatic row lacked.

Usage: hand_and_auto.py      read-only; prints 2, 8 and 24 h. "Automatic" = a row named l6one<PR> or cover<PR>; anything else at the merged head is by hand.
The hand hours are the most that can be saved, not a promise: a hand row can hold a step the automatic one does not.
"""
import os,sys,importlib.util,sqlite3,time,collections,re,json,statistics as st
sp=importlib.util.spec_from_file_location('pf',os.path.join(os.path.dirname(os.path.abspath(__file__)),'pr_flow.py')); pf=importlib.util.module_from_spec(sp); sp.loader.exec_module(pf)
now=time.time(); c=sqlite3.connect(f'file:{pf.DB}?mode=ro',uri=True)
D=pf.load(now-24*3600,now)
auto=lambda t:re.match(r'(l6one|cover)\d+',t)
for h in (2,8,24):
    n=both=0; hh=ah=0; dup=0; serial=0; sh=0; pre=0
    for p in D['merged']:
        if pf.ts(p['mergedAt'])<now-h*3600: continue
        H=p['headRefOid']; R=c.execute("select tag,started_at,ended_at,rc,steps from rows where sha=? and started_at>0 and ended_at>0",(H,)).fetchall()
        if not R: continue
        n+=1; A=[r for r in R if auto(r[0])]; X=[r for r in R if not auto(r[0])]
        hh+=sum(r[2]-r[1] for r in X)/3600; ah+=sum(r[2]-r[1] for r in A)/3600
        if A and X:
            both+=1; f=min(r[1] for r in A); go=max(pf.first_ready(p),pf.head_time(p))
            pre+=sum(max(0,min(r[2],go)-r[1]) for r in X if r[1]<go)/3600
            if f>max(r[2] for r in X if r[1]<f) -60 if any(r[1]<f for r in X) else False: serial+=1; sh+=(max(r[2] for r in A)-f)/3600
            j=lambda L:' '.join(r[4] or '' for r in L)
            dup+=('parked-library-query-audit' in j(A) and 'parked-library-query-audit' in j(X))
    print(h,'h: merged heads with rows',n,'| hand AND automatic rows',both,'| row-hours hand %.1f, automatic %.1f'%(hh,ah),'| automatic started only after the hand row ended',serial,'PRs, their automatic rows %.1f h'%sh,'| hand row time before the PR was ready %.1f h'%pre,'| parked-library audit in both',dup)
S=collections.Counter(); K=collections.Counter()
for tag,a,b,rc,steps in c.execute("select tag,started_at,ended_at,rc,steps from rows where started_at>? and ended_at>0",(now-24*3600,)):
    k='automatic' if auto(tag) else 'L6 hand (l7..)' if re.match(r'l7\w\w-',tag) else 'other: '+re.match(r'[a-z]*\d?',tag)[0]
    S[k]+=(b-a)/3600; K[k]+=1
print('all rows 24 h:',[(k,K[k],round(v)) for k,v in S.most_common(9)])
