#!/usr/bin/env python3
"""shadow-tie.py: the second way a shadowed PICK can differ with no rule difference (found 6 Dec 16:59Z).
Two launches enqueued in the same second, same class; the picker breaks the tie by id. The bash picker starts the first
and drops its line; the shadow REBUILDS that caller's enqueue time as the picker's `now` minus the head's wait, and those
two were read from the clock a moment apart (rr/slotpick.sh lines 237 and 246). One second late, and the caller loses the
tie. Here, through the engine's pure decision function: the true enqueue time gives a start, one second later gives WAIT
behind the other launch; and when the engine DECIDES it reads the caller's real line, so the question does not arise."""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from test_decide import run, host, wline, NOW, NOPACE  # noqa: E402

CLASSES = {'class-release.txt': '', 'class-members.txt': '85920\n85849\n', 'class-onething.txt': ''}
ME, OTHER = 'l3c85920 #85920|1193608', 'l3cl85849 #85849|3567501'
E = 117          # both were enqueued 117 s before the pick


def shadow(enq_ago, with_my_line=False):
    wf = wline(OTHER, 2, E, seen_ago=1, hint='l3cl85849 #85849') + '\n'
    if with_my_line:
        wf = wline(ME, 2, E, seen_ago=30, hint='l3c85920 #85920') + '\n' + wf
    env = dict(NOPACE, SLOTPICK_WAITER_ID=ME, SLOTPICK_TAGHINT='l3c85920 #85920', SLOTPICK_HOLD_OK='1', SLOTPICK_WAITER_PID='778')
    kw = {'ordered': True, 'class_files': CLASSES}
    if enq_ago is not None:
        kw['shadow_enq'] = NOW - enq_ago
    return run(['b', 'c'], host({'b': 0, 'c': 1}), None, env, inp_kw=kw, lk_kw={'waiters': wf}, alive=('778',))


class Tie(unittest.TestCase):
    def test_the_true_enqueue_second_wins_the_tie_by_id(self):
        d = shadow(E)
        self.assertEqual(d.rc, 0)                      # as the bash picker answered at 16:59:10Z (slot k)

    def test_one_second_late_loses_it(self):
        d = shadow(E - 1)                              # rebuilt as now - (wait computed a second earlier)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertIn('WAIT: head is l3cl85849 #85849|3567501 (class 2, waiting 117s)', ' '.join(d.says()))

    def test_deciding_reads_the_caller_s_own_line(self):
        d = shadow(None, with_my_line=True)            # no rebuilding: the line is in the waiter file with its real time
        self.assertEqual(d.rc, 0)


if __name__ == '__main__':
    unittest.main()
