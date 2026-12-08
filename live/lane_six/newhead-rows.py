# newhead-rows.py N <PR>... : for each OPEN non-draft PR: arm unit (l6-arm-<PR><sfx>) + scoped tl in launcher postcut-rows-N.sh
# (rows-1374 form, B = merge-base with the PR base; no tl when the change touches backend/Cargo.lock). Prints what it did.
import subprocess,json,shlex,sys,os
R='/home/reviewer/src/sample_project6'; X='/tmp/lane_six'
def g(*a): return subprocess.run(['git',*a],capture_output=True,text=True,cwd=R).stdout.strip()
N=sys.argv[1]; sfx=sys.argv[2]; prs=sys.argv[3:]
assert not os.path.exists(f'{X}/postcut-rows-{N}.sh'), 'launcher exists'
L=open(f'{X}/postcut-rows-1379.sh').read().split('\n')
st=shlex.split([l for l in open(f'{X}/postcut-rows-1374.sh') if l.startswith('ltl 15027')][0])[4]
body=[l for l in L if not l.startswith('ltl ') and not l.startswith('echo "ROWS-1379') and not l.startswith('# postcut-rows-1379')]
body.append(f'# postcut-rows-{N}.sh (L6 9 Dec, newhead-rows.py): scoped tl at new pushed heads: {" ".join(prs)}')
n=0
for p in prs:
    j=json.loads(subprocess.run(['gh','pr','view',p,'--json','headRefOid,isDraft,state,baseRefName,headRefName'],capture_output=True,text=True,cwd=R).stdout or '{}')
    H=j.get('headRefOid'); base=j.get('baseRefName')
    if not H or j['state']!='OPEN' or j['isDraft']: print(p,'SKIP draft/closed',j.get('isDraft'),j.get('state')); continue
    subprocess.run(['git','fetch','-q','origin',f'+pull/{p}/head:refs/l6tl/{p}',f'+refs/heads/{base}:refs/l6tl/base-{p}'],cwd=R)
    B=g('merge-base',H,f'refs/l6tl/base-{p}'); files=g('diff','--name-only',B,H).split('\n')
    lane=next((t for t in ('l1','l2','l3','l4','l5','l7','l8','l9') if t in j['headRefName']),'l6')
    u=f'l6-arm-{p}{sfx}'
    r=subprocess.CompletedProcess([],0) if os.environ.get('NOARM')=='1' else subprocess.run(['systemd-run','--user','-q','--unit',u,'-p','RuntimeMaxSec=infinity','/usr/bin/bash','-c',f'bash {X}/arm-first-seq-noc.sh {p}:{H} > {X}/arm-{p}{sfx}.out 2>&1'],stdin=subprocess.DEVNULL)
    lock='backend/Cargo.lock' in files
    print(p,H[:8],base[:30],'B',B[:8],'files',len(files),'arm',u,'rc',r.returncode,'NO-TL(Cargo.lock)' if lock else f'tl {lane}tls{p}')
    if lock or not B: continue
    body.append(f'ltl {p} {H} {lane}tls{p} {shlex.quote(st.replace("f26cb2b5fd20cd2caaeafd2abc7da23a7238043d",B))} </dev/null'); n+=1
body.append(f'echo "ROWS-{N}-END $(date -u +%TZ)"')
open(f'{X}/postcut-rows-{N}.sh','w').write('\n'.join(body)+'\n')
if n:
    subprocess.run(['bash','-n',f'{X}/postcut-rows-{N}.sh'],check=True)
    subprocess.run(['systemd-run','--user','-q',f'--unit=l6-rows-{N}','-p','RuntimeMaxSec=infinity',f'--working-directory={X}','bash','-c',f'bash {X}/postcut-rows-{N}.sh > {X}/postcut-rows-{N}.out 2>&1'],check=True)
print('tl rows',n,'launcher',N)
