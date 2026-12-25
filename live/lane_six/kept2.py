import re,os,sys
from collections import Counter,defaultdict
K=os.path.expanduser('~/review_lane/keep/l4-move')
def tab(e,t):
    on=False;cols=None
    for l in open(f'{K}/{e}/database.sql',errors='replace'):
        if l.startswith(f'COPY public.{t} ('): cols=re.search(r'\((.*?)\)',l).group(1).split(', ');on=True;continue
        if on:
            if l.startswith('\\.'):return
            yield dict(zip(cols,l.rstrip('\n').split('\t')))
for e in sorted(os.listdir(K)):
    if not os.path.exists(f'{K}/{e}/database.sql'):continue
    st=[r for r in tab(e,'library_migration_state')]
    back=[r for r in st if r['target_redundancy_class']=='REPLICATED_3X'][0]; lib=back['library_id']
    files={r['file_id']:r for r in tab(e,'files')}; pl=Counter((r['storage_uri'],r['state']) for r in tab(e,'ec_shard_placement')); purl=Counter(r['storage_uri'] for r in tab(e,'ec_shard_placement'))
    bad=set(os.path.basename(os.path.dirname(x)) for x in open(f'/tmp/no-{e}.txt')) if os.path.exists(f'/tmp/no-{e}.txt') else set()
    c=Counter();t=defaultdict(list);disk={}
    for d,_,fs in os.walk(f'{K}/{e}'):
        for f in fs:
            if f.startswith('chunk_'): disk.setdefault(os.path.basename(d),set()).add('shard' if re.search(r'\.s\d+$',f) else 'whole')
    for v in tab(e,'file_versions'):
        f=files.get(v['file_id']); 
        if not f or f.get('library_id')!=lib: continue
        k=os.path.basename(v['storage_uri']); g=('BAD' if k in bad else 'opens',v['storage_backend'],'rows=%d'%purl[v['storage_uri']],'+'.join(sorted(disk.get(k,{'NOFILE'}))))
        c[g]+=1; t[g].append(v['created_at'][11:23])
    if e in('l8cl-1-1','l8cl-1-4','l8cl-2-5','l8cl-1-2'):
        print('##',e,'state',back['state'],'start',back['started_at'][11:23],'complete',back['completed_at'][11:23],'finalised',back['finalised_at'][11:23],'class',[r['redundancy_class'] for r in tab(e,'libraries') if r['library_id']==lib])
        for g in sorted(c): print('  ',c[g],*g,'created',min(t[g]),'to',max(t[g]))
