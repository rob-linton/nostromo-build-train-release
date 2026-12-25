import re,os
K=os.path.expanduser('~/review_lane/keep/l4-move'); e='l8cl-1-4'
def tab(t):
    on=False
    for l in open(f'{K}/{e}/database.sql',errors='replace'):
        if l.startswith(f'COPY public.{t} ('): c=re.search(r'\((.*?)\)',l).group(1).split(', ');on=True;continue
        if on:
            if l.startswith('\\.'):return
            yield dict(zip(c,l.rstrip('\n').split('\t'))),l.rstrip('\n'),c
lib='00000000-0000-4000-8000-8c3872181c04'; F={r['file_id'] for r,_,_ in tab('files') if r['library_id']==lib}
V={r['storage_uri']:r for r,_,_ in tab('file_versions') if r['file_id'] in F}
pick=None
for r,l,c in tab('ec_shard_placement'):
    if r['storage_uri'] in V and pick is None: pick=r['storage_uri']; print('columns:',c); print('version',V[pick]['version_id'],'created',V[pick]['created_at'],'uri',pick)
    if r['storage_uri']==pick: print(l)
print('storage backends:'); 
for t in ('storage_backends','storage_backend_config','storage_containers','storage_locations'):
    for i,(r,l,c) in enumerate(tab(t)): print(t,l[:200]) if i<12 else 0
