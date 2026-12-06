import json,glob,os,re,collections,sys
R='/var/tmp/build-train/results'
keys=collections.Counter(); rows=[]
for f in sorted(glob.glob(R+'/train*.json')):
    b=os.path.basename(f)
    if '.log.' in b or b.endswith('.grade.json') or b.endswith('.run.json') or b.endswith('-fast.json'): continue
    try: d=json.load(open(f))
    except Exception as e: rows.append((b,'UNPARSEABLE',None,None,None)); continue
    if not isinstance(d,dict): continue
    for k in d: keys[k]+=1
    rows.append((b,d))
print("files",len(rows)); print("keys",keys.most_common(40))
ex=[r for r in rows if isinstance(r[1],dict)]
print(json.dumps(ex[len(ex)//2][1],indent=0)[:1800])
