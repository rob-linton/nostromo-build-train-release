# mkset.py: build a standard row-set launcher from a PR's changed files (L6 8 Dec). Args: n p H pfx tl(0|1) [chatfiles...]
import subprocess,sys,re,os
BB=os.environ.get('L6_MKSET_BASE','integration/ExampleOrg-agents')  # L6 8 Dec 05:12Z: main-based PRs (#86031) set L6_MKSET_BASE=main
n,p,H,pf,tlok=sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5]=='1'; chat=sys.argv[6:]
G='/home/reviewer/src/sample_project6'
B=subprocess.run(['git','-C',G,'rev-parse','origin/'+BB],capture_output=True,text=True).stdout.strip()
files=subprocess.run(['git','-C',G,'diff','--name-only',f'{B}...{H}'],capture_output=True,text=True).stdout.split()
L=open('/tmp/lane_six/postcut-rows-1050.sh').read().split('\n'); hdr='\n'.join(L[:28])+'\n'
ev=[x for x in L if x.startswith('eval "$(declare -f pick')]
# L6 8 Dec 05:35Z: lp.sh d77a1f3501c0 wraps pick (the hint lives in lp_pick_body), so the hint edit targets lp_pick_body when it exists
ev=[x.replace('declare -f pick |','declare -f $(declare -F lp_pick_body >/dev/null && echo lp_pick_body || echo pick) |',1) for x in ev]
crates=sorted({m.group(1) for f in files for m in [re.match(r'backend/crates/([^/]+)/.*\.rs$',f)] if m})
tests={}
for f in files:
    m=re.match(r'backend/crates/([^/]+)/tests/([^/]+)\.rs$',f)
    if m: tests.setdefault(m.group(1),[]).append(m.group(2))
F={'sample_project-api':'--features s3,azure,test-license-injection,dev-mock-storage','sampleci-inference':'--features inference-engine,test-license-injection','sampleci-agent':'--features runner,pg'}
def T(nm,c): return f'  "T:{nm}|($(tl "@TL@ {c} --no-fail-fast -- --test-threads=2"))"'
def rowsr(tag,db,steps): return [f"rowsr {p} $H {tag} {db} \\"]+[s+(' \\' if i<len(steps)-1 else '') for i,s in enumerate(steps)]
out=[f'# postcut-rows-{n}.sh (L6 8 Dec, mkset.py): #{p} at {H[:8]}; gated base {B[:8]}; tl={"yes" if tlok else "NO (agent-route pause)"}.',f'H={H}']
out+=rowsr(f'{pf}k{p}',0,["  'T:fmt|cargo fmt --check "+' '.join('-p '+c for c in crates)+"'"]+[f"  'T:clippy-{c}|cargo clippy --locked -p {c}"+(' '+F[c] if c in F and c!='sample_project-api' else '')+" --all-targets -- -D warnings'" for c in crates])
out.append(f"gated {p} $H {B} '^T:' {p}")
if tlok:
    g=subprocess.run(['python3','/tmp/lane_six/gen-gaterows.py',p,H,pf,G,BB],capture_output=True,text=True).stdout.split('\n')
else:
    g=subprocess.run(['python3','/tmp/lane_six/gen-gaterows.py',p,H,pf,G,BB],capture_output=True,text=True).stdout.split('\n')
gl=[x for x in g if x.startswith(('L6_GATEROW','gate '))]
tl=[x for x in gl if f' {pf}tl{p} ' in x]; rest=[x for x in gl if f' {pf}tl{p} ' not in x]
if tlok: out+= [ev[0]]+tl+[ev[1]]
if 'sample_project-api' in crates:
    out+=rowsr(f'{pf}ta{p}',1,[T('api-lib',f"cargo test --locked -p sample_project-api {F['sample_project-api']} --lib")]+[T('api-'+t.replace('pr_',''),f"cargo test --locked -p sample_project-api {F['sample_project-api']} --test {t}") for t in tests.get('sample_project-api',[])])
oth=[]
for c in crates:
    if c=='sample_project-api': continue
    oth.append(T(f'{c}-lib',f"cargo test --locked -p {c} {F.get(c,'')} --lib"))
    oth+=[T(f'{c}-'+t.replace('pr_',''),f"cargo test --locked -p {c} {F.get(c,'')} --test {t}") for t in tests.get(c,[])]
if oth: out+=rowsr(f'{pf}tb{p}',1,oth)
if chat:
    FLP=[x for x in open('/tmp/lane_six/postcut-rows-955.sh').read().split('\n') if x.startswith('FLP=')][0]
    out+=[FLP]+rowsr(f'{pf}fc{p}',0,['  "T:chat-analyze|( $FLP && flutter analyze --no-fatal-infos 2>&1 | tail -n 30 )"','  "T:chat-changed|( $FLP && flutter test --reporter expanded '+' '.join(chat)+' 2>&1 | tail -n 60 )"'])
out+=rest
out.append(f'okhead {p} $H arm && {{ systemd-run --user --unit l6-arm-{p}m -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/arm-first-seq-noc.sh {p}:$H > /tmp/lane_six/arm-{p}m.out 2>&1" 2>&1 | tail -n 1; echo "ARM-PLACED #{p} $(date -u +%TZ)"; }}')
out.append(f'echo "POSTCUT-ROWS{n}-END $(date -u +%TZ)"')
open(f'/tmp/lane_six/postcut-rows-{n}.sh','w').write(hdr+'\n'.join(out)+'\n')
