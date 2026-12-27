import subprocess,sys,re
b,m=sys.argv[1:3]
fs=subprocess.run(['git','diff','--name-only',b+'^',m,'--','*.rs'],capture_output=True,text=True).stdout.split()
for f in fs:
    p=subprocess.run(['git','show',f'{m}:{f}'],capture_output=True,text=True)
    if p.returncode: continue
    L=p.stdout.split('\n'); ind=None
    for i,l in enumerate(L):
        mm=re.match(r'\s*//[/!](.*)$',l)
        if not mm: ind=None; continue
        t=mm.group(1)
        if not t.strip(): ind=None; continue
        k=re.match(r'( *)([-*+]|\d{1,9}[.)]) +\S',t)
        if k: ind=len(re.match(r' *(?:[-*+]|\d{1,9}[.)]) +',t).group(0)); continue
        if ind and len(t)-len(t.lstrip())<ind and not t.strip().startswith(('```','#','|','>')): print(f,i+1,t[:80])
