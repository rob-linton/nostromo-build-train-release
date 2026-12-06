import json,re,os,glob,sys,time,datetime
L='/var/tmp/example-lane/rr/launch'
S35=set('15565 15646 15631 15569 15612 15638 15627 15649 15626 15584 15668 15686 15582 15634 15657 15679 15641 15655 15579 15580 15630 15637 15572 15643 15648 15621 15632 15567 15576'.split())
files=os.listdir(L)
def tag_for(sha,slot):
    s8=sha[:8]; sl=slot.lower()
    c=[f for f in files if f.endswith(f'-{s8}-{sl}.json')]
    c.sort(key=lambda f: os.path.getmtime(os.path.join(L,f)), reverse=True)
    return c[0][:-5] if c else f'?-{s8}-{sl}'
def pr_of(tag):
    m=re.search(r'(1[45]\d{3})',tag); return m.group(1) if m else '?'
now=time.time()
for h in ('worker_a','worker_b'):
    cur=None
    for line in open(f'/tmp/lane_six/locks-{h}.txt'):
        if line.startswith('@@F '): cur=re.search(r'IN-USE-(\w+)\.lock',line).group(1); continue
        m=re.match(r'(HOLDER|WAITING) (\{.*\})',line.strip())
        if not m: continue
        try: d=json.loads(m.group(2))
        except Exception: continue
        sha=d['purpose'].split()[-1]; t=tag_for(sha,cur); p=pr_of(t)
        since=datetime.datetime.strptime(d['since_utc'],'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp()
        print(h, m.group(1), cur, t, p, '35' if p in S35 else 'NON35', d['since_utc'][11:19], '%dmin'%((now-since)/60))
