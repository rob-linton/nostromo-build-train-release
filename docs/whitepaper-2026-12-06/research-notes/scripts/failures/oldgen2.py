import json,glob,os,re,collections
R='/var/tmp/build-train/results'
C=collections.Counter
state=C(); mverd=C(); drop=C(); nodata=C(); weeks=collections.defaultdict(C); sub=C(); inh=0; inh_names=C(); attr=C(); host=C()
first=None; last=None; n=0; members=0; dropped=0
def norm(s):
    s=re.sub(r'#\d+','#N',s); s=re.sub(r'[0-9a-f]{7,40}','H',s); s=re.sub(r'\d+','N',s); return s[:70]
for f in sorted(glob.glob(R+'/train*.json')):
    b=os.path.basename(f)
    if '.log.' in b or b.endswith('.grade.json') or b.endswith('.run.json') or b.endswith('-fast.json'): continue
    try: d=json.load(open(f))
    except Exception: continue
    if not isinstance(d,dict) or 'ts' not in d: continue
    ts=d['ts'][:10]
    if ts<'2026-10-06': continue
    n+=1; first=min(first or ts,ts); last=max(last or ts,ts)
    st=str(d.get('state')); state[st]+=1
    import datetime
    y,m,dd=map(int,ts.split('-')); wk=datetime.date(y,m,dd).isocalendar(); w=f"{wk[0]}-W{wk[1]:02d}"
    weeks[w][st]+=1
    if d.get('no_data'): nodata[str(d.get('no_data'))[:60] if not isinstance(d.get('no_data'),bool) else 'true']+=1
    for m_ in d.get('members') or []:
        members+=1; v=str(m_.get('verdict')); mverd[norm(v.split('(')[0].strip())]+=1
    for x in d.get('dropped') or []:
        dropped+=1; drop[norm(str(x.get('reason')))]+=1
    s_=d.get('subtrains'); 
    if s_: sub[len(s_) if isinstance(s_,list) else 'yes']+=1
    if d.get('inherited'):
        inh+=1
        for i in (d['inherited'] if isinstance(d['inherited'],list) else [d['inherited']]):
            inh_names[norm(str(i if not isinstance(i,dict) else i.get('test') or i.get('step') or list(i.values())[0]))]+=1
    if d.get('attribution'): attr['has-attribution']+=1
    host[str(d.get('build_host') or d.get('build_vm') or 'local/unset')[:20]]+=1
print("trains since 2026-10-06:",n,"first",first,"last",last)
print("state:",state.most_common())
for w in sorted(weeks): print(w,dict(weeks[w]))
print("members:",members,"verdicts:",mverd.most_common(14))
print("dropped:",dropped,drop.most_common(14))
print("no_data:",nodata.most_common(5))
print("trains with subtrains:",sum(sub.values()),sub.most_common(6))
print("trains carrying inherited failures:",inh,inh_names.most_common(8))
print("attribution:",attr, "hosts:",host.most_common(6))
