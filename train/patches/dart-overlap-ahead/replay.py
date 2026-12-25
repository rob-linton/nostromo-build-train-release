# 24 h replay: strict form (a) = nothing the analyzer reads in the overlap's packages changed on main between the early run and the turn; wide form (b) = covered files only
import re,subprocess,time,calendar,collections
G='/home/reviewer/src/sample_project6'; g=lambda *a:subprocess.run(['git','-C',G,*a],capture_output=True,text=True).stdout
ts=lambda s:calendar.timegm(time.strptime(s,'%Y-%m-%dT%H:%M:%SZ')); now=time.time()
Z=r'(20\d\d-\S+Z)'; runs=[];A=[];U={}
for l in open('/var/tmp/example-lane/rr/dart-overlap.log',errors='replace'):
    m=re.match(Z+r' pr=(\d+) branch=main tip=(\w+) head=(\w+) PASS files=(\S+) :: packages=(\S+)',l)
    if m and ts(m[1])>now-24*3600: runs.append((ts(m[1]),m[2],m[4],m[6].split(',')))
for l in open('/var/tmp/example-lane/rr/automerge.log',errors='replace'):
    m=re.match(Z+r' AUTOMERGED #(\d+) \w+ -> main (\w{40})',l)
    if m and ts(m[1])>now-27*3600: A.append((ts(m[1]),m[2],m[3]))
    m=re.match(Z+r' (?:UNION-SKIPPED|DOCS-MD-ONLY) .*?#(\d+)',l)
    if m: U[m[2]]=ts(m[1])
A.sort(); at={p:t for t,p,c in A}; ext=('.dart','.yaml','.lock','.arb')
ch={c:[x for x in g('diff','--name-only','--no-renames',c+'^',c).split() if x.endswith(ext)] for t,p,c in A}
own={p:set(ch[c]) for t,p,c in A}
dirs={'frontend':('frontend/','packages/'),'chat':('chat/','packages/'),'sampleci_core':('frontend/','chat/','packages/')}
R=collections.Counter(); M=collections.Counter(); leads=[]
# when did it enter the queue? signer's queue entry is approximated by the start of the merge stock: see lead limits below
for t,p,h,pk in runs:
    d=tuple(x for k in pk for x in dirs[k]); cost=max(0,at.get(p,t)-U.get(p,t)-21)
    s=max([tt for tt,q,c in A if tt<t-100 and q!=p and any(x.startswith(d) for x in ch[c])],default=0)
    w=max([tt for tt,q,c in A if tt<t-100 and q!=p and set(ch[c])&own.get(p,set())],default=0)
    for n,last in(('strict',s),('wide',w)):
        for lead in (110,):
            ok=(t-100-last)>=lead; R[n]+=ok; M[n]+=cost if ok else 0
    M['all']+=cost
print('runs',len(runs),'cost min',round(M['all']/60)); 
for n in('strict','wide'): print(n,'ready at the turn',R[n],'minutes saved',round(M[n]/60))
