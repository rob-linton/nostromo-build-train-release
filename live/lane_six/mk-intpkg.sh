#!/usr/bin/env bash
# mk-intpkg.sh <sha40> <INT|MAIN> <note>: one sampleci .deb package step (l6pkm-30c6 shape, step 1 only) at the sha; prints the step line.
set -eu
python3 - "$1" "$2" "$3" <<'PY'
import sys, re, base64
S, K, N = sys.argv[1:4]; s8 = S[:8]; k = K.lower()
line = open('/tmp/lane_six/s-l6pkm-30c6.txt').read().splitlines()[0]
m = re.search(r'echo ([A-Za-z0-9+/=]{100,})', line)
src = base64.b64decode(m.group(1)).decode()
src = src.replace('MAIN-212d8efe', f'{K}-{s8}')
old = "MAIN PACKAGE SET sampleci .deb at main %s (W3 merged) for L8, L2, L1 (XO order 15 Dec)"
assert old in src
src = src.replace(old, f"{K} PACKAGE sampleci .deb at %s {N}")
b = base64.b64encode(src.encode()).decode()
line = line.replace(m.group(1), b).replace('T:pkg-main-sampleci-212d8efe-u2404', f'T:pkg-{k}-sampleci-{s8}-u2404').replace('pkm-sampleci-f8582768', f'pk-{k}-{s8}')
print(line)
PY
