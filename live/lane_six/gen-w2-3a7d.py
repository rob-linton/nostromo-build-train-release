#!/usr/bin/env python3
# gen-w2-3a7d.py (L6 15 Dec): W2 ONE launcher step files for #86761 at 857435eb (XO GO via L4; ROWS-857435eb.md).
# Writes /tmp/lane_six/s-w2<x>16761-3a7d.txt from the #86447 c409 templates (sha swapped) + new NX/chat/frontend/C/meta/buildcheck steps.
import re, sys
H = '5d6d31a6eb022e596a270628722fb4f23f41f707'; h8 = H[:8]
OLD = '1bebfd073d6fe7c1a047f29138fe69aceaff01a4'; o8 = OLD[:8]
X = '/tmp/lane_six/'
def rd(t): return [l for l in open(X + f's-{t}16447-c409.txt').read().split('\n') if l.startswith('T:')]
def sw(l): return l.replace(OLD, H).replace(o8 + '-', h8 + '-')
out = {}

# 1 NX over the 116 NXONLY files, grouped per fold binary
m = {}
for l in open(X + 'w2-nx-map.txt'):
    p = l.split()
    if len(p) == 3 and p[0] == 'FOLD-MAP': m.setdefault(p[2], []).append(p[1])
assert sum(len(v) for v in m.values()) == 116, sum(len(v) for v in m.values())
tpl = rd('l6nxo')[0]
a = tpl.index(' --test '); b = tpl.index("' ) > $R")
sel = ''.join(f' --test {k}' for k in sorted(m)) + " -E '" + ' | '.join(
    f"(binary(={k}) & test(/^({'|'.join(sorted(v))})::/))" for k, v in sorted(m.items())) + "'"
nx = tpl[:a] + sel + tpl[b + 1:]
nx = nx.replace(o8 + '-api-nxonly', h8 + '-api-nxonly')
assert 'test-license-injection' in nx and 'datalake-engine' in nx and 'iceberg' in nx
out['w2nx'] = [nx]

# 2 G: sampleci-agent[runner], sampleci-mcp[mcp-server], sampleci-inference[...], sampleci-agent[pg] (rowsr, as l6ca)
out['w2ca'] = [sw(l) for l in rd('l6ca')]
# 4 units from templates
out['w2cn'] = [sw(l) for l in rd('l6cn')]                     # sampleci-connect lib + [service], sample_project-auth lib
out['w2ub'] = [sw(l) for l in rd('l6ub')]                     # sample_storage-api, sample_project-iceberg (--skip tck_)
out['w2up'] = [sw(l) for l in rd('l6up')]                     # migrations: up2 SMO from r41/cut42/main cuts + db lib/upgrade-order
uc = [sw(l) for l in rd('l6uc') if not l.startswith('T:sampleci-ctl|')]
uc.append('T:sampleci-ctl-lib|cargo test --locked --no-fail-fast --manifest-path ../tools/sampleci-ctl/Cargo.toml -p sampleci-ctl --lib --bins -- --test-threads=1')
out['w2uc'] = uc
out['w2ua'] = [f'T:{c}|cargo test --locked --no-fail-fast -p {c} -- --test-threads=1'
               for c in ('sample_project-audit', 'sample_project-policy', 'sample_project-vector', 'sample_project-inference')]
# chat full suite + frontend full suite, default reporter, raw kept
ch = open(X + 's-l6cf16720-4dce.txt').read().rstrip('\n')
i = ch.index('flutter test '); j = ch.index(' > $R 2>&1')
chat = ch[:i] + 'flutter test' + ch[j:]
chat = chat.replace('384f6022-chat-named-tests-full', h8 + '-chat-full-suite').replace('T:chat-named-tests|', 'T:chat-full-suite|', 1)
assert 'cd ../chat/ && flutter pub get --enforce-lockfile' in chat
out['w2ch'] = [chat]
fe = chat.replace('T:chat-full-suite|', 'T:frontend-full-suite|', 1).replace(h8 + '-chat-full-suite', h8 + '-frontend-full-suite') \
         .replace('cd ../chat/ && flutter pub get --enforce-lockfile', 'cd ../frontend/ && flutter pub get')
out['w2fe'] = [fe]
# 6 C + 8 metadata
FA = ('T:flutter-analyze|(set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null '
      '| grep 3.44.2 > /dev/null || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../frontend/ && flutter pub get > /dev/null || exit 9; flutter analyze --no-pub)')
AN = ("T:analyze|bash -o pipefail -c 'export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 "
      "| grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null && flutter analyze --no-pub 2>&1 | tail -n 60'")
MD = lambda lab, p: (f'T:{lab}|( cd .. && cargo metadata --locked --format-version 1 --manifest-path {p} > /dev/null && echo "CARGO-METADATA-LOCKED OK {p}" )')
out['w2cc'] = ['T:rustfmt|cargo fmt --all -- --check', FA, AN,
               MD('cargo-metadata-locked-bluefield-lab-bench', 'tools/bluefield-lab-bench/Cargo.toml'),
               MD('cargo-metadata-locked-fuzz', 'backend/fuzz/Cargo.toml')]
# R-CODEQL: the pinned buildcheck bundle install + codeql rust + js against its baseline
cs = {l.split('|', 1)[0]: l for l in open('/var/tmp/example-lane/rr/lintcut/buildcheck-steps.txt').read().split('\n') if l.startswith('T:')}
out['w2cq'] = [cs['T:buildcheck-tools'], cs['T:buildcheck-codeql'], cs['T:buildcheck-codeqljs']]
assert all('7180f3e953e208cf' in s for s in out['w2cq'])

for k, v in out.items():
    for s in v:
        assert OLD not in s and o8 not in s, (k, s[:80])
    open(X + f's-{k}16761-3a7d.txt', 'w').write('\n'.join(v) + '\n')
    print(k, len(v), ' '.join(s.split('|', 1)[0] for s in v))
print('NX binaries', len(m), 'stems', sum(len(v) for v in m.values()), 'len', len(nx))
