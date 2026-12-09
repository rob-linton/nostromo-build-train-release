#!/usr/bin/env python3
"""Print launcher lines re-placing rows from rr/launch records at a new head.
usage: replace-from-records.py <oldsha40> <sfx> <tag>...   (tags without -h8-slot)
Each line uses $H for the head; the tag gets <sfx> appended; B args are kept."""
import json, os, shlex, sys
old, sfx, tags = sys.argv[1], sys.argv[2], sys.argv[3:]
L = '/var/tmp/example-lane/rr/launch'
files = os.listdir(L)
for t in tags:
    f = [x for x in files if x.startswith(f'{t}-{old[:8]}-')]
    if len(f) != 1:
        print(f'# MISSING-OR-DUP {t} {f}', file=sys.stderr); sys.exit(2)
    d = json.load(open(os.path.join(L, f[0])))
    e = d['env']
    env = dict(x.split('=', 1) for x in shlex.split(e)) if isinstance(e, str) else e
    if 'L6_CALL' in env:
        call = shlex.split(env['L6_CALL'])
    elif d['script'].endswith('queue-X-l1-rows-run.sh'):   # older records: rebuild the rowsr call from args + SLOTPICK_DB
        a = shlex.split(d['args']) if isinstance(d['args'], str) else list(d['args'])
        pr = ''.join(c for c in a[0] if c.isdigit())[-5:]
        call = ['rowsr', pr, a[1], a[0], env.get('SLOTPICK_DB', '0')] + a[2:]
    elif d['script'].endswith('queue-X-gaterow.sh'):   # older gate records: <sha> <tag> <gate list>
        a = shlex.split(d['args']) if isinstance(d['args'], str) else list(d['args'])
        pr = ''.join(c for c in a[1] if c.isdigit())[-5:]
        call = ['gate', pr, a[0], a[1], env.get('SLOTPICK_DB', '0'), ' '.join(a[2:])]
    elif d['script'].endswith('queue-X-gated-nx.sh') and env.get('L6_GATED_ONLY'):   # older gated records: <sha> <B>
        a = shlex.split(d['args']) if isinstance(d['args'], str) else list(d['args'])
        pr = ''.join(c for c in t if c.isdigit())[-5:]
        call = ['gated', pr, a[0], a[1], env['L6_GATED_ONLY'], t[len('gated'):]]
    else:
        print(f'# NO-CALL {t}', file=sys.stderr); sys.exit(2)
    fn = call[0]
    out = []
    for i, a in enumerate(call):
        if a == old: out.append('$H')
        elif fn in ('rowsr', 'gate', 'ltl') and i == 3: out.append(shlex.quote(a + sfx))
        elif fn == 'gated' and i == len(call) - 1: out.append(shlex.quote(a + sfx))
        else: out.append(shlex.quote(a))
    pre = ''
    for k in ('L6_GATEROW_ROOT_CWD', 'L6_GATEROW_CMDLINE'):
        if env.get(k) == '1': pre += f'{k}=1 '
    print(f'( {pre}' + ' '.join(out) + ' </dev/null ) &')
