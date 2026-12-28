#!/usr/bin/env python3
"""A330: the dry run's starts beside the first rows placed by hand for the same head. Read only."""
import json,glob,os,re,calendar,time,collections,statistics as st
S=os.path.dirname(os.path.abspath(__file__)); L='/var/tmp/example-lane/rr/launch'
T0=float(open(S+'/t0').read())
rows=collections.defaultdict(list)
for f in glob.glob(L+'/*.json'):
    try:
        if os.path.getmtime(f)<T0-7200: continue
        d=json.load(open(f))
    except Exception: continue
    if not str(d.get('t','')).isdigit(): continue
    lab=re.findall(r'(?:^|\s)(T:[A-Za-z0-9_.-]+)',d.get('args','')); rows[d['sha'][:10]].append((int(d['t']),d['tag'],lab))
def core(s): return re.sub(r'[^a-z0-9]','',re.sub(r'pr_\d{4}_\d\d_\d\d_','',s).lower())
def match(step,labs):
    k=step.split(':',1)[0]; v=step.split(':',1)[1]
    for l in labs:
        c=l[2:]
        if k=='fmt':
            if c=='fmt-'+v: return l
            continue
        if c.startswith('fmt-'): continue
        b=core(re.sub(r'-nx$','',re.sub(r'pr-\d{4}-\d\d-\d\d-','',c)))
        if k=='api': b=re.sub(r'^api(cluster|tli)?\d*','',b); w=core(v)
        elif k=='lib': b=re.sub(r'^apilib','',b); w=core(re.sub('::tests$','',v))
        else:
            p=step.split(':'); w=core(p[1]+(p[4] if p[3]=='test' else 'lib'+p[4]))
        if b and w and (b==w or (len(b)>18 and w.startswith(b)) or (k!='api' and b and w.startswith(b))): return l
    return None
out=[]; seen=set()
for l in open(S+'/out'):
    p=l.split()
    if len(p)<4 or p[1]!='WOULD-START' or p[2] in seen: continue
    seen.add(p[2]); t=calendar.timegm(time.strptime(p[0],'%Y-%m-%dT%H:%M:%SZ')); steps=[x for x in p[5:] if re.match(r'(api|lib|crate|fmt|apit):',x)]
    rr=sorted(rows.get(p[2][:10],[]))
    # all rows placed for this head within two hours of the first one
    rr=[r for r in rr if r[0]>=t-3600]
    if not rr: out.append((p[2][:10],p[3],'NO-HAND-ROW',None,'-',steps,[],[],[])); continue
    f=rr[0]; near=[r for r in rr if r[0]<=f[0]+1800]; labs=[x for r in near for x in r[2] if not x.startswith(('T:chat','T:flutter','T:frontend','T:i18n'))]
    app=any(x.startswith(('T:chat','T:flutter')) for r in near for x in r[2])
    hit={s:match(s,labs) for s in steps}; miss=[s for s in steps if not hit[s] and not s.startswith('fmt:')]; more=[x for x in dict.fromkeys(labs) if x not in hit.values() and not x.startswith(('T:fmt','T:rustfmt','T:clippy'))]
    kind='SAME' if not miss and not more else 'HAND-MORE' if not miss else 'DRY-MORE' if not more else 'DIFFER'
    if not labs: kind='HAND-APP-ONLY' if app else 'HAND-NO-TEST'
    tag=f[1]; hand='L5' if tag.startswith('l5') else 'L6' if tag.startswith('l6one') or tag.startswith('cover') else 'L9' if tag.startswith('l9') else 'optimiser' if tag.startswith('op') else 'other:'+tag[:6]
    out.append((p[2][:10],p[3],kind,(f[0]-t)/60,hand,steps,miss,more,tag))
c=collections.Counter((o[2]) for o in out); print(dict(c),len(out))
for h in sorted({o[4] for o in out}):
    x=[o[3] for o in out if o[4]==h and o[3] is not None]
    if x: print(h,'heads',len(x),'median min earlier %.0f'%st.median(x),'over 30:',sum(v>30 for v in x),'hand was first:',sum(v<0 for v in x),dict(collections.Counter(o[2] for o in out if o[4]==h)))
with open(S+'/compare.tsv','w') as w:
    for o in out: w.write('\t'.join([o[0],o[2],'' if o[3] is None else '%.0f'%o[3],o[4],str(o[8]) if o[8] else '-',o[1],'dry only: '+','.join(o[6]),'hand only: '+','.join(o[7]) if o[7] else 'hand only: '])+'\n')
