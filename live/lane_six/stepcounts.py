import re,sys,os
os.chdir(os.path.expanduser('~/review_lane/detached'))
for f in sys.argv[1:]:
    L=open(f,errors='replace').read().split('\n'); p=0; n=f=0; seen_tail=False
    passed=failed=ign=0; bins=0
    for l in L:
        if l.strip()=='-- tail': seen_tail=True
        m=re.match(r'^test result: \w+\. (\d+) passed; (\d+) failed; (\d+) ignored',l)
        if m and not seen_tail: passed+=int(m.group(1)); failed+=int(m.group(2)); ign+=int(m.group(3)); bins+=1
        m=re.match(r'^== rc=(\d+) (T:\S+)',l)
        if m:
            print(f'{m.group(2)} rc={m.group(1)} passed={passed} failed={failed} ignored={ign} results={bins}'); passed=failed=ign=bins=0; seen_tail=False
