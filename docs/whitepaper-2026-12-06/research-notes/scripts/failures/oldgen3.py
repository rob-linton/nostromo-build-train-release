import json,glob,os,re,collections
R='/var/tmp/build-train/results'
seen=set(); cls=collections.Counter(); mem=set(); mv=collections.Counter(); red_first=collections.Counter()
def k(r):
    if r.startswith('superseded'): return 'superseded by a newer registration'
    if r.startswith('held by'): return 'held by train owner'
    if r.startswith('merge conflict'): return 'merge conflict with the union'
    if r.startswith('stale sha'): return 'stale sha (branch gone / moved)'
    if r.startswith('same branch and head'): return 'duplicate registration'
    return 'other'
for f in sorted(glob.glob(R+'/train*.json')):
    b=os.path.basename(f)
    if '.log.' in b or b.endswith(('.grade.json','.run.json','-fast.json')): continue
    try: d=json.load(open(f))
    except Exception: continue
    if not isinstance(d,dict) or d.get('ts','')[:10]<'2026-10-06': continue
    for x in d.get('dropped') or []:
        key=(x.get('branch'),x.get('sha'),k(str(x.get('reason'))))
        if key in seen: continue
        seen.add(key); cls[key[2]]+=1
    for m in d.get('members') or []:
        v=str(m.get('verdict')).split('(')[0].strip().split()[0] if m.get('verdict') else 'None'
        key=(m.get('branch'),m.get('sha'))
        mv[v]+=1
        mem.add(key)
print("distinct dropped (branch,sha,class):",len(seen),cls.most_common())
print("distinct member (branch,sha):",len(mem),"distinct branches:",len({a for a,b in mem}))
heads=collections.Counter(a for a,b in mem)
import statistics
print("heads per branch that reached a train: mean",round(statistics.mean(heads.values()),2),"max",max(heads.values()),">=3 heads:",sum(1 for v in heads.values() if v>=3))
