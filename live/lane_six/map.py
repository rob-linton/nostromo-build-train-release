import subprocess,sys,re
def run(*a): return subprocess.run(a,capture_output=True,text=True,cwd="/var/tmp/l6-wt-anch").stdout
import os
OLD=os.environ.get("OLD","67e9ad3976bae262a3232f126ef583bf98291cf4")
f=sys.argv[1]
d=run("git","diff","-U0",OLD,"HEAD","--",f)
hunks=[]
for m in re.finditer(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',d,re.M):
    os_,oc,ns,nc=int(m[1]),int(m[2]) if m[2] is not None else 1,int(m[3]),int(m[4]) if m[4] is not None else 1
    hunks.append((os_,oc,ns,nc))
old=run("git","show",f"{OLD}:{f}").split("\n")
new=open("/var/tmp/l6-wt-anch/"+f).read().split("\n")
for n in map(int,sys.argv[2:]):
    delta=0;inh=False
    for os_,oc,ns,nc in hunks:
        if oc==0:
            if os_<n: delta=ns+nc-os_-oc-1+ (0)
            continue
        if n<os_: break
        if n<os_+oc: inh=True;break
        delta=(ns+nc)-(os_+oc) if nc else (ns+1)-(os_+oc)
    # recompute properly
    delta=0
    for os_,oc,ns,nc in hunks:
        if oc==0: end=os_+1; 
        else: end=os_+oc
        if n>=end: delta=(ns+nc if nc else ns+1)-end if oc else (ns+nc)-os_-1
        elif oc and n>=os_: inh=True
    m=n+delta
    print(f"old {n}: {old[n-1].strip()[:90]!r} -> new {m}{' (IN HUNK)' if inh else ''}: {new[m-1].strip()[:90]!r}")
