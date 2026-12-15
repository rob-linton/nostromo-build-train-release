#!/usr/bin/env bash
# mk-intpkg.sh <sha40> <INT|MAIN> <note>: one sampleci .deb package step (l6pkm-30c6 shape, step 1 only) at the sha; prints the step line.
# RULE (L6 16 Dec, observer 03:47 AEDT, after l6pkm+l6pkn built the same sampleci .deb at 90d64a85): ONE sampleci build per sha. Before placing
# any package row, ls $HOME/review_lanepkg/out/*<sha8>*/sampleci/*.deb on worker_b and grep CHANGES for a pk row at that sha; a later set
# (core/nas, D46, walks) reuses that .deb (core+nas-only step, l6pkc form) instead of building sampleci again.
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
