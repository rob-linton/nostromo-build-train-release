# fixture-hg.py: headgate named()/WRAP (live vs nextest-v1) and auto-one pkgs() regex, offline. L6 14 Dec.
import re, sys
ST = '/var/tmp/l6-stage/nextest-named'
def load(path):
    src = open(path).read()
    i = src.index("GATE = re.compile"); j = src.index("for s in steps:")
    ns = {'re': re}; exec(src[i:j], ns); return ns
L, N = load(f'{ST}/headgate.sh.live-snapshot'), load(f'{ST}/headgate.sh.nextest-v1')
nx = open(f'{ST}/fixture-out/fold-main.new').readline().rstrip('\n').split('|', 1)[1]
nx_whole = "( ../scripts/nextest-lanes.sh --slots 1 --fresh test -- --locked -p sample_project-api --no-fail-fast > /tmp/x 2>&1 )"
nx_noflt = "( ../scripts/nextest-lanes.sh --slots 1 --fresh test -- --locked -p sample_project-api -E 'all()' )"
cases = [  # name, cmd, expect_new_named, expect_new_gates, same_as_live
 ('nextest named step (named-cover form)', nx, True, [], False),
 ('nextest whole crate (no -E)', nx_whole, False, [], False),
 ('nextest -E all() (not binary/test)', nx_noflt, False, [], False),
 ('cargo test --test', "( @TL@ cargo test --locked -p sample_project-api --test api_03 -- x:: )", True, [], True),
 ('cargo test whole crate', "( @TL@ cargo test --locked -p sample_project-api )", False, [], True),
 ('flutter named test', "(cd ../chat && flutter test test/a_test.dart)", True, [], True),
 ('gate script', "( cd .. && bash scripts/check-tests-lane.sh )", False, ['scripts/check-tests-lane.sh'], True),
 ('gate next to nextest', "( ../scripts/nextest-lanes.sh --slots 1 test -- -p x -E 'binary(=a)'; bash ../scripts/check-x.sh )", True, ['scripts/check-x.sh'], False),
]
fails = 0
for name, cmd, en, eg, same in cases:
    ln, lg = L['named'](cmd), [x for x in L['GATE'].findall(cmd) if x not in L['WRAP']]
    nn, ng = N['named'](cmd), [x for x in N['GATE'].findall(cmd) if x not in N['WRAP']]
    ok = nn == en and ng == eg and (not same or (ln, lg) == (nn, ng))
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'} {name}: live named={ln} gates={lg} | new named={nn} gates={ng}")
# auto-one pkgs() regex
old = r'\bcargo\s+(test|nextest)\b'; new = r'\bcargo\s+(test|nextest)\b|nextest-lanes\.sh'
def pk(rx, s): return set(re.findall(r'(?:^|\s)-p\s+([A-Za-z0-9_.-]+)', s.split('|', 1)[1])) if '|' in s and re.search(rx, s) else set()
for name, s, eo, en in [('nextest step', 'T:sample_project-api-named|' + nx, set(), {'sample_project-api'}),
                        ('cargo step', 'T:x|( @TL@ cargo test -p sample_project-db --lib )', {'sample_project-db'}, {'sample_project-db'}),
                        ('gate step', 'T:g|( bash ../scripts/check-x.sh -p y )', set(), set())]:
    o, n = pk(old, s), pk(new, s); ok = o == eo and n == en; fails += not ok
    print(f"{'PASS' if ok else 'FAIL'} auto-one pkgs {name}: old={o} new={n}")
print(f"FIXTURE-HG fails={fails}"); sys.exit(1 if fails else 0)
