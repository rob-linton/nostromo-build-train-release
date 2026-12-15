#!/usr/bin/env python3
# mk-nx.py <label> <rawprefix> <bin:file:bar>... : one NXONLY nextest step line (l6nx form), one -E clause and one bar per file.
import sys
lab, raw = sys.argv[1], sys.argv[2]; items = [a.split(':') for a in sys.argv[3:]]
bins = sorted({b for b, _, _ in items})
tests = ' '.join(f'--test {b}' for b in bins)
expr = ' | '.join(f'(binary(={b}) & test(/^{f}::/))' for b, f, _ in items)
bars = ' '.join(f'{b}:{f}:{n}' for b, f, n in items)
print(f"T:{lab}|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$(mktemp -p $D {raw}-XXXXXX.out) || exit 2; ( ../scripts/nextest-lanes.sh --slots 3 --fresh test -- --locked --no-fail-fast -p sample_project-api --features test-license-injection {tests} -E '{expr}' ) > $R 2>&1; l6r=$?; echo RAW=$R; grep -aE '^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) \\[' $R | sed -E 's/\\[[^]]*\\]//' | sort -u; grep -aE '^ *PASS \\[' $R | grep -oE 'api_[a-z0-9_]+ [a-z0-9_]+::' | sort | uniq -c; for b in {bars}; do IFS=: read x m w <<< \"$b\"; n=$(grep -aE '^ *PASS \\[' $R | grep -c \"::$x $m::\"); echo \"NAMED-PASS $m binary=$x passed=$n bar=$w\"; [ \"$n\" -ge \"$w\" ] || {{ echo \"BAR-MISS $m want $w PASS got $n\"; l6r=1; }}; done; grep -aE '^ *Starting [0-9]+ tests? |^ *Summary \\[|^nextest-lanes: |^error' $R | tail -n 8; exit $l6r )")
