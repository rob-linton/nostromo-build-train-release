# asked.py <family head> <sha8,...> <stem-json-glob>: test files that the hand-off pages of the contained heads name, against those the auto row of the family runs. L6 26 Dec
import sys,re,glob,os,subprocess,json
h,ids,js=sys.argv[1],sys.argv[2].split(','),sys.argv[3]
R='/home/reviewer/src/sample_project6'
fs=subprocess.run(['git','-C',R,'ls-tree','-r','--name-only',h],capture_output=True,text=True).stdout.split('\n')
T={}
for f in fs:
    m=re.search(r'(backend/crates|tools)/([^/]+)/tests/([^/]+)\.rs$',f)
    if m: T.setdefault(m.group(3),m.group(2))
    m=re.search(r'(chat|frontend)/(test/.*_test)\.dart$',f)
    if m: T.setdefault(os.path.basename(m.group(2)),m.group(1)+':'+m.group(2)+'.dart')
named={}
for p in glob.glob('/var/tmp/xo-handoff/*')+glob.glob('/var/tmp/l6-share/*'):
    if not re.search(r'\.(md|txt|sh)$',p) or os.path.getsize(p)>200000: continue
    s=open(p,errors='replace').read(); b=os.path.basename(p)
    if not any(i in s or i in b for i in ids): continue
    if not re.search(r'ROW|ASK|TEST|row|TO-L6',b): continue
    for w in set(re.findall(r'[A-Za-z0-9_]{8,}',s)):
        if w in T: named.setdefault(w,set()).add(b)
ran=set()
for j in glob.glob(js): ran|=set(re.findall(r'[A-Za-z0-9_]{8,}',open(j).read()))
for w in sorted(named): print(('ran ' if w in ran else 'MISSING '),w,T[w],sorted(named[w])[0][:60])
