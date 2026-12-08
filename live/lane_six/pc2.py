
import subprocess,re,os,json
R='/home/reviewer/src/sample_project6'
def sh(*a,cwd=R):
    p=subprocess.run(a,cwd=cwd,capture_output=True,text=True,errors='replace'); return p.returncode,p.stdout,p.stderr
def tip(ref):
    o=sh('timeout','60','git','ls-remote','origin',f'refs/heads/{ref}')[1]
    return o.split()[0] if o.strip() else ''
sh('git','fetch','-q','origin','main','integration/ExampleOrg-agents')
TIPS={'integration/ExampleOrg-agents':tip('integration/ExampleOrg-agents'),'main':tip('main')}
for t in TIPS.values(): sh('git','fetch','-q','origin',t)
om=TIPS['main']
S='/home/reviewer/src/'
# pr, sha, lease, wt, clone, branch(for new), base, extra
heads=[
("15267","cb9ce99a9cf1a04a5d226bbc5c39d1f4e1eb73a8","09aa7165","/var/tmp/sample_project-agents-l1-s1413","sample_project",None,"integration/ExampleOrg-agents",{}),
(None,"dcc74e48a619f4c9568b7838a3d55fd7bb8ae538",None,"/var/tmp/sample_project-agents-l1","sample_project","PR/agents-l1-s13-13-collate","integration/ExampleOrg-agents",{'phrase':'outside assistant'}),
(None,"b6995f964e2c94a1f09a1790a40e88ef9340b242",None,"/var/tmp/l1-compliance39","sample_project","PR/docs-39-compliance-summary","main",{'anc':'1e70210c159b8741ae5532c5c2920b3237fb0059'}),
("16042","0fded6579a70d04635b401450c6127055cb3220c","95421553","/var/tmp/l1-16042","sample_project",None,"main",{}),
(None,"94345ab4c1366e9d5deac26a54c6cc6b70913521",None,"/var/tmp/sample_project2-docs-mcp-app-wording","sample_project2","PR/docs-ai-app-connected-over-mcp","main",{'phrase':'outside assistant','expmain':'95a1ca66'}),
("15681","fafd11132d900b580e664a87230239f6b26864a3","8141207f","/var/tmp/l3-w-s15681","sample_project3",None,None,{'branch':'PR/l3-nas-mxac-join'}),
("15671","08929d94ab02fff00023f43810bcae38db243025","d3fb5eb2","/var/tmp/l4-rs15671c","sample_project4",None,None,{}),
("16069","1cfe1691d014ebf3b56b954419f42544f1c38a1a","e3661572","/var/tmp/l4-guidedocs","sample_project4",None,None,{}),
("15509","81c928484f8eb38ccdb36e0a61c990f83ceeacdd","9dde2162","/var/tmp/l4-15509r","sample_project4",None,None,{}),
(None,"9f780a54d6d605a1cc27a6d70cc1114e219373f0",None,"/var/tmp/l4-scrub","sample_project4","PR/l4-customer-scrub-internal","main",{'expmain':'95a1ca66'}),
("15871","8880d2b88ae95ce6ddf05be648a982a6b5ee33ae","260c9c90","/var/tmp/l5-ksr5","sample_project5",None,"integration/ExampleOrg-agents",{}),
]
def maxmig(rev):
    n=[os.path.basename(x) for x in sh('git','ls-tree','--name-only',rev,'backend/migrations/')[1].split('\n') if x]
    return max([m.group(1) for m in (re.match(r'(\d{14})',x) for x in n) if m] or ['none'])
norm=lambda l: re.sub(r'\d+','#',l.strip())
def emset(rev):
    return {norm(l) for l in sh('git','grep','-h','-P',r'\x{2014}',rev)[1].split('\n')}
cache={}
def em(rev):
    if rev not in cache: cache[rev]=emset(rev)
    return cache[rev]
res=[]
for pr,sha,lease,wt,clone,newbr,base,ex in heads:
    s8=sha[:8]; out=[]; P=out.append
    P(f"== {'PR '+pr if pr else 'NEW '+str(newbr)} sha {sha}")
    rc,o,e=sh('git','fetch','-q',S+clone,f'+{sha}:refs/l6chk/pc-{s8}'); P(f"fetch from {clone} rc={rc} {e.strip()}")
    head=sh('git','rev-parse','HEAD',cwd=wt)[1].strip()
    br=sh('git','branch','--show-current',cwd=wt)[1].strip()
    dirty=sh('git','status','--porcelain',cwd=wt)[1].split('\n'); dirty=len([x for x in dirty if x])
    P(f"worktree {wt} HEAD==sha {head==sha} branch {br} dirty {dirty}")
    lease_ok=None; ff=None; hr=newbr
    if pr:
        rc,o,e=sh('timeout','60','gh','pr','view',pr,'--json','headRefName,headRefOid,baseRefName,isDraft,state,labels')
        P("gh "+o.strip()+e.strip()); j=json.loads(o); hr=j['headRefName']
        if base is None: base=j['baseRefName']
        elif base!=j['baseRefName']: P(f"!! gh base {j['baseRefName']} != expected {base}")
        if ex.get('branch') and ex['branch']!=hr: P(f"!! headRefName {hr} != {ex['branch']}")
        rsha=tip(hr); P(f"remote {hr} {rsha}")
        lease_ok=rsha.startswith(lease) and j['headRefOid']==rsha
        P(f"lease_ok {lease_ok} (gh oid {j['headRefOid'][:8]} base {j['baseRefName']} draft {j['isDraft']} state {j['state']})")
        sh('git','fetch','-q','origin',rsha)
        ff=sh('git','merge-base','--is-ancestor',rsha,sha)[0]==0; P(f"ff {ff}")
    else:
        r=tip(newbr); lease_ok=(r==''); P(f"remote branch {newbr} absent {lease_ok} ({r!r})")
    if base not in TIPS:
        TIPS[base]=tip(base); sh('git','fetch','-q','origin',TIPS[base])
    B=TIPS[base]; P(f"base {base} tip {B}")
    if ex.get('expmain'): P(f"main tip startswith {ex['expmain']}: {om.startswith(ex['expmain'])}")
    if ex.get('anc'):
        sh('git','fetch','-q',S+clone,ex['anc'])
        P(f"stack base {ex['anc'][:8]} ancestor of head: {sh('git','merge-base','--is-ancestor',ex['anc'],sha)[0]==0}; ancestor of main: {sh('git','merge-base','--is-ancestor',ex['anc'],om)[0]==0}")
    bc=sh('git','merge-base','--is-ancestor',B,sha)[0]==0; P(f"base contained {bc}")
    ss=sh('git','diff','--shortstat',B,sha)[1].strip(); P("shortstat "+ss)
    names=sh('git','diff','--name-status',B,sha)[1].split('\n')
    touch=[n for n in names if re.search(r'backend/migrations|Cargo\.(lock|toml)$',n)]
    P("migr/cargo files: "+(' | '.join(touch) or 'none'))
    added=[n.split('\t')[1] for n in names if n.startswith('A') and 'backend/migrations/' in n]
    mx=maxmig(B); pf=[m.group(1) for m in (re.match(r'(\d{14})',os.path.basename(a)) for a in added) if m]
    orderok=all(p>mx for p in pf); P(f"added migrations {added} base max {mx} order_ok {orderok}")
    rc,o,e=sh('git','merge-tree','--write-tree',B,sha)
    cf=[l for l in (o+e).split('\n') if 'CONFLICT' in l]
    P(f"merge-tree rc={rc} first={o.split(chr(10))[0]} conflicts={cf}")
    msgs=sh('git','log','--format=%B',f'{B}..{sha}')[1]
    ai=len([l for l in msgs.split('\n') if re.search(r'co-authored-by|generated with|anthropic|claude code',l,re.I)]); P(f"AI lines {ai}")
    mb=sh('git','merge-base',sha,om)[1].strip()
    known=em(B)|em(om)|em(mb)
    diff=sh('git','diff',B,sha)[1]; f=None; cur=[]; ph=0
    for l in diff.split('\n'):
        if l.startswith('+++ '): f=l[4:]; continue
        if l.startswith('+'):
            if '—' in l: cur.append((f,l[1:]))
            if ex.get('phrase') and ex['phrase'] in l.lower(): ph+=1
    new=[(f,l) for f,l in cur if norm(l) not in known]
    P(f"emdash total {len(cur)} not-new {len(cur)-len(new)} new {len(new)}")
    for f,l in new:
        c=sh('git','log','--format=%h',f'-S{l.strip()[:60]}',f'{B}..{sha}','--',(f or '')[2:])[1].split()
        P(f"  NEW [{f}] commits={c}: {l.strip()}")
    if ex.get('phrase'): P(f"phrase {ex['phrase']!r} added-line count {ph}")
    txt='\n'.join(out); open(f'/tmp/lane_six/precheck-{s8}.txt','w').write(txt+'\n'); print(txt)
    res.append((pr or newbr,s8,lease_ok,ff,bc,dirty==0 and head==sha,br,ss,len(added),orderok,rc==0 and not cf,ai,len(cur),len(new)))
print()
for r in res: print(r)
