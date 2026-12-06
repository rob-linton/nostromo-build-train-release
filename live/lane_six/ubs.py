import sys,json,re,glob,os,datetime
t,sim,now,M=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4].split()
line=sys.stdin.read(); parts=line.strip().split('\t')
hold=None; mine=None
for p in parts:
    mm=re.search(r'(QUEUE HOLDER|WAITING) (\{.*\})',p)
    if not mm: continue
    d=json.loads(mm.group(2))
    if mm.group(1)=='QUEUE HOLDER': hold=d
    elif sim in d.get('purpose',''): mine=d
if not hold or not mine: sys.exit(0)
ts=lambda s: int(datetime.datetime.strptime(s,'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp())
age=(now-ts(mine['since_utc']))//60
hsha=hold.get('purpose','').split()[-1][:8]
tags=[os.path.basename(f)[:-5] for f in glob.glob(f'launch/*-{hsha}-*.json')]
slot=t.rsplit('-',1)[1]
htags=[x for x in tags if x.rsplit('-',1)[1]==slot] or tags
member=any(re.search(r'(^|[a-z])'+n+r'(\D|$)',x) for x in htags for n in M)
long=any(re.match(r'^(cover|tl|gate)',x) for x in htags)
kind='MEMBER' if member else ('LONG-NONMEMBER' if long else 'OTHER')
print(f"{'BLOCK' if age>=10 and kind=='LONG-NONMEMBER' else 'WAIT'} union={t} queued={age}min holder_sha={hsha} holder_tags={','.join(htags) or '?'} kind={kind} holder_lane={hold.get('lane')} since={hold.get('since_utc')}")
