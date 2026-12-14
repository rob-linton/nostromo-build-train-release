import sys,subprocess,re
mb,h=sys.argv[1:]
out=subprocess.check_output(['git','diff','-U0',mb,h,'--','keyservice/*.dart'],text=True)
f=None; r=[]
for l in out.splitlines():
    if l.startswith('+++ '): f=None if l[4:]=='/dev/null' else l[6:]
    m=re.match(r'@@ -\S+ \+(\d+)(?:,(\d+))? @@',l)
    if m and f:
        s=int(m.group(1)); n=int(m.group(2) or 1)
        r.append(f"{f}:{s}-{s+max(n,1)-1}")
print(' '.join(r))
