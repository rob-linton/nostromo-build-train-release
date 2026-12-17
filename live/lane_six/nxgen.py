#!/usr/bin/env python3
"""nxgen.py <repo> <sha> <out> <stem>... : one T:sample_project-api-nx step per test file, bar = test fns in the file
(fn-count of #[test]/#[tokio::test]), program from that sha's api-test-fold.py map. Prints the map."""
import subprocess,sys,tempfile,re,os,glob
repo,sha,out,*stems=sys.argv[1:]
d=tempfile.mkdtemp(dir='/tmp/lane_six/nxgen')
paths=['scripts','backend/crates/sample_project-api/tests','backend/crates/sample_project-api/Cargo.toml']
a=subprocess.Popen(['git','-C',repo,'archive',sha,*paths],stdout=subprocess.PIPE)
subprocess.check_call(['tar','-x','-C',d],stdin=a.stdout)
m=subprocess.run(['python3','-I',d+'/scripts/api-test-fold.py','--root',d,'map',*stems],capture_output=True,text=True)
if m.returncode: sys.exit(m.stdout+m.stderr)
T=open('/tmp/lane_six/s-l1kn17251.txt').readline().rstrip('\n')
OLD='pr_2026_12_03_s149c_order_suggestions_tests'
res=[]
for l in m.stdout.splitlines():
    f=l.split('\t') if '\t' in l else l.split()
    if f[0] not in stems: print('skip line',l); continue
    stem,prog,feat=f[0],f[1],f[2]
    src=open(f'{d}/backend/crates/sample_project-api/tests/{stem}.rs').read()
    n=len(re.findall(r'^\s*#\[(?:tokio::)?test\b',src,re.M)); ig=len(re.findall(r'^\s*#\[ignore',src,re.M))
    bar=n-ig
    t=T.replace('T:sample_project-api-nx-'+OLD[3:],'T:sample_project-api-nx-'+(stem[3:] if stem.startswith('pr_') else stem))
    t=t.replace(OLD,stem).replace('api_00',prog).replace('1cb08e3e-',sha[:8]+'-').replace('bar=2',f'bar={bar}').replace('-ge 2 ',f'-ge {bar} ').replace('want 2 ',f'want {bar} ')
    t=t.replace('--features test-license-injection ','--features test-license-injection,dev-mock-storage ').replace('--no-fail-fast ','--no-fail-fast --success-output immediate --failure-output immediate ')
    res.append(t); print(stem,prog,feat,'tests',n,'ignored',ig)
open(out,'w').write('\n'.join(res)+'\n')
