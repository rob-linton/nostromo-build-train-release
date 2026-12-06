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
rec=find('recsrvGB4-e627305d-b')
out.append(rekey(rec,'recsrvGB4','recsrvGB5','d997d41ebca7451c027d5cc7990ab04489d97453'))
for t in open(rr+'r90-order.txt').read().split():
    b=find(t); name=t.rsplit('-',2)[0]
    if t in special: out.append(rekey(b,name,*special[t]))
    else: out.append(rekey(b,name,name+'r'))
hdr='#!/bin/bash\n# L6 22 Nov 14:3xZ: L5 #84458 recsrvGB5 c1afeaa9 (test-only lost-wording fix) at the front; rest +r\n'
open(rr+'queue-reorderB-r90.sh','w').write(hdr+''.join(out))
print(len(out))
