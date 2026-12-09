#!/usr/bin/env python3
"""test_load1.py: the 1-minute start rule (rr/SCHED-V3-LOAD1, docs/LOAD1-RULE.md) through the PURE decision function.
Both halves of every clause; with the file absent or in observe mode every answer, every line said and every effect is
as without the rule.
python3 tests/test_load1.py"""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pick  # noqa: E402
from test_decide import run, host, ledger_lines, NOW  # noqa: E402

ON, OBS = 'mode on\n', 'mode observe\n'
NOGAP = {'SLOTPICK_HOST_GAP_S': '0'}          # no start gap: only the hold is asked. Flat charge 10 for 300 s (defaults)
PICK100 = 'e %d\n' % (NOW - 100)              # worker_a started a row 100 s ago: one charge of 10


def one(load5, load1, rule=None, ledger=PICK100, env=NOGAP, lk=None):
    """One host (worker_a, slot e) with these loads and one recent start."""
    kw = dict(lk or {})
    kw['load1'] = rule
    return run(['e'], host({'e': 0}, load5, load1=load1), None, env, ledger=ledger, lk_kw=kw)


def same(a, b):
    """Two decisions are the same in everything a caller or the ledger can see."""
    return (a.out, a.rc, a.fault, a.effects) == (b.out, b.rc, b.fault, b.effects)


class Params(unittest.TestCase):
    def test_absent_is_none_and_the_defaults(self):
        self.assertIsNone(pick.load1_params(None))
        self.assertEqual(pick.load1_params(''), {'mode': 'observe', 'window': None, 'revert': 92.0})
        self.assertEqual(pick.load1_params('mode on  # why\nwindow 120\nrevert-over 88\n'), {'mode': 'on', 'window': 120, 'revert': 88.0})

    def test_out_of_range_or_unreadable_values_keep_the_default(self):
        for text in ('mode loud\n', '# mode on\n', 'mode\n', 'on\n'):
            self.assertEqual(pick.load1_params(text)['mode'], 'observe', text)
        for text in ('window 29\n', 'window 301\n', 'window x\n', 'window 60.5\n'):
            self.assertIsNone(pick.load1_params(text)['window'], text)
        self.assertEqual(pick.load1_params('window 30\n')['window'], 30)
        self.assertEqual(pick.load1_params('window 300\n')['window'], 300)
        for text in ('revert-over 79.9\n', 'revert-over 96.1\n', 'revert-over hot\n'):
            self.assertEqual(pick.load1_params(text)['revert'], 92.0, text)
        self.assertEqual(pick.load1_params('revert-over 80\n')['revert'], 80.0)
        self.assertEqual(pick.load1_params('revert-over 96\n')['revert'], 96.0)


class QuietHostAfterAnOverload(unittest.TestCase):
    """8 Dec 23:56Z: worker_b at 30% CPU busy, 1-minute load 46, 5-minute load 67 and charges: starts refused."""

    def test_without_the_file_the_five_minute_load_holds_it(self):
        d = one('85.0', '40.0')
        self.assertEqual(d.rc, 4)
        self.assertTrue(any('load5 85.0 + 1 pick(s) x 10 = 95.00 over hold 90' in s for s in d.says()), d.says())
        self.assertNotIn('load1', d.info)

    def test_on_it_starts(self):
        d = one('85.0', '40.0', ON)
        self.assertEqual((d.out, d.rc, d.info['host']), ('e', 0, 'worker_a'))
        self.assertEqual(ledger_lines(d), ['e %d' % NOW])
        i = d.info['load1']
        self.assertEqual((i['mode'], i['ok5'], i['ok1']), ('on', [], ['worker_a']))
        self.assertEqual(i['hosts']['worker_a'], {'load1': 40.0, 'load5': 85.0, 'eff5': 95.0, 'eff1': 50.0, 'gap': False,
                                                  'picks': [[100, 10.0]]})

    def test_observe_answers_as_without_the_file_and_records_what_the_rule_would_do(self):
        a, d = one('85.0', '40.0'), one('85.0', '40.0', OBS)
        self.assertTrue(same(a, d))
        self.assertEqual(d.rc, 4)
        i = d.info['load1']
        self.assertEqual((i['mode'], i['ok5'], i['ok1'], i['hold'], i['window']), ('observe', [], ['worker_a'], 90.0, 300))


class ClimbingHost(unittest.TestCase):
    """8 Dec 23:13Z to 23:16Z and 23:38Z to 23:44Z: starts made at 1-minute loads of 77 to 97 against 5-minute loads of
    58 to 74, the minutes before each run over the cores."""

    def test_without_the_file_it_starts(self):
        d = one('60.0', '88.0')
        self.assertEqual((d.out, d.rc), ('e', 0))

    def test_on_it_is_held_and_the_line_names_the_one_minute_load(self):
        d = one('60.0', '88.0', ON)
        self.assertEqual(d.rc, 4)
        self.assertEqual(ledger_lines(d), [])
        self.assertTrue(any('PACE: worker_a(load1 88.0 + 1 pick(s) x 10 in the last 300s = 98.00 over hold 90)' in s for s in d.says()), d.says())
        self.assertEqual((d.info['load1']['ok5'], d.info['load1']['ok1']), (['worker_a'], []))

    def test_observe_starts_as_without_the_file_and_records_the_hold(self):
        a, d = one('60.0', '88.0'), one('60.0', '88.0', OBS)
        self.assertTrue(same(a, d))
        self.assertEqual((d.info['load1']['ok5'], d.info['load1']['ok1']), (['worker_a'], []))

    def test_exactly_at_the_hold_starts_and_a_hundredth_over_is_held(self):
        self.assertEqual(one('60.0', '80.0', ON).rc, 0)        # 80 + 10 = 90.00: not over
        self.assertEqual(one('60.0', '80.01', ON).rc, 4)       # 90.01
        self.assertEqual(one('60.0', '79.99', ON).rc, 0)


class TheRestOfTheRulesStand(unittest.TestCase):
    def test_a_five_minute_load_over_the_hold_still_shuts_the_host_whatever_the_one_minute_load(self):
        a, d = one('91.0', '20.0', None, ledger=''), one('91.0', '20.0', ON, ledger='')
        self.assertEqual(d.rc, 4)
        self.assertTrue(any('HOLD: LOAD-HOLD 90' in s for s in d.says()), d.says())
        self.assertTrue(same(a, d))

    def test_the_start_gap_is_still_asked(self):
        env = {'SLOTPICK_HOST_GAP_S': '120', 'SLOTPICK_PICK_CHARGE': '0'}
        d = one('60.0', '20.0', ON, ledger='e %d\n' % (NOW - 60), env=env)   # at a 5-minute load of 60 the gap is 120 s
        self.assertEqual(d.rc, 4)
        self.assertTrue(any('worker_a(1 start(s) in the last 120s)' in s for s in d.says()), d.says())
        self.assertEqual(d.info['load1']['hosts']['worker_a']['gap'], True)
        self.assertEqual((d.info['load1']['ok5'], d.info['load1']['ok1']), ([], []))     # the gap shuts it under both

    def test_another_hosts_start_is_not_charged_here(self):
        d = one('60.0', '85.0', ON, ledger='9 %d\n' % (NOW - 100))      # the start was on worker_b
        self.assertEqual(d.rc, 0)                                # 85 + 0
        self.assertEqual(d.info['load1']['hosts']['worker_a']['picks'], [])

    def test_a_start_older_than_the_charge_window_is_not_recorded_as_a_charge(self):
        # a start gap longer than the charge window keeps the old start in the picker's view; it is not a charge
        d = one('60.0', '20.0', OBS, ledger='e %d\n' % (NOW - 400), env={'SLOTPICK_HOST_GAP_S': '600'})
        self.assertEqual(d.info['load1']['hosts']['worker_a']['picks'], [])
        self.assertEqual(d.info['load1']['hosts']['worker_a']['gap'], True)

    def test_a_host_whose_one_minute_load_was_not_read_is_judged_on_its_five_minute_load(self):
        # HOSTLOAD's first figure unreadable: the engine has no 1-minute load for the host
        d = run(['e'], 'e 0 0 -1\nHOSTLOAD x 96 2 85.0\nTLCOUNT 0\nSLOTPICK-READ-OK', None, NOGAP, ledger=PICK100, lk_kw={'load1': ON})
        self.assertEqual(d.rc, 4)
        self.assertEqual(d.info['load1']['hosts']['worker_a']['load1'], None)
        self.assertEqual(d.info['load1']['hosts']['worker_a']['eff1'], 95.0)
        self.assertTrue(any('load5 85.0 + 1 pick(s) x 10 in the last 300s = 95.00 over hold 90' in s for s in d.says()), d.says())

    def test_charges_by_kind_are_the_charges_added(self):
        cbk = '3 cover\n'
        led = '# %d CHARGE e 3\ne %d\n' % (NOW - 100, NOW - 100)
        d = one('60.0', '86.0', ON, ledger=led, lk={'charge_by_kind': cbk})
        self.assertEqual(d.rc, 0)                                # 86 + 3 = 89
        self.assertEqual(d.info['load1']['hosts']['worker_a']['picks'], [[100, 3.0]])
        d = one('60.0', '87.5', ON, ledger=led, lk={'charge_by_kind': cbk})
        self.assertEqual(d.rc, 4)                                # 90.5
        self.assertTrue(any('load1 87.5 + 1 pick(s) charged 3.00 by kind in the last 300s = 90.50 over hold 90' in s for s in d.says()), d.says())


class Window(unittest.TestCase):
    def test_a_start_older_than_the_window_is_not_charged_under_the_rule(self):
        self.assertEqual(one('60.0', '85.0', ON).rc, 4)                            # default window: 85 + 10
        d = one('60.0', '85.0', 'mode on\nwindow 60\n')
        self.assertEqual(d.rc, 0)                                                   # the start is 100 s old: 85 + 0
        self.assertEqual((d.info['load1']['window'], d.info['load1']['hosts']['worker_a']['eff1']), (60, 85.0))
        self.assertEqual(d.info['load1']['hosts']['worker_a']['picks'], [[100, 10.0]])   # recorded whatever the window

    def test_the_window_edge(self):
        self.assertEqual(one('60.0', '85.0', 'mode on\nwindow 100\n').rc, 0)       # exactly 100 s old is outside "the last 100 s"
        self.assertEqual(one('60.0', '85.0', 'mode on\nwindow 101\n').rc, 4)


class TwoHosts(unittest.TestCase):
    def call(self, rule):
        led = '9 %d\n' % (NOW - 100)                                                # worker_b started a row 100 s ago
        return run(['e', '9'], host({'e': 0}, '60.0', load1='95.0'), host({'9': 0}, '86.0', load1='50.0'), NOGAP, ledger=led,
                   lk_kw={'load1': rule})

    def test_without_the_file_the_row_goes_to_the_climbing_host(self):
        d = self.call(None)
        self.assertEqual((d.out, d.info['host']), ('e', 'worker_a'))                # worker_b: 86 + 10 = 96, held

    def test_on_it_goes_to_the_quiet_one(self):
        d = self.call(ON)
        self.assertEqual((d.out, d.info['host']), ('9', 'worker_b'))
        self.assertEqual((d.info['load1']['ok5'], d.info['load1']['ok1']), (['worker_a'], ['worker_b']))

    def test_observe_is_the_answer_without_the_file(self):
        self.assertTrue(same(self.call(None), self.call(OBS)))


class Revert(unittest.TestCase):
    def test_on_and_a_host_over_revert_over_sets_the_file_aside_and_decides_as_without_it(self):
        rule = 'mode on\nrevert-over 80\n'
        d = one('82.0', '40.0', rule)                            # as without the rule: 82 + 10 = 92, held
        self.assertEqual(d.rc, 4)
        rv = [e for e in d.effects if e[0] == 'revert']
        self.assertEqual(len(rv), 1)
        self.assertEqual(rv[0][1], 'SCHED-V3-LOAD1')
        self.assertIn('LOAD1-REVERT: worker_a load5 82.0 is over revert-over 80', rv[0][2])
        self.assertNotIn('load1', d.info)
        self.assertEqual(one('80.0', '40.0', rule).rc, 0)        # exactly at revert-over: the rule still decides (40 + 10)
        self.assertEqual([e for e in one('80.0', '40.0', rule).effects if e[0] == 'revert'], [])

    def test_observe_is_never_set_aside(self):
        d = one('82.0', '40.0', 'mode observe\nrevert-over 80\n')
        self.assertEqual([e for e in d.effects if e[0] == 'revert'], [])
        self.assertIn('load1', d.info)


class ObserveChangesNothing(unittest.TestCase):
    def test_a_grid_of_loads_and_starts(self):
        n = 0
        for l5 in ('10.0', '55.0', '79.0', '80.0', '81.0', '89.9', '90.0', '90.1', '97.0'):
            for l1 in ('5.0', '60.0', '79.9', '80.0', '80.1', '95.0', '120.0'):
                for led in ('', PICK100, 'e %d\ne %d\n' % (NOW - 100, NOW - 200), 'e %d\n' % (NOW - 30)):
                    for env in (NOGAP, {'SLOTPICK_HOST_GAP_S': '120'}):
                        a, d = one(l5, l1, None, ledger=led, env=env), one(l5, l1, OBS, ledger=led, env=env)
                        self.assertTrue(same(a, d), (l5, l1, led, env, a.effects, d.effects))
                        n += 1
        self.assertEqual(n, 504)


if __name__ == '__main__':
    unittest.main(verbosity=1)
