#!/usr/bin/env python3
# mk-nx.py <tag8-label> <feat|-> <bin:stem:bar>... : prints one nextest NAMED-PASS step (s-l6na form)
import sys
lab, feat, specs = sys.argv[1], sys.argv[2], sys.argv[3:]
bins = []; ex = []; bars = []
for s in specs:
    b, m, w = s.split(":")
    if b not in bins: bins.append(b)
    ex.append(f"(binary(={b}) & test(/^{m}::/))")
    bars.append(s)
fe = f" --features {feat}" if feat != "-" else ""
name = "T:sample_project-api-named" + (f"[{feat}]" if feat != "-" else "")
tests = " ".join(f"--test {b}" for b in bins)
line = (f"{name}|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$(mktemp -p $D {lab}-XXXXXX.out) || exit 2; "
 f"( ../scripts/nextest-lanes.sh --slots 3 --fresh test -- --locked -p sample_project-api{fe} {tests} -E '{' | '.join(ex)}' --no-fail-fast ) > $R 2>&1; l6r=$?; echo RAW=$R; "
 "grep -aE '^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) \\[' $R | sed -E 's/\\[[^]]*\\]//' | sort -u; grep -aE -A12 'panicked at' $R | cut -c1-300 | head -n 60; "
 f"for b in {' '.join(bars)}; do IFS=: read x m w <<< \"$b\"; n=$(grep -aE '^ *PASS \\[' $R | grep -c \"::$x $m::\"); echo \"NAMED-PASS $m binary=$x passed=$n bar=$w\"; [ \"$n\" -ge \"$w\" ] || {{ echo \"BAR-MISS $m want $w PASS got $n\"; l6r=1; }}; done; "
 "grep -aE '^ *Starting [0-9]+ tests? |^ *Summary \\[|^nextest-lanes: |^error' $R | tail -n 8; (exit $l6r) )")
print(line)
