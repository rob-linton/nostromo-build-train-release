#!/usr/bin/env python3
# union0-uwait.py [install HH:MM:SS]: union start-waits from L9's /var/tmp/lane-nine/union/union-wait.log (read only). Wait = the tree's
# first WAIT-START (since its last launch) to its WAIT-LAUNCHED. Chat (TAG l9unionc*) apart from main. Before/after = launched before
# or after the install second. Optional 2nd arg <HH:MM:SS>: count an after-launch only if its wait STARTED at/after it. Still-waiting trees are listed OPEN with the wait so far.
import sys, re, statistics, datetime
INST=sys.argv[1] if len(sys.argv)>1 else '05:59:40'
def sec(t): h,m,s=map(int,t.rstrip('Z').split(':')); return h*3600+m*60+s
I=sec(INST); MS=sec(sys.argv[2]) if len(sys.argv)>2 else 0; start={}; res={'before':{'main':[],'chat':[]},'after':{'main':[],'chat':[]}}; lab={}
for l in open('/var/tmp/lane-nine/union/union-wait.log', errors='replace'):
    m=re.match(r'(\d\d:\d\d:\d\dZ) WAIT-START (\w+) .*label (\S+)', l)
    if m: start.setdefault(m.group(2), sec(m.group(1))); lab[m.group(2)]=m.group(3); continue
    m=re.match(r'(\d\d:\d\d:\d\dZ) WAIT-(END|EXPIRED|GIVEUP|ABANDON)\w* (\w+)', l)
    if m and 'LAUNCHED' not in l: start.pop(m.group(3), None); continue
    m=re.match(r'(\d\d:\d\d:\d\dZ) WAIT-LAUNCHED (\w+) .*TAG (\S+)', l)
    if m and m.group(2) in start:
        t=sec(m.group(1)); s0=start.pop(m.group(2)); w=t-s0; tag=m.group(3)
        if s0 < MS and t >= I: continue
        res['after' if t>=I else 'before']['chat' if tag.startswith('l9unionc') else 'main'].append((w,tag))
now=datetime.datetime.now(datetime.UTC); n=now.hour*3600+now.minute*60+now.second
for per in ('before','after'):
    for k in ('main','chat'):
        r=res[per][k]; w=[x[0] for x in r]
        print(f"{per:6} {k:4} n={len(r)} median={'%ds'%statistics.median(w) if w else '-'} max={'%ds'%max(w) if w else '-'} :: "+' '.join(f"{x[1]}={x[0]}s" for x in sorted(r,key=lambda x:-x[0])[:6]))
print("OPEN "+' '.join(f"{lab.get(k,k[:8])}={n-v}s" for k,v in start.items()))
