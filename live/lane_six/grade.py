# grade.py <full-log> <tag>: per-step grade by tests run (L6 8 Dec; 0 tests = NO DATA). Script/clippy/fmt steps (no test lines) are "RC".
import sys,re
L=open(sys.argv[1],errors='replace').read().split('\n'); tag=sys.argv[2]
cur=[]; res=[]
for ln in L:
    m=re.match(r'^== rc=(\d+) (T:\S+)',ln)
    if m:
        n=0; seen=False; f=0
        for c in cur:
            a=re.search(r'test result: \w+\. (\d+) passed; (\d+) failed',c); b=re.search(r'Summary \[.*?\] (\d+) tests? run: (\d+) passed(?:, (\d+) failed)?',c)
            d=re.search(r'\+(\d+)(?: -(\d+))?: (All tests passed|Some tests failed)',c)
            if a: n+=int(a.group(1)); f+=int(a.group(2)); seen=True
            if b: n+=int(b.group(2)); f+=int(b.group(3) or 0); seen=True
            if d: n=max(n,int(d.group(1))); f=max(f,int(d.group(2) or 0)); seen=True
        rc=m.group(1); lab=m.group(2)
        g='RED' if rc!='0' or f>0 else ('GREEN' if n>0 else ('NO-DATA' if seen or '-doc]' in lab else 'RC0'))
        res.append((lab,g,n)); cur=[]
    else: cur.append(ln)
end=[l for l in L if l.startswith('DETACHED-END')]
c={k:sum(1 for r in res if r[1]==k) for k in ('GREEN','RC0','NO-DATA','RED')}
print(f"{tag}: steps={len(res)} GREEN={c['GREEN']} RC0(no tests: gate/lint)={c['RC0']} NO-DATA={c['NO-DATA']} RED={c['RED']} {end[-1] if end else 'NO-END'}")
for lab,g,n in res:
    if g in ('NO-DATA','RED'): print(f"   {g} {lab} tests={n}")
