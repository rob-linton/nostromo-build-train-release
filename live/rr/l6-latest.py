import json,glob,os,sys
# args: key prefixes (tag minus -slot) or 'vssre*'; prints the newest unseen tag per key
seen=set(open('seen-tlfix').read().split())
void=set(l.split()[0] for l in open('void-rows.txt') if l.strip()) if os.path.exists('void-rows.txt') else set()
best={}
for f in glob.glob('launch/*.json'):
    t=os.path.basename(f)[:-5]; k=t.rsplit('-',1)[0]
    if t in void: continue
    if not any(k==a or (a.endswith('*') and k.startswith(a[:-1])) for a in sys.argv[1:]): continue
    try: ts=json.load(open(f)).get('t',0)
    except Exception: ts=0
    if k not in best or ts>best[k][0]: best[k]=(ts,t)
print(' '.join(v[1] for v in best.values() if v[1] not in seen))
