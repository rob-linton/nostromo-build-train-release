#!/usr/bin/env python3
# L6 24 Dec: notes-met.py: open PRs whose hold note names a number that is merged (run after every merge; XO rule). Read-only.
import re,glob,subprocess,sys
g=lambda st,n:set(subprocess.run(['gh','pr','list','-R','ExampleOrg/sample_project','--state',st,'--limit',str(n),'--json','number','-q','.[].number'],capture_output=True,text=True).stdout.split())
op,me=g('open',300),g('merged',2500); only=set(sys.argv[1:])
for f in sorted(glob.glob('/var/tmp/example-lane/rr/HOLD-*.txt')):
    m=re.search(r'/HOLD-(\d+)\.txt$',f)
    if not m: continue
    p=m.group(1)
    if p not in op: print('CLOSED-PR',p) if not only else None; continue
    t=open(f,errors='replace').read().strip().splitlines()
    last=[l for l in t if '#' in l][-1:]
    for l in last:
        for x in re.finditer(r'#(1\d{4})',l):
            n=x.group(1)
            if n!=p and n in me and (not only or n in only): print(f"#{p} <- #{n} | {l[max(0,x.start()-60):x.end()+40]}")
