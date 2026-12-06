#!/bin/bash
# test-signer-headref.sh (L9 3 Dec, XO MINOR after CHANGES #377): fetch_head()'s same-repo head-branch fallback.
# GREEN: pull/N/head ok -> 0; pull missing + same-repo + branch sha == headRefOid -> 0.
# RED arms (must stay nonzero = refuse): branch sha != headRefOid; cross-repo; isCrossRepository unknown; bad branch name;
# branch fetch fails; rev-parse fails.
set -u; S=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cp "$S" $T/signer.py
python3 - "$T" <<'PY'
import sys, importlib.util
T = sys.argv[1]; sp = importlib.util.spec_from_file_location('signer', T + '/signer.py'); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
m.time.sleep = lambda s: None
H = 'a' * 40; OTHER = 'b' * 40
def mk(pull_rc, branch_rc=0, rev_rc=0, rev_out=H):
    calls = []
    def sh(cmd, inp=None, t=200):
        calls.append(cmd)
        if 'rev-parse' in cmd: return rev_rc, rev_out + '\n'
        if any(str(c).startswith('+pull/') for c in cmd): return pull_rc, ''
        if any(str(c).startswith('+refs/heads/PR/') for c in cmd): return branch_rc, ''
        return 99, ''
    return sh, calls
base = dict(baseRefName='integration/ExampleOrg-agents', headRefName='PR/x-branch', isCrossRepository=False)
cases = [
 ('GREEN pull ref present', dict(pull_rc=0), base, True),
 ('GREEN pull missing, same-repo, sha match', dict(pull_rc=128), base, True),
 ('RED branch sha != headRefOid', dict(pull_rc=128, rev_out=OTHER), base, False),
 ('RED cross-repo', dict(pull_rc=128), dict(base, isCrossRepository=True), False),
 ('RED isCrossRepository unknown', dict(pull_rc=128), {k: v for k, v in base.items() if k != 'isCrossRepository'}, False),
 ('RED bad branch name', dict(pull_rc=128), dict(base, headRefName='-x;rm'), False),
 ('RED branch fetch fails', dict(pull_rc=128, branch_rc=128), base, False),
 ('RED rev-parse fails', dict(pull_rc=128, rev_rc=1), base, False),
]
bad = 0
for name, kw, meta, want_ok in cases:
    m.sh, calls = mk(**kw); rc = m.fetch_head(15460, meta, H); ok = (rc == 0) == want_ok
    if not ok: bad += 1
    print(('PASS ' if ok else 'FAIL ') + f'{name}: rc={rc} calls={len(calls)}')
print('TEST-SIGNER-HEADREF ' + ('PASS' if bad == 0 else f'FAIL ({bad})')); sys.exit(1 if bad else 0)
PY
