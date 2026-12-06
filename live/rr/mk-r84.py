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
order=open(rr+'r84-order.txt').read().split()
newhead={'nasrecG2hj-91b31357-b':'b17d9721e04de682a19d7780e498f6037300b7be','wbfailG2hj-287baae4-b':'b12809adca8127a5997221961291314af9756037'}
out=[]
rec=find('recsrvGB-b295324c-b')
rec=re.sub(r'^A=[0-9a-f]{40}$','A=568c949c983887dd20dd3c3d3c2fe7332d6c0c57',rec,flags=re.M).replace('q recsrvGB-','q recsrvGB2-',1)
rec=rec.replace('  "T:dblib|','  "T:lib|bash -o pipefail -c \'$TL cargo test --no-fail-fast -p sample_project-api --lib nas_recovered_saves 2>&1 | $T\'" \\\n  "T:dblib|',1)
assert 'T:lib|' in rec
out.append(rec)
for t in order:
    b=find(t); name=t.rsplit('-',2)[0]
    if t in newhead:
        b=re.sub(r'^A=[0-9a-f]{40}$','A='+newhead[t],b,flags=re.M); new=re.sub(r'G2hj$','G3',name)
    else: new=name+'n'
    out.append(b.replace(f'q {name}-',f'q {new}-',1))
    if t.startswith('upd14452G2-'):
        l3=find('l3s14348xywzabcdefghijkl-c905ad02-b')
        l3=re.sub(r'^A=[0-9a-f]{40}$','A=371504cd1a4882575145cd03b42b950c8bbd6a55',l3,flags=re.M).replace('q l3s14348xywzabcdefghijkl-','q l3s14348G2-',1)
        out.append(l3)
hdr='#!/bin/bash\n# L6 22 Nov 13:5xZ: L5 new heads: recsrvGB2 efe7950b (front, replaces running recsrvGB b295324c), nasrecG3 20aa5c37, wbfailG3 9bf1ef9d in place; L3 l3s14348G2 b92b6e23 after upd14452G2; all others +n\n'
open(rr+'queue-reorderB-r84.sh','w').write(hdr+''.join(out))
open(rr+'r84-cancel.txt','w').write('\n'.join(order)+'\n')
print(len(out),'blocks')
