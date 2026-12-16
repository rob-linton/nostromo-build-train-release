import re,glob,os
A=re.compile(r'\x1b\[[0-9;]*m')
R=re.compile(r'\s*(PASS|FAIL|SIG\w+|TIMEOUT|ABORT)\s+\[\s*([\d.]+)s\]\s+(?:\(\s*\d+/\d+\)\s+)?(\S+)\s+(\S+)')
def rd(fs):
    d={}
    for f in fs:
        for l in open(f,errors='replace'):
            m=R.match(A.sub('',l))
            if m: d.setdefault((m[3].split('::')[-1],m[4]),[]).append((m[1],f[:44],float(m[2])))
    return d
af=rd(['l6af43-0fbaadcd-apifull-shipped.out']); afF={k for k,v in af.items() if v[-1][0]!='PASS'}
cx=rd(glob.glob('crafx-*.out')); cr=rd(glob.glob('crrel-*.out'))
print('af43 fails',len(afF),'in crafx',len(afF&set(cx)),'in crrel',len(afF&set(cr)),'in neither',len(afF-set(cx)-set(cr)))
for k in sorted(afF-set(cx)-set(cr))[:15]: print('  NEITHER',k)
for n,d in(('crafx',cx),('crrel',cr)):
    for k,v in d.items():
        if any(x[0]!='PASS' for x in v): print(n,'NONPASS',k,v, 'other:',(cr if n=='crafx' else cx).get(k))
u={**cx}; 
for k,v in cr.items(): u[k]=u.get(k,[])+v
print('crafx',len(cx),'crrel',len(cr),'union',len(u),'overlap',len(set(cx)&set(cr)))
print('crrel fast passes <0.05s',sum(1 for v in cr.values() if v[-1][0]=='PASS' and v[-1][2]<0.05),'crafx',sum(1 for v in cx.values() if v[-1][0]=='PASS' and v[-1][2]<0.05))
