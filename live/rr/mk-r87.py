import re,glob,os
rr='/var/tmp/example-lane/rr/'
def blocks(path):
    return re.findall(r'^\(\n.*?^\)\n', open(path).read(), flags=re.S|re.M)
files=sorted(glob.glob(rr+'queue-*.sh'),key=os.path.getmtime,reverse=True)
def find(tag):
    name,a8=tag.rsplit('-',2)[0],tag.rsplit('-',2)[1]
    for f in files:
        for b in blocks(f):
            if f'q {name}-'+'${A:0:8}-b ' in b and re.search(r'^A='+a8,b,flags=re.M): return b
    raise SystemExit('NOBLOCK '+tag)
def rekey(b,name,new,sha=None):
    if sha: b=re.sub(r'^A=[0-9a-f]{40}$','A='+sha,b,flags=re.M)
    return b.replace(f'q {name}-',f'q {new}-',1)
special={}
out=[]
rec=find('recsrvGB3-04f86b0f-b')
out.append(rekey(rec,'recsrvGB3','recsrvGB4','4dcb15e9a05bd717e6a5236a38f6c45565f7e84a'))
for t in open(rr+'r87-order.txt').read().split():
    b=find(t); name=t.rsplit('-',2)[0]
    if t in special: out.append(rekey(b,name,*special[t]))
    else: out.append(rekey(b,name,name+'p'))
hdr='#!/bin/bash\n# L6 22 Nov 14:3xZ: L5 #84458 recsrvGB4 e627305d (time 13.40 fix) at the front; rest +p\n'
open(rr+'queue-reorderB-r87.sh','w').write(hdr+''.join(out))
print(len(out))
