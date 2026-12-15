import sys, subprocess, re, collections
H, args, out = sys.argv[1], sys.argv[2], sys.argv[3]
R='/home/reviewer/src/sample_project6'
def cnt(path):
    r=subprocess.run(['python3','/tmp/lane_six/count-tests.py',H,path],capture_output=True,text=True,cwd=R)
    if r.returncode!=0: return None
    return int(r.stdout.strip().split('\n')[-1])
groups=collections.OrderedDict()
for l in open(args):
    l=l.strip()
    if not l: continue
    pre,_,filt=l.partition(' -- ')
    groups.setdefault(pre.strip(),[]).extend(filt.split())
T=("( set -o pipefail; o=$(mktemp); @TL@ cargo test --locked --no-fail-fast {pre} -- {filt}--test-threads=1 > $o 2>&1; r=$?; "
 "grep -E '^ *Running |^test .* FAILED$|^test result:|^error' $o | head -n 60; grep -aE -A8 'panicked at' $o | head -n 80; "
 "grep -aE -A3 '^error(\\[E[0-9]+\\])?:' $o | head -n 40; n=$(grep -E '^test result:' $o | grep -oE '[0-9]+ passed' | awk '{{s+=$1}} END {{print s+0}}'); "
 "f=$(grep -E '^test result:' $o | grep -oE '[0-9]+ failed' | awk '{{s+=$1}} END {{print s+0}}'); [ $((n+f)) -gt 0 ] || {{ echo '-- RAW TAIL (zero tests)'; tail -n 40 $o; }}; "
 "rm -f $o; [ \"$n\" -ge {bar} ] || {{ echo \"BAR-MISS {name} want {bar} passed got $n (failed $f)\"; r=1; }}; exit $r )")
lines=[]; miss=[]
for pre,fl in groups.items():
    m=re.search(r'-p (\S+).*?--test (\S+)',pre); crate,tb=m.group(1),m.group(2)
    bar=0
    if fl:
        for f in fl:
            c=cnt(f'backend/crates/{crate}/tests/{f.rstrip(":")}.rs')
            if c is None: miss.append(f); c=1
            bar+=c
    else:
        c=cnt(f'backend/crates/{crate}/tests/{tb}.rs'); 
        if c is None: miss.append(tb); c=1
        bar=c
    name=f'{tb}-{crate.split("-")[-1]}'.replace('_','')
    lines.append(f'T:{name}|'+T.format(pre=pre,filt=''.join(x+' ' for x in fl),bar=bar,name=name))
    print(name,len(fl),bar,file=sys.stderr)
open(out,'w').write('\n'.join(lines)+'\n')
print('MISS',miss,file=sys.stderr)
