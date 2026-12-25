# revcheck.py <main> <hours> < "PR head40": lines a trial merge takes away that a main change of the last hours added; deleted files too. L6 26 Dec
import subprocess,sys,collections
R='/home/reviewer/src/sample_project6'
def g(*a):
    p=subprocess.run(['git','-C',R,*a],capture_output=True); return p.returncode,p.stdout.decode('utf8','replace')
M,H=sys.argv[1],sys.argv[2]
def hunks(a,b,sign):
    d=collections.defaultdict(collections.Counter); f=None
    for l in g('diff','--no-renames','-U0',a,b)[1].split('\n'):
        if l.startswith('--- '): fa=l[6:]
        elif l.startswith('+++ '): f=l[6:] if l!='+++ /dev/null' else fa
        elif l.startswith(sign) and f and len(l.strip())>12: d[f][l[1:].strip()]+=1
    return d
cs=g('log','--first-parent','--format=%H %s','--since=%s hours ago'%H,M)[1].strip().split('\n')
add=[(c[:8],c[41:80],hunks(c[:40]+'^',c[:40],'+')) for c in cs]
print('main changes looked at:',len(add))
for ln in sys.stdin:
    n,h=ln.split()[:2]
    rc,o=g('merge-tree','--write-tree',M,h); t=o.split('\n')[0]
    if rc: print('#%s %s CONFLICTS'%(n,h[:8])); continue
    dele=[x for x in g('diff','--diff-filter=D','--no-renames','--name-only',M,t)[1].split('\n') if x]
    rem=hunks(M,t,'-'); hit=[]
    for s,sub,a in add:
        k=sum(sum((rem[f]&a[f]).values()) for f in rem if f in a); tot=sum(sum(v.values()) for v in a.values())
        if k: hit.append((k,tot,s,sub))
    hit.sort(reverse=True)
    print('#%s %s deleted=%d takes-back=%s'%(n,h[:8],len(dele),'; '.join('%d of %d of %s %s'%x for x in hit[:3]) or 'none'))
    for d in dele[:4]: print('     D',d)
