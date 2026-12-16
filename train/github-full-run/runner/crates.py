# crates.py <repo> a|b: the "-p" selection and the feature list for half of the workspace, without the three crates the tests workflow runs
import json, subprocess, sys
repo, half = sys.argv[1], sys.argv[2]
OUT = {'sample_project-api', 'sample_storage-api', 'sample_project-iceberg'}
m = json.loads(subprocess.run(['cargo', 'metadata', '--no-deps', '--locked', '--format-version', '1', '--manifest-path', repo + '/backend/Cargo.toml'], capture_output=True, text=True, check=True).stdout)
pk = {p['name']: p for p in m['packages'] if p['name'] not in OUT}
sel = sorted(n for n in pk if (n.startswith(('sample_project-', 'vectordrop-'))) == (half == 'b'))
feats = subprocess.run(['bash', repo + '/scripts/check-tests-lane.sh', '--print-features', '--workspace'], capture_output=True, text=True, cwd=repo).stdout.strip().splitlines()[-1]
keep = []
for f in feats.split(','):
    if '/' in f:
        c, x = f.split('/', 1)
        if c in sel: keep.append(f)
    else:
        keep += [f'{n}/{f}' for n in sel if f in pk[n]['features']]
if not sel or not keep: sys.exit('no selection')
print(' '.join('-p ' + n for n in sel)); print(','.join(dict.fromkeys(keep)))
# line 3: the test programs these features cannot build (cargo refuses a named one); the gated group runs them with their feature
on={n:set() for n in sel}
for f in keep: c,x=f.split('/',1); on[c].add(x)
def close(n):
    fs=pk[n]['features']; st=list(on[n]|({'default'} if 'default' in fs else set())); got=set()
    while st:
        x=st.pop()
        if x in got: continue
        got.add(x); st+=[y for y in fs.get(x,[]) if '/' not in y and not y.startswith('dep:')]
    return got
no=sorted({t['name'] for n in sel for t in pk[n]['targets'] if t['kind']==['test'] and not set(t.get('required-features') or [])<=close(n)})
print('^('+'|'.join(no)+')$' if no else '')
