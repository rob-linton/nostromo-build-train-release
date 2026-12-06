#!/usr/bin/env python3
"""armcover-list.py <PR> <head40>: the gate keys a per-PR combined cover row must run (XO 2 Dec 23:4xZ).
Derived from THIS head's own arm result (bound exactly as the signer binds it: autosign-l9.find_arm), never a fixed list:
every row whose rc is NOT-RUN (train2-skipped, rc 97) or that is cargo_blocked with a nonzero rc (CB). The signer accepts
each of those only beside a green gate row T:<label> at the head (arm_notrun_covered). check-full-surface-classification is
left out: it has its own FSC rows. Prints the keys space-separated on stdout. Exit 0 = list printed (may be empty);
2 = no bound arm result at this head; 4 = a key holds '+' (the gate-row token separator): fail closed.
A key with arguments is printed as a gate-row token, 'scripts/x.sh+--arg'. A gate whose tail shows test-lane's 'no free lane'
error never ran and is covered too (L2/L9 3 Dec)."""
import importlib.util, sys
SIGNER = '/var/tmp/lane-nine/autosign-l9.py'
OWN_ROWS = {'scripts/check-full-surface-classification.sh'}

def cover_keys(rows):
    out = []
    for r in rows:
        rc = r.get('rc')
        if rc in (0, 'N/A'): continue
        if rc == 'NOT-RUN' or r.get('cargo_blocked') or '[test-lane] ERROR: no free lane' in r.get('tail', ''):   # 3 Dec: no lane = never ran
            if r['key'] not in OWN_ROWS and r['key'] not in out: out.append(r['key'])
    return out

def token(key):
    """queue-X-gaterow token: 'scripts/x.sh --a --b' -> 'scripts/x.sh+--a+--b' (gaterow runs x.sh with those args, label x)."""
    return '+'.join(key.split())

def main(argv):
    if len(argv) != 3 or len(argv[2]) != 40:
        print('usage: armcover-list.py <PR> <head40>', file=sys.stderr); return 2
    p, h = argv[1].lstrip('#'), argv[2]
    spec = importlib.util.spec_from_file_location('autosign', SIGNER); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    why = []; arm = m.find_arm(p, h[:8], why)
    rows = m.load_arm(arm) if arm and arm != 'BOUND-FAIL' else None
    if not rows:
        print(f'ARMCOVER-NO-ARM #{p} {h[:8]}: {arm or "no arm"} {"; ".join(why)}', file=sys.stderr); return 2
    keys = cover_keys(rows)
    bad = [k for k in keys if '+' in k]
    if bad:
        print(f'ARMCOVER-ARGS #{p}: a key holds "+", which the gate-row token form cannot carry: {bad}', file=sys.stderr); return 4
    keys = [token(k) for k in keys]
    print(f'ARMCOVER #{p} {h[:8]} arm={arm} n={len(keys)}', file=sys.stderr)
    print(' '.join(keys)); return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv))
