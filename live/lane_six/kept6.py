import re,os
from collections import Counter
K=os.path.expanduser('~/review_lane/keep/l4-move')
def tab(e,t):
    on=False
    for l in open(f'{K}/{e}/database.sql',errors='replace'):
        if l.startswith(f'COPY public.{t} ('): c=re.search(r'\((.*?)\)',l).group(1).split(', ');on=True;continue
        if on:
            if l.startswith('\\.'):return
            yield dict(zip(c,l.rstrip('\n').split('\t')))
tot={'BAD':Counter(),'nojournal-ok':Counter(),'journal':Counter()}
for e in ('l8cl-1-1','l8cl-1-4','l8cl-2-5'):
    lib=[r for r in tab(e,'library_migration_state') if r['target_redundancy_class']=='REPLICATED_3X'][0]['library_id']
    F={r['file_id']:r for r in tab(e,'files') if r['library_id']==lib}
    failed=set(re.findall(r'no file_versions row for version_id ([0-9a-f-]{36})',open(f'{K}/{e}/output.txt',errors='replace').read()))
    bad=set(os.path.basename(os.path.dirname(x)) for x in open(f'/tmp/no-{e}.txt'))
    pc=[k for k in next(iter(F.values())) if any('beside' in str(f[k]) for f in F.values())]; print(e,'path column',pc)
    for v in tab(e,'file_versions'):
        f=F.get(v['file_id']); 
        if not f or v['storage_backend']!='ec_rs_6_3': continue
        name=f.get('filename') or f.get('name') or ''; rel=[f[k] for k in pc]
        g=re.sub(r'\d+','N',name); inside='in-copied-folder' if any('beside' in str(x) for x in rel) else 'top'
        k='BAD' if os.path.basename(v['storage_uri']) in bad else ('nojournal-ok' if v['version_id'] in failed else 'journal')
        tot[k][(g,inside,'v1' if v['version_number']=='1' else 'v2+')]+=1
for k in tot: print('##',k,sum(tot[k].values())); [print('  ',n,*g) for g,n in tot[k].most_common()]
