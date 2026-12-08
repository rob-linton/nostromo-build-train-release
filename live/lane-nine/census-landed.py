import json,subprocess
from concurrent.futures import ThreadPoolExecutor
G='/home/reviewer/src/sample_project'; D=json.load(open('/var/tmp/lane-nine/census-data.json')); P=D['prs']; I={r['n']:r for r in P}; T=D['tip']
def s(*a): return subprocess.run(['git','-C',G,*a],capture_output=True,text=True,errors='replace')
def one(r):
    h=r['head']; par=I.get(r['parent']); b=s('merge-base',par['head'] if par else T,h).stdout.strip()
    f=None; tot=hit=0; c={}
    for l in s('diff','-U0',b,h,'--','backend','chat','frontend','packages','scripts','deploy','tools','docs').stdout.split('\n'):
        if l.startswith('+++ b/'): f=l[6:]; c.setdefault(f,set(x.strip() for x in s('show',T+':'+f).stdout.split('\n')))
        elif l.startswith('+') and not l.startswith('+++') and len(l.strip())>12 and f: tot+=1; hit+=l[1:].strip() in c[f]
    return r['n'],tot,hit
with ThreadPoolExecutor(6) as e: o={n:(t,h) for n,t,h in e.map(one,P)}
json.dump(o,open('/var/tmp/lane-nine/census-landed.json','w'))
for n,(t,h) in sorted(o.items(),key=lambda x:-(x[1][1]/max(1,x[1][0]))):
    if t and h/t>=.5: print(n,I[n]['lane'],'D' if I[n]['draft'] else 'R',I[n]['upd'][5:],f'{h}/{t}',I[n]['title'][:80])
