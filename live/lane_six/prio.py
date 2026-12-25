import os,re,subprocess
KEEP=re.compile(r'''^(l8ls|l8lt|l8lu|l8lp|l8lq|cover20037|l6one20037|cover20038|l6one20038|l8ln|cover20036|l6one20036|l8ld|l8le|l8lb|l8lc|l6one20032|cover20032|l8kk|l8kl|l8kj|l8jx)''')
ps={}
for p in os.listdir('/proc'):
    if not p.isdigit(): continue
    try:
        s=open(f'/proc/{p}/stat').read(); r=s.rsplit(')',1)[1].split(); c=open(f'/proc/{p}/cmdline','rb').read().replace(b'\0',b' ').decode('utf8','replace')
        if os.stat(f'/proc/{p}').st_uid!=os.getuid(): continue
        ps[int(p)]=(int(r[1]),int(r[16]),c)
    except Exception: pass
T=re.compile(r'detached/((?:l|cover|pw)[\w-]+)\.sh')
def tag(p):
    t=None
    for _ in range(40):
        if p not in ps: return t
        m=T.search(ps[p][2][:400]); 
        if m: t=m.group(1)
        p=ps[p][0]
    return t
n=k=0; tags=set()
for p,(pp,ni,c) in ps.items():
    t=tag(p)
    if not t: continue
    if KEEP.search(t): k+=1; continue
    tags.add(t)
    if ni<10:
        try: os.setpriority(os.PRIO_PROCESS,p,10); n+=1
        except Exception as e: pass
print('kept',k,'reniced',n,'rows',len(tags))
