#!/usr/bin/env python3
# L6 24 Dec: nxrow.py <sha40> <stem> <spec>... -> /tmp/lane_six/s-<stem>-<sha8>.txt, one nextest step per spec; prints label + bar.
#  api:<file stem>            sample_project-api test file, fold program resolved from the head's own api-test-fold.py
#  lib:<module::path>         sample_project-api --lib module (tests counted when the file is found, else bar=1)
#  crate:<pkg>:<features|->:lib:<filter regex|->      any crate's lib
#  crate:<pkg>:<features|->:test:<program>            any crate's test program
#  fmt:<pkg>   clippy:<pkg>:<features|->
import sys,re,os,subprocess,tempfile
R='/home/reviewer/src/sample_project6'; H,stem=sys.argv[1:3]; s8=H[:8]
FEAT='s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness'
g=lambda *a:subprocess.run(['git','-C',R,*a],capture_output=True,text=True).stdout
tpl=open('/tmp/lane_six/s-lane_six3-528385b2.txt').read().splitlines()[0].split('|',1)[1]
core=re.search(r'\( \.\./scripts/nextest-lanes\.sh .*?\) > \$R',tpl).group(0)
cnt=lambda t:len(re.findall(r'(?m)^\s*#\[(?:tokio::)?test',t))-len(re.findall(r'(?m)^\s*#\[ignore',t))
def step(label,slots,args,bar,i):
    t=tpl.replace(core,"( ../scripts/nextest-lanes.sh --slots %d --fresh test -- --locked --no-fail-fast %s ) > $R"%(slots,args))
    t=t.replace('528385b2-lane_six3-a23','%s-%s-%d'%(s8,stem,i)); t=re.sub(r'bar=\d+','bar=%d'%bar,t)
    if '-p sample_storage-api' in args: t=t.replace('nextest-lanes.sh --slots','nextest-lanes.sh --aof-redis --slots')   # L6 26 Dec: async-WAL tests need AOF, else a false red (l8hp)
    print(label,'bar=%d'%bar); return label+'|'+t
fold=None; out=[]
for i,sp in enumerate(sys.argv[3:]):
    assert not re.match(r'(all|clippy):sampleci-mcp:-$|crate:sampleci-mcp:-:',sp), 'sampleci-mcp needs mcp-server, not - (L6 25 Dec: without it only the contract part is built)'
    k,*r=sp.split(':',1) ; r=r[0]
    if k=='api':
        if fold is None:
            fold=tempfile.mkdtemp(prefix='nxfold-',dir='/var/tmp/l6rd'); __import__('atexit').register(__import__('shutil').rmtree,fold,True); p=subprocess.Popen(['git','-C',R,'archive',H,'backend/crates/sample_project-api/tests','backend/crates/sample_project-api/Cargo.toml','scripts/api-test-fold.py'],stdout=subprocess.PIPE); subprocess.run(['tar','-x','-C',fold],stdin=p.stdout,check=True)
        m=subprocess.run(['python3','-I',fold+'/scripts/api-test-fold.py','--root',fold,'map',r],capture_output=True,text=True,cwd='/var/tmp').stdout.split('\t'); assert len(m)>1 and m[0]==r,(r,m)
        b=cnt(open(f'{fold}/backend/crates/sample_project-api/tests/{r}.rs').read()); assert b>0,r
        out.append(step('T:%s-%s-nx'%(m[1].replace('_',''),re.sub(r'^pr_\d{4}_\d\d_\d\d_','',r).replace('_','-')[:50]),1,"-p sample_project-api --features %s --test %s -E 'binary(=%s) & test(/^%s::/)'"%(FEAT,m[1],m[1],r),b,i))
    elif k=='apit':   # apit:<file stem>::<regex of test names>:<bar>  (some tests of one file, by name)
        f,rest=r.split('::',1); rx,b=rest.rsplit(':',1)
        if fold is None:
            fold=tempfile.mkdtemp(prefix='nxfold-',dir='/var/tmp/l6rd'); __import__('atexit').register(__import__('shutil').rmtree,fold,True); p=subprocess.Popen(['git','-C',R,'archive',H,'backend/crates/sample_project-api/tests','backend/crates/sample_project-api/Cargo.toml','scripts/api-test-fold.py'],stdout=subprocess.PIPE); subprocess.run(['tar','-x','-C',fold],stdin=p.stdout,check=True)
        m=subprocess.run(['python3','-I',fold+'/scripts/api-test-fold.py','--root',fold,'map',f],capture_output=True,text=True,cwd='/var/tmp').stdout.split('\t'); assert len(m)>1 and m[0]==f,(f,m)
        out.append(step('T:%s-%s-nx'%(m[1].replace('_',''),re.sub(r'\W+','-',rx).replace('_','-').strip('-')[:55]),1,"-p sample_project-api --features %s --test %s -E 'binary(=%s) & test(/^%s::%s/)'"%(FEAT,m[1],m[1],f,rx),int(b),i))
    elif k=='lib':
        parts=[x for x in r.split('::') if x and x!='tests']; b=0
        for d in range(len(parts),0,-1):
            t=g('show',f"{H}:backend/crates/sample_project-api/src/{'/'.join(parts[:d])}.rs") or g('show',f"{H}:backend/crates/sample_project-api/src/{'/'.join(parts[:d])}/mod.rs")
            if t: b=cnt(t); break
        if b==0:   # L6 25 Dec: an empty module is a false red (rc 4, 'no tests to run'): count its subfolder, else refuse
            d='/'.join(parts); b=sum(cnt(g('show',f'{H}:{f}')) for f in g('ls-tree','-r','--name-only',H,f'backend/crates/sample_project-api/src/{d}/').split() if f.endswith('.rs'))
            assert b>0, f'EMPTY-MODULE {r}: no #[test] in it; name the api: file that tests it'
        out.append(step('T:api-lib-%s-nx'%'-'.join(parts).replace('_','-'),1,"-p sample_project-api --features %s --lib -E 'kind(lib) & test(/^%s/)'"%(FEAT,r),max(b,1),i))
    elif k=='crate':
        pkg,f,kind,x=r.split(':',3); assert kind!='lib' or x=='-' or re.search(r'\w',x), f'EMPTY-NAME {sp}: the filter names nothing; - for the whole lib, all:<pkg>: for the crate'; fa='' if f=='-' else ' --features '+f
        a=("--lib -E 'kind(lib)%s'"%('' if x=='-' else ' & test(/%s/)'%x)) if kind=='lib' else "--test %s -E 'binary(=%s)'"%(x,x)
        b=1 if kind=='lib' else cnt(g('show',f'{H}:backend/crates/{pkg}/tests/{x}.rs') or g('show',f'{H}:tools/{pkg}/tests/{x}.rs')); assert b>0,sp
        if kind=='test':   # L6 25 Dec: a file behind #![cfg(feature = "x")] runs 0 tests without x
            src=g('show',f'{H}:backend/crates/{pkg}/tests/{x}.rs') or g('show',f'{H}:tools/{pkg}/tests/{x}.rs')
            miss=[q for q in re.findall(r'(?m)^#!\[cfg\(.*',src) for q in re.findall(r'feature = "([^"]+)"',q) if q not in f.split(',')]; assert not miss, f'FEATURE-GATED {x}: needs {miss}'
        out.append(step('T:%s-%s-nx'%(pkg,'lib' if kind=='lib' else x.replace('_','-')[:45]) if kind=='test' or x=='-' else 'T:%s-lib-%s-nx'%(pkg,re.sub(r'\W+','-',x).strip('-')[:40]),1 if pkg=='sample_project-api' else 4,'-p '+pkg+fa+' '+a,b,i))
    elif k=='all':   # all:<pkg>:<features|->   every program of one crate (bar = tests counted in src and tests files the features open, 80 %)
        pkg,f=r.split(':'); fa='' if f=='-' else ' --features '+f; n=0
        for q in g('ls-tree','-r','--name-only',H,f'backend/crates/{pkg}/src/',f'backend/crates/{pkg}/tests/').split():
            if q.endswith('.rs'): n+=cnt(g('show',f'{H}:{q}'))
        assert n>0,sp; out.append(step('T:%s-all-nx'%pkg,4,'-p '+pkg+fa+(" -E 'not binary(tck_conformance)'" if pkg=='sample_project-iceberg' else ''),int(n*0.8),i)); print('  counted',n)
    elif k=='fmt': out.append(f'T:fmt-{r}|cargo fmt -p {r} -- --check'); print(out[-1])
    elif k=='clippy':
        pkg,f=r.split(':'); fa='' if f=='-' else ' --features '+(FEAT if f=='API' else f)
        out.append("T:clippy-p-%s|( set -o pipefail; cargo clippy --locked -p %s%s --all-targets --keep-going -- -D warnings 2>&1 | grep -av 'generated [0-9]* warning' | grep -aE -A6 '^error|^ *--> ' | head -n 300; r=${PIPESTATUS[0]}; echo \"CLIPPY-RC=$r\"; exit $r )"%(pkg,pkg,fa)); print('T:clippy-p-'+pkg)
# L6 24 Dec (L1's find): the W1 tripwire compares only with cluster-mode; without it the test skips and nextest prints PASS
W1='pr_2026_12_08_w1_off_is_main_tripwire_tests'
# XO 24 Dec: a test that skips itself is not a pass in a named row: its SELF-SKIP line is shown and taken off PASSED
def sk(l):
    if 'nextest-lanes' not in l or '--success-output' in l: return l
    m="; echo \"PASSED=${n:-0} bar="; assert l.count(m)==1,l[:60]
    l=l.replace(' --no-fail-fast ',' --no-fail-fast --success-output immediate ',1)
    return l.replace(m,"; k=$(grep -aoE 'SELF-SKIP: [^ ]+' $R | sort -u | wc -l); grep -aE 'SELF-SKIP: ' $R | cut -c1-220 | sort -u | sed 's/^ */SKIPPED /'; n=$(( ${n:-0} - k ))"+m)
out=[sk(l) for l in out]
out=[l.replace('test-harness --test ','test-harness,cluster-mode --test ').replace('( ../scripts/nextest-lanes','( export SAMPLECI_TEST_REQUIRE_PREREQS=1; ../scripts/nextest-lanes') if W1 in l and 'nextest-lanes' in l else l for l in out]
out=[l.replace('test-harness --test ','test-harness,cluster-mode --test ') if '--test api_cluster' in l and 'cluster-mode' not in l else l for l in out]  # L6 27 Dec: api_cluster_* files are cfg(cluster-mode); without it 0 tests (l9gd rc=4)
p=f'/tmp/lane_six/s-{stem}-{s8}.txt'; fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644); os.write(fd,('\n'.join(out)+'\n').encode()); os.close(fd); print(p,len(out))
