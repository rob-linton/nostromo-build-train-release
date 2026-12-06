import json, re, subprocess, sys
d = json.load(open('/tmp/lane_six/wsp_final.json'))
REF = ('chat helper', 'GATED-LABEL', 'GATED-ALL', 'queue-X-fe.sh full', 'nextest')
def refused(i):
    r = i[2]
    if any(r.startswith(x) or x in r[:40] for x in REF): return 'refused:' + r[:30]
    if r.startswith('--lib no filter: cargo test --locked --lib'): return 'refused:workspace --lib'
    return None
base = {}
def pbase(pr):
    if pr not in base:
        o = subprocess.run(['gh', 'pr', 'view', pr, '--json', 'baseRefName,state', '-q', '.baseRefName+" "+.state'],
                           capture_output=True, text=True, cwd='/home/reviewer/src/sample_project6').stdout.strip()
        base[pr] = o or '? ?'
    return base[pr]
plan = []
for u in d:
    acts = []
    for i in u['items']:
        why = refused(i)
        if not why and i[1] == 'SIGNER-GATE':
            m = re.findall(r"gate (\d+)", i[3]); pr = m[0] if m else "14946"
            b = pbase(pr)
            if not b.startswith('main '): why = 'refused:tl non-main (%s)' % b
        acts.append((i[0], 'STOP' if why else 'KEEP', why or i[1], i[3]))
    st = [a for a in acts if a[1] == 'STOP']
    if not st: continue
    kind = 'ALL-STOP' if len(st) == len(acts) else 'MIXED'
    plan.append({'unit': u['unit'], 'script': u['script'], 'kind': kind, 'acts': acts})
json.dump(plan, open('/tmp/lane_six/wsp_plan.json', 'w'), indent=1)
print(len(plan), 'units;', sum(1 for p in plan if p['kind'] == 'ALL-STOP'), 'all-stop;', sum(1 for p in plan if p['kind'] == 'MIXED'), 'mixed;',
      sum(1 for p in plan for a in p['acts'] if a[1] == 'STOP'), 'rows stopped;', sum(1 for p in plan for a in p['acts'] if a[1] == 'KEEP'), 'rows to relaunch')
for p in plan: print(p['kind'], p['unit'], ' '.join(a[0] + ('*' if a[1] == 'STOP' else '') for a in p['acts']))
