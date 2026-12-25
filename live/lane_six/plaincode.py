import json,re,subprocess,csv,sys,concurrent.futures as cf
R='ExampleOrg/sample_project'
rows={}
for l in open('/var/tmp/lane-nine/review-verdicts.tsv'):
    p=l.rstrip('\n').split('\t')
    if len(p)>=5 and p[2]=='CLEAN' and '2026-12-25T09:04:40Z'<=p[3]<='2026-12-25T14:15:59Z': rows.setdefault(p[0],[]).append((p[1],p[3],p[4]))
# merged state in pages of the closed list (few calls)
merged={}
for pg in range(1,8):
    d=json.loads(subprocess.run(['gh','api',f'repos/{R}/pulls?state=closed&sort=updated&direction=desc&per_page=100&page={pg}'],capture_output=True,text=True).stdout)
    for x in d:
        if x['merged_at']: merged[str(x['number'])]=(x['head']['sha'],x['merged_at'],x['title'])
want=[n for n in rows if n in merged]
def files(n):
    r=subprocess.run(['gh','api',f'repos/{R}/pulls/{n}/files?per_page=100'],capture_output=True,text=True)
    return n,[(f['filename'],f['additions'],f['deletions']) for f in json.loads(r.stdout)] if r.returncode==0 else None
F={}
with cf.ThreadPoolExecutor(6) as e:
    for n,f in e.map(files,want): F[n]=f
json.dump({'rows':{n:rows[n] for n in want},'merged':{n:merged[n] for n in want},'files':F},open('/tmp/lane_six/plaincode.json','w'))
print('PRs with a line in the window',len(rows),'merged',len(want),'no file list',sum(v is None for v in F.values()),'lists at the 100 cap',[n for n in F if F[n] and len(F[n])>=100])
