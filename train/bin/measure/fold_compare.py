#!/usr/bin/env python3
"""fold_compare.py <pre-fold nextest log> <post-fold nextest log>: read-only. Per-test durations of the same tests before and after
the sample_project-api test fold (#86374, 13 Dec 2026): matched by <stem>::<test> (pre-fold binary id = the stem; post-fold api_NN
binaries name tests <stem>::<test>), lib unit tests as a (weak: they run first) control, ratio by pre-fold duration band, a
linear fit (a constant intercept = spawn cost, a slope = contention), the ratio by position in the post-fold run, and by fold
group with its correlation to group size. Made for the observer's fold-vs-load question; first read 13 Dec 13:3xZ on main
f9fc4ba2 (pre) vs 6f4383d9 (post): integration 2.16x, proportional, no group-size correlation (-0.17)."""
import collections, re, statistics as st, sys
R=re.compile(r'^\s+(PASS|FAIL) \[\s*([\d.]+)s\] \(\s*\d+/\d+\) sample_project-api(?:::(\S+))? (\S+)')
def load(p,folded):
    d={}
    for ln in open(p,errors='replace'):
        m=R.match(ln)
        if not m: continue
        res,secs,binid,test=m.groups(); secs=float(secs)
        if binid is None: key=('lib',test)
        elif folded and re.fullmatch(r'api_\d+',binid): key=('it',test)          # test = <stem>::<name>
        elif not folded: key=('it',f'{binid}::{test}')
        else: key=('other:'+binid,test)
        if key not in d: d[key]=(res,secs)
    return d
a=load(sys.argv[1],False); b=load(sys.argv[2],True)
common=[k for k in a if k in b]
print(f"pre-fold tests {len(a)}, post-fold {len(b)}, matched {len(common)}")
def summ(keys,label):
    r=[b[k][1]/max(a[k][1],1e-3) for k in keys]; d=[b[k][1]-a[k][1] for k in keys]
    if not r: return
    print(f"{label:38s} n={len(keys):5d} ratio median {st.median(r):5.2f}  p90 {sorted(r)[int(.9*len(r))]:5.2f}  added secs median {st.median(d):6.2f}")
lib=[k for k in common if k[0]=='lib']; it=[k for k in common if k[0]=='it']
summ(lib,"LIB unit tests (binary unchanged: load)")
summ(it,"INTEGRATION tests (folded binaries)")
for lo,hi in ((0,0.5),(0.5,2),(2,10),(10,60),(60,1e9)):
    summ([k for k in it if lo<=a[k][1]<hi],f"  integration, pre-fold {lo}-{hi if hi<1e9 else 'inf'} s")
    summ([k for k in lib if lo<=a[k][1]<hi],f"  lib, pre-fold {lo}-{hi if hi<1e9 else 'inf'} s")
# linear fit after = c + m*before on integration tests

xs=[a[k][1] for k in it]; ys=[b[k][1] for k in it]
mx,my=st.mean(xs),st.mean(ys); m=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/sum((x-mx)**2 for x in xs); c=my-m*mx
print(f"fit integration: after = {c:.2f} s + {m:.2f} x before")
xs=[a[k][1] for k in lib]; ys=[b[k][1] for k in lib]
if len(xs)>2:
    mx,my=st.mean(xs),st.mean(ys); m=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/sum((x-mx)**2 for x in xs); c=my-m*mx
    print(f"fit lib:         after = {c:.2f} s + {m:.2f} x before")
print("fastest-decile pre-fold integration tests, median secs before -> after:",
      round(st.median(sorted(a[k][1] for k in it)[:len(it)//10]),3), "->", round(st.median(sorted((b[k][1] for k in sorted(it,key=lambda k:a[k][1])[:len(it)//10])) ),3))
# by position in the post-fold run (sequence number ~ time), the ratio for integration tests, against load then
SEQ=re.compile(r'^\s+(?:PASS|FAIL) \[\s*([\d.]+)s\] \(\s*(\d+)/(\d+)\) sample_project-api(?:::(\S+))? (\S+)')
pos={}
for ln in open(sys.argv[2],errors='replace'):
    m=SEQ.match(ln)
    if m:
        secs,n,N,binid,test=m.groups()
        key=('it',test) if binid and re.fullmatch(r'api_\d+',binid) else ('lib',test) if binid is None else None
        if key: pos[key]=int(n)/int(N)
print("post-fold position decile | n | integration ratio median")
for d in range(10):
    ks=[k for k in it if k in pos and d/10<=pos[k]<(d+1)/10]
    if ks: print(f"  {d*10:3d}-{d*10+10:3d}% | {len(ks):4d} | {st.median(b[k][1]/max(a[k][1],1e-3) for k in ks):.2f}")
grp={}
for ln in open(sys.argv[2],errors='replace'):
    m=SEQ.match(ln)
    if m and m.group(4) and re.fullmatch(r'api_\d+',m.group(4)): grp[('it',m.group(5))]=m.group(4)
size=collections.Counter(grp.values()) if False else None

size=collections.Counter(grp.values())
rows=[]
for g in sorted(size):
    ks=[k for k in it if grp.get(k)==g]
    if len(ks)>=20:
        stems=len(set(k[1].split('::')[0] for k in ks))
        rows.append((g,size[g],stems,st.median(b[k][1]/max(a[k][1],1e-3) for k in ks),st.median(b[k][1]-a[k][1] for k in ks)))
print("group | tests in group | files folded | ratio median | added s median")
for r in rows: print(f"  {r[0]} | {r[1]:4d} | {r[2]:3d} | {r[3]:.2f} | {r[4]:.1f}")
xs=[r[1] for r in rows]; ys=[r[3] for r in rows]
mx,my=st.mean(xs),st.mean(ys); cov=sum((x-mx)*(y-my) for x,y in zip(xs,ys)); vx=sum((x-mx)**2 for x in xs); vy=sum((y-my)**2 for y in ys)
print(f"correlation(group size, ratio) = {cov/(vx*vy)**0.5:.2f} over {len(rows)} groups")
