import json,os,re,collections
D='/var/tmp/l20-pdf-compare/'
def rd(s):
    return [json.loads(l) for l in open(D+s+'/found.jsonl')]
m,h=rd('main'),rd('head'); assert len(m)==len(h)
cls=collections.Counter()
def c(p):
    if p.startswith('/var/tmp/l20-pdf-compare'): return p.split('/')[4]
    if '/remote-wt/' in p: return 'repo'
    return '/'.join(p.split('/')[:5])
for a in m: cls[c(a['path'])]+=1
print(cls)
print(collections.Counter((a['disposition'],b['disposition']) for a,b in zip(m,h)).most_common(12))
print('whole',collections.Counter((str(a['whole']),str(b['whole'])) for a,b in zip(m,h)))
z=[(a,b) for a,b in zip(m,h) if (a['disposition']!='None' and a['disposition']!='none') and b['disposition'].lower()=='none']; print('verdict on main, none now',len(z)); [print('  ',a['path'][-90:],a['disposition'],a['level'],'->',b['disposition'],b['level']) for a,b in z[:20]]
w=[(a,b) for a,b in zip(m,h) if a['whole'] and not b['whole']]; print('whole on main, not whole now',len(w)); [print('  ',a['path'][-90:],a['disposition'],'->',b['disposition']) for a,b in w[:25]]
s=sorted([(os.path.getsize(a['path']),a['path']) for a in m if os.path.exists(a['path'])],reverse=True)[:8]; print(s)
