#!/bin/bash
# test-signer-qhold.sh (XO 2 Dec 18:5xZ): a PR the signer queues BEHIND others gets train-hold before the append; one that
# is next in order (empty queue) goes in unheld; a label that cannot be added leaves it unqueued; the main path calls it.
# SIGNER= overrides (mutant runs). Exit 0 = PASS.
set -u; SIGNER=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}
python3 -I - "$SIGNER" <<'PY'
import importlib.util, sys, tempfile, os
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
for fn in ('needs_hold', 'queue_with_hold'):
    if not hasattr(m, fn): print('FAIL signer has no ' + fn); sys.exit(1)
T = tempfile.mkdtemp(); q = T + '/automerge-queue.txt'; qi = T + '/automerge-queue-int.txt'; calls = []; order = []
class FakeQ:
    @staticmethod
    def edit(path, op, line):
        order.append('append'); open(path, 'a').write(line + '\n')
m.QEDIT = FakeQ
def gh_ok(cmd, **kw): calls.append(cmd); order.append('label'); return 0, ''
def gh_bad(cmd, **kw): calls.append(cmd); order.append('label'); return 1, 'HTTP 502'
# 0 (L9 LANDING-38-SIGNER) the LIVE rule since XO GO 5 Dec: HOLD_NO_UNION_BEHIND = False (the merge loop refuses "not its
#   turn"), so a PR queued behind others is appended with NO label and no gh call. Arms 1 and 3 below test the DORMANT label
#   path, which still exists in the code behind that flag, so they run with the flag forced on (restored after).
ok('the live flag is off (queue order kept by the merge loop, XO GO 5 Dec)', getattr(m, 'HOLD_NO_UNION_BEHIND', None) is False)
calls.clear(); order.clear(); open(q, 'w').write('15356 ' + 'a'*40 + ' main\n15283 ' + 'b'*40 + ' main\n')
r = m.queue_with_hold(q, '15377 ' + 'z'*40 + ' main', 15377, gh_ok)
ok('flag off: a PR behind others is queued with no label and no gh call', r[0] is True and not calls and '15377 ' in open(q).read())
_live_flag = m.HOLD_NO_UNION_BEHIND; m.HOLD_NO_UNION_BEHIND = True
# 1 behind others: labelled, then appended, label first (dormant path, flag forced on)
calls.clear(); order.clear()
open(q, 'w').write('15356 ' + 'a'*40 + ' main\n15283 ' + 'b'*40 + ' main\n')
r = m.queue_with_hold(q, '15378 ' + 'c'*40 + ' main', 15378, gh_ok)
ok('a PR queued behind others is queued', r[0] is True)
ok('...and carries train-hold (gh pr edit --add-label train-hold on that PR)', any(c[:4] == ['gh', 'pr', 'edit', '15378'] and 'train-hold' in c for c in calls))
ok('...added BEFORE the append (no unheld window)', order[:2] == ['label', 'append'])
ok('...and the line is in the queue', '15378 ' in open(q).read())
# 2 next in order (empty queue or only comments): no label
calls.clear(); order.clear(); open(q, 'w').write('# header\n')
r = m.queue_with_hold(q, '15400 ' + 'd'*40 + ' main', 15400, gh_ok)
ok('a PR that is next in order goes in unheld', r[0] is True and not calls)
# 3 label fails: not queued
calls.clear(); order.clear(); open(q, 'w').write('15356 ' + 'a'*40 + ' main\n')
r = m.queue_with_hold(q, '15401 ' + 'e'*40 + ' main', 15401, gh_bad)
ok('a label that cannot be added leaves it unqueued (fail closed)', r[0] is False and '15401 ' not in open(q).read() and 'train-hold' in r[1])
m.HOLD_NO_UNION_BEHIND = _live_flag   # back to the live value for the arms below
# 4 its own stale line only (re-queue of the same PR): not "behind others"
calls.clear(); open(q, 'w').write('15402 ' + 'f'*40 + ' main\n')
r = m.queue_with_hold(q, '15402 ' + 'g'*40 + ' main', 15402, gh_ok)
ok('its own older line does not count as others', r[0] is True and not calls)
# 5 review HIGH-1: a re-sign of a PR already queued (the lifted front PR) is never re-labelled
calls.clear(); open(q, 'w').write('15356 ' + 'a'*40 + ' main\n15283 ' + 'b'*40 + ' main\n')
r = m.queue_with_hold(q, '15356 ' + 'a'*40 + ' main', 15356, gh_ok)
ok('a re-sign of the queued front PR makes no gh call (no re-hold)', not calls)
calls.clear(); r = m.queue_with_hold(q, '15283 ' + 'b'*40 + ' main', 15283, gh_ok)
ok('a re-sign of a PR already behind others makes no gh call either', not calls)
# 6 review MED-3: the int queue has no lifter, so it gets no label
calls.clear(); open(qi, 'w').write('15354 ' + 'a'*40 + ' integration/ExampleOrg-agents\n')
r = m.queue_with_hold(qi, '15358 ' + 'h'*40 + ' integration/ExampleOrg-agents', 15358, gh_ok)
ok('the int queue is never labelled (no lifter runs there)', r[0] is True and not calls)
src = open(sys.argv[1]).read()
ok('the signer main path queues through queue_with_hold (no bare append left)', 'queue_with_hold(q, line, p, sh)' in src and src.count("QEDIT.edit(q, 'append', line)") == 1)
print('test-signer-qhold: ' + ('PASS' if not bad else f'FAIL ({bad})')); sys.exit(1 if bad else 0)
PY
