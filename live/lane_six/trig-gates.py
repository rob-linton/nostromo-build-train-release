import sys,subprocess,fnmatch
sha=sys.argv[1]; base=sys.argv[2]
files=subprocess.check_output(['git','diff','--name-only',f'{base}...{sha}'],text=True).split()
tsv=subprocess.check_output(['git','show',f'{sha}:scripts/local-gates.tsv'],text=True)
for l in tsv.splitlines():
    if l.startswith('#') or not l.strip(): continue
    c=l.split('\t')
    if len(c)<4 or c[1]!='triggered': continue
    aw=c[2]
    if aw.startswith('glob:'):
        pats=aw[5:].split(',')
        hit=[f for f in files if any(fnmatch.fnmatchcase(f,p) for p in pats)]
        if hit: print('GLOB',c[0],'args='+c[3],'hits='+','.join(hit[:3]))
    else:
        # prose: print if any changed file basename/dir token appears
        toks=set()
        for f in files:
            toks.add(f.split('/')[-1]); toks.update(p for p in f.split('/')[:-1] if len(p)>4)
        m=[t for t in toks if t in aw]
        if m: print('PROSE',c[0],'args='+c[3],'match='+','.join(sorted(m)[:4]))
