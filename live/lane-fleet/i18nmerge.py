# i18nmerge.py <lang.json> <old-base-commit>: resolve conflict hunks key by key.
# Union of keys (HEAD order, then incoming-only keys). For a key on both sides: HEAD's value if main's en.json
# English for it differs from the English at <old-base> (meaning changed on main), else the incoming (PR) value.
import json, re, subprocess, sys
p, ob = sys.argv[1], sys.argv[2]
EN = sys.argv[3] if len(sys.argv) > 3 else 'frontend/assets/i18n/en.json'
en_now = json.load(open(EN))
en_old = json.loads(subprocess.run(['git', 'show', f'{ob}:'+EN], capture_output=True, text=True).stdout or '{}')
KV = re.compile(r'^\s*"([^"]+)"\s*:')
log = []
def res(m):
    h, t = m.group(1).splitlines(True), m.group(2).splitlines(True)
    hk = {KV.match(l).group(1): l for l in h if KV.match(l)}; tk = {KV.match(l).group(1): l for l in t if KV.match(l)}
    out = []
    for l in h:
        k = KV.match(l).group(1) if KV.match(l) else None
        if k and k in tk:
            changed = en_now.get(k) != en_old.get(k)
            out.append(l if changed else tk[k]); log.append(f"{'HEAD(en changed)' if changed else 'PR'} {k}")
        else:
            out.append(l); log.append(f"HEAD-only {k}") if k else None
    for l in t:
        k = KV.match(l).group(1) if KV.match(l) else None
        if k and k not in hk: out.append(l); log.append(f"PR-only {k}")
    # keep trailing commas consistent: every line but a closing one ends with ','
    out = [x if x.rstrip().endswith(',') else x.rstrip('\n') + ',\n' for x in out]
    return ''.join(out)
s = open(p).read()
s, n = re.subn(r'<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n', res, s, flags=re.S)
open(p, 'w').write(s); print(p, "hunks", n)
for x in log: print("  ", x)
