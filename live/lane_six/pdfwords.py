#!/usr/bin/env python3
# L6 26 Dec: per PDF of a compare run: words our reader found (the run's text file) against words pdftotext finds. Files under half are listed.
import json,re,subprocess,sys,collections,os
D,out=sys.argv[1:3]; W=lambda t: collections.Counter(re.findall(r'\w{2,}',t.lower()))
R=[json.loads(l) for l in open(D+'/found.jsonl',encoding='utf-8')]; rows=[]; nod=[]; none=0
for r in R:
    if not r['path'].endswith('.pdf'): continue
    q=r['path']
    if not os.path.exists(q):
        m=re.search(r'/remote-wt/[^/]+/(.*)',q); g=m and subprocess.run(['git','-C',sys.argv[3],'show',sys.argv[4]+':'+m.group(1)],capture_output=True)
        if not g or g.returncode: nod.append(q); continue
        q='/tmp/l6-pw-%d.pdf'%os.getpid(); open(q,'wb').write(g.stdout)
    p=subprocess.run(['timeout','20','pdftotext','-q',q,'-'],capture_output=True)
    if p.returncode: nod.append(r['path']+' rc=%d'%p.returncode); continue
    a=W(open(f"{D}/{r['text']:04}.txt",encoding='utf-8',errors='replace').read()); b=W(p.stdout.decode('utf-8','replace'))
    n=sum(b.values()); 
    if n==0: none+=1; continue
    rows.append((sum((a&b).values())/n,sum(a.values()),n,r['path']))
rows.sort(); u=[x for x in rows if x[0]<.5]
with open(out,'w') as f:
    print(f'files with words in pdftotext={len(rows)} under half={len(u)} no words in pdftotext={none} could not look={len(nod)}',file=f)
    print('share of pdftotext\'s words that our reader found too | our words | pdftotext words | file',file=f)
    for x in u: print('%.0f%% | %d | %d | %s'%(100*x[0],*x[1:]),file=f)
    for i,(lo,hi) in enumerate(((.5,.8),(.8,.95),(.95,1.01))): print(f'files from {lo:.0%} to {min(hi,1):.0%}: {sum(lo<=x[0]<hi for x in rows)}',file=f)
    for x in nod: print('could not look:',x,file=f)
print('done')
