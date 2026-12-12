#!/usr/bin/env python3
"""newest.py <head40|head8> [--json]  (L9 12 Dec, for L6's l6one folds; READ-ONLY).
Prints the live signer's newest[] table at one head: "<label> <rc> <log>" per T: step label, newest by row mtime,
built by the signer's OWN collect() + rows_verdict() (the code that grades). No rename-credit carry, no skip cache,
no writes. rc 0 = the label is green at this head (a fold may drop it); anything else must re-run.
A RUNNING row's steps are not results yet: they are listed as "<label> RUNNING <log>" when no finished result exists."""
import sys, json, importlib.util as u
SIGNER = '/var/tmp/lane-nine/autosign-l9.py'
def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if len(a) != 1 or len(a[0]) < 8: print(__doc__); return 2
    h8 = a[0][:8].lower()
    sp = u.spec_from_file_location('signer', SIGNER); S = u.module_from_spec(sp); sp.loader.exec_module(S)
    logs_all = S.collect([h8])
    if S.COLLECT_FAIL: print('COLLECT-FAIL ' + ' '.join(S.COLLECT_FAIL), file=sys.stderr)
    logs = {f: v for f, v in logs_all.items() if f'-{h8}-' in f}
    running = sorted(f for f, v in logs.items() if v.get('end') == 'RUNNING')
    if not logs:
        if '--json' in sys.argv: print(json.dumps(dict(head8=h8, running=[], newest=[])))
        else: print('# no rows at this head')
        return 0
    _, newest = S.rows_verdict(logs)
    if not isinstance(newest, dict): newest = {}
    rows = [(lab, rc, f) for lab, (rc, f, _) in sorted(newest.items())]
    seen = {lab for lab, _, _ in rows}
    for f in running:
        for lab, _ in logs[f].get('steps', []):
            if lab not in seen: rows.append((lab, 'RUNNING', f)); seen.add(lab)
    if '--json' in sys.argv: print(json.dumps(dict(head8=h8, running=running, newest=[dict(label=l, rc=r, log=f) for l, r, f in rows]))); return 0
    for lab, rc, f in rows: print(f'{lab} {rc} {f}')
    if running: print('# running at this head: ' + ' '.join(running))
    return 0
if __name__ == '__main__': sys.exit(main())
