#!/usr/bin/env python3
# gen-gaterows.py <pr> <head40> <tagpfx> <clone> <basebranch>: prints launcher lines for select_gates' list (selg.py): plain gates in
# rows of <= 9 (<tagpfx>g9<N>x<pr>), CARGO gates as one tests-lane row (<tagpfx>tl<pr>, check-tests-lane.sh) plus one row with the rest
# (<tagpfx>tg<pr>: NOT tl, so slotpick TL-CAP does not count it; XO + observer, L9 checked 6 Dec). Gate rows use L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1.
import sys, subprocess
pr, H, tp, C, B = sys.argv[1:6]
out = subprocess.run(['python3', '/tmp/lane_six/selg.py', C, H, B], capture_output=True, text=True, check=True).stdout.split('\n')
import re
OK = re.compile(r'^(scripts|Documentation|deploy|docs|\.claude)/[^ ]+$')
raw = [l for l in out if l and not l.startswith('#') and not l.startswith('CARGO ') and not l.startswith('NA ')]
plain = [l for l in raw if OK.match(l.split('+')[0])]
for l in raw:
    if l not in plain: print(f'# NOT-ROWED (outside the gate-row allowlist): {l}')
cargo = [l.split(' ', 1)[1] for l in out if l.startswith('CARGO ')]
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34): plain and CARGO gates pass rr/gates34.py (GATES34-/GATESC-SCHEDULED; CUT3-KEEP.txt and own-suite edits keep
# them; base = origin/<basebranch>); each decision prints as a '# ' line (mkset.py passes those on). Both switches absent: untouched.
import os
if os.path.exists(os.environ.get('GATES34_SCHEDULED_FILE') or '/var/tmp/example-lane/rr/GATES34-SCHEDULED') or os.path.exists(os.environ.get('GATESC_SCHEDULED_FILE') or '/var/tmp/example-lane/rr/GATESC-SCHEDULED'):
    try:
        import importlib.machinery
        _g = importlib.machinery.SourceFileLoader('gates34', os.environ.get('GATES34_HELPER') or '/var/tmp/example-lane/rr/gates34.py').load_module()
        plain, _l1 = _g.filter_tokens(pr, H, 'origin/' + B, plain); cargo, _l2 = _g.filter_tokens(pr, H, 'origin/' + B, cargo)
        for _x in _l1 + _l2: print(f'# {_x}')
    except Exception as _e:
        print(f'# GATES34-ERROR #{pr}: {type(_e).__name__}: gates kept')
pfx = 'L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 '
for i in range(0, len(plain), 9):
    print(f'{pfx}gate {pr} {H} {tp}g9{i//9+1}x{pr} 0 "{" ".join(plain[i:i+9])}"')
if 'scripts/check-tests-lane.sh' in cargo:
    print(f'gate {pr} {H} {tp}tl{pr} 1 "scripts/check-tests-lane.sh"')
rest = [g for g in cargo if g != 'scripts/check-tests-lane.sh']
if rest: print(f'{pfx}gate {pr} {H} {tp}tg{pr} 0 "{" ".join(rest)}"')
print(f'# {tp}{pr}: plain={len(plain)} cargo={len(cargo)}', file=sys.stderr)
