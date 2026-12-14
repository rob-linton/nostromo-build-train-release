import re,subprocess,sys
# prlines-regen.py <stepfile> <head40> <base40>: recompute RG ranges + label in T:chat-dart-format-prlines (L6 15 Dec)
sf,head,base=sys.argv[1:4]
G=['git','-C','/home/reviewer/src/sample_project6']
lines=open(sf).read().split('\n')
for i,l in enumerate(lines):
    if not l.startswith('T:chat-dart-format-prlines|'): continue
    F=re.search(r'F="([^"]*)"',l).group(1).split()
    files=['chat/'+f for f in F]
    d=subprocess.run(G+['diff','-U0',base,head,'--']+files,capture_output=True,text=True,check=True).stdout
    rg=[];cur=None
    for x in d.split('\n'):
        if x.startswith('+++ '): cur=None if x=='+++ /dev/null' else x[6:]
        m=re.match(r'@@ -\S+ \+(\d+)(?:,(\d+))? @@',x)
        if m and cur:
            a=int(m.group(1)); n=int(m.group(2) or 1)
            if n>0: rg.append(f'{cur}:{a}-{a+n-1}')
    new=' '.join(rg)
    olds=set(re.findall(r'RG="([^"]*)"',l))
    assert len(olds)==1, olds
    old=olds.pop(); l=l.replace('RG="'+old+'"','RG="'+new+'"')
    l=re.sub(r'ranges = PR lines [0-9a-f]+\.\.[0-9a-f]+','ranges = PR lines %s..%s'%(base[:8],head[:8]),l)
    lines[i]=l
    print(sf,'old',len(old.split()),'new',len(rg),'files',len(files))
open(sf,'w').write('\n'.join(lines))
