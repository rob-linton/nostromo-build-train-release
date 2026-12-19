import sys,re
cur=None; out=set()
for line in open(sys.argv[1],errors='replace'):
    m=re.match(r'\s*Running (?:unittests )?(\S+)',line)
    if m: cur=re.sub(r'-[0-9a-f]{16}\)?$','',m.group(1).split('/')[-1]); continue
    m=re.match(r'test (\S+) \.\.\. FAILED',line)
    if m: out.add(f"{cur} {m.group(1)}")
for x in sorted(out): print(x)
