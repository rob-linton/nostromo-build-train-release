import subprocess,sys,re,os
R='/home/reviewer/src/sample_project6'
INT='e151cb978c98e2c5f0b9345ad0bf5084fe4c7030'
def sh(*a,cwd=R,ok=(0,)):
    p=subprocess.run(a,cwd=cwd,capture_output=True,text=True,errors='replace')
    return p.returncode,p.stdout,p.stderr
heads=[("15518","84c2060f952b275ce579eeb7807d9104e9992602","e226311e","/var/tmp/l3-w-15518"),
("15519","7d427b915cccb3e16cfb694dc100e5f83644ed52","4ca7e31d","/var/tmp/l3-b10-15519"),
("15948","125efe51da1cd0f101119abed09ca793e30c9991","81ca5325","/var/tmp/l3-w-15948"),
("15134","511bc8d6a249284e43e7beb386210897b6eb1727","bae7a182","/var/tmp/l3-b10-15134"),
("15130","5bd9f8bbe4c4f5855c4b91019828a8a1dc533a1f","a4d7e854","/var/tmp/l3-b10-15130"),
("14959","cd6523babed446d0ced8ab588d255592d949e6d0","ca1aa3c9","/var/tmp/l3-rr14959"),
("15267","8ddd7afd196e2f01ed149f43c51ac829c82fa2ef","09aa7165","/var/tmp/sample_project-agents-l1-s1413"),
(None,"2e450154aec72aba2b9b4c77b0ab6cc89a1644ce",None,"/var/tmp/sample_project-agents-l1")]
# fetch int and main
sh('git','fetch','-q','origin','integration/ExampleOrg-agents','main')  # may hit network
print('int rev', sh('git','cat-file','-t',INT)[1].strip())
mig=lambda rev: sh('git','ls-tree','--name-only',rev,'backend/migrations/')[1].split('\n')
def maxmig(rev):
    n=[os.path.basename(x) for x in mig(rev) if x]
    return max([re.match(r'(\d{14})',x).group(1) for x in n if re.match(r'\d{14}',x)] or ['none'])
om=sh('git','rev-parse','origin/main')[1].strip()
print('origin/main',om,'maxmig int',maxmig(INT))
def emset(rev):
    s=set()
    rc,o,_=sh('git','grep','-h','-P',r'\x{2014}',rev)
    for l in o.split('\n'):
        s.add(re.sub(r'\d+','#',l.strip()))
    return s
norm=lambda l: re.sub(r'\d+','#',l.strip())
base_sets={'int':emset(INT),'main':emset(om)}
res=[]
for pr,sha,lease,wt in heads:
    s8=sha[:8]; out=[]
    P=out.append
    P(f"== PR {pr} sha {sha}")
    rc,o,e=sh('git','fetch','-q',wt,f'+{sha}:refs/l6chk/pc-{s8}'); P(f"fetch rc={rc} {e.strip()}")
    head=sh('git','rev-parse','HEAD',cwd=wt)[1].strip()
    br=sh('git','branch','--show-current',cwd=wt)[1].strip()
    dirty=len([x for x in sh('git','status','--porcelain',cwd=wt)[1].split('\n') if x])
    P(f"worktree {wt} HEAD==sha {head==sha} branch {br} dirty {dirty}")
    lease_ok=None; ff=None
    if pr:
        rc,o,e=sh('timeout','60','gh','pr','view',pr,'--json','headRefName,headRefOid,baseRefName,isDraft,state,labels')
        P("gh "+o.strip()+e.strip())
        import json
        j=json.loads(o); hr=j['headRefName']
        rc,o,e=sh('timeout','60','git','ls-remote','origin',f'refs/heads/{hr}')
        rsha=o.split()[0] if o.strip() else ''
        P(f"remote {hr} {rsha}")
        lease_ok= rsha.startswith(lease) and j['headRefOid']==rsha
        P(f"lease_ok {lease_ok} (gh oid {j['headRefOid'][:8]} base {j['baseRefName']} draft {j['isDraft']} state {j['state']})")
        sh('git','fetch','-q','origin',rsha) 
        ff=sh('git','merge-base','--is-ancestor',rsha,sha)[0]==0
        P(f"ff {ff}")
    else:
        rc,o,e=sh('timeout','60','git','ls-remote','origin','refs/heads/PR/agents-l1-s13-13-collate')
        P(f"remote branch absent {not o.strip()} rc={rc} out={o.strip()!r}")
        lease_ok=(not o.strip())
    bc=sh('git','merge-base','--is-ancestor',INT,sha)[0]==0
    P(f"base contained {bc}")
    ss=sh('git','diff','--shortstat',INT,sha)[1].strip(); P("shortstat "+ss)
    names=sh('git','diff','--name-status',INT,sha)[1].split('\n')
    touch=[n for n in names if re.search(r'backend/migrations|Cargo\.(lock|toml)$',n)]
    P("migr/cargo files: "+(' | '.join(touch) or 'none'))
    added=[n.split('\t')[1] for n in names if n.startswith('A') and 'backend/migrations/' in n]
    mx=maxmig(INT)
    pf=[re.match(r'(\d{14})',os.path.basename(a)) for a in added]
    pf=[m.group(1) for m in pf if m]
    P(f"added migrations {added} int max {mx} order_ok {all(p>mx for p in pf)}")
    rc,o,e=sh('git','merge-tree','--write-tree',INT,sha)
    P(f"merge-tree rc={rc} first={o.split(chr(10))[0]} conflicts={[l for l in (o+e).split(chr(10)) if 'CONFLICT' in l]}")
    msgs=sh('git','log','--format=%B',f'{INT}..{sha}')[1]
    ai=len([l for l in msgs.split('\n') if re.search(r'co-authored-by|generated with|anthropic|claude code',l,re.I)])
    P(f"AI lines {ai}")
    mb=sh('git','merge-base',sha,om)[1].strip()
    sets=[base_sets['int'],base_sets['main'],emset(mb)]
    known=set().union(*sets)
    diff=sh('git','diff',INT,sha)[1]
    f=None;cur=[];
    for l in diff.split('\n'):
        if l.startswith('+++ '): f=l[4:]; continue
        if l.startswith('+') and '—' in l: cur.append((f,l[1:]))
    new=[(f,l) for f,l in cur if norm(l) not in known]
    P(f"emdash total {len(cur)} not-new {len(cur)-len(new)} new {len(new)}")
    for f,l in new:
        key=l.strip()[:60]
        c=sh('git','log','--format=%h',f'-S{key}',f'{INT}..{sha}','--',f.replace('b/','',1))[1].split()
        P(f"  NEW [{f}] commits={c}: {l.strip()}")
    txt='\n'.join(out); open(f'/tmp/lane_six/precheck-{s8}.txt','w').write(txt+'\n'); print(txt)
    res.append((pr,s8,lease_ok,ff,bc,dirty==0 and head==sha,br,ss,added,len(cur),len(new),ai,rc))
print()
for r in res: print(r)
