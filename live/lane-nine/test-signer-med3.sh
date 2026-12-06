#!/bin/bash
# test-signer-med3.sh: keep_signed() + withdraw() (XO MED-3). An AUTOSIGN head that now refuses is withdrawn; a hand-signed
# head is withdrawn on ANY refuse too (XO 2 Dec 08:04, #85063: a hand receipt never outranks the signer's latest round); a
# signed head with no reason stays; the withdraw targets the PR's own queue (main as well as int). Exit 0 = PASS.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
python3 -I - /var/tmp/lane-nine/autosign-l9.py "$T" <<'PY'
import importlib.util, sys, os
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
T = sys.argv[2]; m.OK = T; A, B, C = 'a' * 40, 'b' * 40, 'c' * 40
open(os.path.join(T, A), 'w').write('#1 ' + A + ' x AUTOSIGN-L9: ...\n'); open(os.path.join(T, B), 'w').write('#2 ' + B + ' x L9 HAND-SIGN INHERITED\n')
q = os.path.join(T, 'q'); bad = 0
def ok(name, cond):
    global bad; print(('PASS ' if cond else 'FAIL ') + name); bad += not cond
ok('auto receipt, signer agrees -> keep', m.keep_signed(A, []))
ok('auto receipt, base moved, new gated row missing -> withdraw', not m.keep_signed(A, ['G: gated row x[y] has no rc-0 step at this head (missing)']))
ok('auto receipt, any other refuse (CI red) -> withdraw', not m.keep_signed(A, ['C: CI RED']))
ok('hand receipt, non-gated refuse (red row at its head) -> withdraw (XO 08:04)', not m.keep_signed(B, ['R: T:x newest rc=101']))
ok('hand receipt, gated set grew (row missing) -> withdraw', not m.keep_signed(B, ['G: gated row x[y] has no rc-0 step at this head (missing)']))
ok('hand receipt, RED gated row after the receipt (#85063 shape) -> withdraw (XO 08:04)', not m.keep_signed(B, ['G: gated row x[y] has no rc-0 step at this head (red rc=100)']))
ok('hand receipt, signer agrees -> keep', m.keep_signed(B, []))
ok('hand receipt, gated set cannot be computed -> withdraw', not m.keep_signed(B, ['G: cannot compute the gated rows (fetch rc=1 merge-base rc=0 gated-rows rc=1): refuse']))
ok('no receipt -> not kept', not m.keep_signed(C, []))
open(q, 'w').write(f'1 {A} integration/ExampleOrg-agents\n2 {B} integration/ExampleOrg-agents\n')
ok('withdraw removes exactly that line', m.withdraw(q, '1', A) and open(q).read() == f'2 {B} integration/ExampleOrg-agents\n')
ok('withdraw of an absent line is a no-op', not m.withdraw(q, '1', A))
ok('a main PR withdraws from automerge-queue.txt', m.queue_file('main') == 'automerge-queue.txt')
ok('an int PR withdraws from automerge-queue-int.txt', m.queue_file('integration/ExampleOrg-agents') == 'automerge-queue-int.txt')
mq = os.path.join(T, m.queue_file('main')); open(mq, 'w').write(f'13784 {C} main\n15063 {B} main\n14040 {A} main\n')
ok('#85063 shape: hand-signed main head refused -> its main line removed, the rest kept in order', (not m.keep_signed(B, ['G: gated row x (red rc=1)'])) and m.withdraw(mq, '15063', B) and open(mq).read() == f'13784 {C} main\n14040 {A} main\n')
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo TEST-SIGNER-MED3 PASS || echo TEST-SIGNER-MED3 FAIL; exit $r
