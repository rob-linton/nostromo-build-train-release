import re
rr='/var/tmp/example-lane/rr/'
def blocks(path):
    txt=open(path).read()
    return re.findall(r'^\(\n.*?^\)\n', txt, flags=re.S|re.M)
b81=[b for b in blocks(rr+'queue-reorderB-r81.sh') if 'q e2e14455G-' in b]
assert len(b81)==1
e2e=b81[0]
e2e=re.sub(r'^A=[0-9a-f]{40}$','A=ed624e647344ab28ed86402d6cbcf10c71ea1d5a',e2e,flags=re.M)
e2e=e2e.replace('q e2e14455G-','q e2e14455G2-')
leg_pg=('  "T:libpq|bash -o pipefail -c \'mkdir -p $HOME/review_lane/tmpe2e && chmod 700 $HOME/review_lane/tmpe2e && export TMPDIR=$HOME/review_lane/tmpe2e && export PGHOSTADDR=\\${SAMPLECI_TEST_PG_HOST:-127.0.0.2}; $TL cargo test --locked --no-fail-fast --manifest-path ../tools/sampleci-ctl/Cargo.toml --bin sampleci-ctl no_production_libpq_spawn_bypasses_pg_client_command 2>&1 | $T\'" \\\n'
        '  "T:ctlall|bash -o pipefail -c \'mkdir -p $HOME/review_lane/tmpe2e && chmod 700 $HOME/review_lane/tmpe2e && export TMPDIR=$HOME/review_lane/tmpe2e && export PGHOSTADDR=\\${SAMPLECI_TEST_PG_HOST:-127.0.0.2}; $TL cargo test --locked --no-fail-fast --manifest-path ../tools/sampleci-ctl/Cargo.toml --bin sampleci-ctl 2>&1 | $T\'" \\\n')
e2e=e2e.replace('  "T:ctlclippy|', leg_pg+'  "T:ctlclippy|',1)
assert 'T:ctlall' in e2e
ns=e2e
ns=re.sub(r'^A=[0-9a-f]{40}$','A=__NS__',ns,flags=re.M)
ns=ns.replace('q e2e14455G2-','q ns14456G-')
ns=re.sub(r'  "T:e2e\|.*?\n','  "T:up1|bash -o pipefail -c \'$TL cargo test --locked --no-fail-fast --manifest-path ../tools/sampleci-ctl/Cargo.toml --bins nas_upgrade_without_the_previous_release 2>&1 | $T\'" \\\n  "T:up2|bash -o pipefail -c \'$TL cargo test --locked --no-fail-fast --manifest-path ../tools/sampleci-ctl/Cargo.toml --bins allow_the_first_nas_update 2>&1 | $T\'" \\\n',ns,count=1)
ns=re.sub(r'  "T:libpq\|.*?\n','',ns,count=1)
ns=re.sub(r'  "T:ctlall\|.*?\n','',ns,count=1)
ns=re.sub(r'(  "T:con\|.*?Cargo.toml) 2>&1',r'\1 --lib nas_tests 2>&1',ns,count=1)
assert 'nas_tests' in ns and 'T:e2e' not in ns
b82=blocks(rr+'queue-reorderB-r82.sh')
assert len(b82)==17, len(b82)
out=[];cancel=['e2e14455G-54c9e300-b']
for b in b82:
    m=re.search(r'q ([A-Za-z0-9]+)-\$\{A:0:8\}-b',b); A=re.search(r'^A=([0-9a-f]{8})',b,flags=re.M).group(1)
    cancel.append(f'{m.group(1)}-{A}-b')
    out.append(b.replace(f'q {m.group(1)}-',f'q {m.group(1)}m-',1))
import subprocess
nsA=subprocess.check_output(['git','-C','/home/reviewer/src/sample_project6','rev-parse','refs/l6/pr84456']).decode().strip()
ns=ns.replace('__NS__',nsA)

b79=[b for b in blocks(rr+'queue-reorderB-r79.sh') if 'q upd14452G-' in b]
assert len(b79)==1
upd=re.sub(r'^A=[0-9a-f]{40}$','A=e73f7afef34657d9e6d1fa2abc62bdf416954d0a',b79[0],flags=re.M).replace('q upd14452G-','q upd14452G2-')
upd=upd.replace('  "T:con|','  "T:rb|bash -o pipefail -c \'$TL cargo test --no-fail-fast --manifest-path ../tools/sampleci-ctl/Cargo.toml --bin sampleci-ctl rollback::tests::deb_undo_holds_sampleci 2>&1 | $T\'" \\\n  "T:con|',1)
assert 'T:rb|' in upd
hdr='#!/bin/bash\n# L6 22 Nov 13:5xZ: L3 #84455 new head e9626766 (+libpq leg, whole sampleci-ctl suite) replaces 54c9e300; L4 #84456 HARD (d) ns14456G 40a16ec9; L2 #84452 upd14452G2 c9ec1ee2 (+rollback leg); then chat14442G2 and 16 waiters +m\n'
open(rr+'queue-reorderB-r83.sh','w').write(hdr+e2e+ns+upd+''.join(out))
open(rr+'r83-cancel.txt','w').write('\n'.join(cancel)+'\n')
print(len(cancel),'cancel;',nsA[:8])
