import subprocess,sys,re
G='/var/tmp/lane-nine/dryG.git'
def g(*a,ok=False):
    r=subprocess.run(['git','--git-dir='+G,*a],capture_output=True,text=True)
    return r.stdout if (r.returncode==0 or ok) else None
STAMP=re.compile(r'20\d{12}|20_\d{3}_\d{3}_\d{3}_\d{3}')
P,cur,prev=sys.argv[1:4]
if not prev: print(f'{P}\t{cur[:8]}\t-\tREAL\tno earlier head with GREEN rows: nothing to credit'); sys.exit()
for x in (cur,prev):
    if g('cat-file','-e',x+'^{commit}') is None:
        subprocess.run(['git','--git-dir='+G,'fetch','-q','origin',x],capture_output=True)
if g('cat-file','-e',prev+'^{commit}') is None: print(f'{P}\t{cur[:8]}\t{prev[:8]}\tCOULD-NOT-LOOK\told head not fetchable'); sys.exit()
ns=g('diff','-M100%','--name-status',prev,cur)
ren=[];other=[]
for l in ns.splitlines():
    f=l.split('\t')
    if f[0]=='R100' and f[1].startswith('backend/migrations/') and f[2].startswith('backend/migrations/'): ren.append(f[1]); continue
    other.append(f[-1])
bad={}
for f in other:
    d=g('diff','-U0',prev,cur,'--',f) or ''
    n=sum(1 for l in d.splitlines() if l[:1] in '+-' and not l.startswith(('+++','---')) and not STAMP.search(l))
    if n: bad[f]=n
if not bad: print(f'{P}\t{cur[:8]}\t{prev[:8]}\tPURE\t{len(ren)} R100 migration rename(s) + {len(other)} file(s) whose every changed line cites a stamp')
else:
    code=[f for f in bad if not f.startswith(('Documentation/','.claude/','docs/'))]
    tot=sum(bad.values())
    top=sorted(bad.items(),key=lambda x:-x[1])[:3]
    print(f'{P}\t{cur[:8]}\t{prev[:8]}\tREAL\t{tot} non-stamp lines in {len(bad)} files ({len(code)} code); renames {len(ren)}; top: '+', '.join(f'{f.split("/")[-1]}:{n}' for f,n in top))
