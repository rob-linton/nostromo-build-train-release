import sys,zipfile,re,html
X=sys.argv[1]
def norm(s):
    s=re.sub(r'^\s*(?:[-+]|\d+\.)\s+','',s)
    s=html.unescape(s); s=re.sub(r'!?\[([^\]]*)\]\([^)]*\)',r'\1',s); s=re.sub(r'[*`_\\|#>]','',s)
    s=s.translate({0x201c:'"',0x201d:'"',0x2018:"'",0x2019:"'",0x2013:'-',0x2014:'-',0xa0:' ',0x2026:'.'}).replace('...','.').replace('--','-')
    return re.sub(r'\s+','',s).lower()
for d in ['SAMPLECI-Architecture-Whitepaper-NDA','SAMPLECI-End-to-End-ABAC-Whitepaper','SAMPLECI-Primer','sample_project-Feature-Catalogue']:
    x=zipfile.ZipFile(f'{X}/{d}.docx').read('word/document.xml').decode()
    t=norm(''.join(re.findall(r'<w:t(?: [^>]*)?>([^<]*)</w:t>',x)))
    new=open(f'{X}/{d}.md').read().split('\n'); old=set(open(f'{X}/{d}.old').read().split('\n')); ns=set(new)
    miss=0;n=0;stale=0
    def sents(l): return [q for q in re.split(r'(?<=[.!?:])\s+|\|',l) if len(norm(q))>25]
    alln=norm('\n'.join(new))
    for l in new:
        if l in old: continue
        for q in sents(l):
            n+=1
            if norm(q) not in t: miss+=1; print('  MISSING',d[:12],q[:140])
    for l in old-ns:
        for q in sents(l):
            if norm(q) not in alln and norm(q) in t: stale+=1; print('  STALE',d[:12],q[:140])
    print(d,'changed sentences',n,'missing',miss,'old still there',stale)
