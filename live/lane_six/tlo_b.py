import json,re,datetime
D=json.load(open('/tmp/lane_six/fs24_rows2.json'));now=D['now']
O=json.load(open('/tmp/lane_six/tlo_ov.json'))
I1=set("1c 1d d b e z g p x r 1e j a i c k f s q h 1b y".split())
res={}
for f in ['fs24_out_worker_a','fs24_out_worker_b','tlo_covout_worker_a','tlo_covout_worker_b']:
    for l in open(f'/tmp/lane_six/{f}.txt'):
        p=l.split(None,1)
        if len(p)==2: res[p[0]]=p[1].strip()
def info(r):
    l=res.get(r['tag'],'')
    m=re.search(r'END rc=(\S+) secs=(\d+)',l)
    if m: return int(m.group(2)),'rc='+m.group(1)
    if 'S=1' in l or l=='' : return now-r['t'],'RUNNING at window end (secs=window end minus start)'
    if 'S=0' in l: return 0,'NOT-RUN'
    return 0,'UNREADABLE'
rows=[];cs=hs=0;nc=nh=0
for s in O['ov']:
    C=O['cov'][s];H=O['hand'][s]
    pr=re.search(r'(\d{5})',C[0]['tag']).group(1)
    ci=[(r['tag'],)+info(r)+(r['t'],) for r in C]
    hi=[(r['tag'],)+info(r)+(r['t'],) for r in H]
    c=sum(x[1] for x in ci);h=sum(x[1] for x in hi);cs+=c;hs+=h
    first='cover' if min(x[3] for x in ci)<min(x[3] for x in hi) else 'hand'
    gap=min(x[3] for x in hi)-min(x[3] for x in ci)
    rows.append((pr,s[:8],ci,hi,first,gap,c,h))
rows.sort(key=lambda x:(x[0],x[1]))
f=lambda s:'%.2f'%(s/3600)
nfc=sum(1 for r in rows if r[4]=='cover')
out=[]
out.append(f'- FIGURE (i): {len(rows)} heads had both an automatic cover check-tests-lane row and a hand tl row; hand tl slot-hours on those heads (duplicated spend) = {f(hs)} h ({len([1 for r in rows for _ in r[3]])} hand rows); cover rows on the same heads = {f(cs)} h ({len([1 for r in rows for _ in r[2]])} rows); cover started first on {nfc} heads, hand first on {len(rows)-nfc}.')
tab=['## Figure (i) detail\n','| PR | head8 | cover tag (status, secs) | hand tag(s) (status, secs) | first | hand start minus cover start (s) | cover h | hand h |','|---|---|---|---|---|---|---|---|']
for pr,h8,ci,hi,first,gap,c,h in rows:
    tab.append(f"| {pr} | {h8} | "+'; '.join(f'{x[0]} ({x[2]}, {x[1]}s)' for x in ci)+' | '+'; '.join(f'{x[0]} ({x[2]}, {x[1]}s)' for x in hi)+f' | {first} | {gap} | {f(c)} | {f(h)} |')
json.dump({'sum':out,'tab':tab,'hs':hs,'cs':cs},open('/tmp/lane_six/tlo_fig1.json','w'))
print(out[0]);print(len(tab))
