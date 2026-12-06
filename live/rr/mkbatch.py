#!/usr/bin/env python3
# mkbatch.py <slot b|c> <out.sh> <spec.json>: build queue blocks from TRAIN2-TESTS lines (+extras), clippy per crate.
import json,sys,re,subprocess,shlex
slot,out,spec=sys.argv[1],sys.argv[2],json.load(open(sys.argv[3]))
helper={'b':'slotb-q.sh','c':'slotc-q.sh'}[slot]
pre=f'''(
set -u; cd /var/tmp/example-lane/rr
T='grep -E -A2 "Running|^test |test result|panicked|assertion|^error|could not compile|left:|right:|test-lane|^ *--> " | grep -v "^--$" | tail -n 1200'
E='grep -E ": (error|warning)(\\\\[|:)|^error|^warning: unused|^ *--> " | tail -n 200'
( . ./{helper}; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 1000/')"; L6_NEED=30; L6_CAP=200
'''
def body(pr):
    return subprocess.check_output(['gh','pr','view',str(pr),'--json','body','-q','.body'],cwd='/home/reviewer/src/sample_project6',text=True)
blocks=[]
for s in spec:
    tests=s.get('tests')
    if tests is None:
        m=re.search(r'^TRAIN2-TESTS:\s*(\[.*\])\s*$',body(s['pr']),re.M); tests=json.loads(m.group(1))
    legs=[]; crates=[]
    for i,t in enumerate(tests+s.get('extra',[])):
        pg='export PGHOSTADDR=\\${SAMPLECI_TEST_PG_HOST:-127.0.0.2}; ' if 'sampleci-ctl' in t or 'sampleci-console' in t else ''
        legs.append(f"T:t{i+1}|bash -o pipefail -c '{pg}$TL cargo test --no-fail-fast {t} 2>&1 | $T'")
        # one clippy per workspace: a --manifest-path test's -p crates go with that manifest (22 Nov: a
        # combined `-p sampleci-appliance-enroll --manifest-path ../tools/sampleci-console/...` clippy could not find the crate)
        mp=re.search(r'--manifest-path [^ ]+',t); key=mp.group(0) if mp else ''
        g=next((x for x in crates if x[0]==key),None)
        if g is None: g=(key,[]); crates.append(g)
        for c in re.findall(r'-p [\w-]+',t):
            if c not in g[1]: g[1].append(c)
    for k,sh in enumerate(s.get('sh',[])):
        legs.append(f"T:sh{k+1}|bash -o pipefail -c 'bash ../{sh} 2>&1 | tail -n 80'")
    for c in s.get('check',[]):
        legs.insert(0,f"T:check|bash -o pipefail -c 'cargo check --message-format short {c} --all-targets 2>&1 | $E; exit \\${{PIPESTATUS[0]}}'")
    if crates and not s.get('noclippy'):
        for j,(key,ps) in enumerate(crates):
            legs.append(f"T:clippy{'' if j==0 else j+1}|bash -o pipefail -c 'cargo clippy --message-format short {(key+' ') if key else ''}{' '.join(ps)} --all-targets -- -D warnings 2>&1 | $E; exit \\${{PIPESTATUS[0]}}'")
    q=' \\\n'.join('  "'+l+'"' for l in legs)
    blocks.append(pre+f"A={s['sha']}\nq {s['tag']}-${{A:0:8}}-{slot} $A \\\n{q}\n) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'\n)\n")
open(out,'w').write('#!/bin/bash\n# '+spec[0].get('note','L6 batch')+'\n'+''.join(blocks))
print(len(blocks))
