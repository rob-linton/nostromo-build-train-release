#!/usr/bin/env python3
"""gh_callers.py SECONDS: which programs on this machine call GitHub. Read-only: it only watches /proc for `gh` processes; it asks GitHub nothing.

One line per kind of call: count | command, with numbers and shas blanked | systemd unit | the scripts that started it. A list or a view costs 1 GraphQL
point (measured 25 Dec 2026); the budget is 5,000 an hour. `git-credential` lines cost nothing. Two counters exist: `gh api rate_limit` can show 99 used
while the endpoint refuses at 5,006, so read `gh api graphql -f query='{rateLimit{used resetAt}}'`."""
import os,re,time,collections,sys
end=time.time()+float(sys.argv[1]); seen={}; 
def rd(p,f):
    try: return open(f'/proc/{p}/{f}','rb').read()
    except OSError: return b''
while time.time()<end:
    for p in os.listdir('/proc'):
        if not p.isdigit() or p in seen: continue
        if rd(p,'comm').strip()!=b'gh': continue
        c=rd(p,'cmdline').replace(b'\0',b' ').decode(errors='replace')
        if not c.strip(): continue
        ch=[]; q=p
        for _ in range(7):
            s=rd(q,'stat').decode(errors='replace')
            if not s: break
            q=s.rsplit(')',1)[1].split()[1]
            if q in('0','1'): break
            k=rd(q,'cmdline').replace(b'\0',b' ').decode(errors='replace').strip(); ch.append(' '.join(os.path.basename(w) for w in k.split()[:3])[:50])
        cg=rd(p,'cgroup').decode().strip().rsplit('/',1)[-1]; seen[p]=(re.sub(r'\b\d{5}\b','N',re.sub(r'[0-9a-f]{40}','SHA',c))[:110],cg,' < '.join(ch[:4]))
    time.sleep(0.05)
K=collections.Counter((a,b,x) for a,b,x in seen.values())
for (a,b,x),n in K.most_common(45): print(n,'|',a,'|',b,'|',x)
print('gh calls seen',len(seen))
