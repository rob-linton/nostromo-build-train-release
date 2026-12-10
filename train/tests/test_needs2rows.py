#!/usr/bin/env python3
"""test_needs2rows.py: the dry-run reader (train/bin/measure/needs2rows.py) that turns the signer's "what is missing" reason
lines into lane 6's launcher calls. Real reason lines from the signer's log of 9-10 Dec 2026 are the fixtures. No live
path is read: the merge-tree check runs against a local git remote, and every rr/ input is a temp folder."""
import hashlib, json, os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'bin', 'measure'))
import needs2rows as N  # noqa: E402

bad = 0


def check(name, cond):
    global bad
    print(('PASS ' if cond else 'FAIL ') + name)
    bad += 0 if cond else 1


PKG = {'backend/crates/sample_project-api': 'sample_project-api', 'backend/crates/sampleci-mcp': 'sampleci-mcp', 'backend/crates/sample_project-sso': 'sample_project-sso'}
FILES = ['backend/crates/sample_project-sso/tests/pr_2026_12_09_sso_tests.rs', 'backend/crates/sample_project-sso/src/lib.rs',
         'backend/crates/sampleci-mcp/src/server.rs', 'scripts/test-sampleci-console.sh']
CTX = {'fgm': [('777d485284f2aac0116c06ee4c6954b97f130ab7', 'sample_project-api', ['test-license-injection'],
                'contract_goldens,pr_2026_10_04_licensable_features_drift_tests')],
       'pkg': PKG.get, 'files': FILES, 'has': lambda p: p in ('keyservice/scripts/test-pack-portal-docs.sh',), 'serves': {}}
M = lambda r, ctx=CTX: N.map_reason(r, ctx)

# real reason lines (autosign-timer.log, 9-10 Dec 2026), copied whole
G1 = 'G: gated row sample_project-api[embedded-frontend] has no rc-0 step at this head (missing)'
G2 = 'G: gated row sampleci-mcp[mcp-server] has no rc-0 step at this head (missing)'
G3 = 'G: gated row sampleci-inference[inference-engine,test-license-injection] has no rc-0 step at this head (missing)'
GR = 'G: gated row sampleci-agent[runner] has no rc-0 step at this head (red rc=101)'
SO_ST = 'T: scripts-only PR: scripts/build-api-catalogue.py needs a green gate row T:build-api-catalogue.py at this head gate=scripts/build-api-catalogue.py+--self-test (its self-test or the gate it serves)'
SO_STROW = ('T: scripts-only PR: scripts/nightly/remote-lane.sh needs a green self-test row T:remote-lane+self-test at this head gate=scripts/nightly/remote-lane.sh+--self-test '
            '(one launcher line "GATE-CMD T:remote-lane+self-test scripts/nightly/remote-lane.sh --self-test"; final line "<script basename> --self-test: passed=<N> failed=0" (N >= 1) or its SELFTEST_STRICT line)')
SO_G = 'T: scripts-only PR: scripts/docs/gen-nist-customer-summary.py needs a green gate row T:test-gen-nist-customer-summary at this head gate=scripts/docs/test-gen-nist-customer-summary.sh (its self-test or the gate it serves)'
SO_G2 = 'T: scripts-only PR: scripts/check-chat-tests.py needs a green gate row T:check-chat-tests.py at this head gate=scripts/check-chat-tests.py (its self-test or the gate it serves)'
SO_TL = 'T: scripts-only PR: scripts/check-tests-lane.sh needs a green gate row T:check-tests-lane at this head gate=scripts/check-tests-lane.sh (its self-test or the gate it serves)'
SO_NONE = 'T: scripts-only PR: scripts/x-helper.sh has no self-test at this head and no gate named in rr/script-serves.txt: refuse'
NA = ('N: NOT-ARM gate scripts/check-full-surface-classification.sh needs a green row (rr/queue-X-gaterow.sh) and a "GATEROW-GREEN '
      'scripts/check-full-surface-classification.sh <tag>" line in rr/receipt-notes/<head40> (the main loop refuses without it)')
CK = 'T: unit backend/crates/sample_project-api: a .rs file changed and no green clippy step at this head lints it (one `cargo clippy -p <its package> --all-targets -- -D warnings` step)'
CK_FG = (CK + " [l4d1keyg-9d39f0c7-v.log T:d-clippy-api: FEATURE-GATE: 1 changed gated file(s) do not compile in it, e.g. backend/crates/sample_project-api/tests/"
         "pr_2026_11_12_day1_leader_licence_tests.rs (frozenset({'test-license-injection'})); a row that clears it: cargo clippy -p sample_project-api --all-targets "
         "--features test-license-injection -- -D warnings]")
CK_TOOL = 'T: unit tools/sampleci-console: a .rs file changed and no green clippy step at this head lints it (one `cargo clippy -p <its package> --all-targets -- -D warnings` step)'
CK_SSO = 'T: unit backend/crates/sample_project-sso: a .rs file changed and no green clippy step at this head lints it (one `cargo clippy -p <its package> --all-targets -- -D warnings` step)'
FG = ('T: unit backend/crates/sample_project-api: no green step at this head ran a test of it with the features its gated test files need (FEATURE-GATE, XO 6 Dec) '
      '[cover84961gb5f1-60446b3c-8.log T:check-vector-security-suites: no cargo test / nextest invocation in the step targets it]')
UT = 'T: unit backend/crates/sample_project-sso: no green step at this head ran a test of it'
UT_MCP = 'T: unit backend/crates/sampleci-mcp: no green step at this head ran a test of it'
UT_CHAT = 'T: unit chat: no green step at this head ran a test of it'
UT_MIG = 'T: unit backend/migrations: no green step at this head ran a test of it'
OWN = 'T: unit keyservice/scripts/pack-portal-docs.py: no green gate row T:test-pack-portal-docs at this head (its own test)'
A_TL = 'A: arm bad scripts/check-tests-lane.sh rc=NOT-RUN (l6-15953-res-worker_a-par.json)'
A_NR = 'A: arm bad scripts/check-bin-target-tests.sh rc=NOT-RUN (l6-16126-res-worker_b-par.json)'
A_CB = 'A: arm CB scripts/test-sampleci-console.sh rc=1: cargo blocked, the check never ran; needs a green gate row T:test-sampleci-console at this head (l6-15953-res-worker_a-par.json)'
A_CB2 = 'A: arm CB scripts/governance-safety-battery.sh rc=1: cargo blocked, the check never ran; needs a green gate row T:governance-safety-battery at this head (l6-16126-res-worker_b-par.json)'
A_RED = 'A: arm bad scripts/check-tests-lane-readers.py --check rc=1 (l6-16126-res-worker_b-par.json)'
A_RED2 = 'A: arm bad scripts/check-local-gate-parity.py rc=2 (l6-16017-res-worker_a-par.json)'
A_NONE = 'A: no arm result at head a96ab236'
R_NOLOG = 'R: no job log at this head'
R_RN = 'R: rename-credit from 8b60b286 needs green upgrade-order (sample_project-db pr_2026_12_08_notification_type_check_upgrade_order_tests) at this head: no green step ran pr_2026_12_08_notification_type_check_upgrade_order_tests'
R_RED = 'R: T:check-tests-lane newest rc=1 (l9tls85816-26cbf12a-f.log)'
C_NONE = 'C: CI NONE'
LK = 'T: unit tools/lakekeeper-fips: no T:lk-build step at this head (its test is the build: scripts/build-lakekeeper.sh + check-lakekeeper-fips.sh)'

print('# each real reason line maps to exactly one need, of the right kind and key')
cases = [(G1, 'gated', 'sample_project-api[embedded-frontend]'), (G2, 'gated', 'sampleci-mcp[mcp-server]'),
         (G3, 'gated', 'sampleci-inference[inference-engine,test-license-injection]'),
         (SO_ST, 'selftest', 'scripts/build-api-catalogue.py+--self-test'), (SO_STROW, 'selftest', 'scripts/nightly/remote-lane.sh+--self-test'),
         (SO_G, 'gate', 'scripts/docs/test-gen-nist-customer-summary.sh'), (SO_G2, 'gate', 'scripts/check-chat-tests.py'),
         (SO_TL, 'tl', 'scripts/check-tests-lane.sh'), (NA, 'notarm', 'scripts/check-full-surface-classification.sh'),
         (CK, 'clippy', 'sample_project-api'), (CK_FG, 'clippy', 'sample_project-api[test-license-injection]'), (CK_TOOL, 'clippy', 'tools/sampleci-console'),
         (FG, 'fg', 'sample_project-api[test-license-injection]:contract_goldens,pr_2026_10_04_licensable_features_drift_tests'),
         (UT, 'unit', 'sample_project-sso:pr_2026_12_09_sso_tests'), (UT_MCP, 'unit', 'sampleci-mcp:--lib'),
         (OWN, 'gate', 'keyservice/scripts/test-pack-portal-docs.sh'), (A_TL, 'tl', 'scripts/check-tests-lane.sh'),
         (A_NR, 'gate', 'scripts/check-bin-target-tests.sh'), (A_CB, 'gate', 'scripts/test-sampleci-console.sh'),
         (A_CB2, 'gate', 'scripts/governance-safety-battery.sh'), (R_NOLOG, 'anyrow', None)]
for r, k, key in cases:
    n = M(r)
    check('%-8s %s' % (k, r[:90]), (n['kind'], n['key']) == (k, key))

print('# never a guessed call: these are UNMAPPED')
for r in (GR, SO_NONE, UT_CHAT, UT_MIG, A_RED, A_RED2, A_NONE, R_RN, R_RED, C_NONE, LK, 'Q: a reason letter nobody has seen', 'T: some brand new rule wording'):
    check('UNMAPPED %s' % r[:90], M(r)['kind'] == 'UNMAPPED')
check('a crate whose package cannot be read is UNMAPPED (clippy and unit), never the dir name guessed',
      M(CK_SSO, dict(CTX, pkg=lambda u: None))['kind'] == 'UNMAPPED' and M(UT, dict(CTX, pkg=lambda u: None))['kind'] == 'UNMAPPED')
check('a unit need when the change cannot be read is UNMAPPED', M(UT, dict(CTX, files=None))['kind'] == 'UNMAPPED')
check('a unit with no changed test or src file is UNMAPPED (only a whole-crate run would answer)',
      M(UT, dict(CTX, files=['backend/crates/sample_project-sso/Cargo.toml']))['kind'] == 'UNMAPPED')
check('FEATURE-GATE with no FEATURE-GATE-MISSING line for its package is UNMAPPED', M(FG, dict(CTX, fgm=[]))['kind'] == 'UNMAPPED')
check('FEATURE-GATE asking for the whole crate ("-") is UNMAPPED', M(FG, dict(CTX, fgm=[('b' * 40, 'sample_project-api', ['x'], '-')]))['kind'] == 'UNMAPPED')
check('an own-test script missing at the head is UNMAPPED', M(OWN, dict(CTX, has=lambda p: False))['kind'] == 'UNMAPPED')
check('a gate path queue-X-gaterow.sh would refuse is UNMAPPED', M('A: arm bad tools/x.sh rc=NOT-RUN (a.json)')['kind'] == 'UNMAPPED')

print('# the calls, in L6 syntax, as the signer credits them')
B40 = 'f889e8339e630ec73668746ef1299e44aa504451'
reasons = [R_NOLOG, G1, G2, SO_ST, SO_G, A_NR, A_CB, CK, CK_FG, CK_TOOL, FG, UT, A_TL, NA, NA.replace('check-full-surface-classification', 'test-sampleci-memory-dropin'), UT_CHAT, A_CB]
calls, um, mapped = N.plan(85505, 'L4', reasons, CTX, B40)
txt = [c for c, _, _ in calls]
sfx = lambda lab: '85505g' + hashlib.md5(lab.encode()).hexdigest()[:4]
want = [
    "gated 85505 $H %s '^T:(sample_project-api\\[embedded-frontend\\])$' %s" % (B40, sfx('sample_project-api[embedded-frontend]')),
    "gated 85505 $H %s '^T:(sampleci-mcp\\[mcp-server\\])$' %s" % (B40, sfx('sampleci-mcp[mcp-server]')),
    "L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 85505 $H l4gr85505n 1 'scripts/docs/test-gen-nist-customer-summary.sh scripts/check-bin-target-tests.sh scripts/test-sampleci-console.sh scripts/build-api-catalogue.py+--self-test'",
    "L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 85505 $H l4na85505n 1 'scripts/check-full-surface-classification.sh'",
    "L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 85505 $H l4na85505n2 1 'scripts/test-sampleci-memory-dropin.sh'",
    "ltl 85505 $H l4tl85505n %s" % B40,
    "rowsr 85505 $H l4ck85505n 0 'T:clippy-sample_project-api|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings' "
    "'T:clippy-sample_project-api-test-license-injection|cargo clippy --locked -p sample_project-api --all-targets --features test-license-injection -- -D warnings' "
    "'T:clippy-sampleci-console|cargo clippy --locked --manifest-path ../tools/sampleci-console/Cargo.toml --all-targets -- -D warnings'",
    'rowsr 85505 $H l4fg85505n 1 "T:sample_project-api-fg|($(tl "@TL@ cargo test --locked -p sample_project-api --features test-license-injection --test contract_goldens '
    '--test pr_2026_10_04_licensable_features_drift_tests -- --test-threads=1"))"',
    'rowsr 85505 $H l4ut85505n 1 "T:sample_project-sso-ut|($(tl "@TL@ cargo test --locked -p sample_project-sso --test pr_2026_12_09_sso_tests -- --test-threads=1"))"']
for w in want:
    check('call: %s' % w[:110], w in txt)
check('no other call (one per kind; gated one per label)', sorted(txt) == sorted(want))
check('every mapped reason is answered by exactly one call, the duplicate A_CB folded into the same token', all(
    sum(r in rs for _, rs, _ in calls) == 1 for r in reasons if r not in (UT_CHAT,)) and len([1 for _, rs, _ in calls for r in rs if r == A_CB]) == 2)
check('"R: no job log" rides on the first call; chat is the one UNMAPPED', R_NOLOG in calls[0][1] and [n['reason'] for n in um] == [UT_CHAT])
check('the NOT-ARM row carries its receipt note: L6 writes GATEROW-GREEN by hand once green', any(
    'GATEROW-GREEN scripts/check-full-surface-classification.sh l4na85505n-<h8>-<slot>' in note and 'by hand' in note for _, _, note in calls))
md = subprocess.run("printf '%s' 'sampleci-mcp[mcp-server]' | md5sum | cut -c1-4", shell=True, capture_output=True, text=True).stdout.strip()
check('the gated sfx is launch-missing.sh\'s own (<PR>g + md5sum of the label, 4 hex), so the two never double a label', sfx('sampleci-mcp[mcp-server]') == '85505g' + md)
check('a guest or unowned PR gets the neutral tag prefix', 'nxtl7n' in N.plan(7, 'guest:guest', [A_TL], CTX, B40)[0][0][0] and N.lane_prefix('unowned') == 'nx')
many = ['A: arm bad scripts/check-g%d.sh rc=NOT-RUN (a.json)' % i for i in range(11)]
gc = [c for c, _, _ in N.plan(1, 'L2', many, CTX, B40)[0]]
check('gate tokens split at 9 a row (the remote arg limit; the header)', len(gc) == 2 and gc[0].count('scripts/check-g') == 9 and ' l2gr1n2 ' in gc[1])
check('no base known: the gated and ltl calls say <base40>, never a guessed sha', all('<base40>' in c for c, _, _ in N.plan(1, 'L2', [G1, A_TL], CTX, None)[0]))
check('only R: no job log, nothing else: UNMAPPED, no call', N.plan(1, 'L2', [R_NOLOG], CTX, B40)[:2] == ([], [{'kind': 'UNMAPPED', 'key': None, 'reason': R_NOLOG, 'why': 'no other reason maps to a row'}]))

print('# the signer log: FULL verdicts only; SKIPPED-UNCHANGED repeats are ignored')
H1, H2 = '1' * 40, '2' * 40
LOG = """== 2026-12-10T07:05:56Z round 99 ready: 7001 7002
#7001 %s base=main REFUSE
   %s
   %s
   OWN-T: backend/crates/sampleci-mcp tested: l4mp7001-11111111-f.log T:mcp
   (cont. reason 2) [l4d1keyg-9d39f0c7-v.log T:d-clippy-api: FEATURE-GATE: x; a row that clears it: cargo clippy -p sample_project-api --all-targets --features test-license-injection -- -D warnings]
   FEATURE-GATE-MISSING 7001 %s sample_project-api[test-license-injection] contract_goldens
#7002 cccccccc base=main SIGN SIGNED QUEUED
== 2026-12-10T07:15:56Z round 100 ready: 7001
#7001 %s base=main REFUSE SKIPPED-UNCHANGED
   S: unchanged since its refusal at 07:05:56Z (no new head, arm, row, CI or ruling-file change; XO 3 Dec): its reasons then:
   %s
   %s
== 2026-12-10T07:25:56Z round 101 ready: 7001
#7001 %s base=main REFUSE
   %s
""" % (H1[:8], G2, CK, H1, H1[:8], 'G: a stale reason only the skip block shows', A_TL, H2[:8], A_NR)
bl = N.parse_blocks(LOG)
lf = N.last_full(bl)
b1 = lf[(7001, H1[:8])]
check('the last FULL block at the head is used; the SKIPPED-UNCHANGED block after it is ignored', b1['t'] == N.ts('2026-12-10T07:05:56Z') and b1['reasons'][0] == G2 and len(b1['reasons']) == 2)
check('a cut reason gets its "(cont. reason i)" tail back (the FEATURE-GATE hint the clippy call needs)',
      b1['reasons'][1].endswith('-- -D warnings]') and M(b1['reasons'][1])['key'] == 'sample_project-api[test-license-injection]')
check('the block\'s FEATURE-GATE-MISSING line is read (head40, package, features, tests)', b1['fgm'] == [(H1, 'sample_project-api', ['test-license-injection'], 'contract_goldens')])
check('notes (OWN-T ...) are not reasons; a SIGN block has none', all(not r.startswith('OWN-T') for r in b1['reasons']) and lf[(7002, 'cccccccc')]['reasons'] == [])
check('a later head has its own last full block', lf[(7001, H2[:8])]['reasons'] == [A_NR])
check('first_full_refuse: the first full refusal per head', N.first_full_refuse(bl)[(7001, H1[:8])]['t'] == N.ts('2026-12-10T07:05:56Z'))
check('8 reasons shown = the log may hide more (emit() prints 8)', N.parse_blocks('== 2026-12-10T07:05:56Z round 1 ready: 1\n#1 cc61c6f5 base=main REFUSE\n' + ''.join('   T: r%d\n' % i for i in range(8)))[0]['more'])

print('# selection: held, ruled, running and waiting PRs are skipped')
rec = lambda **k: dict({'pr': 7001, 'stage': 'REFUSED-IDLE', 'flag': 'LOST', 'head': H1[:8], 'base': 'main', 'owner': 'L4', 'running': 0, 'live': 0, 'title': 't'}, **k)
cand, skip = N.select([rec(), rec(pr=7002, stage='HELD', flag=''), rec(pr=7003, stage='WAIT-PARENT', flag=''), rec(pr=7004, running=1),
                       rec(pr=7005, live=2), rec(pr=7006), rec(pr=7007, stage='TESTING', flag='STUCK'), rec(pr=7008, stage='STACKED', flag='LOST')],
                      {7006: (None, 'parked under the account cap; L5 releases it')})
check('only the idle, unheld, unruled PR with nothing running or waiting is a candidate', [r['pr'] for r in cand] == [7001])
check('held, wait-parent and TESTING are not candidates; running, live and a waits-on hold are skipped with the reason',
      {p for p, _ in skip} == {7004, 7005, 7006, 7008} and any('waits-on' in w for p, w in skip if p == 7006))
td = tempfile.mkdtemp(prefix='n2r-rr-')
open(os.path.join(td, 'slotpick-waiters.tsv'), 'w').write('l4gr7001n #7001|123\t2\t1\t1\t123\t0\tl4gr7001n #7001\n')
check('live_now: a picker waiter naming #<pr> is seen (the run skips it as waiting)', N.live_now(7001, H1[:8], td, ps_args=[]) != [] and N.live_now(7009, 'deadbeef', td, ps_args=[]) == [])

print('# placed, waiting or expired: no duplicate of a row already there')
n_g = M(G2)
check('NEVER-PLACED when nothing at the head answers it', N.need_state(n_g, {}, {}, {}, 100)[0] == 'NEVER-PLACED')
exp = {'gated7001g1': (True, "gated 7001 %s %s ^T:(sampleci-mcp[mcp-server])$ 7001g1 " % (H1, B40))}
check('a wait-expired call the re-placer still holds: EXPIRED-PENDING (no new call)', N.need_state(n_g, {}, {}, exp, 100)[0] == 'EXPIRED-PENDING')
check('an expired call already re-placed: EXPIRED (it may be proposed again)', N.need_state(n_g, {}, {}, {'g': (False, exp['gated7001g1'][1])}, 100)[0] == 'EXPIRED')
rows = {'gated7001g1-11111111-f': ('ended', 0, 50, 200, [('T:sampleci-mcp[mcp-server]', 0)], '/var/tmp/example-lane/rr/queue-X-gated-nx.sh')}
check('a green gated row that ended after the verdict: RAN-GREEN-AFTER (the next round credits it; no call)', N.need_state(n_g, rows, {}, {}, 100)[0] == 'RAN-GREEN-AFTER')
check('the same row ended before the verdict: RAN-GREEN-NOT-CREDITED', N.need_state(n_g, rows, {}, {}, 300)[0] == 'RAN-GREEN-NOT-CREDITED')
rr_rows = {'l4mp7001-11111111-f': ('ended', 0, 50, 90, [('T:mcp-plan-only-tools-call', 0)], '/tmp/lane_six/queue-X-l1-rows-run.sh')}
rr_blob = {'l4mp7001-11111111-f': (40, '/tmp/lane_six/queue-X-l1-rows-run.sh', 'l4mp7001 %s T:mcp-plan-only-tools-call|(@TL@ cargo test --locked -p sampleci-mcp --features mcp-server --test x)' % H1)}
check('a rows-run test row does not answer a gated label (#85505, 10 Dec: l4mp ran green, G stayed missing)', N.need_state(n_g, rr_rows, rr_blob, {}, 100)[0] == 'NEVER-PLACED')
tl_old = {'l4tl7001-11111111-g': ('ended', 0, 50, 90, [('T:check-tests-lane', 0)], '/tmp/lane_six/queue-X-l1-rows-run.sh')}
check('a rows-run tests-lane row without GATEEV does not answer the arm NOT-RUN (the 07:15Z LOST class)',
      N.need_state(M(A_TL), tl_old, {'l4tl7001-11111111-g': (40, '/tmp/lane_six/queue-X-l1-rows-run.sh', 'T:check-tests-lane|( cargo test ...)')}, {}, 100)[0] == 'NEVER-PLACED')
check('the tlg form (GATEEV in its step) does', N.need_state(M(A_TL), tl_old, {'l4tl7001-11111111-g': (40, '/tmp/lane_six/queue-X-l1-rows-run.sh', 'T:check-tests-lane|( ... GATEEV-VERDICT ...)')}, {}, 100)[0] == 'RAN-GREEN-NOT-CREDITED')
check('launched, not in the store yet: a plain rows-run tests-lane row does not answer; the tlg form (GATEEV) is LIVE',
      N.need_state(M(A_TL), {}, {'l4tl7001-11111111-g': (40, '/tmp/lane_six/queue-X-l1-rows-run.sh', 'l4tl7001 %s T:check-tests-lane|( cargo test ...)' % H1)}, {}, 100)[0] == 'NEVER-PLACED'
      and N.need_state(M(A_TL), {}, {'l4tl7001-11111111-g': (40, '/tmp/lane_six/queue-X-l1-rows-run.sh', 'l4tl7001 %s T:check-tests-lane|( ... GATEEV-VERDICT ...)' % H1)}, {}, 100)[0] == 'LIVE')
cv = {'cover7001gb5f1-11111111-8': ('running', None, 50, None, [], '/var/tmp/example-lane/rr/queue-X-gaterow.sh')}
check('an autocover gate row running for the token: LIVE', N.need_state(M(A_NR), cv, {'cover7001gb5f1-11111111-8': (40, '/var/tmp/example-lane/rr/queue-X-gaterow.sh', '%s cover7001gb5f1 scripts/check-bin-target-tests.sh ' % H1)}, {}, 100)[0] == 'LIVE')

print('# #86192 (10 Dec, XO via observer): a GREEN full chat run labelled T:chat-tests-full never covers the gate row T:check-chat-tests.py')
# the signer's own lines, its full REFUSE block of 2026-12-10T08:28:24Z at head b85f6b4b (autosign-timer.log)
C1 = ('T: scripts-only PR: scripts/check-chat-tests.py needs a green gate row T:check-chat-tests.py at this head gate=scripts/check-chat-tests.py '
      '(its self-test or the gate it serves)')
C2 = ('T: scripts-only PR: scripts/test-check-chat-tests.sh needs a green gate row T:test-check-chat-tests at this head gate=scripts/test-check-chat-tests.sh '
      '(its self-test or the gate it serves)')
LOG86192 = ('== 2026-12-10T08:28:24Z round 9 ready: 86192\n#86192 b85f6b4b base=main REFUSE\n   R: no job log at this head\n   %s\n   %s\n'
            '   THREE-CHECKS: none deferred (THREE-NONE off (/var/tmp/lane-nine/union/THREE-OFF)): docs-only, no union check of the three (observer P=A)\n') % (C1, C2)
b92 = N.last_full(N.parse_blocks(LOG86192))[(86192, 'b85f6b4b')]
H92 = '16549ffd9adb866bb2c73d2afaf4ab87adea89fe'
VT = N.ts('2026-12-10T08:28:24Z')
# the two rows the store and rr/launch hold at that head (both ended rc 0 at 1796893449 / 1796893181, after the verdict)
ROWS92 = {'l2cf86192r-b85f6b4b-4': ('ended', 0, 1796893130, 1796893449, [('T:chat-tests-full', 0)], '/tmp/lane_six/queue-X-l1-rows-run.sh'),
          'l2cs86192r-b85f6b4b-6': ('ended', 0, 1796893152, 1796893181, [('T:test-check-chat-tests', 0)], '/var/tmp/example-lane/rr/queue-X-gaterow.sh')}
BLOBS92 = {'l2cf86192r-b85f6b4b-4': (1796893130, '/tmp/lane_six/queue-X-l1-rows-run.sh',
                                     'l2cf86192r %s T:chat-tests-full|( cd .. && export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH && flutter --version 2>/dev/null '
                                     '| head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; CHAT_TESTS_FLUTTER=$HOME/flutter/bin/flutter python3 scripts/check-chat-tests.py ) ' % H92),
           'l2cs86192r-b85f6b4b-6': (1796893152, '/var/tmp/example-lane/rr/queue-X-gaterow.sh', '%s l2cs86192r scripts/test-check-chat-tests.sh ' % H92)}
n1, n2 = M(C1), M(C2)
check('(1) the real reason maps to a gate need with the signer\'s own label T:check-chat-tests.py (gate_row_label keeps .py)',
      (n1['kind'], n1['key'], N.need_label(n1)) == ('gate', 'scripts/check-chat-tests.py', 'T:check-chat-tests.py') and N.gate_row_label(n1['key']) == 'check-chat-tests.py')
check('(2) the green T:chat-tests-full row (same script, rows-run) does NOT cover it: NEVER-PLACED',
      N.need_state(n1, ROWS92, BLOBS92, {}, VT) == ('NEVER-PLACED', ''))
check('    while the exact-label gaterow T:test-check-chat-tests, green after the verdict, does cover its own need (no duplicate)',
      N.need_state(n2, ROWS92, BLOBS92, {}, VT) == ('RAN-GREEN-AFTER', 'l2cs86192r-b85f6b4b-6'))
check('    nor does a gaterow row that names the script but records another step label (the 84a3e8e matcher took it on the token)',
      N.need_state(n1, {'gx-b85f6b4b-1': ('ended', 0, VT + 5, VT + 60, [('T:chat-tests-full', 0)], '/var/tmp/example-lane/rr/queue-X-gaterow.sh')},
                   {'gx-b85f6b4b-1': (VT + 5, '/var/tmp/example-lane/rr/queue-X-gaterow.sh', '%s gx scripts/check-chat-tests.py ' % H92)}, {}, VT)[0] == 'NEVER-PLACED')
check('    a row carrying the exact label T:check-chat-tests.py does cover it',
      N.need_state(n1, dict(ROWS92, **{'l2cq-b85f6b4b-9': ('ended', 0, VT + 5, VT + 60, [('T:check-chat-tests.py', 0)], '/var/tmp/example-lane/rr/queue-X-gaterow.sh')}), BLOBS92, {}, VT)[0] == 'RAN-GREEN-AFTER')
kept = [n for n in (n1, n2) if N.need_state(n, ROWS92, BLOBS92, {}, VT)[0] not in ('LIVE', 'RAN-GREEN-AFTER', 'EXPIRED-PENDING')]
c92 = N.build_calls(86192, 'unowned', kept + [M('R: no job log at this head')], None)
check('(1) the reader emits exactly the gaterow call for the script, nothing for the covered need',
      [c for c, _, _ in c92] == ["L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate 86192 $H nxgr86192n 1 'scripts/check-chat-tests.py'"] and C1 in c92[0][1] and C2 not in c92[0][1])
check('    the parsed block holds exactly the signer\'s three reason lines', b92['reasons'] == ['R: no job log at this head', C1, C2])
# (3) the de-dup must fail closed on the label: a matcher loosened to the script path or to the kind marks it covered
loose_script = lambda n, script, blob, labels=(): n['key'] in blob or any(n['key'] in l for l, _ in labels)
loose_kind = lambda n, script, blob, labels=(): n['kind'] in ('gate', 'notarm', 'selftest') and bool(labels)
real = N.answers
try:
    states = []
    for lo in (loose_script, loose_kind):
        N.answers = lo
        states.append(N.need_state(n1, ROWS92, BLOBS92, {}, VT)[0])
finally:
    N.answers = real
check('(3) loosened to script or to kind, the T:chat-tests-full row WOULD count as covering it (so (2) is the check that catches that loosening)',
      states == ['RAN-GREEN-AFTER', 'RAN-GREEN-AFTER'])

print('# merge-tree first: a real conflict is REBASE FIRST and no rows (local git remote, as test_prtrack)')
rd = tempfile.mkdtemp(prefix='n2r-mt-'); rem = os.path.join(rd, 'remote.git'); wk = os.path.join(rd, 'work')
env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@x', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@x')
g = lambda *a: subprocess.run(['git', '-C', wk] + list(a), capture_output=True, text=True, env=env)
subprocess.run(['git', 'init', '-q', '--bare', rem]); subprocess.run(['git', 'init', '-q', '-b', 'main', wk])
os.makedirs(os.path.join(wk, 'backend/crates/sso-dir/src')); os.makedirs(os.path.join(wk, 'backend/crates/sso-dir/tests'))
open(os.path.join(wk, 'backend/crates/sso-dir/Cargo.toml'), 'w').write('[package]\nname = "sample_project-sso"\nversion = "0.1.0"\n')
open(os.path.join(wk, 'backend/crates/sso-dir/src/lib.rs'), 'w').write('a\nb\nc\n'); open(os.path.join(wk, 'f.txt'), 'w').write('a\nb\nc\n')
g('add', '.'); g('commit', '-qm', 'base')
g('checkout', '-qb', 'pr1'); open(os.path.join(wk, 'f.txt'), 'w').write('a\nB1\nc\n'); g('commit', '-qam', 'pr1')
g('checkout', '-q', 'main'); g('checkout', '-qb', 'pr2'); open(os.path.join(wk, 'backend/crates/sso-dir/tests/t_one.rs'), 'w').write('x\n')
open(os.path.join(wk, 'backend/crates/sso-dir/src/lib.rs'), 'w').write('a\nb\nc\nd\n'); g('add', '.'); g('commit', '-qm', 'pr2')
g('checkout', '-q', 'main'); open(os.path.join(wk, 'f.txt'), 'w').write('a\nMAIN\nc\n'); g('commit', '-qam', 'main moves')
g('push', '-q', rem, 'main', 'pr1:refs/pull/1/head', 'pr2:refs/pull/2/head')
h1, h2 = g('rev-parse', 'pr1').stdout.strip(), g('rev-parse', 'pr2').stdout.strip()
mtd = os.path.join(rd, 'mt.git'); rr = tempfile.mkdtemp(prefix='n2r-rr2-'); db = os.path.join(rr, 'none.db')
blk = lambda h, rs: {'t': 100, 'pr': 0, 'h8': h[:8], 'base': 'main', 'verdict': 'REFUSE', 'skipped': False, 'reasons': rs, 'fgm': [], 'more': False}
UTS = 'T: unit backend/crates/sso-dir: no green step at this head ran a test of it'
CKS = 'T: unit backend/crates/sso-dir: a .rs file changed and no green clippy step at this head lints it (one `cargo clippy -p <its package> --all-targets -- -D warnings` step)'
o1, t1 = N.run_pr(rec(pr=1, head=h1[:8]), blk(h1, [G2, A_TL]), mtd, rem, rr, db)
check('conflict: "REBASE FIRST onto main: conflict in f.txt" and no CALL line', any(l.strip() == 'REBASE FIRST onto main: conflict in f.txt   (no rows proposed)' for l in o1)
      and not any('CALL' in l for l in o1) and t1['rebase'] == 1)
o2, t2 = N.run_pr(rec(pr=2, head=h2[:8]), blk(h2, [UTS, CKS, A_TL, UT_CHAT]), mtd, rem, rr, db)
base40 = g('rev-parse', 'main').stdout.strip()
check('clean: merge-tree says clean, the head is printed whole', any('merge-tree onto main: clean' in l for l in o2) and ('  H=' + h2) in o2)
check('clean: the package is read from Cargo.toml AT THE HEAD (dir sso-dir, package sample_project-sso)',
      any("'T:clippy-sample_project-sso|cargo clippy --locked -p sample_project-sso --all-targets -- -D warnings'" in l for l in o2))
check('clean: the unit row runs the changed test file of the change (diff against the base tip)',
      any('--test t_one -- --test-threads=1' in l and '-p sample_project-sso' in l for l in o2))
check('clean: ltl is given the base tip', any(l.strip().startswith('CALL ( ltl 2 $H l4tl2n %s ' % base40) for l in o2))
check('clean: the unmapped reason is listed, the tallies count it', any(l.startswith('  UNMAPPED: T: unit chat') for l in o2) and t2['unmapped'] == 1)
o3, t3 = N.run_pr(rec(pr=3, head='cc61c6f5'), blk('cc61c6f5' + '0' * 32, [G2]), mtd, rem, rr, db)
check('a failed check says so and still proposes rows (with placeholders, never a guessed sha)', any('CHECK FAILED' in l for l in o3) and any('CALL ( gated 3 $H <base40>' in l for l in o3))
rx = tempfile.mkdtemp(prefix='n2r-rrx-'); os.makedirs(os.path.join(rx, 'wait-expired'))
open(os.path.join(rx, 'wait-expired', 'gated2g1-%s.call' % h2[:8]), 'w').write("gated 2 %s %s \\^T:\\(sampleci-mcp\\\\\\[mcp-server\\\\\\]\\)\\$ 2g1 \n" % (h2, B40))
o5, t5 = N.run_pr(rec(pr=2, head=h2[:8]), blk(h2, [G2, CKS]), mtd, rem, rx, db)
check('a row the re-placer still holds (wait-expired .call, 4-h wait ran out) gets NO new call; the other need still does (lane 4\'s #85505 case)',
      any(l.startswith('  NO CALL (EXPIRED-PENDING gated2g1)') for l in o5) and not any('CALL ( gated' in l for l in o5) and any('CALL ( rowsr 2 $H l4ck2n' in l for l in o5))
os.rename(os.path.join(rx, 'wait-expired', 'gated2g1-%s.call' % h2[:8]), os.path.join(rx, 'wait-expired', 'gated2g1-%s.call.replaced-20261210T0000Z' % h2[:8]))
o6, _ = N.run_pr(rec(pr=2, head=h2[:8]), blk(h2, [G2]), mtd, rem, rx, db)
check('once re-placed and not running, it is proposed again, marked as expired before', any('CALL ( gated 2 $H' in l for l in o6) and any('[before: EXPIRED gated2g1]' in l for l in o6))
o4, _ = N.run_pr(rec(pr=2, head='99999999'), blk('99999999', [G2]), mtd, rem, rr, db)
check('a head that moved since pr-track: skipped, no call', any('HEAD MOVED' in l for l in o4) and not any('CALL' in l for l in o4))

print('# the whole dry run: pr-track file in, text out; nothing written')
trk = os.path.join(rr, 'latest.jsonl')
open(trk, 'w').write(json.dumps({'t': 1796890000}) + '\n' + ''.join(json.dumps(x) + '\n' for x in [rec(pr=2, head=h2[:8]), rec(pr=1, head=h1[:8]), rec(pr=5, stage='HELD', flag='')]))
lg = os.path.join(rr, 'signer.log')
open(lg, 'w').write('== 2026-12-10T07:05:56Z round 9 ready: 1 2\n#1 %s base=main REFUSE\n   %s\n#2 %s base=main REFUSE\n   %s\n   %s\n#2 %s base=main REFUSE SKIPPED-UNCHANGED\n   S: unchanged since x: its reasons then:\n   C: CI NONE\n'
                    % (h1[:8], G2, h2[:8], CKS, UT_CHAT, h2[:8]))
before = sorted(os.listdir(rr))
out, tot = N.dry_run(trk, lg, mtd, rem, rr, db, {}, 1796890100, live=lambda *a: [])
check('summary: 2 considered, 1 rebase-first, 1 rowsr call, 1 unmapped', tot['considered'] == 2 and tot['rebase'] == 1 and tot['calls'] == {'rowsr': 1} and tot['unmapped'] == 1
      and out[-1].startswith('SUMMARY: PRs considered 2; rebase-first 1; calls rowsr 1;'))
check('the dry run writes nothing in rr/ (read only)', sorted(os.listdir(rr)) == before)
out2, tot2 = N.dry_run(trk, lg, mtd, rem, rr, db, {}, 1796890100, live=lambda pr, h8, rr: ['l4gr2n #2'] if pr == 2 else [])
check('a PR with a waiter now is skipped as waiting (no duplicate)', tot2['considered'] == 1 and any(l.startswith('skipped #2: waiting/running now') for l in out2))
check('main refuses an --mt-dir under the state dir', N.main(['--mt-dir', os.path.join(N.STATE, 'pr-track', 'x.git')]) == 2)

print('%d failed' % bad if bad else 'all passed')
sys.exit(1 if bad else 0)
