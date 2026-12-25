import re,glob,os,collections,calendar,time
S=re.compile(r'REMOTE-RUN START host=\S+ sha=(\w{8})\w* .*?worktree=(\S+?)/remote-wt/(\S+) .*?utc=(\S+)'); E=re.compile(r'REMOTE-RUN END rc=(\S+) .*?utc=(\S+)')
ts=lambda s:calendar.timegm(time.strptime(s,'%Y-%m-%dT%H:%M:%SZ')); now=time.time(); R=collections.defaultdict(dict); n=noend=0
fs=[]
for d in ('/home/builduser/review_lane/detached',):
    for r,ds,ff in os.walk(d):
        if r.count('/')-d.count('/')>2: ds[:]=[]
        ds[:]=[x for x in ds if x not in('remote-wt','remote-clone','target','.cargo','.rustup','.git') and not x.startswith('remote-target')]
        fs+=[os.path.join(r,f) for f in ff if f.endswith('.log')]
for f in set(fs):
    try:
        if now-os.path.getmtime(f)>400*86400: continue
        b=open(f,'rb'); h=b.read(200000).decode(errors='replace'); b.seek(max(0,os.path.getsize(f)-6000)); t=b.read().decode(errors='replace')
    except OSError: continue
    m=S.search(h)
    if not m: continue
    e=E.findall(t); end=ts(e[-1][1]) if e else None; n+=1
    if end is None:
        noend+=1; end=os.path.getmtime(f)
    R[m[2]][m[3]]=(ts(m[4]),end,m[1],os.path.basename(f),bool(e))
print('rows read',n,'without an end line (last write used)',noend,'folders',len(R)); ov=0; rep=0; mn=[]
if R: print('oldest',time.strftime('%d %b %H:%MZ',time.gmtime(min(v[0] for r in R.values() for v in r.values()))))
for s,r in R.items():
    L=sorted(r.values()); last=None
    for x in L:
        if last and x[0]<last[1]:
            ov+=1; print('OVERLAP',s,last,x)
        if last: rep+=1; mn.append(x[0]-last[1])
        if not last or x[1]>last[1]: last=x
print('row after row in one folder:',rep,'| overlaps:',ov,'| smallest gaps s',sorted(mn)[:6])
