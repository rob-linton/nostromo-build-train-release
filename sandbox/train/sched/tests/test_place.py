import unittest

from train.sched import pick
from train.sched.tests.test_decide import run, host, ledger_lines, NOW

ON = 'mode on\n'
OBS = 'mode observe\n'
SLOTS = ['b', 'c', '9', '4']


def both(l5_1, l5_2, l1_1=None, l1_2=None):
    return (host({'b': 0, 'c': 0}, load5=l5_1, load1=l1_1), host({'9': 0, '4': 0}, load5=l5_2, load1=l1_2))


def go(place, i1, i2, ledger=None, env=None, **kw):
    lk = {'place': place}
    lk.update(kw.pop('lk_kw', {}))
    return run(SLOTS, i1, i2, env or {}, ledger=ledger, lk_kw=lk, **kw)


def same_answer(a, b):
    return (a.out, a.rc, a.effects) == (b.out, b.rc, b.effects)


class Params(unittest.TestCase):
    def test_absent_file_is_no_rule(self):
        self.assertIsNone(pick.place_params(None))

    def test_empty_file_observes_with_the_defaults(self):
        self.assertEqual(pick.place_params(''), {'mode': 'observe', 'target': 80.0, 'mingap': 15, 'margin': 5.0, 'revert': 92.0})

    def test_values_and_comments(self):
        p = pick.place_params('# c\nmode on  # why\ntarget 75\nmingap 20\nmargin 8\nrevert-over 90\n')
        self.assertEqual(p, {'mode': 'on', 'target': 75.0, 'mingap': 20, 'margin': 8.0, 'revert': 90.0})

    def test_out_of_range_or_unreadable_values_keep_the_default(self):
        p = pick.place_params('mode fast\ntarget 120\ntarget x\nmingap 0\nmingap 3\nmargin -1\nrevert-over 200\nrevert-over 50\n')
        self.assertEqual(p, pick.place_params(''))

    def test_the_target_can_never_be_set_above_the_default_load_hold(self):
        self.assertEqual(pick.place_params('target 90.5\n')['target'], 80.0)
        self.assertEqual(pick.place_params('target 90\n')['target'], 90.0)


class OneHost(unittest.TestCase):
    P = pick.place_params('')

    def test_projected_load_is_the_larger_load_plus_charges(self):
        self.assertEqual(pick.place_host(self.P, 40.0, 60.0, 10.0, [], 5.0)[0], 70.0)
        self.assertEqual(pick.place_host(self.P, 95.0, 60.0, 0.0, [], 5.0)[0], 95.0)
        self.assertEqual(pick.place_host(self.P, None, 60.0, 0.0, [], 5.0)[0], 60.0)

    def test_candidate_up_to_the_target_with_this_picks_charge(self):
        self.assertTrue(pick.place_host(self.P, 70.0, 70.0, 5.0, [], 5.0)[1])
        pl, cand, why, spacing = pick.place_host(self.P, 70.0, 70.0, 5.0, [], 5.01)
        self.assertFalse(cand)
        self.assertIn('over target 80', why)
        self.assertFalse(spacing)

    def test_spacing(self):
        pl, cand, why, spacing = pick.place_host(self.P, 30.0, 30.0, 5.0, [14, 200], 5.0)
        self.assertEqual((cand, why, spacing), (False, '1 start(s) in the last 15s', True))
        self.assertTrue(pick.place_host(self.P, 30.0, 30.0, 5.0, [15, 200], 5.0)[1])

    def test_spacing_and_no_room_is_not_spacing_only(self):
        self.assertFalse(pick.place_host(self.P, 90.0, 90.0, 0.0, [3], 5.0)[3])


class AbsentAndObserve(unittest.TestCase):
    CASES = [
        (both('50.0', '69.0'), None),
        (both('50.0', '69.0'), 'b %d\n' % (NOW - 19)),
        (both('50.0', '69.0'), 'b %d\n9 %d\n' % (NOW - 19, NOW - 20)),
        (both('85.0', '69.0'), 'b %d\n' % (NOW - 200)),
        (both('50.0', '69.0'), 'xx %d\nb %d\nyy %d\n' % (NOW - 40, NOW - 19, NOW - 200)),
        (both('91.0', '20.0'), None),
    ]

    def test_absent_file_records_nothing(self):
        for (i1, i2), led in self.CASES:
            self.assertNotIn('place', go(None, i1, i2, ledger=led, env={'PICK_HOLD_OK': '1'}).info)

    def test_observe_answers_exactly_as_with_no_file(self):
        for (i1, i2), led in self.CASES:
            a = go(None, i1, i2, ledger=led, env={'PICK_HOLD_OK': '1'})
            b = go(OBS, i1, i2, ledger=led, env={'PICK_HOLD_OK': '1'})
            self.assertTrue(same_answer(a, b), (led, a.out, b.out, a.effects, b.effects))
            self.assertEqual(b.info['place']['mode'], 'observe')


    def test_observe_records_what_the_rule_saw(self):
        (i1, i2), led = self.CASES[1]
        d = go(OBS, i1, i2, ledger=led)
        pl = d.info['place']
        self.assertEqual(d.info['host'], 'worker-b')
        self.assertEqual((pl['hosts']['worker-a']['pl'], pl['hosts']['worker-b']['pl']), (60.0, 69.0))
        self.assertEqual((pl['hosts']['worker-a']['parity_cand'], pl['hosts']['worker-a']['cand']), (False, True))
        self.assertEqual(pl['prefer'], 'worker-a')


class On(unittest.TestCase):
    def test_the_overload_case_the_lighter_host_takes_the_pick(self):
        i1, i2 = both('49.0', '69.0')
        led = 'b %d\n' % (NOW - 19)
        self.assertEqual(go(None, i1, i2, ledger=led).info['host'], 'worker-b')
        d = go(ON, i1, i2, ledger=led)
        self.assertEqual((d.rc, d.info['host']), (0, 'worker-a'))
        self.assertTrue(any(s.startswith('PLACE: worker-b projected 69.00 is more than 5 over worker-a (59.00)') for s in d.says()), d.says())
        self.assertFalse(any(s.startswith('PACE:') for s in d.says()))

    def test_inside_the_spacing_the_busier_host_waits_for_the_lighter(self):
        i1, i2 = both('49.0', '69.0')
        d = go(ON, i1, i2, ledger='b %d\n' % (NOW - 5), env={'PICK_HOLD_OK': '1'})
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertEqual(ledger_lines(d), [])
        text = d.says()[-1]
        self.assertTrue(text.startswith('HOLD: PACE: worker-a(1 start(s) in the last 15s) worker-b(worker-a is in its 15s spacing and lighter'), text)

    def test_inside_the_spacing_a_host_within_the_margin_takes_it(self):
        i1, i2 = both('50.0', '62.0')
        d = go(ON, i1, i2, ledger='b %d\n' % (NOW - 5))
        self.assertEqual((d.rc, d.info['host']), (0, 'worker-b'))

    def test_a_host_with_no_room_is_not_waited_for(self):
        i1, i2 = both('78.0', '40.0')
        d = go(ON, i1, i2, ledger='b %d\n' % (NOW - 5))
        self.assertEqual((d.rc, d.info['host']), (0, 'worker-b'))

    def test_both_over_the_target_is_a_hold(self):
        i1, i2 = both('76.0', '79.0')
        d = go(ON, i1, i2, env={'PICK_HOLD_OK': '1'})
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertIn('over target 80', d.says()[-1])
        self.assertTrue(d.says()[-1].startswith('HOLD: PACE: worker-a(projected 76.00'))

    def test_without_the_rule_those_two_hosts_would_have_started_a_row(self):
        i1, i2 = both('76.0', '79.0')
        self.assertEqual(go(None, i1, i2).rc, 0)

    def test_the_one_minute_load_counts(self):
        i1, i2 = both('70.0', '60.0', l1_2='99.0')
        d = go(ON, i1, i2)
        self.assertEqual(d.info['host'], 'worker-a')
        self.assertFalse(d.info['place']['hosts']['worker-b']['cand'])

    def test_within_the_margin_the_slot_score_decides_as_before(self):
        i1 = host({'b': 1, 'c': 1}, load5='50.0')
        i2 = host({'9': 0, '4': 0}, load5='53.0')
        d = go(ON, i1, i2)
        self.assertEqual(d.info['host'], 'worker-b')
        self.assertFalse(any(s.startswith('PLACE:') for s in d.says()))

    def test_the_start_gap_no_longer_bars_a_light_host(self):
        i1, i2 = both('60.0', '60.0')
        led = 'b %d\n9 %d\n' % (NOW - 30, NOW - 40)
        self.assertEqual(go(None, i1, i2, ledger=led, env={'PICK_HOLD_OK': '1'}).rc, 4)
        self.assertEqual(go(ON, i1, i2, ledger=led, env={'PICK_HOLD_OK': '1'}).rc, 0)

    def test_charges_bound_a_burst(self):
        i1 = host({'b': 1, 'c': 1, 'd': 1, 'e': 1, 'f': 0}, load5='50.0')
        led = ''.join('%s %d\n' % (x, NOW - 20 - 30 * k) for k, x in enumerate('bcde'))
        d = run(['b', 'c', 'd', 'e', 'f'], i1, None, {'PICK_HOLD_OK': '1'}, ledger=led, lk_kw={'place': ON})
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertIn('projected 90.00', d.says()[-1])

    def test_a_row_that_has_ended_is_not_charged(self):
        i1 = host({'b': 0, 'c': 0, 'd': 0, 'e': 0, 'f': 0}, load5='50.0')
        led = ''.join('%s %d\n' % (x, NOW - 40 - 30 * k) for k, x in enumerate('bcde'))
        d = run(['b', 'c', 'd', 'e', 'f'], i1, None, {'PICK_HOLD_OK': '1'}, ledger=led, lk_kw={'place': ON})
        self.assertEqual(d.rc, 0)
        self.assertEqual((d.info['place']['hosts']['worker-a']['charged'], d.info['place']['hosts']['worker-a']['pl']), (0.0, 50.0))
        led5 = led + 'f %d\n' % (NOW - 200)
        self.assertEqual(run(['b', 'c', 'd', 'e', 'f'], i1, None, {'PICK_HOLD_OK': '1'}, ledger=led5).rc, 4)
        self.assertEqual(run(['b', 'c', 'd', 'e', 'f'], i1, None, {'PICK_HOLD_OK': '1'}, ledger=led5, lk_kw={'place': ON}).rc, 0)

    def test_a_pick_under_30_s_old_is_charged_though_its_slot_looks_empty(self):
        i1 = host({'b': 0, 'c': 0}, load5='50.0')
        d = go(ON, i1, None, ledger='b %d\n' % (NOW - 29))
        self.assertEqual(d.info['place']['hosts']['worker-a']['charged'], 10.0)
        d = go(ON, i1, None, ledger='b %d\n' % (NOW - 30))
        self.assertEqual(d.info['place']['hosts']['worker-a']['charged'], 0.0)

    def test_two_picks_on_a_slot_that_holds_one_row_charge_once(self):
        i1 = host({'b': 1, 'c': 0}, load5='50.0')
        d = go(ON, i1, None, ledger='b %d\nb %d\n' % (NOW - 250, NOW - 100))
        self.assertEqual(d.info['place']['hosts']['worker-a']['charged'], 10.0)

    def test_the_row_still_on_a_slot_is_its_newest_pick(self):
        i1 = host({'b': 1, 'c': 0}, load5='50.0')
        led = '# %d CHARGE b 4\nb %d\n# %d CHARGE b 15\nb %d\n' % (NOW - 250, NOW - 250, NOW - 100, NOW - 100)
        d = go(ON, i1, None, ledger=led, lk_kw={'charge_by_kind': '5 nothing-matches\n'})
        self.assertEqual(d.info['place']['hosts']['worker-a']['charged'], 15.0)

    def test_a_slot_that_was_not_read_is_charged_in_full(self):
        i1 = host({'b': 0}, load5='50.0')
        d = run(['b'], i1, None, {}, ledger='c %d\nc %d\n' % (NOW - 250, NOW - 100), lk_kw={'place': ON})
        self.assertEqual(d.info['place']['hosts']['worker-a']['charged'], 20.0)

    def test_the_charge_table_values_are_used(self):
        i1 = host({'b': 1, 'c': 1, 'd': 0}, load5='50.0')
        led = '# %d CHARGE b 4\nb %d\n# %d CHARGE c 15\nc %d\n' % (NOW - 100, NOW - 100, NOW - 60, NOW - 60)
        d = run(['b', 'c', 'd'], i1, None, {}, ledger=led, lk_kw={'place': ON, 'charge_by_kind': '5 nothing-matches\n'})
        self.assertEqual(d.info['place']['hosts']['worker-a']['charged'], 19.0)

    def test_the_load_hold_still_applies(self):
        i1, i2 = both('95.0', '20.0')
        d = go(ON + 'target 90\n', i1, i2)
        self.assertEqual(d.info['host'], 'worker-b')
        self.assertTrue(any(s.startswith('LOAD-HOLD 90') for s in d.says()))

    def test_a_lowered_load_hold_still_bars_a_host_the_rule_would_admit(self):
        i1 = host({'b': 2, 'c': 0}, load5='50.0')
        led = 'b %d\nb %d\n' % (NOW - 100, NOW - 200)
        d = go(ON, i1, None, ledger=led, env={'PICK_HOLD_OK': '1'}, hs_kw={'load_hold': '60\n'})
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertIn('over hold 60', d.says()[-1])
        self.assertEqual(go(ON, i1, None, ledger=led, env={'PICK_HOLD_OK': '1'}).rc, 0)

    def test_a_host_with_no_load_reading_keeps_the_bash_rule(self):
        i1 = host({'b': 0, 'c': 0}, load5=None)
        i2 = host({'9': 0, '4': 0}, load5='70.0')
        d = go(ON, i1, i2, ledger='b %d\n' % (NOW - 30))
        self.assertEqual(d.info['host'], 'worker-b')
        self.assertNotIn('worker-a', d.info['place']['hosts'])


class ObserveSaysWhatOnDoes(unittest.TestCase):

    def test_would_equals_the_answer_in_mode_on(self):
        import itertools
        n = holds = moves = 0
        loads = ['30.0', '55.0', '68.0', '74.0', '81.0', '89.0']
        for l1, l2, age1, age2, held1, l1min in itertools.product(loads, loads, (None, 5, 20, 100), (None, 12, 200), (0, 1), (None, '97.0')):
            i1 = host({'b': held1, 'c': 0}, load5=l1, load1=l1min)
            i2 = host({'9': 0, '4': 0}, load5=l2)
            led = ''
            if age1 is not None:
                led += 'b %d\n' % (NOW - age1)
            if age2 is not None:
                led += '9 %d\n' % (NOW - age2)
            env = {'PICK_HOLD_OK': '1'}
            obs = go(OBS, i1, i2, ledger=led, env=env)
            on = go(ON, i1, i2, ledger=led, env=env)
            if 'place' not in obs.info:
                self.assertTrue(any(e[0] == 'revert' for e in obs.effects))
                continue
            would = obs.info['place']['would']
            got = on.info['host'] if on.rc == 0 else 'HOLD'
            n += 1
            holds += got == 'HOLD'
            moves += got != 'HOLD' and obs.rc == 0 and obs.info['host'] != got
            if would == 'either':
                self.assertIn(got, ('worker-a', 'worker-b'), (l1, l2, age1, age2, held1, l1min))
            else:
                self.assertEqual(would, got, (l1, l2, age1, age2, held1, l1min, obs.info['place']))
            self.assertEqual(on.info['place']['would'], would)
        self.assertGreater(n, 800)
        self.assertGreater(holds, 50)
        self.assertGreater(moves, 50)

    def test_the_line_carries_what_is_needed_to_judge_another_target(self):
        i1, i2 = both('74.0', '79.0')
        pl = go(OBS, i1, i2).info['place']
        self.assertEqual((pl['target'], pl['my'], pl['mingap'], pl['margin'], pl['hold']), (80.0, 10.0, 15, 5.0, 90.0))
        h = pl['hosts']['worker-a']
        self.assertEqual((h['pl'], h['load5'], h['charged'], h['recent'], h['over_hold'], h['cand']), (74.0, 74.0, 0.0, 0, False, False))
        self.assertEqual(pl['would'], 'HOLD')
        self.assertEqual(go('mode observe\ntarget 85\n', i1, i2).info['place']['would'], 'worker-a')


class Revert(unittest.TestCase):
    def test_a_host_over_the_bar_sets_the_file_aside_and_the_answer_is_the_bash_pickers(self):
        i1, i2 = both('49.0', '93.0')
        led = 'b %d\n' % (NOW - 19)
        a = go(None, i1, i2, ledger=led)
        d = go(ON, i1, i2, ledger=led)
        rev = [e for e in d.effects if e[0] == 'revert']
        self.assertEqual([(e[1], e[2][:44]) for e in rev], [('POLICY-PLACE', 'PLACE-REVERT: worker-b load5 93.0 is over re')])
        self.assertEqual((d.out, d.rc), (a.out, a.rc))
        self.assertEqual([e for e in d.effects if e[0] != 'revert'], a.effects)
        self.assertNotIn('place', d.info)

    def test_in_hand_over_mode_it_is_set_aside_too_and_is_not_a_fault(self):
        i1, i2 = both('49.0', '93.0')
        d = go(ON, i1, i2, inp_kw={'handover': True})
        self.assertIsNone(d.fault)
        self.assertEqual([e[1] for e in d.effects if e[0] == 'revert'], ['POLICY-PLACE'])

    def test_observe_mode_reverts_as_well(self):
        i1, i2 = both('49.0', '93.0')
        self.assertEqual([e[1] for e in go(OBS, i1, i2).effects if e[0] == 'revert'], ['POLICY-PLACE'])

    def test_at_the_bar_exactly_nothing_is_set_aside(self):
        i1, i2 = both('49.0', '92.0')
        self.assertEqual([e for e in go(ON + 'target 90\n', i1, i2).effects if e[0] == 'revert'], [])


if __name__ == '__main__':
    unittest.main()
