import subprocess,re
R='/home/reviewer/src/sample_project6'
g=lambda *a,**k:subprocess.run(['git','-C',R,*a],capture_output=True,text=True,**k)
M=g('rev-parse','refs/l2sim/main').stdout.strip(); H=g('rev-parse','69a400b4').stdout.strip(); B=g('merge-base',M,H).stdout.strip()
def row(c):
    return [l for l in g('show',c+':scripts/local-gates.tsv').stdout.split('\n') if l.startswith('scripts/check-tests-lane.sh\t')][0]
b,m,h=[row(c).split('\t') for c in (B,M,H)]
for i in range(len(b)):
    if b[i]!=m[i] or b[i]!=h[i]:
        s=lambda x:[y for y in x[i].split(',')]
        print(i,'main+',[x for x in s(m) if x not in s(b)],'main-',[x for x in s(b) if x not in s(m)],'pr+',[x for x in s(h) if x not in s(b)],'pr-',[x for x in s(b) if x not in s(h)])
        print(len(s(b)),len(s(m)),len(s(h)))
