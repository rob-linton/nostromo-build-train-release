import sys
# spec lines: name|cargo args before --|filters after -- (may be empty)|bar
T=("( set -o pipefail; o=$(mktemp); @TL@ cargo test --locked --no-fail-fast {pre} -- {filt}--test-threads=1 > $o 2>&1; r=$?; "
 "grep -E '^ *Running |^test .* FAILED$|^test result:|^error' $o | head -n 60; grep -aE -A8 'panicked at' $o | head -n 80; "
 "grep -aE -A3 '^error(\\[E[0-9]+\\])?:' $o | head -n 40; n=$(grep -E '^test result:' $o | grep -oE '[0-9]+ passed' | awk '{{s+=$1}} END {{print s+0}}'); "
 "f=$(grep -E '^test result:' $o | grep -oE '[0-9]+ failed' | awk '{{s+=$1}} END {{print s+0}}'); [ $((n+f)) -gt 0 ] || {{ echo '-- RAW TAIL (zero tests)'; tail -n 40 $o; }}; "
 "rm -f $o; [ \"$n\" -ge {bar} ] || {{ echo \"BAR-MISS {name} want {bar} passed got $n (failed $f)\"; r=1; }}; exit $r )")
for l in sys.stdin:
    l=l.rstrip('\n')
    if not l: continue
    if l.startswith('T:'): print(l); continue
    name,pre,filt,bar=l.split('|')
    print(f'T:{name}|'+T.format(pre=pre,filt=(filt+' ' if filt else ''),bar=bar,name=name))
