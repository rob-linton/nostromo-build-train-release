import json,subprocess,collections,re
G='/home/reviewer/src/sample_project'
D=json.load(open('/var/tmp/lane-nine/census-data.json')); P=D['prs']; I={r['n']:r for r in P}; tip=D['tip']
def sh(c): return subprocess.run(c,shell=True,capture_output=True,text=True,errors='replace',cwd=G).stdout
PATHS="-- backend frontend chat packages scripts deploy tools"
def pids(rng):
    o=sh(f"git log --no-merges -p --no-ext-diff --format='commit %H' {rng} {PATHS} | git patch-id --stable"); return {l.split()[1]:l.split()[0] for l in o.split('\n') if l}
tipm=collections.defaultdict(list)
for c,p in pids(f"--since=2026-11-25 {tip}").items(): tipm[p].append(c)
allc=pids(' '.join(['^'+tip]+[r['head'] for r in P])); print('commits',len(allc),'tip',len(tipm))
kids=collections.defaultdict(list)
for r in P:
    if r['parent']: kids[r['parent']].append(r['n'])
def desc(n):
    o=set(); s=[n]
    while s:
        for k in kids[s.pop()]:
            if k not in o: o.add(k); s.append(k)
    return o
def anc(n):
    o=set()
    while I.get(n) and I[n]['parent'] in I and I[n]['parent'] not in o: n=I[n]['parent']; o.add(n)
    return o
has={r['n']:set(sh(f"git rev-list --no-merges {r['head']} ^{tip}").split()) for r in P}
pidof={n:{allc[c] for c in cs if c in allc} for n,cs in has.items()}
out={}
for r in P:
    n=r['n']; par=I.get(r['parent']); ex=f"^{par['head']}" if par else ''
    own=[c for c in sh(f"git rev-list --no-merges {r['head']} ^{tip} {ex}").split() if c in allc]
    ow={allc[c] for c in own}
    for x in anc(n): ow-=pidof[x]
    if not ow: out[n]=dict(own=0); continue
    whole=sh(f"git diff {par['head'] if par else tip}...{r['head']} {PATHS} | git patch-id --stable").split(); w=whole[0] if whole else None
    it=sum(1 for p in ow if p in tipm); d=desc(n)|{n}; best=[]
    for b in P:
        if b['n'] in d or b['n'] in anc(n): continue
        k=len(ow&pidof[b['n']])
        if k and k/len(ow)>=.6: best.append((b['n'],k))
    out[n]=dict(own=len(ow),in_tip=it,whole_in_tip=tipm.get(w,[])[:1],in_pr=sorted(best,key=lambda x:-x[1])[:6])
json.dump(out,open('/var/tmp/lane-nine/census-patch.json','w'))
for n,o in sorted(out.items()):
    if o['own']==0 or o.get('in_tip') or o.get('whole_in_tip') or o.get('in_pr'): print(n,I[n]['lane'],'D' if I[n]['draft'] else 'R',o,I[n]['title'][:60])
