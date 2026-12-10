#!/usr/bin/env python3
"""stage-set.py <PR> <head40> <B40> <prefix> <sfx> [--clippy crate[:feat],...] [--gates 'scripts/a scripts/b']
   [--anchors] [--dbord] [--se <old40>] -> prints launcher rows (with H=) for one head.
Gated rows: computed from gated-rows.py AT THE HEAD (git archive), split into g3 (sampleci-mcp[mcp-server], sampleci-agent[runner],
sample_storage-api[test-hooks] when present) and the rest. The tl row is v2 (ltl) with B. Tags: <prefix>ck/tl/gx/an/du<PR><sfx>,
gated <PR>g3<sfx>/<PR>gN<sfx>, l6se<PR><sfx>. Refuses unless B is an ancestor of head and B != head."""
import argparse, re, subprocess, tempfile, os, sys
R = '/home/reviewer/src/sample_project6'
a = argparse.ArgumentParser(); a.add_argument('pr'); a.add_argument('head'); a.add_argument('base'); a.add_argument('prefix'); a.add_argument('sfx')
a.add_argument('--clippy', default=''); a.add_argument('--gates', default=''); a.add_argument('--anchors', action='store_true')
a.add_argument('--dbord', action='store_true'); a.add_argument('--se', default='')
o = a.parse_args()
for s in (o.head, o.base): assert re.fullmatch(r'[0-9a-f]{40}', s), s
assert o.head != o.base
assert subprocess.run(['git', '-C', R, 'merge-base', '--is-ancestor', o.base, o.head]).returncode == 0, 'B not ancestor'
d = tempfile.mkdtemp()
subprocess.run(f'git -C {R} archive {o.head} scripts/buildtrain/rr/gated-rows.py scripts/buildtrain/rr/gated-rows.tsv | tar -x -C {d}', shell=True, check=True)
labs = [l.split('|', 1)[0][2:] for l in subprocess.check_output(['python3', f'{d}/scripts/buildtrain/rr/gated-rows.py', R, o.base, o.head], text=True).splitlines() if l.startswith('T:')]
heavy = [x for x in labs if x in ('sampleci-mcp[mcp-server]', 'sampleci-agent[runner]', 'sample_storage-api[test-hooks]')]
rest = [x for x in labs if x not in heavy]
rx = lambda L: "'^T:(" + '|'.join(re.escape(x).replace('\\-', '-').replace('\\ ', ' ') for x in L) + ")$'"
P, H, B, p, s = o.pr, o.head, o.base, o.prefix, o.sfx
out = [f'H={H}']
if o.clippy:
    steps = []
    for c in o.clippy.split(','):
        cr, _, f = c.partition(':')
        lab = f'clippy-{cr}' + (f'-{f.replace(",", "-")}' if f else '')
        steps.append(f"'T:{lab}|cargo clippy --locked -p {cr} --all-targets" + (f' --features {f}' if f else '') + " -- -D warnings'")
    out.append(f'( rowsr {P} $H {p}ck{P}{s} 0 ' + ' '.join(steps) + ' </dev/null ) &')
out.append(f'( ltl {P} $H {p}tl{P}{s} {B} </dev/null ) &')
if rest: out.append(f'( gated {P} $H {B} {rx(rest)} {P}g{len(rest)}{s} </dev/null ) &')
if heavy: out.append(f'( gated {P} $H {B} {rx(heavy)} {P}g{len(heavy)}h{s} </dev/null ) &')
if o.gates: out.append(f"( L6_GATEROW_ROOT_CWD=1 gate {P} $H {p}gx{P}{s} 1 '{o.gates}' </dev/null ) &")
if o.anchors: out.append(f"( L6_GATEROW_ROOT_CWD=1 gate {P} $H {p}an{P}{s} 0 'Documentation/verification/check-anchors.py' </dev/null ) &")
if o.dbord: out.append(f'( rowsr {P} $H {p}du{P}{s} 1 "T:db-notification-order|($(tl "@TL@ cargo test --locked -p sample_project-db --test pr_2026_12_08_notification_type_check_upgrade_order_tests -- --test-threads=1"))" </dev/null ) &')
if o.se:
    ship = f'/tmp/lane_six/schema-eq/ship-{P}-{H[:8]}.b64'; assert os.path.exists(ship), 'no ship ' + ship
    out.append(subprocess.check_output(['python3', '/tmp/lane_six/schema-eq/mk-se-line.py', P, o.se, H, ship, f'l6se{P}{s}'], text=True).rstrip('\n'))
print('\n'.join(out)); print(f'# gated {len(labs)}: rest {len(rest)} heavy {len(heavy)}', file=sys.stderr)
