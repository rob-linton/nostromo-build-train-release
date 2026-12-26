"""Usage: test_one_check_read.py <the patched autosign-l9.py>. ci_from_read against lane 6's real grader; no network."""
import importlib.util, json, subprocess, sys, time
sys.argv, path = ['x'], sys.argv[1]
s = importlib.util.spec_from_file_location('signer', path); A = importlib.util.module_from_spec(s); s.loader.exec_module(A)
asked = []; real = A.sh
def sh(cmd, inp=None, t=200): asked.append(cmd); return real(cmd, inp, t)
A.sh = sh; N = time.time()
ok = lambda n, st='COMPLETED', c='SUCCESS': {'name': n, 'status': st, 'conclusion': c, 'workflowName': 'CI', 'startedAt': '2026-12-26T01:00:00Z'}
post = lambda n, s: {'context': n, 'state': s, 'createdAt': '2026-12-26T01:00:00Z'}
G = lambda r: subprocess.run(['python3', A.RR + '/ci-grade.py'], input=json.dumps({'statusCheckRollup': r}), capture_output=True, text=True).stdout.strip().splitlines()[-1]
bad = 0
def eq(a, b, what):
    global bad
    if a != b: bad += 1; print('FAIL', what, repr(a), repr(b))
for what, r, want in (('none', [], 'NONE'), ('green', [ok('a'), post('b', 'SUCCESS')], 'GREEN'), ('red', [ok('a', c='FAILURE'), ok('b')], 'RED:CI/a'), ('running', [ok('a', 'IN_PROGRESS', ''), ok('b')], 'PENDING'), ('own status only', [post('sampleci-train', 'PENDING')], 'NONE')):
    eq(A.ci_from_read({'statusCheckRollup': r}, N - 5), want, what); eq(G(r), want, what + ' (the grader itself)')
R = {'statusCheckRollup': [ok('a')]}
eq(A.ci_from_read(R, N - 299, N), 'GREEN', 'just fresh')
for what, m, t in (('too old', R, N - 301), ('no time', R, None), ('a time to come', R, N + 9), ('no field', {}, N), ('no answer', None, N), ('null', {'statusCheckRollup': None}, N), ('a full page', {'statusCheckRollup': [ok(str(i)) for i in range(100)]}, N)):
    eq(A.ci_from_read(m, t, N), None, what)
A.sh = lambda *a, **k: (0, 'COULD-NOT-READ\n'); eq(A.ci_from_read(R, N, N), None, 'the grader could not read'); A.sh = lambda *a, **k: (124, ''); eq(A.ci_from_read(R, N, N), None, 'the grader hung')
eq([c for c in asked if 'gh' in c[0]], [], 'no GitHub request')
print('OK' if not bad else f'{bad} failed'); sys.exit(bool(bad))
