#!/usr/bin/env python3
"""Tests for v3ctl.py's shadow_condition and pair_installed: the shadow part of the switch-on condition, judged on the
installed pair (engine and picker as they are now) and on nothing older."""
import os
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'bin'))
sys.path.insert(0, os.path.join(HERE, '..', 'lib'))
import v3ctl  # noqa: E402

PAIR = 1_000_000            # the pair was complete at this second
NOW = PAIR + 7300           # two hours and 100 s later
PACE = 'HOLD: PACE: worker_a(1 start(s) in the last 120s): no start anywhere'
TL = 'HOLD: TL-CAP: worker_a(5/5) worker_b(5/5): every host already runs its check-tests-lane rows'
LH = 'HOLD: LOAD-HOLD: worker_a(load5 97.1 over 96)'


def row(t, rc=4, reason=PACE, v3=None, same=True, hint='l4x15000 #85000', handed=True):
    return {'t': t, 'hint': hint, 'same': same, 'enq_handed': handed,
            'bash': {'rc': rc, 'out': 'HOLD' if rc else 'f', 'reason': '' if rc == 0 else reason},
            'v3': {'rc': rc, 'out': 'HOLD' if rc else 'f', 'reason': '' if rc == 0 else (reason if v3 is None else v3)}}


def good(n=400, first=PAIR + 40, last=NOW - 20):
    """A clean two hours on the pair: holds every few seconds, a pick, a union call, a TL-CAP refusal and a load hold."""
    step = (last - first) / (n - 1)
    rows = [row(int(first + i * step)) for i in range(n)]
    rows[5] = row(rows[5]['t'], rc=0)
    rows[6] = row(rows[6]['t'], hint='queue-X-l9union.sh 15900')
    rows[7] = row(rows[7]['t'], reason=TL)
    rows[8] = row(rows[8]['t'], reason=LH)
    return rows


class Condition(unittest.TestCase):
    def need(self, rows, t_pair=PAIR, now=NOW):
        return v3ctl.shadow_condition(rows, t_pair, now)[2]

    def test_clean_two_hours_is_met(self):
        start, pr, need = v3ctl.shadow_condition(good(), PAIR, NOW)
        self.assertEqual(need, [])
        self.assertEqual(start, PAIR + 40)          # counted from the first handed call, not from the install second
        self.assertEqual(len(pr), 400)

    def test_differences_before_the_pair_are_not_judged(self):
        old = [row(PAIR - 9000 + i * 60, same=(i % 7 != 0)) for i in range(100)]      # another engine or picker file
        self.assertEqual(self.need(old + good()), [])

    def test_old_rows_cannot_supply_what_the_pair_lacks(self):
        old = [row(PAIR - 500, rc=0), row(PAIR - 400, hint='queue-X-l9union.sh 1'), row(PAIR - 300, reason=TL), row(PAIR - 200, reason=LH)]
        rows = [r for r in good() if r['bash']['rc'] != 0 and 'l9union' not in r['hint'] and r['bash']['reason'] == PACE]
        need = self.need(old + rows)
        self.assertEqual(need, ['at least one pick compared', 'a union call compared', 'a refusal at TL-CAP compared', 'a hold at the load hold compared'])

    def test_one_difference_of_any_class_on_the_pair_blocks(self):
        rows = good()
        rows[200] = row(rows[200]['t'], same=False)
        rows[200]['loads'] = {'bash': {'worker_a': 70.0}, 'v3': {'worker_a': 70.4}}       # what the view calls "timing": blocks all the same
        self.assertEqual(self.need(rows), ['1 difference(s) on the installed pair (a difference of any class blocks)'])

    def test_under_two_hours_since_the_first_handed_call(self):
        need = self.need(good(last=PAIR + 7100), now=PAIR + 7120)
        self.assertEqual(len(need), 1)
        self.assertTrue(need[0].startswith('2 h of shadow on the installed pair (have 1.97 h'), need)
        self.assertEqual(self.need(good(last=PAIR + 7230), now=PAIR + 7240), [])           # 7,200 s after the first handed call (PAIR + 40)
        self.assertNotEqual(self.need(good(last=PAIR + 7230), now=PAIR + 7239), [])        # one second short

    def test_count_starts_at_the_first_handed_call(self):
        # calls that began on the previous picker file arrive after the install second with no handed list: not counted,
        # and a difference among them is not the pair's
        early = [row(PAIR + 5, handed=False, same=False), row(PAIR + 20, handed=False)]
        start, pr, need = v3ctl.shadow_condition(early + good(), PAIR, NOW)
        self.assertEqual((start, len(pr), need), (PAIR + 40, 400, []))

    def test_no_handed_call_counts_from_the_install_second(self):
        rows = [row(r['t'], r['bash']['rc'], r['bash']['reason'], hint=r['hint'], handed=False) for r in good()]
        start, pr, need = v3ctl.shadow_condition(rows, PAIR, NOW)
        self.assertEqual((start, need), (PAIR, []))

    def test_shadow_stopped_comparing(self):
        need = self.need(good(last=NOW - 400))
        self.assertEqual(need, ['a compared call in the last 5 minutes (the shadow has stopped comparing)'])

    def test_too_few_calls(self):
        need = self.need(good(n=120))
        self.assertEqual(need, ['300 compared calls on the installed pair (have 120)'])

    def test_load_hold_missing_is_the_single_waivable_line(self):
        rows = [r for r in good() if r['bash']['reason'] != LH]
        need = self.need(rows)
        self.assertEqual(need, ['a hold at the load hold compared'])     # the exact words install-engine.sh's waiver matches

    def test_a_kind_counts_only_when_both_sides_name_it(self):
        rows = good()
        rows[7] = row(rows[7]['t'], reason=TL, v3=PACE)                  # the logged bash reason can be another call's line
        self.assertEqual(self.need(rows), ['a refusal at TL-CAP compared'])

    def test_install_time_unreadable(self):
        start, pr, need = v3ctl.shadow_condition(good(), None, NOW)
        self.assertEqual(pr, [])
        self.assertEqual(len(need), 1)
        self.assertIn('could not be read', need[0])

    def test_no_rows_at_all(self):
        need = self.need([])
        self.assertIn('a compared call in the last 5 minutes (the shadow has stopped comparing)', need)
        self.assertTrue(any(n.startswith('2 h of shadow') for n in self.need([], now=PAIR + 10)))


class PairInstalled(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.pin, self.picker = os.path.join(self.d, 'PINNED'), os.path.join(self.d, 'slotpick.sh')
        self.keep = {k: os.environ.get(k) for k in ('SCHED_V3_PINNED', 'SCHED_V3_PICKER')}
        os.environ['SCHED_V3_PINNED'], os.environ['SCHED_V3_PICKER'] = self.pin, self.picker

    def tearDown(self):
        for k, v in self.keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_later_of_engine_and_picker(self):
        open(self.picker, 'w').write('#!/bin/bash\n')
        ct = int(os.stat(self.picker).st_ctime)
        open(self.pin, 'w').write('abc commit 31c8d07 installed 2026-12-07T04:25:03Z\n')        # engine long before the picker file
        self.assertEqual(v3ctl.pair_installed(), ct)
        open(self.pin, 'w').write('abc commit 31c8d07 installed 2099-01-01T00:00:00Z\n')        # engine after the picker file
        self.assertEqual(v3ctl.pair_installed(), 4070908800)

    def test_unreadable_is_none(self):
        self.assertIsNone(v3ctl.pair_installed())                       # neither file
        open(self.pin, 'w').write('abc installed not-a-time\n')
        open(self.picker, 'w').write('x')
        self.assertIsNone(v3ctl.pair_installed())
        open(self.pin, 'w').write('')
        self.assertIsNone(v3ctl.pair_installed())


if __name__ == '__main__':
    unittest.main()
