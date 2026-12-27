# A331 measurement: own rows (l6one*) against proof rows at the same commit. Read only: state.db (mode=ro) and rr/launch/*.json. `python3 twice.py`
import sqlite3,os,time,json,re,collections,shlex,statistics as st,sys
now=time.time(); L='/var/tmp/example-lane/rr/launch/'
db=sqlite3.connect('file:%s?mode=ro'%os.path.expanduser('~/train-v3/state.db'),uri=True)
def steps(tag):
    try: a=json.load(open(L+tag+'.json'))['args']
    except Exception: return None
    try: a=shlex.split(a)
    except ValueError: return None
    out={}
    for x in a:
        if x.startswith('T:') and '|' in x: n,c=x.split('|',1); out[n]=c
    return out
def keys(c):
    # (package, stem or lib-filter) the step runs; None when it cannot be read
    p=re.findall(r'(?:^|\s)-p\s+([\w-]+)',c)
    if not p: return None
    p=p[0]; S=set()
    for m in re.findall(r"test\(/\^?\(?([^/]+?)\)?/\)",c):
        for s in re.split(r'\|',m): S.add((p,s.strip('^()').replace('::','').split('::')[0]))
    for m in re.findall(r'\s((?:pr_\d{4}_|[a-z0-9_]+_tests)[\w]*)::(?:\s|$)',c): S.add((p,m))
    for m in re.findall(r'--test\s+([\w-]+)',c):
        if not re.match(r'api_?\w*\d+$',m): S.add((p,m))
    if '--lib' in c:
        S={(p,'lib:'+k[1]) for k in S} or {(p,'lib:*')}
    return S or None
def whole(c):
    if '--no-run' in c or 'nextest' not in c: return set()   # L9, 27 Dec: NXONLY wants a nextest pass per changed file; a compile-only step proves nothing
    p=re.findall(r'(?:^|\s)-p\s+([\w-]+)',c)
    if len(set(p))!=1 or re.search(r'not\s*test|--skip|!\s*test|- test|--exact',c): return set()
    p=p[0]; S=set(); lib='--lib' in c
    F=re.findall(r"test\(/([^/]+)/\)",c)
    for m in F:
        for x in re.split(r'\|',m.strip('^').strip('()')):
            y=re.fullmatch(r'\^?\(?([\w:]+?)(?:::)?\)?',x)
            if y and (m.endswith('::') or m.endswith('::)') or '::' in x or lib): 
                if lib: S.add((p,'lib:'+y[1].split('::')[0]) if '::' not in y[1] else (p,'lib:'+y[1]))
                elif '::' not in y[1]: S.add((p,y[1]))
    if not lib:
        for m in re.findall(r'\s((?:pr_\d{4}_|[a-z0-9_]+_tests)\w*)::(?=\s|$|\))',c): S.add((p,m))
        if not F and not re.search(r'--\s+(?:--\S+\s+)*[a-z_]\w+',c):
            for m in re.findall(r'--test\s+([\w-]+)',c):
                if not re.match(r'api_?\w*\d+$',m): S.add((p,m))
    return S
def run(win):
    H=collections.defaultdict(list)
    for t,s,a,b,S,la in db.execute("select tag,sha,started_at,ended_at,steps,launched_at from rows where started_at is not null and ended_at is not null and state='ended' and launched_at>?",(now-win*3600,)): H[s].append((t,a,b,json.loads(S or '[]'),la))
    c=collections.Counter(); hrs=collections.Counter(); late=[]; ex=[]; miss=collections.Counter()
    for s,R in H.items():
        for o in [r for r in R if r[0].startswith('l6one')]:
            nm=[x[1] for x in o[3] if x[1].endswith('-named') and 'flutter' not in x[1] and 'frontend' not in x[1]]
            if not nm: continue
            c['own rows with named cargo tests']+=1; hrs['own']+=o[2]-o[1]
            P=[r for r in R if not r[0].startswith(('l6one','cover','pw','gated'))]
            if not P: c['no proof row']+=1; continue
            sp=steps(o[0]); 
            if sp is None: c['own spec not read']+=1; continue
            want=set(); bad=False
            for n in nm:
                k=keys(sp.get(n,'')); 
                if k is None: bad=True
                else: want|=k
            if bad: c['own files not read']+=1; continue
            before=set(); anyt=set()
            for r in P:
                q=steps(r[0]) or {}; g={x[1] for x in r[3] if x[0]==0}
                for n,cmd in q.items():
                    if n in g:
                        k=whole(cmd); anyt|=k
                        if r[2]<=o[4]: before|=k
            if want<=before: k='A all green BEFORE it was launched'
            elif want<=anyt: k='B all green, proof row ended after its launch'
            elif want&anyt: k='C part of them'
            else: k='D none of them'
            c[k]+=1; hrs[k]+=o[2]-o[1]
            others=[x[1] for x in o[3] if x[1] not in nm]
            if k[0] in 'AB': 
                pe=max(r[2] for r in P); late.append(max(0,o[2]-pe)/60); hrs['only rustfmt beside']+=(o[2]-o[1]) if all(x=='T:rustfmt' for x in others) else 0; ex.append((o[0],P[0][0],len(want)))
                c['AB red in the own row']+=any(x[0]!=0 for x in o[3] if x[1] in nm)
                hrs['delay']+=max(0,o[2]-pe) if False else 0
                if any(x[0]!=0 for x in o[3] if x[1] in nm): print('RED',o[0],[x for x in o[3] if x[0]],[(p[0],[x[1] for x in p[3]][:9]) for p in P],sorted(want)[:4])
            if k[0]=='C': 
                for m in want-anyt: miss[m]+=1
    print(win,'h'); 
    for k,v in sorted(c.items()): print(f'   {v:5} {k}' + (f'  {hrs[k]/3600:.1f} row-h' if k in hrs else ''))
    print('   own rows total',round(hrs['own']/3600,1),'row-h; A+B with only rustfmt beside',round(hrs['only rustfmt beside']/3600,1),'row-h; A+B: own row ended after the proof row by median',round(st.median(late),1) if late else '-','min, sum',round(sum(late)/60,1),'h'); print('   e.g.',ex[-6:])
    return ex
run(24); run(168)
