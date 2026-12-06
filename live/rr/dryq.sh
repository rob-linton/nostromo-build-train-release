#!/bin/bash
# dryq.sh <queue-script>: dry-expand a slot queue script safely. Replaces EVERY `eval "$(declare -f q | sed '...')"`
# variant with a printer, refuses (exit 3) unless overrides == q-call count and no eval is left, then runs the copy.
# Made 22 Nov 02:10Z after the third unguarded dry run launched real jobs (memory: dry-run-override-must-match).
set -euo pipefail
src=$1; shift; dry=$(mktemp /tmp/l6-dryq.XXXXXX.sh)
python3 - "$src" "$dry" <<'EOF'
import re, sys
s = open(sys.argv[1]).read()
pat = re.compile(r'''eval "\$\(declare -f q \| sed '[^']*'\)"''')
n = len(pat.findall(s))
d = pat.sub('q(){ echo "DETACHED-LAUNCH DRYQ $1 $2 n=$(($#-2))"; }', s)
qn = len(re.findall(r'(?m)^q ', s))
left = d.count('eval ')
print(f"OVERRIDES={n} Q={qn} EVALS-LEFT={left}")
if n != qn or left != 0:
    print("REFUSE: unmatched eval, the dry copy would launch real jobs"); sys.exit(3)
open(sys.argv[2], 'w').write(d)
EOF
[ "$(grep -c 'eval ' "$dry")" = 0 ] || { echo "REFUSE: eval left in $dry"; exit 3; }
bash "$dry" "$@" 2>&1
rm -f "$dry"
