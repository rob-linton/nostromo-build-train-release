import re,sys,os,glob
os.chdir(os.path.expanduser('~/review_lane'))
for tag in sys.argv[1:]:
    f=sorted(glob.glob('detached/'+tag+'-*.log'),key=os.path.getmtime)[-1]
    L=open(f,errors='replace').read().split('\n'); seg=[]
    print('#####',f)
    for l in L:
        m=re.match(r'^== rc=(\d+) (T:\S+)',l)
        if m:
            body=[x for x in seg if not x.startswith(("grep ","case "))]
            cut=body.index('-- tail') if '-- tail' in body else len(body)
            tr=[x for x in body[:cut] if x.startswith('test result')]
            fails=sorted(set(re.sub(r'^---- (\S+) stdout ----$',r'\1',x) for x in body if x.startswith('---- ')))
            pan=[]
            for i,x in enumerate(body):
                if 'panicked at' in x:
                    pan.append((x.split('panicked at ')[-1][:120], body[i+1][:200] if i+1<len(body) else ''))
            print(f'{m.group(2)} rc={m.group(1)} | {tr[:2]} | FAILED: {fails}')
            for p in list(dict.fromkeys(pan))[:3]: print('   PANIC',p[0],'::',p[1])
            seg=[]
        else: seg.append(l)
