#!/usr/bin/env python3
# grade-crrel.py <letter>: per step of s-crrel<letter>-0c60.txt, asked vs passed/failed/not-run by test name from the f5 raw
import re,sys,subprocess
L=sys.argv[1]; PFX=sys.argv[2] if len(sys.argv)>2 else 'crrel'; tag=f'{PFX}{L}-0fbaadcd-f5'
bh=lambda cmd: subprocess.run(['bash','/var/tmp/lane-fleet/bh.sh','node_d-buildnode_a','run',cmd],stdin=subprocess.DEVNULL,capture_output=True,text=True).stdout
raws=sorted(set(re.findall(r'RAW=(/\S+)',bh(f'grep -ao "RAW=/[^ ]*" /home/builduser/review_lane-f5/detached/{tag}.log'))))
tot=dict(asked=0,passed=0,failed=0,notrun=0,fast=0)
for line in open(f'/tmp/lane_six/s-{PFX}{L}-0c60.txt'):
    if not line.startswith('T:'): continue
    name=line.split('|')[0]
    asked=set(re.findall(r'test\(=([^)]+)\)',line))
    m=re.search(r'binary\(=([a-z0-9_-]+)\)',line)
    if not asked or not m:
        print(name,'WHOLE-STEP (grade by hand)'); continue
    b=m.group(1); r=[x for x in raws if f'-{b}-' in x]
    out=bh('cat '+' '.join(r)) if r else ''
    P=set();F={};fast=set()
    for l in out.split('\n'):
        mm=re.match(r'\s*(PASS|FAIL|SIGSEGV|SIGABRT|TIMEOUT) \[\s*([0-9.]+)s\]\s+(?:\(\s*\d+/\d+\)\s+)?(\S+)\s+(\S+)',l)
        if not mm: continue
        st,secs,bb,t=mm.groups()
        if st=='PASS':
            P.add(t)
            if float(secs)<0.05: fast.add(t)
        else: F[t]=st
    p=asked&P; f=set(F)&asked; n=asked-P-set(F)
    for k,v in (('asked',asked),('passed',p),('failed',f),('notrun',n),('fast',fast&asked)): tot[k]+=len(v)
    print(f'{name} {b} raw={len(r)} asked={len(asked)} passed={len(p)} failed={len(f)} notrun={len(n)} fast<0.05s={len(fast&asked)}')
    for t in sorted(f)[:20]: print('   FAIL',t)
    for t in sorted(n)[:10]: print('   NOTRUN',t)
print('TOTAL',tot)
