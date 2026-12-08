#!/usr/bin/env python3
# Read-only census of open non-main PRs: git object reads in G only (no GitHub writes). Output: census-data.json
import json,subprocess,re,sys,os
from concurrent.futures import ThreadPoolExecutor
G='/home/reviewer/src/sample_project'; R='/var/tmp/lane-nine/'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def g(*a,ok=True):
    p=subprocess.run(['git','-C',G,*a],capture_output=True,text=True,env=env,errors='replace'); return p.returncode,p.stdout
d=json.load(open(R+'census-raw.json')); n=[x for x in d if x['baseRefName']!='main']
tip=g('rev-parse','origin/integration/ExampleOrg-agents')[1].strip()
byhead={x['headRefName']:x for x in d}
def lane(x):
    h=x['headRefName'].lower()
    m=re.search(r'(?:^|[/_-])l(\d)(?:[-_/]|$)',h); return 'L'+m[1] if m else '?'
def one(x):
    H=x['headRefOid']; b=x['baseRefName']; r=dict(n=x['number'],title=x['title'],lane=lane(x),base=b,draft=x['isDraft'],upd=x['updatedAt'][:10],head=H,branch=x['headRefName'])
    if g('cat-file','-e',H)[0]: r['err']='no object'; return r
    p=byhead.get(b); r['parent']=p['number'] if p else None
    bo=p['headRefOid'] if p else None
    if b=='integration/ExampleOrg-agents': bo=tip
    elif not bo:
        rc,o=g('rev-parse','-q','--verify','refs/l9census/base/'+b); bo=o.strip() if rc==0 else None
    r['base_exists']=bool(bo)
    mbt=g('merge-base',tip,H)[1].strip(); own=g('merge-base',bo,H)[1].strip() if bo else mbt
    r['behind']=int(g('rev-list','--count',H+'..'+tip)[1] or 0); r['mb']=mbt; r['parent_contained']=(bo==own) if bo else None
    f=[l for l in g('diff','--name-only','--no-renames',own,H)[1].split('\n') if l]
    r['files']=len(f); r['code']=len([y for y in f if re.match(r'(backend|frontend|chat|packages|scripts|deploy|tools)/',y)])
    r['mig']=[y.split('/')[-1][:14] for y in f if re.match(r'backend/migrations/\d{14}',y) and g('cat-file','-e',own+':'+y)[0]]
    rc,o=g('merge-tree','--write-tree','--name-only','--no-messages',tip,H); L=o.strip().split('\n')
    r['conf']=(rc==1); cf=[y for y in L[1:] if y] if rc==1 else []; r['conf_code']=len([y for y in cf if re.match(r'(backend|frontend|chat|packages|scripts|deploy|tools)/',y)]); r['conf_n']=len(cf)
    # own files whose content at head already equals the tip: landed already?
    cf2=[y for y in f if re.match(r'(backend|frontend|chat|packages|scripts|deploy|tools)/',y)]
    if cf2:
        def bl(c): return {l.split('\t')[1]:l.split()[2] for l in g('ls-tree','-r',c,'--',*cf2[:400])[1].split('\n') if l}
        a,t=bl(H),bl(tip); r['same']=sum(a.get(y)==t.get(y) for y in cf2); r['newgone']=sum(1 for y in cf2 if y in a and y not in t)
    if rc==0:
        r['net']=len([1 for y in g('diff','--name-only',tip,L[0])[1].split('\n') if y])
    return r
with ThreadPoolExecutor(6) as e: out=list(e.map(one,n))
json.dump(dict(tip=tip,prs=out),open(R+'census-data.json','w'),indent=0); print(len(out),'err',[r['n'] for r in out if 'err' in r])
