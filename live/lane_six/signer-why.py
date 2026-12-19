import re,sys,subprocess
prs=sys.argv[1:]; L=open('/var/tmp/lane-nine/autosign-timer.log',errors='replace').read().split('\n')
last={}
for i,l in enumerate(L):
    m=re.match(r'#(\d+) ([0-9a-f]{8}) base=(\S+) (\S+)',l)
    if m and m.group(1) in prs: last[m.group(1)]=(i,m.group(2),m.group(4))
pl=open('/var/tmp/example-lane/rr/placements.log',errors='replace').read().split('\n')
for p in prs:
    if p not in last: print(f"#{p} no signer line"); continue
    i,h,v=last[p]; reasons=[]
    for l in L[i+1:i+40]:
        if re.match(r'#\d+ ',l) or l.startswith('GRADE-TIME'): break
        s=l.strip()
        if re.match(r'(T|A|V|G|R|S|C|F|N|B|M|X)[A-Z-]*:',s) and not s.startswith('OWN-'): reasons.append(s[:110])
    rows=sorted({x.split()[2] for x in pl if re.search(rf'LAUNCHED \S+{p}\S*-{h} ',x) or re.search(rf'LAUNCHED l6one{p}-{h}',x)})
    print(f"#{p} {h} {v} n={len(reasons)} rows={','.join(rows) or '-'} :: {' | '.join(reasons[:2])}")
