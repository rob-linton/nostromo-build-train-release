#!/usr/bin/env python3
# mkbatch.py <out.sh> <spec.json>: builds ONE launcher from per-PR specs (L6 7 Dec). Changed parts only:
#  - clippy: one plain `cargo clippy -p <crate> --all-targets -- -D warnings` step per crate in spec "clippy"; plus the feature form for
#    crates in FEAT (their gated test files need those features).
#  - tests: for each crate in spec "test": the crate's CHANGED test files (tests/<name>.rs at top level, from git diff merge-base(origin/<base>, head)..head)
#    with --test <name>, features from FEAT or from a cfg(feature = "...") line in the file; plus --lib when a src/ file changed.
#  - chat: chat() (queue-X-chatfull) when "chat"; sampleci_core: flutter test in packages/sampleci_core (plain pub get, no lockfile).
#  - gated: gated <pr> <head> <mergebase> '' <pr>g (every gated label in scope) when "gated".
#  - extra: literal launcher lines; arm: l6-arm-<pr><sfx> when "arm".
import json, os, re, subprocess, sys
O, S = sys.argv[1], sys.argv[2]
if os.path.exists(O): sys.exit('EXISTS ' + O)
C = '/home/reviewer/src/sample_project6'; D = '/tmp/lane_six'
FEAT = {'sampleci-agent': 'pg,runner', 'sampleci-inference': 'inference-engine,test-license-injection', 'sampleci-mcp': 'mcp-server'}
git = lambda *a: subprocess.run(['git', '-C', C, *a], capture_output=True, text=True, check=True).stdout
spec = json.load(open(S))
hdr = open(f'{D}/postcut-rows-541.sh').read().splitlines()[:27]
chatdef = open(f'{D}/postcut-rows-675.sh').read().splitlines()[27]
FLP = [l for l in open(f'{D}/postcut-rows-660.sh').read().splitlines() if l.startswith('FLP=')][0]
L = hdr + [chatdef, FLP, '# ' + spec['comment']]
def tl(name, cmd): return f'  "T:{name}|($(tl "@TL@ {cmd}"))"'
def row(p, h, tag, t, steps):
    return [f"rowsr {p} {h} {tag} {t} \\"] + [s + (' \\' if i < len(steps) - 1 else '') for i, s in enumerate(steps)] if steps else []
for it in spec['prs']:
    p, h, bb = str(it['pr']), it['head'], it['base']; pre = it.get('pfx', 'l5')
    mb = git('merge-base', f'origin/{bb}', h).strip()
    files = [f for f in git('diff', '--name-only', mb, h).splitlines() if f]
    L.append(f"# #{p} {h[:8]} base {bb} mb {mb[:8]} ({len(files)} files)")
    cl = []
    for c in it.get('clippy', []):
        cl.append(f"  'T:clippy-{c}|cargo clippy --locked -p {c} --all-targets -- -D warnings'")
        if c in FEAT: cl.append(f"  'T:clippy-{c}-feat|cargo clippy --locked -p {c} --features {FEAT[c]} --all-targets -- -D warnings'")
    L += row(p, h, f'{pre}cl{p}b', 0, cl)
    ts = []
    for c in it.get('test', []):
        base = f'backend/crates/{c}/'
        tfs = sorted({re.sub(r'\.rs$', '', f[len(base) + 6:]) for f in files if re.fullmatch(re.escape(base) + r'tests/[^/]+\.rs', f)})
        srcch = any(f.startswith(base + 'src/') for f in files)
        for t in tfs:
            try: body = git('show', f'{h}:{base}tests/{t}.rs')
            except subprocess.CalledProcessError: continue   # deleted in this change
            fs = FEAT.get(c, '')
            if not fs:
                m = sorted(set(re.findall(r'cfg\(\s*feature\s*=\s*"([a-z0-9_-]+)"\s*\)', body)))
                fs = ','.join(m)
            ff = f' --features {fs}' if fs else ''
            ts.append(tl(f'{c}-{t}'[:60], f'cargo test --locked -p {c}{ff} --test {t} --no-fail-fast -- --test-threads=1'))
        if srcch or (not tfs and it.get('libfallback', True)):
            ff = f' --features {FEAT[c]}' if c in FEAT else ''
            ts.append(tl(f'{c}-lib', f'cargo test --locked -p {c}{ff} --lib --no-fail-fast'))
    L += row(p, h, f'{pre}t{p}b', 1, ts)
    if it.get('chat'): L.append(f"chat {p} {h} {pre}ch{p}b")
    if it.get('sampleci_core'):
        L += row(p, h, f'{pre}hc{p}b', 0, ['  "T:sampleci-core-tests|( set -o pipefail; export PATH=$HOME/flutter/bin:$PATH; cd ../packages/sampleci_core && flutter pub get > /dev/null && flutter test --reporter expanded 2>&1 | tail -n 60 )"'])
    if it.get('gated'): L.append(f"gated {p} {h} {mb} '' {p}g")
    L += [x.replace('@H@', h) for x in it.get('extra', [])]
    if it.get('arm'):
        sfx = it.get('armsfx', 'g')
        L.append(f'okhead {p} {h} arm && {{ systemd-run --user --unit l6-arm-{p}{sfx} -p RuntimeMaxSec=infinity /usr/bin/bash -c '
                 f'"bash /tmp/lane_six/arm-first-seq-noc.sh {p}:{h} > /tmp/lane_six/arm-{p}{sfx}.out 2>&1" 2>&1 | tail -n 1; echo "ARM-PLACED #{p} $(date -u +%TZ)"; }}')
L.append(f'echo "{os.path.basename(O)}-END $(date -u +%TZ)"')
open(O, 'w').write('\n'.join(L) + '\n'); print('WROTE', O, len(L))
