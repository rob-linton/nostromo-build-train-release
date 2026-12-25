import subprocess,json,concurrent.futures as cf
R='/home/reviewer/src/sample_project6'; g=lambda *a:subprocess.run(['git','-C',R,*a],capture_output=True).stdout.decode('utf8','replace')
T={l.split('\t')[1][:10]:l.rstrip('\n').split('\t') for l in open('/var/tmp/l6rd/handed.tsv')}
prs=[l.rstrip('\n').split('\t') for l in open('/var/tmp/l6rd/prs-open.tsv')]
def share(h,ref):
  mb=g('merge-base',ref,h).strip(); d=g('diff','--no-color','-U0',mb,h); add={}; f=None
  for l in d.split('\n'):
    if l.startswith('+++ b/'): f=l[6:]
    elif l.startswith('+') and not l.startswith('+++') and len(l.strip())>14 and f: add.setdefault(f,set()).add(l[1:].strip())
  tot=sum(map(len,add.values())); miss=0
  for f,s in add.items():
    have={x.strip() for x in g('show',f'{ref}:{f}').split('\n')}; miss+=len(s-have)
  return miss,tot
def one(l):
  p=l.rstrip('\n').split('\t')
  if len(p)<3 or p[1] in('ALL-ON-MAIN','NO-OBJECT'): return
  h=p[0]; m,t=share(h,'refs/l2sim/main'); best=''
  if t and m/t>0.05:
    for q in prs:
      try: mm,_=share(h,q[2])
      except Exception: continue
      if mm/t<=0.05: best='#'+q[0]; break
  t0=T.get(h,['?']*7); return (t0[0],h,t0[2],p[1].split()[0],m,t,best,p[2])
with cf.ThreadPoolExecutor(3) as ex: res=[r for r in ex.map(one,open('/var/tmp/l6rd/landed.tsv')) if r]
with open('/var/tmp/l6rd/share.tsv','w') as o:
  for r in res: o.write('\t'.join(map(str,r))+'\n')
  o.write('DONE\n')
