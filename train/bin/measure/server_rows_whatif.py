#!/usr/bin/env python3
"""server_rows_whatif.py: how long a green server row takes, and how many rows end an hour, by the number of server rows (sample_project-api) running at once. Read only; since 24 Dec 2026 21:00 AEDT (96 processors, 64 slots)."""
import sqlite3,time,json,collections,statistics as st,re,bisect,calendar
c=sqlite3.connect("file:/home/reviewer/train-v3/state.db?mode=ro",uri=True); z=lambda s: calendar.timegm(time.strptime(s,'%Y-%m-%dT%H:%M:%SZ')); T0=z('2026-12-24T10:00:00Z'); now=time.time()
R=c.execute("select tag,kind,pr,started_at,ended_at,rc,steps,state from rows where started_at>? and started_at is not null",(T0,)).fetchall()
big=lambda s: bool(re.search(r'sample_project-api|server|T:api\d',s or ''))
I=[]
for t,k,p,a,b,rc,s,state in R:
    b=b or now; L=[x[1] for x in json.loads(s or '[]')]; I.append((a,b,any(big(x) for x in L),t,rc,len(L)))
# minutes: rows running, big rows running
N=int((now-T0)//60); run=[0]*(N+1); bg=[0]*(N+1)
for a,b,g,*_ in I:
    for m in range(max(0,int((a-T0)//60)),min(N,int((b-T0)//60))+1): run[m]+=1; bg[m]+=g
# host busy per minute from load-spikes.log
B={}
for l in open('/home/reviewer/train-v3/load-spikes.log',errors='replace'):
    l=l.lstrip('\0'); m=re.match(r'(\S+Z) worker_b LOAD ([\d.]+) .*CPU busy=(\d+)%',l)
    if m: B[int((z(m[1])-T0)//60)]=(int(m[3]),float(m[2]))
print('minutes with a busy reading',len(B),'of',N)
E1=[(a,b,g,t) for a,b,g,t,rc,n in I if g and rc==0 and b-a>300 and b<now]
print('green big rows',len(E1))
def avg(a,b,A): i=int((a-T0)//60); j=max(i+1,int((b-T0)//60)); q=A[i:j]; return sum(q)/len(q)
G=collections.defaultdict(list)
for a,b,g,t in E1: G[min(int(avg(a,b,bg)//4*4),40)].append((b-a)/60)
print('duration of a green big row by the number of big rows beside it (its own mean)')
for k in sorted(G): v=sorted(G[k]); print('  %2d-%2d n %4d median %5.1f p90 %5.1f'%(k,k+3,len(v),st.median(v),v[int(len(v)*.9)]))
# throughput: per 30-min window: mean big running -> big rows ended, all rows ended, busy
W=collections.defaultdict(list)
ends=sorted(b for a,b,g,t in E1); alle=sorted(b for a,b,g,t,rc,n in I if b<now and rc==0)
for i in range(0,N-30,30):
    q=bg[i:i+30]; n=sum(q)/30; r=sum(run[i:i+30])/30; s=T0+i*60; e=s+1800
    eb=bisect.bisect(ends,e)-bisect.bisect(ends,s); ea=bisect.bisect(alle,e)-bisect.bisect(alle,s); bu=[B[m][0] for m in range(i,i+30) if m in B]
    W[int(n//4*4)].append((eb*2,ea*2,r,st.mean(bu) if bu else None))
print('half hours by big rows running: big rows ended/h, all green rows ended/h, all running, busy %')
for k in sorted(W):
    v=W[k]; b=[x[3] for x in v if x[3] is not None]; print('  %2d-%2d n %3d | big/h %5.1f | all/h %5.1f | running %4.1f | busy %s'%(k,k+3,len(v),st.mean(x[0] for x in v),st.mean(x[1] for x in v),st.mean(x[2] for x in v),'%.0f'%st.mean(b) if b else '-'))
