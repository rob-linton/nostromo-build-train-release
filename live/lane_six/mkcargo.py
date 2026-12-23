#!/usr/bin/env python3
# mkcargo.py <label> <sha8> <rawtag> <cargo-args> <bar>: one cargo-form named step from the l6fpl line-3 template
import sys
lab, h8, raw, args, bar = sys.argv[1:6]
t = open('/tmp/lane_six/s-l6fpl-17b730c8.txt').read().splitlines()[2]
old_lab = t.split('|', 1)[0]
old_cmd = 'cargo test --locked --no-fail-fast -p sample_project-policy --lib -- --test-threads=1 f12_role_ceiling::'
assert old_cmd in t, 'template drift'
s = t.replace(old_lab, 'T:' + lab, 1).replace('17b730c8-policy-lib-f12.out', f'{h8}-{raw}.out').replace(old_cmd, 'cargo test --locked --no-fail-fast ' + args)
s = s.replace('bar=10', f'bar={bar}').replace('-ge 10 ', f'-ge {bar} ').replace('want 10', f'want {bar}')
assert s.count(f'bar={bar}') == 1 and s.count(f'-ge {bar} ') == 1 and s.count(f'want {bar}') == 1, 'bar literals'
print(s)
