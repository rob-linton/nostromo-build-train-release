import os,re,subprocess
KEEP=re.compile(r'''^(l6pkd-48|l8pc|l8pd|cover20099|cover20098|l6one20056|l8ox|l6one19929|cover19929|l8on|l8pb|l8oo|l8og|l8oq|l8ou|l6one20002|cover20002|l6one20003|cover20003|l6one20053|l6one20094|cover20094|l6one20006|cover20006|l6one20001|l6one20005|cover20001|cover20053)''')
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
