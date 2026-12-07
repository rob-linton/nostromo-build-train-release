#!/usr/bin/env python3
"""Tests for v3ctl.py's wholecrate_read: the record of rr/wholecrate-due.py read against the XO's two conditions for `on`."""
import os
import sys
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'bin'))
sys.path.insert(0, os.path.join(HERE, '..', 'lib'))
import v3ctl  # noqa: E402

A, B, C = 'a' * 40, 'b' * 40, 'c' * 40
NOW = 100000


def ans(t, pr, head, due, key=None, **kw):
    l = {'t': t, 'pr': str(pr), 'head': head, 'key': key or head + ':main', 'due': due, 'early': kw.pop('early', None), 'why': kw.pop('why', '')}
    l.update(kw)
    return l


def call(t, pr, head, a, asked=True, reused=False, ms=6000):
    return {'t': t, 'pr': str(pr), 'h8': head[:8], 'a': a, 'ms': ms, 'asked': asked, **({'reused': True} if reused else {})}


class Read(unittest.TestCase):
    def read(self, rec, calls=(), signed=None, moved=None, since=0, bases=None):
        return v3ctl.wholecrate_read(list(rec), list(calls), since, NOW, signed, moved, bases)

    def test_condition_one_one_due_launch_per_commit(self):
        r = self.read([ans(10, 1, A, True, would_launch=True), ans(20, 2, B, True, would_launch=True), ans(30, 1, A, True)])
        self.assertEqual((r['due']['commits'], r['due']['launches'], r['due']['more_than_one']), (2, 2, []))
        # the same commit due twice with the SAME base is the fault the condition is for; a retargeted base is shown as such
        r = self.read([ans(10, 1, A, True, would_launch=True), ans(40, 1, A, True, key=A + ':main', would_launch=True)])
        self.assertEqual([(x['pr'], x['retargeted']) for x in r['due']['more_than_one']], [('1', False)])
        r = self.read([ans(10, 1, A, True, would_launch=True), ans(40, 1, A, True, key=A + ':integration', would_launch=True)])
        self.assertEqual([(x['pr'], x['retargeted']) for x in r['due']['more_than_one']], [('1', True)])

    def test_condition_two_what_happened_after_a_commit_was_due(self):
        rec = [ans(10, 1, A, True, would_launch=True), ans(10, 2, B, True, would_launch=True), ans(10, 3, C, True, would_launch=True),
               ans(10, 4, 'd' * 40, True, would_launch=True),
               ans(50, 2, B, False, other=1, why='other refusal(s): CLIPPY: no green clippy step'),      # refused for another reason after it was due
               ans(60, 4, 'd' * 40, False, running=1, why='still running: x.log')]                      # a row still running is not "another reason"
        r = self.read(rec, signed={('1', A): 70, ('2', B): 90}, moved={('3', C): 80})
        self.assertEqual(r['after_due']['outcome'], {'signed at that head': 1, 'refused for another reason after it was due': 1,
                                                     'head replaced before it was signed (the run would have been wasted)': 1,
                                                     'still waiting (not signed, not replaced)': 1})
        self.assertEqual([(x['pr'], x['at']) for x in r['after_due']['refused_after']], [('2', 50)])
        # a sign BEFORE the commit was due (an earlier head state) does not count as signed after
        r = self.read([ans(100, 1, A, True, would_launch=True)], signed={('1', A): 50})
        self.assertEqual(r['after_due']['outcome'], {'still waiting (not signed, not replaced)': 1})
        # a red after due, and a disagreement after due, both count as refused
        r = self.read([ans(10, 1, A, True, would_launch=True), ans(20, 1, A, False, red=1), ans(10, 2, B, True, would_launch=True),
                       ans(20, 2, B, False, why='DISAGREE: the class says due, the fields say not due (x)')])
        self.assertEqual(r['after_due']['outcome'], {'refused for another reason after it was due': 2})

    def test_main_based_and_chat_based_commits_are_counted_apart(self):
        rec = [ans(10, 1, A, True, key=A + ':integration/ExampleOrg-agents', would_launch=True),
               ans(10, 2, B, None, key=B + ':main', fail_n=1), ans(20, 2, B, None, key=B + ':main', fail_n=2),
               ans(10, 3, C, False, key=C + ':main', other=1), {'t': 10, 'pr': '4', 'head': 'd' * 40, 'key': None, 'due': None, 'early': None, 'why': 'x', 'fail_n': 1},
               {'t': 11, 'pr': '1', 'head': A, 'key': A + ':integration/ExampleOrg-agents', 'event': 'launched', 'after_due': True, 'hand': False}]
        r = self.read(rec)
        # an answer from the list with no call has no key: its base comes from the change's own record
        r2 = self.read(rec, bases={'4': 'main', '9': 'x'})
        self.assertEqual(r2['by_base']['main'], {'due_commits': 0, 'failed_look_commits': 2, 'answered_commits': 3})
        self.assertNotIn('(base not known)', r2['by_base'])
        self.assertEqual(r['by_base'], {'(base not known)': {'due_commits': 0, 'failed_look_commits': 1, 'answered_commits': 1},
                                        'integration/ExampleOrg-agents': {'due_commits': 1, 'failed_look_commits': 0, 'answered_commits': 1},
                                        'main': {'due_commits': 0, 'failed_look_commits': 1, 'answered_commits': 2}})

    def test_failed_looks_by_commit(self):
        rec = [ans(t, 1, A, None, fail_n=n) for t, n in ((10, 1), (20, 2), (30, 3), (40, 4))] + [ans(10, 2, B, None, fail_n=1)]
        r = self.read(rec)
        self.assertEqual((r['failed_looks']['commits'], r['failed_looks']['three_or_more']), (2, [{'pr': '1', 'head': A, 'n': 4}]))

    def test_questions_are_counted_by_kind(self):
        calls = [call(NOW - 10, 1, A, 'NOT-DUE', asked=False), call(NOW - 20, 1, A, 'NOT-DUE', asked=False, reused=True),
                 call(NOW - 30, 2, B, 'DUE', ms=5000), call(NOW - 40, 3, C, 'NO-LOOK', ms=9000), call(NOW - 7200, 3, C, 'NOT-DUE', ms=7000)]
        r = self.read([], calls)
        self.assertEqual((r['calls']['total'], r['calls']['asked'], r['calls']['reused'], r['calls']['no_call'], r['calls']['commits']), (5, 3, 1, 1, 3))
        self.assertEqual((r['calls']['asked_ms_median'], r['last_hour']['total'], r['last_hour']['asked']), (7000, 4, 2))
        self.assertEqual(self.read([], calls, since=NOW - 3600)['calls']['total'], 4)       # the window is honoured

    def test_launch_reports_and_the_two_definitions(self):
        rec = [ans(10, 1, A, False, early=True, running=1), ans(100, 1, A, True, early=True, would_launch=True),
               {'t': 101, 'pr': '1', 'head': A, 'key': A + ':main', 'event': 'launched', 'after_due': True, 'hand': False},
               {'t': 5, 'pr': '1', 'head': A, 'key': A + ':main', 'event': 'launched-today', 'after_due': False, 'hand': False},
               {'t': 200, 'pr': '9', 'head': B, 'key': B + ':?', 'event': 'launched', 'after_due': False, 'hand': True},
               {'t': 300, 'pr': '1', 'head': A, 'key': A + ':main', 'event': 'void', 'launched_at': 101},
               ans(10, 2, C, False, early=True, running=2)]                                # early, never due, then its head moved
        r = self.read(rec, moved={('2', C): 400})
        self.assertEqual(r['launches'], {'after_due': 1, 'hand_or_fallback': 1, 'today_early': 1, 'voided': 1})
        self.assertEqual((r['early']['commits_early'], r['early']['became_due'], r['early']['lead_s_median'], r['early']['early_never_due'],
                          r['early']['early_then_replaced']), (2, 1, 90, 1, 1))


if __name__ == '__main__':
    unittest.main()
