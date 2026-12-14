import sys,re,glob,os
os.chdir(os.path.expanduser('~/review_lane/detached'))
pat=re.compile(r'^error(\[|:)|panicked at|test result: FAILED|^\s*FAIL +\[|\[E\]|^FAIL|^ERROR|Some tests failed|^GATEEV-BAD|NO-DATA|NO DATA|exit (code )?[1-9]|^.*: (FAIL|ERROR)')
for t in sys.argv[1:]:
    fs=sorted(glob.glob(t+'16761-857435eb*.log'),key=os.path.getmtime)
    f=fs[-1]; L=open(f,errors='replace').read().split('\n')
    start=0
    for i,l in enumerate(L):
        m=re.match(r'^== rc=(\d+) (T:\S+)',l)
        if m:
            if m.group(1)!='0':
                blk=L[start:i]
                fe=next((b for b in blk if pat.search(b)),'(no error-pattern line in row-log tail)')
                body=[b for b in blk if b.strip() and b.strip()!='-- tail']
                print(f'##### {t} {f} {m.group(2)} rc={m.group(1)} (row-log lines {start+1}-{i})')
                print('FIRST:',fe[:300])
                print('LAST5:'); [print('  ',b[:300]) for b in body[-5:]]
            start=i+1
