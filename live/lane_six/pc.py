import subprocess,sys,re,json
R='/home/reviewer/src/sample_project6'
def g(*a,check=False):
    p=subprocess.run(['git','-C',R]+list(a),capture_output=True,text=True)
    return p.returncode,p.stdout,p.stderr
sha,base,wt,lease,remote,label=sys.argv[1:7]
sha8=sha[:8]
o=[f"== {label} sha {sha}"]
rc,hd,_=g('rev-parse',sha); 
o.append(f"fetched ref refs/l6chk/pc-{sha8} -> {g('rev-parse','refs/l6chk/pc-'+sha8)[1].strip()}")
if wt!='-':
    h=subprocess.run(['git','-C',wt,'rev-parse','HEAD'],capture_output=True,text=True).stdout.strip()
    br=subprocess.run(['git','-C',wt,'rev-parse','--abbrev-ref','HEAD'],capture_output=True,text=True).stdout.strip()
    st=subprocess.run(['git','-C',wt,'status','--porcelain'],capture_output=True,text=True).stdout.splitlines()
    unt=sum(1 for l in st if l.startswith('??')); dirty=len(st)-unt
    o.append(f"worktree {wt} HEAD==sha {h==sha} branch {br} dirty(tracked) {dirty} untracked {unt}")
rt=remote if remote!='-' else None
if rt:
    o.append(f"remote tip {rt}")
    o.append(f"lease_ok {rt==lease}  (lease {lease})")
    o.append(f"ff {g('merge-base','--is-ancestor',rt,sha)[0]==0}")
else:
    o.append("remote branch absent True; ff n/a")
bt=g('rev-parse',base)[1].strip()
o.append(f"base {base} tip {bt}")
o.append(f"base contained {g('merge-base','--is-ancestor',bt,sha)[0]==0}")
o.append(f"head lacks {g('rev-list','--count',sha+'..'+bt)[1].strip()} base commits; head has {g('rev-list','--count',bt+'..'+sha)[1].strip()} not in base")
o.append("shortstat(base...head) "+g('diff','--shortstat',bt+'...'+sha)[1].strip())
mrc,mo,me=g('merge-tree','--write-tree',bt,sha)
o.append(f"merge-tree rc={mrc} first={mo.splitlines()[0] if mo else ''} conflicts={[l for l in mo.splitlines() if 'CONFLICT' in l]}")
msgs=g('log','--format=%H%n%B%n--END--',bt+'..'+sha)[1]
ai=[l for l in msgs.splitlines() if re.search(r'co-authored-by|generated with|claude code|noreply@anthropic',l,re.I)]
o.append(f"AI lines {len(ai)} {ai[:3]}")
d=g('diff','-U0','--no-color',bt+'...'+sha)[1]
cur=None;ln=0;added=[];removed=set()
for l in d.splitlines():
    if l.startswith('+++ '): cur=l[6:]; continue
    if l.startswith('--- '): continue
    m=re.match(r'@@ -\d+(?:,\d+)? \+(\d+)',l)
    if m: ln=int(m.group(1)); continue
    if l.startswith('+'):
        added.append((cur,ln,l[1:])); ln+=1
    elif l.startswith('-'): removed.add(l[1:].strip())
ED='—'
ea=[a for a in added if ED in a[2]]
tot=sum(a[2].count(ED) for a in ea)
rem=sum(l.count(ED) for l in removed)
new=[a for a in ea if a[2].strip() not in removed]
newc=sum(a[2].count(ED) for a in new)
o.append(f"emdash chars added {tot} (lines {len(ea)}); in removed lines {rem}; not-new {tot-newc} new {newc}")
for a in new[:15]: o.append(f"  NEW {a[0]}:{a[1]}: {a[2].strip()[:100]}")
oa=sum(1 for a in added if re.search('outside assistant',a[2],re.I))
o.append(f"'outside assistant' added {oa}")
am=[l for l in g('diff','--name-only','--diff-filter=A',bt+'...'+sha)[1].splitlines() if l.startswith('backend/migrations/')]
bm=[l.split('/')[-1] for l in g('ls-tree','-r','--name-only',bt,'backend/migrations')[1].splitlines()]
num=lambda s:re.match(r'(\d+)',s).group(1) if re.match(r'\d+',s) else ''
bmax=max([num(x) for x in bm if num(x)] or ['0'])
o.append(f"added migrations {am} base max {bmax} order_ok {all(num(x.split('/')[-1])>bmax for x in am)}")
cf=[l for l in g('diff','--name-only',bt+'...'+sha)[1].splitlines() if l.endswith(('Cargo.toml','Cargo.lock'))]
o.append(f"cargo files {cf}")
open(f'/tmp/lane_six/precheck-{sha8}.txt','w').write('\n'.join(o)+'\n')
print('\n'.join(o))
