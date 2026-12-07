#!/usr/bin/env python3
# skiprows.py <launcher-stem>...: for every "SKIP ...: no pick" line in /tmp/lane_six/<stem>.out, find the row's block in <stem>.sh (rowsr +
# continuation lines, or a one-line gate/gated/chat/rawrow call), resolve the head it used ($H/$X from the last assignment above, or a
# literal sha40), and read the PR's state and current head from gh. Prints TSV: stem pr tag usedhead state curhead same blockfile.
# Writes each block (with the variable assignments it needs re-expanded as literals) to /tmp/lane_six/skip-blocks/<tag>.blk.
import json, os, re, subprocess, sys
D = '/tmp/lane_six'; os.makedirs(f'{D}/skip-blocks', exist_ok=True)
C = '/home/reviewer/src/sample_project6'
def gh(p):
    r = subprocess.run(['gh', 'pr', 'view', p, '--json', 'state,headRefOid'], capture_output=True, text=True, cwd=C, stdin=subprocess.DEVNULL)
    try: j = json.loads(r.stdout); return j['state'], j['headRefOid']
    except Exception: return 'ERR', ''
for stem in sys.argv[1:]:
    out = open(f'{D}/{stem}.out', errors='replace').read(); sh = open(f'{D}/{stem}.sh').read().split('\n')
    for m in re.finditer(r'SKIP (?:#(\d+) )?(\S+?): no pick', out):
        p, tag = m.group(1), m.group(2)
        if not p: p = (re.findall(r'\d{5}', tag) or [''])[0]
        # find the call line: a call whose 3rd (rowsr/gate/chat) or 5th (gated: tag is gated<sfx>) argument is the tag
        idx = None
        for i, l in enumerate(sh):
            s = l.strip()
            if re.match(r'^(L6_\S+=\S+ )*(rowsr|gate|chat|rawrow) ', s):
                parts = s.split()
                parts = [x for x in parts if not re.match(r'^L6_\S+=', x)]
                if len(parts) >= 4 and parts[3] == tag: idx = i; break
            if s.startswith('gated ') and tag.startswith('gated'):
                parts = s.split()
                if len(parts) >= 6 and parts[1] == p and 'gated' + parts[-1] == tag: idx = i; break
        if idx is None:
            print(f'{stem}\t{p}\t{tag}\t?\t?\t?\tNOTFOUND\t-'); continue
        blk = [sh[idx]]; j = idx
        while blk[-1].rstrip().endswith('\\') and j + 1 < len(sh): j += 1; blk.append(sh[j])
        # variables used: $NAME tokens; resolve from the last assignment above idx
        names = sorted(set(re.findall(r'\$([A-Z][A-Z0-9_]*)', '\n'.join(blk))))
        assigns = []
        for n in names:
            for k in range(idx - 1, -1, -1):
                mm = re.search(r'(?:^|[;\s])' + n + r'=(\S+)', sh[k])
                if mm and not sh[k].lstrip().startswith('#'):
                    assigns.append(f'{n}={mm.group(1).rstrip(";")}'); break
        av = dict(a.split('=', 1) for a in assigns)
        parts = [x for x in blk[0].split() if not re.match(r'^L6_\S+=', x)]
        hv = parts[2] if parts[0] in ('rowsr', 'gate', 'chat', 'rawrow', 'gated') else ''
        used = av.get(hv[1:], '') if hv.startswith('$') else hv
        used = used.strip("'\"")
        st, cur = gh(p) if p else ('NOPR', '')
        open(f'{D}/skip-blocks/{tag}.blk', 'w').write('\n'.join(assigns + blk) + '\n')
        print(f'{stem}\t{p}\t{tag}\t{used[:8]}\t{st}\t{cur[:8]}\t{"SAME" if used and used == cur else "MOVED"}\t{D}/skip-blocks/{tag}.blk')
