import re,sys
def parse(p):
    prog=None; fails=set(); progres={}; passed=0; failed=0
    for l in open(p,encoding='utf-8',errors='replace'):
        m=re.match(r'^\s*Running (?:unittests )?(\S+)',l)
        if m: prog=re.sub(r'-[0-9a-f]{16}\)?$','',m.group(1).split('/')[-1].rstrip(')')); continue
        m=re.match(r'^test (\S+) \.\.\. FAILED',l)
        if m: fails.add((prog,m.group(1)))
        m=re.match(r'^test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored',l)
        if m and prog: progres[prog]=(m.group(1),int(m.group(2)),int(m.group(3)),int(m.group(4)))
    return fails,progres
hf,hr=parse(sys.argv[1]); bf,br=parse(sys.argv[2])
print('head fails',len(hf),'base fails',len(bf))
print('HEAD-ONLY fails (delta):',len(hf-bf))
for x in sorted(hf-bf): print('  +',x)
print('BASE-ONLY fails:',len(bf-hf))
for x in sorted(bf-hf)[:40]: print('  -',x)
print('programs head',len(hr),'base',len(br),'missing in base:',sorted(set(hr)-set(br)),'missing in head:',sorted(set(br)-set(hr)))
for p in sorted(set(hr)|set(br)):
    a=hr.get(p);b=br.get(p)
    if a!=b: print('  diff',p,'head',a,'base',b)
