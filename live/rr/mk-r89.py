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
rec=find('nasrecG4-ca268fde-b')
out.append(rekey(rec,'nasrecG4','nasrecG5','8d6e4ecfab323cc9cc8a6fcb1e407dd4f8a0c1db'))
for t in open(rr+'r89-order.txt').read().split():
    b=find(t); name=t.rsplit('-',2)[0]
    if t in special: out.append(rekey(b,name,*special[t]))
    else: out.append(rekey(b,name,name+'q'))
hdr='#!/bin/bash\n# L6 22 Nov 14:3xZ: L5 #84459 nasrecG5 b80e59f1 (mock cause fix) behind running recsrvGB4; rest +q\n'
open(rr+'queue-reorderB-r89.sh','w').write(hdr+''.join(out))
print(len(out))
