import subprocess,re,sys,difflib
def sh(*a): return subprocess.run(a,capture_output=True,text=True,cwd="/var/tmp/l6-wt-anch").stdout
P=sys.argv[1]
for l in open("/tmp/lane_six/anch-34.txt"):
    l=l.strip()
    if "luna" in l: continue
    doc,dl,rest=l.split(":",2); dl=int(dl)
    tok=re.search(r'`([^`]*)`',rest).group(1)
    new=open(doc).read().split("\n"); old=sh("git","show",f"{P}:{doc}").split("\n")
    sm=difflib.SequenceMatcher(None,old,new,autojunk=False)
    res=None
    for tag,i1,i2,j1,j2 in sm.get_opcodes():
        if j1<=dl-1<j2:
            if tag=="equal": res=("EQ",old[i1+dl-1-j1])
            elif i2-i1==j2-j1: res=(tag,old[i1+dl-1-j1])
            else: res=("UNALIGNED"+tag,"")
    if not res: print(doc,dl,tok,"NOALIGN");continue
    ot=re.findall(r'`([^`]*?\.rs:[0-9,\-]+)`',res[1]); nt=re.findall(r'`([^`]*?\.rs:[0-9,\-]+)`',new[dl-1])
    # pair by index of the tok in new
    idx=[i for i,t in enumerate(nt) if t==tok]
    pr=[ot[i] if i<len(ot) and len(ot)==len(nt) else "?" for i in idx]
    print(f"{doc}:{dl} {tok}  PRIOR={pr} ({res[0]}) ")
