import re,glob,os,collections
A=re.compile(r'\x1b\[[0-9;]*m')
tot=collections.defaultdict(dict)
def setof(f):
    b=os.path.basename(f)
    for k,n in (('crafx-','crafx'),('crhsm-','crhsm'),('crkm-','crkm'),('crvs','crvs'),('crrel-api-full','crrel api-full'),('crrel-crall','crrel crall'),('crrel-hdoc','crrel hdoc'),('crrelj','crrelj'),('crrelk','crrelk'),('crre','other '+b[:6])):
        if b.startswith(k): return n
    return b
for f in sorted(glob.glob('*.out')):
    s=setof(f); cur='?'; sums=[]; d=tot[s]
    for l in open(f,errors='replace'):
        l=A.sub('',l).rstrip()
        m=re.match(r'\s+Running (?:unittests )?(\S+)',l)
        if m: cur=m[1]
        m=re.match(r'\s*(PASS|FAIL|SIG\w+|TIMEOUT|ABORT|LEAK)\s+\[\s*([\d.]+)s\]\s+(?:\(\s*\d+/\d+\)\s+)?(\S+)\s+(\S+)',l)
        if m:
            d[(os.path.basename(f) if 0 else m[3],m[4])]=m[1]; continue
        m=re.match(r'test (\S+) \.\.\.\s*(.*)',l)
        if m and m[1]!='result:':
            d.setdefault((cur,m[1]),'ok' if m[2].startswith('ok') else 'FAILED' if 'FAILED' in m[2] else 'ignored' if m[2].startswith('ignored') else 'split')
        m=re.match(r'test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored',l)
        if m: sums.append(tuple(map(int,m.groups()[1:])))
        if re.match(r'\s*Summary \[',l): sums.append(l.strip()[:120])
        if 'SELF-SKIP:' in l or 'OPT-IN:' in l: d[('skip',l.split(':',1)[1].split()[0])]='NOTRUN'
    print(f, sums if len(sums)<4 else [sum(x[i] for x in sums if isinstance(x,tuple)) for i in range(3)])
for s,d in tot.items(): print(s, len(d), dict(collections.Counter(d.values())))
