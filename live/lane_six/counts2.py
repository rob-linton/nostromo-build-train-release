import re,sys,os,glob
os.chdir(os.path.expanduser('~/review_lane/detached'))
for tag in sys.argv[1:]:
    f=sorted(glob.glob(tag+'-*.log'),key=os.path.getmtime)[-1]; print('##',f)
    seg=[]
    for l in open(f,errors='replace').read().split('\n'):
        m=re.match(r'^== rc=(\d+) (T:\S+)',l)
        if m:
            cut=seg.index('-- tail') if '-- tail' in seg else len(seg)
            tr=[x for x in seg[:cut] if x.startswith('test result')]
            p=sum(int(re.search(r'(\d+) passed',x).group(1)) for x in tr); fl=sum(int(re.search(r'(\d+) failed',x).group(1)) for x in tr)
            dart=[x for x in seg if 'All tests passed' in x or re.search(r'"passed":\s*\d+|DART-JSON|PASS=|testDone',x)][:2]
            print(f'  {m.group(2)} rc={m.group(1)} cargo {p}/{fl} ({len(tr)} results) {[d[:90] for d in dart]}'); seg=[]
        else: seg.append(l.strip())
