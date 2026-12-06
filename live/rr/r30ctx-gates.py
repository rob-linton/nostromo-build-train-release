# r30ctx-gates.py (run from the repo root at the head): every kernel row and every triggered row of scripts/local-gates.tsv
# whose glob hits `git diff af01d8cc HEAD`, each with its row argument, logs kept under ~/review_lane/raw/r30ctx/gates/<sha8>/.
import fnmatch, os, subprocess, sys
base = '6d9042a7899dca24e9198af023f7234cafcaa58d'
head = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
logs = os.path.expanduser(f'~/review_lane/raw/r30ctx/gates/{head[:8]}'); os.makedirs(logs, exist_ok=True)
files = subprocess.run(['git', 'diff', '--name-only', base, 'HEAD'], capture_output=True, text=True).stdout.split()
rows = []
for line in open('scripts/local-gates.tsv'):
    p = line.rstrip('\n').split('\t')
    if len(p) < 4 or p[0].startswith('#'):
        continue
    hit = p[1] == 'kernel' or (p[1] == 'triggered' and p[2].startswith('glob:') and
                               any(fnmatch.fnmatch(f, g) for f in files for g in p[2][5:].split(',')))
    if hit:
        rows.append((p[0], [] if p[3] == '-' else p[3].split()))
fails = 0
for cmd, args in rows:
    run = (['python3', cmd] if cmd.endswith('.py') else ['bash', cmd]) + args
    name = os.path.basename(cmd)
    with open(f'{logs}/{name}.log', 'w') as fh:
        try:
            rc = subprocess.run(run, stdout=fh, stderr=subprocess.STDOUT, timeout=1500).returncode
        except subprocess.TimeoutExpired:
            rc = 124
    last = [l for l in open(f'{logs}/{name}.log', errors='replace').read().splitlines() if l.strip()]
    print(f'STEP {" ".join([cmd] + args)} rc={rc} :: {(last[-1] if last else "")[:160]}')
    fails += rc != 0
print(f'VERDICT gates head={head[:12]} rows={len(rows)} fails={fails} logs={logs}')
sys.exit(1 if fails else 0)
