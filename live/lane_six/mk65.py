import subprocess,re,os,glob,sys
D='/var/tmp/l6-share/lanes65';R='/home/reviewer/src/sample_project6';M=open('/tmp/lane_six/main65').read().strip()
def g(*a):
    p=subprocess.run(['git','-C',R,*a],capture_output=True,text=True);return p.returncode,p.stdout.strip(),p.stderr
openpr={}
for l in open(D+'/open.tsv'):
    b,n,s,d=l.rstrip('\n').split('\t');openpr[b]=(n,s)
rows=[]
for l in open('/var/tmp/bt-narrow-stage/bundles-waiting.tsv'):
    if l[0]=='#':continue
    f=l.rstrip('\n').split('\t');
    if f[2]=='local':continue
    rows.append((f[2],f[3],f[4].replace('/var/tmp/xo-handoff/','')))
have=set()
out=open(D+'/plan.tsv','w')
for m,h,p in rows:
    b=f'{D}/{m}/{p}';s=f'{D}/side/{m}/'
    rc,o,_=g('bundle','list-heads',b);refs=[x.split()[1] for x in o.splitlines() if x.startswith(h)]
    if not refs: print(h[:8],'NOREF',p,o[:80]);continue
    r=next((x for x in refs if x!='HEAD'),refs[0]);rc,_,e=g('fetch','-q','--no-write-fetch-head',b,f'+{r}:refs/l6/65-{h[:8]}')
    if rc: print(h[:8],'FETCHFAIL',p,e[:200]);continue
    rc,o,_=g('merge-tree','--write-tree','--name-only',M,h);st='CLEAN' if rc==0 else 'CONFLICT'
    if rc==0 and o.split('\n')[0]==g('rev-parse',M+'^{tree}')[1]:st='ONMAIN'
    stem=p[:-7];d=os.path.dirname(p);rd=''
    cand=glob.glob(s+(d+'/*' if d else stem+'*'))
    for c in cand:
        if re.search('READY|NOTE',c): rd+=open(c,errors='replace').read()[:3000]+'\n'
    if any(re.search(r'SUPERSEDED|\.HELD|\.HOLD|WITHDRAWN',os.path.basename(c)) and h[:8] in c for c in cand): st='SUPERSEDED'
    bd=[c for c in cand if re.search('body',c,re.I)]
    x=re.findall(r'[\w./-]*[bB][oO][dD][yY][\w.-]*\.md',rd)
    if not bd: bd=[s+os.path.basename(y) for y in x if os.path.exists(s+os.path.basename(y))]
    if not bd:
        z=re.sub(r'-[0-9a-f]{8,10}$','',stem); bd=[c for c in glob.glob(s+z+'*') if re.search('body',c,re.I)]
    if not bd: bd=[c for c in cand if c.endswith('.md') and 'TESTS' not in c]
    br=r.replace('refs/heads/','')
    if br=='HEAD' or not br.startswith('PR/'):
        y=re.findall(r'PR/[a-z0-9-]+',rd); br=y[0] if y else br
    t=re.search(r'Title:\s*(.+?)(?:\s+Body:|\n|$)',rd);t=t.group(1).strip().rstrip('.') if t else ''
    if not t and bd:
        q=open(bd[0]).read().split('\n')
        for l in q[:4]:
            k=re.match(r'^(?:#+\s*)?(?:\*\*)?(?:(?:PR )?[Tt]itle:?\s*)?((?:feat|fix|docs|test|chore|refactor|perf|style)(?:\([^)]*\))?:.*)',l)
            if k:t='B:'+k.group(1);break
    if not t:t='S:'+g('log','-1','--no-merges','--format=%s',h)[1]
    n=openpr.get(br);out.write('\t'.join([h,br,st,n[0] if n else '-',bd[0] if bd else '-',t,p])+'\n')
    print(h[:8],stem[:34],'|',br,'|',st,'|',('#'+n[0]) if n else '-','|',os.path.basename(bd[0]) if bd else 'NOBODY','|',t[:110])
