import os,re,sys,glob,collections
base=sys.argv[1]; files=[l.strip() for l in open(sys.argv[2]) if l.strip()]
logs={}
for part in ('crates-a','crates-b'):
    for p in glob.glob(os.path.join(base,part,'iso','*.log')):
        n=os.path.basename(p)[:-4]; m=re.match(r'(.+)-[0-9a-f]{16}$',n); b=m.group(1) if m else n
        logs.setdefault(b,[]).append((part,p))
def stats(p):
    t=open(p,errors='replace').read()
    res=re.findall(r'test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored',t)
    ps=sum(int(r[1]) for r in res); fl=sum(int(r[2]) for r in res); ig=sum(int(r[3]) for r in res)
    opt=sorted(set(re.findall(r'OPT-IN: (\S+)',t))); sk=sorted(set(re.findall(r'SELF-SKIP: (\S+)',t)))
    r0=len(re.findall(r'running 0 tests',t))
    return ps,fl,ig,opt,sk,len(res),r0
print('== (1) sample_project-crypto test files vs iso binaries')
for f in files:
    if f not in logs: print('MISSING',f); continue
    for part,p in logs[f]:
        ps,fl,ig,opt,sk,nr,r0=stats(p)
        print(f'{f}\t{part}\tpassed={ps} failed={fl} ignored={ig} optin={len(opt)} selfskip={len(sk)}' + (f' running0={r0}' if r0 else '') + ('' if nr else ' NO-RESULT-LINE'))
print('== (2) every iso binary with OPT-IN, SELF-SKIP, 0 passed, ignored or no result line')
for b in sorted(logs):
    for part,p in logs[b]:
        ps,fl,ig,opt,sk,nr,r0=stats(p)
        flags=[]
        if opt: flags.append('OPT-IN x%d [%s]'%(len(opt),', '.join(o.split('::')[-1] for o in opt)[:300]))
        if sk: flags.append('SELF-SKIP x%d [%s]'%(len(sk),', '.join(o.split('::')[-1] for o in sk)[:300]))
        if nr and ps==0: flags.append('0 passed')
        if not nr: flags.append('NO test result line')
        if ig: flags.append('ignored=%d'%ig)
        if flags: print(f'{part}\t{b}\tpassed={ps} failed={fl}\t'+'; '.join(flags))
