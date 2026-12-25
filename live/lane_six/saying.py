import re,os
en=['second sign-in step','sign-in step','a second step','second sign-in factor','second factor']; two=en[0::3]
def t(p):
    L=[l for l in open(p,encoding='utf8').read().splitlines() if p.endswith('.md') or not l.lstrip().startswith('//')]
    s='\n'.join(L); s=re.sub(r"'\s*\n\s*'|\\\n\s*",'',s); return re.sub(r'\s+',' ',s).lower()
n=0
for ds,ws in ((['chat/lib','backend/crates/sampleci-mcp/src','backend/crates/sampleci-agent/src'],en),(['backend/crates/sample_project-api/src','backend/crates/sample_project-policy/src','docs/user-manual/src','docs/admin-manual/src','docs/api-manual/src','docs/nda-pack/src'],two)):
    for d in ds:
        for r,_,fs in os.walk(d):
            for f in fs:
                p=os.path.join(r,f)
                if re.search(r'\.(dart|rs|md)$',p) and '/release-notes/' not in p:
                    n+=1; x=t(p)
                    for w in ws:
                        if w in x: print('HIT',p,w)
print('files',n)
