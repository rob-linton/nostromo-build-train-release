#!/usr/bin/env python3
"""A193 replay (read-only): for each ready head the signer judged in the window, the first launched test row's steps as
--planned, then featgate-rows.py --from-head; and for the heads the signer refused FEATURE-GATE-MISSING, the live --missing pick.
Writes replay/out.tsv: pr h8 fg_refused predicted_labels reactive_labels first_row."""
import glob, json, os, re, shlex, subprocess, sys, time, datetime as D
HERE = os.path.dirname(os.path.abspath(__file__)); RR = '/var/tmp/example-lane/rr'; G = '/home/reviewer/src/sample_project6'
NEW = os.path.join(HERE, 'replay', 'rr', 'featgate-rows.py'); LIVE = os.path.join(RR, 'featgate-rows.py')
hours = float(sys.argv[1]) if len(sys.argv) > 1 else 24
since = (D.datetime.now(D.UTC) - D.timedelta(hours=hours)).strftime('%Y-%m-%dT%H:%M')
t = open('/var/tmp/lane-nine/autosign-timer.log', errors='replace').read()
heads, fgm = {}, {}
for r in re.split(r'\n(?=== \d{4}-\d\d-\d\dT[\d:]+Z round )', t):
    m = re.match(r'== (\S+) round \d+ ready:', r)
    if not m or m[1] < since: continue
    for x in re.finditer(r'^#(\d+) ([0-9a-f]{8}) base=(\S+) ', r, re.M): heads.setdefault((x[1], x[2]), (x[3], m[1]))
    for x in re.finditer(r'FEATURE-GATE-MISSING (\d+) ([0-9a-f]{40}) (\S+?)\[([^\]]*)\] (\S+)', r):
        fgm.setdefault((x[1], x[2][:8]), {})[(x[3], x[5])] = dict(crate=x[3], pkg=x[3], features=[f for f in x[4].split(',') if f], tests=x[5])
recs = []
for f in glob.glob(RR + '/launch/*.json'):
    try: d = json.load(open(f))
    except (OSError, ValueError): continue
    a = d.get('args') or []
    if isinstance(a, str):
        try: a = shlex.split(a)
        except ValueError: continue
    if isinstance(a, list) and len(a) >= 3 and isinstance(d.get('sha'), str): recs.append((d.get('t') or 0, d['sha'], d.get('tag'), a))
recs.sort(key=lambda x: x[0])
def unesc(s): return re.sub(r'\\(.)', r'\1', s)
out = open(os.path.join(HERE, 'replay', 'out.tsv'), 'w')
for (pr, h8), (base, first_seen) in sorted(heads.items()):
    rc = subprocess.run(['git', '-C', G, 'rev-parse', '--verify', '-q', h8 + '^{commit}'], capture_output=True, text=True)
    if rc.returncode: out.write(f'{pr}\t{h8}\t-\tNOOBJ\t-\t-\n'); continue
    H = rc.stdout.strip()
    first = next((r for r in recs if r[1] == H and any(str(x).startswith('T:') for x in r[3])), None)
    planned = [str(x).split('|', 1)[1] for x in (first[3] if first else []) if str(x).startswith('T:') and '|' in str(x)]
    cd = subprocess.run(['git', '-C', G, 'show', '-s', '--format=%cI', H], capture_output=True, text=True).stdout.strip()
    b = subprocess.run(['git', '-C', G, 'rev-list', '-1', f'--before={cd}', f'origin/{base}'], capture_output=True, text=True).stdout.strip() or f'origin/{base}'
    pf = os.path.join(HERE, 'replay', f'planned-{pr}-{h8}.txt'); open(pf, 'w').write('\n'.join(planned) + '\n')
    o = subprocess.run(['nice', 'python3', '-I', NEW, pr, H, '--from-head', b, '--planned', pf, '--tsv', RR + '/gated-rows.tsv'],
                       capture_output=True, text=True, timeout=300, cwd='/tmp').stdout
    pred = ','.join(l[9:] for l in o.splitlines() if l.startswith('FG-LABEL ')) or ('NONE' if 'FG-NONE' in o or not o.strip() else 'NOROW:' + o.strip()[:80].replace('\t', ' '))
    react = '-'
    if (pr, h8) in fgm:
        mf = os.path.join(HERE, 'replay', f'missing-{pr}-{h8}.json'); json.dump({pr: dict(head=H, missing=list(fgm[(pr, h8)].values()))}, open(mf, 'w'))
        o2 = subprocess.run(['nice', 'python3', '-I', LIVE, pr, H, '--missing', mf], capture_output=True, text=True, timeout=300, cwd='/tmp').stdout
        react = ','.join(l[9:] for l in o2.splitlines() if l.startswith('FG-LABEL ')) or o2.strip()[:80].replace('\t', ' ')
    out.write(f"{pr}\t{h8}\t{'FG' if (pr, h8) in fgm else '-'}\t{pred}\t{react}\t{first[2] if first else 'NOROW-LAUNCHED'}\n"); out.flush()
