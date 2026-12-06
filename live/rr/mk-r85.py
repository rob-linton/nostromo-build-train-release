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
special={'recsrvGB2-efe7950b-b':('recsrvGB3','4e843c647b83269fdd2070528d9034ae48ba9b39'),
         'nasrecG3-20aa5c37-b':('nasrecG4','ab9b056b5bb276bfaaed54df4f7be85202326915')}
out=[]
for t in open(rr+'r85-order.txt').read().split():
    b=find(t); name=t.rsplit('-',2)[0]
    if t in special: out.append(rekey(b,name,*special[t]))
    else: out.append(rekey(b,name,name+'o'))
    if t.startswith('l3s14348G2-'):
        out.append('''(
set -u; cd /var/tmp/example-lane/rr
T='grep -E "Running|^test |test result|panicked|assertion|^error|could not compile|left:|right:|test-lane|^ *--> " | tail -n 900'
E='grep -E ": (error|warning)(\\[|:)|^error|^warning: unused|^ *--> " | tail -n 200'
( . ./slotb-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 1000/')"; L6_NEED=30; L6_CAP=200
A=6b40275abea7be8403eb373689acb39691699b95
q pt14457G-${A:0:8}-b $A \\
  "T:portal|bash -o pipefail -c '$TL cargo test --locked --no-fail-fast --manifest-path ../tools/sampleci-ctl/Cargo.toml --bin sampleci-ctl portal::tests::a_new_download_removes_the_earlier_downloads_of_its_set_only 2>&1 | $T'" \\
  "T:ctlclippy|bash -o pipefail -c 'cargo clippy --locked --message-format short --manifest-path ../tools/sampleci-ctl/Cargo.toml --all-targets -- -D warnings 2>&1 | $E; exit \\${PIPESTATUS[0]}'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
)
''')
hdr='#!/bin/bash\n# L6 22 Nov 14:0xZ: L5 zero-leak heads recsrvGB3 04f86b0f, nasrecG4 ca268fde (docs gate at 0b272af8); L2 #84457 pt14457G 2dbf0b3b after l3s14348G2; rest +o\n'
open(rr+'queue-reorderB-r85.sh','w').write(hdr+''.join(out))
print(len(out))
