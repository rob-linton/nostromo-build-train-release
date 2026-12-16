import re,subprocess,sys
p='Documentation/_internal/security-register.md'; s=open(p).read()
n=0
def key(l): m=re.match(r'\| ([A-Z0-9-]+)',l); return m.group(1) if m else None
out=[];i=0;L=s.split('\n')
while i<len(L):
    if L[i].startswith('<<<<<<< '):
        a=[];b=[];i+=1
        while not L[i].startswith('=======') and not L[i].startswith('||||||| '): a.append(L[i]); i+=1
        while not L[i].startswith('======='): i+=1
        i+=1
        while not L[i].startswith('>>>>>>> '): b.append(L[i]); i+=1
        i+=1; n+=1
        ka=[key(x) for x in a]; kb=[key(x) for x in b]; print('conflict ours',ka,'theirs',kb)
        both=[k for k in ka if k in kb and k]
        for k in both: print(' SAME ROW BOTH SIDES',k, a[ka.index(k)]==b[kb.index(k)])
        out+=a+[x for x,k in zip(b,kb) if k is None or k not in ka]
    else: out.append(L[i]); i+=1
open(p,'w').write('\n'.join(out)); print('resolved',n)
