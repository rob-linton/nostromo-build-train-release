#!/usr/bin/env python3
"""Tests for wc_unlisted_sample.py's judging of a DUE answer for an unlisted commit against a later round."""
import importlib.util
import os
import sys
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('wus', os.path.join(HERE, '..', 'bin', 'measure', 'wc_unlisted_sample.py'))
wus = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wus)
A, B, C, D = 'a' * 40, 'b' * 40, 'c' * 40, 'd' * 40


def s(pr, head, a, list_t=100, **kw):
    return dict({'t': 110, 'pr': str(pr), 'head': head, 'a': a, 'list_t': list_t}, **kw)


class Judge(unittest.TestCase):
    def test_a_due_for_an_unlisted_commit_is_judged_only_against_a_later_round(self):
        prev = [s(1, A, 'DUE'), s(2, B, 'NOT-DUE'), s(3, C, 'NO-LOOK')]
        same = {'t': 100, 'judged': ['1 ' + A], 'ready': {}}
        self.assertEqual(wus.judge_pending(prev, same, lambda p, h: self.fail('asked')), [])       # no later round yet: still pending

    def test_listed_by_the_next_round_is_timing(self):
        later = {'t': 700, 'judged': ['1 ' + A], 'ready': {'1 ' + A: A + ':main'}}
        v = wus.judge_pending([s(1, A, 'DUE')], later, lambda p, h: self.fail('asked'))
        self.assertEqual([(x['pr'], x['verdict']) for x in v], [('1', 'timing')])

    def test_not_listed_by_a_later_round_and_still_due_is_a_fault(self):
        later = {'t': 700, 'judged': ['1 ' + A, '2 ' + B], 'ready': {}}
        asks = []
        def asker(p, h):
            asks.append(p)
            return ('DUE', 'k', 'the signer would sign', 6.0) if p == '1' else ('NOT-DUE', None, 'still running: x.log', 6.0)
        v = wus.judge_pending([s(1, A, 'DUE'), s(2, B, 'DUE')], later, asker)
        self.assertEqual([(x['pr'], x['verdict']) for x in v], [('1', 'FAULT'), ('2', 'passed')])
        self.assertEqual(asks, ['1', '2'])                                                          # one fresh question each, no more

    def test_a_head_that_is_no_longer_judged_passed_and_a_verdict_is_given_once(self):
        later = {'t': 700, 'judged': [], 'ready': {}}
        v = wus.judge_pending([s(1, A, 'DUE')], later, lambda p, h: self.fail('asked'))
        self.assertEqual(v[0]['verdict'], 'passed')
        prev = [s(1, A, 'DUE'), {'t': 720, 'pr': '1', 'head': A, 'verdict': 'timing'}]
        self.assertEqual(wus.judge_pending(prev, {'t': 1300, 'judged': ['1 ' + A], 'ready': {}}, lambda p, h: self.fail('asked')), [])
        two = [s(1, A, 'DUE'), s(1, A, 'DUE', list_t=100)]                                          # the same commit sampled twice: one verdict
        self.assertEqual(len(wus.judge_pending(two, {'t': 700, 'judged': ['1 ' + A], 'ready': {'1 ' + A: 'k'}}, None)), 1)


if __name__ == '__main__':
    unittest.main()
