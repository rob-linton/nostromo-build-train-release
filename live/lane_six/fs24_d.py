import json,re,collections,shlex
D=json.load(open('/tmp/lane_six/fs24_rows.json'));rows=D['rows']
EX=('cover','l9union','l9uniontip','l9unionc','autocover','anc','bat','l6ord','tbt','arm','union')
I1=set("1c 1d d b e z g p x r 1e j a i c k f s q h 1b y".split())
OPV={'-p','--package','--features','-F','--manifest-path','--target-dir','--bin','-j','--jobs','--color','--profile','--exclude','--target','--message-format','--config','-Z'}
POSV={'--test-threads','--skip','--format','--color','--logfile','--report-time','--shuffle-seed','--test-threads'}
SEP={'|','&&',';',')','||','2>&1','>','2>','&'}
def parse_cargo(txt):
    res=[]
    for m in re.finditer(r'cargo\s+(?:\+\S+\s+)?test\b',txt):
        s=txt[m.end():]
        toks=re.split(r'\s+',s.strip())
        t=[];
        for x in toks:
            if x in SEP or x.startswith('>') or x.startswith('2>') or x.endswith(')') and False: break
            if re.search(r'[|;&]',x) : break
            t.append(x.rstrip(')'))
        has_test=has_lib=has_pos=False;pkg=None;man=None;i=0;after=False
        while i<len(t):
            x=t[i]
            if x=='--': after=True;i+=1;continue
            if not after:
                if x=='--test' or x.startswith('--test='): has_test=True; i+=1 if '=' in x else 2; continue
                if x in('--lib',): has_lib=True
                if x in('--bins','--doc','--examples','--benches','--example','--bench','--bin'): has_test=True
                if x in('-p','--package'): pkg=t[i+1] if i+1<len(t) else None
                if x=='--manifest-path': man=t[i+1] if i+1<len(t) else None
                if x in OPV: i+=2;continue
                if x.startswith('-'): i+=1;continue
                if x.startswith('$'): i+=1;continue  # unexpanded var: options
                has_pos=True;i+=1
            else:
                base=x.split('=')[0]
                if base in POSV and '=' not in x: i+=2;continue
                if x.startswith('-'): i+=1;continue
                if x.startswith('$'): i+=1;continue
                has_pos=True;i+=1
        if has_test or has_pos: res.append(('filtered',pkg));continue
        if has_lib:
            res.append(('lib',pkg));continue
        if man and 'sampleci-console' in man: res.append(('console',pkg));continue
        res.append(('whole',pkg))
    return res
def parse_flutter(txt):
    out=[]
    for m in re.finditer(r'flutter\s+test\b',txt):
        t=[]
        for x in re.split(r'\s+',txt[m.end():].strip()):
            if re.search(r'[|;&>\'")]',x): 
                x=re.split(r'[|;&>\'")]',x)[0]
                if x: t.append(x)
                break
            t.append(x)
        files=False;i=0
        while i<len(t):
            x=t[i]
            if x in('--reporter','-r','--name','-n','--plain-name','-N','-j','--concurrency','--tags','-t','--exclude-tags','-x','--timeout'): i+=2;continue
            if x.startswith('-'): i+=1;continue
            files=True;i+=1
        out.append('files' if files else 'whole')
    return out
cache={}
def stext(path):
    if path not in cache:
        try: cache[path]=open(path).read()
        except Exception: cache[path]=''
    return cache[path]
def classify(r):
    sname=r['script'].split('/')[-1]
    args=r['args'].replace('\\','')
    kinds=[]
    if 'scripts/check-tests-lane.sh' in args: kinds.append('1:check-tests-lane.sh')
    if sname=='queue-X-chatfull.sh': kinds.append('2:chatfull')
    if 'scripts/test-build-train.sh' in args: kinds.append('6:test-build-train.sh')
    txt=args
    if sname=='queue-X-fe.sh':
        mode=args.split()[0]
        if mode in('full','core','sui'): kinds.append('5:flutter test whole pkg (fe %s)'%mode)
        txt=''
    elif sname not in('queue-X-gaterow.sh','queue-X-l1-rows-run.sh','queue-X-l1-rows.sh','queue-X-gated-nx.sh','queue-X-chatfull.sh'):
        txt=args+'\n'+stext(r['script'])
    elif sname=='queue-X-chatfull.sh': txt=args
    for k,p in parse_cargo(txt):
        if k=='whole': kinds.append('3:cargo test whole crate (%s)'%p)
        elif k=='lib' and p=='sample_project-api': kinds.append('4:sample_project-api --lib')
        elif k=='console': kinds.append('6:sampleci-console cargo test')
    for k in parse_flutter(txt):
        if k=='whole': kinds.append('5:flutter test whole pkg')
    return kinds
out=[]
for r in rows:
    t=r['tag']
    ex=t.startswith(EX) or 'arm-par' in r['script'] or 'arm_worker' in r['script']
    r['hand']=not ex
    if ex: continue
    r['kinds']=classify(r)
    r['auto']=t.startswith('gated')
    out.append(r)
json.dump({'now':D['now'],'rows':rows},open('/tmp/lane_six/fs24_rows2.json','w'))
fs=[r for r in out if r['kinds']]
print(len(out),len(fs))
for r in out: r['kinds']=list(dict.fromkeys(k for k in r['kinds'] if not (k.startswith('3:') and any(x.startswith('6:sampleci-console') for x in r['kinds']) and '(None)' in k)))
fs=[r for r in out if r['kinds']]
print(len(fs))
json.dump({'now':D['now'],'rows':rows},open('/tmp/lane_six/fs24_rows2.json','w'))
c=collections.Counter(k.split(' ')[0] for r in fs for k in r['kinds']); print(c)
cc=collections.Counter((r['script'].split('/')[-1],r['kinds'][0][:40]) for r in fs); print(cc)
for r in fs:
    if not r['kinds'][0].startswith('1') and not r['kinds'][0].startswith('2'): print(r['tag'],r['kinds'])
