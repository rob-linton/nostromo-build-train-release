#!/usr/bin/env python3
"""test_place.py: the load-aware host choice (rr/SCHED-V3-PLACE), the one rule in pick.py that is not the bash picker's.
Pure: state in, decision out, through the same decide() the engine runs.   python3 tests/test_place.py

The cases come from the overload of 6 Dec 2026 09:58Z: 30 of 38 rows went to the busier host because the lighter one had
started a row a moment before and was inside its start gap (docs/SCHEDULER.md)."""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pick  # noqa: E402
from test_decide import run, host, ledger_lines, NOW  # noqa: E402

ON = 'mode on\n'
OBS = 'mode observe\n'
SLOTS = ['b', 'c', '9', '4']            # b, c on worker_a; 9, 4 on worker_b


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
        self.assertTrue(pick.place_host(self.P, 70.0, 70.0, 5.0, [], 5.0)[1])        # 75 + 5 = 80: at the target
        pl, cand, why, spacing = pick.place_host(self.P, 70.0, 70.0, 5.0, [], 5.01)
        self.assertFalse(cand)
        self.assertIn('over target 80', why)
        self.assertFalse(spacing)

    def test_spacing(self):
        pl, cand, why, spacing = pick.place_host(self.P, 30.0, 30.0, 5.0, [14, 200], 5.0)
        self.assertEqual((cand, why, spacing), (False, '1 start(s) in the last 15s', True))
        self.assertTrue(pick.place_host(self.P, 30.0, 30.0, 5.0, [15, 200], 5.0)[1])  # 15 s ago: the spacing is over

    def test_spacing_and_no_room_is_not_spacing_only(self):
        self.assertFalse(pick.place_host(self.P, 90.0, 90.0, 0.0, [3], 5.0)[3])


class AbsentAndObserve(unittest.TestCase):
    """With the file absent nothing is recorded; in observe mode every answer and every effect is the bash picker's."""
    CASES = [
        (both('50.0', '67.5'), None),                                             # a plain pick
        (both('50.0', '67.5'), 'b %d\n' % (NOW - 16)),                           # worker_a inside the 120 s gap
        (both('50.0', '67.5'), 'b %d\n9 %d\n' % (NOW - 16, NOW - 20)),           # both inside the gap: HOLD
        (both('85.0', '67.5'), 'b %d\n' % (NOW - 200)),                          # flat charge takes worker_a over the hold
        (both('50.0', '67.5'), '3a %d\nb %d\n3c %d\n' % (NOW - 40, NOW - 16, NOW - 200)),   # ledger lines for the terminated third host
        (both('91.0', '20.0'), None),                                             # over the load hold (and under the rule's own bar of 92)
    ]

    def test_absent_file_records_nothing(self):
        for (i1, i2), led in self.CASES:
            self.assertNotIn('place', go(None, i1, i2, ledger=led, env={'SLOTPICK_HOLD_OK': '1'}).info)

    def test_observe_answers_exactly_as_with_no_file(self):
        for (i1, i2), led in self.CASES:
            a = go(None, i1, i2, ledger=led, env={'SLOTPICK_HOLD_OK': '1'})
            b = go(OBS, i1, i2, ledger=led, env={'SLOTPICK_HOLD_OK': '1'})
            self.assertTrue(same_answer(a, b), (led, a.out, b.out, a.effects, b.effects))
            self.assertEqual(b.info['place']['mode'], 'observe')

    def test_the_rule_adds_no_refusal_line_for_the_terminated_third_host(self):
        # the bash picker prints its worker_c refusal once per host_of() call on such a slot; the engine reproduces each;
        # the rule's own look at the ledger must add none (in observe mode AND on)
        i1, i2 = both('50.0', '67.5')
        led = '3a %d\nb %d\n3c %d\n' % (NOW - 40, NOW - 16, NOW - 200)
        n0 = len([e for e in go(None, i1, i2, ledger=led).effects if e[0] == 'err' and 'worker_c' in e[1]])
        self.assertGreater(n0, 0)                         # the fixture does produce the line without the rule
        for place in (OBS, ON):
            n = len([e for e in go(place, i1, i2, ledger=led).effects if e[0] == 'err' and 'worker_c' in e[1]])
            self.assertEqual(n, n0, place)

    def test_observe_records_what_the_rule_saw(self):
        (i1, i2), led = self.CASES[1]
        d = go(OBS, i1, i2, ledger=led)
        pl = d.info['place']
        self.assertEqual(d.info['host'], 'worker_b')                              # the bash picker's choice: the busier host
        self.assertEqual((pl['hosts']['worker_a']['pl'], pl['hosts']['worker_b']['pl']), (60.0, 67.5))
        self.assertEqual((pl['hosts']['worker_a']['parity_cand'], pl['hosts']['worker_a']['cand']), (False, True))
        self.assertEqual(pl['prefer'], 'worker_a')                                # where the rule would have sent it


class On(unittest.TestCase):
    def test_the_overload_case_the_lighter_host_takes_the_pick(self):
        # 6 Dec 09:33:24Z: worker_a at 50.5 had started a row 16 s before; worker_b was at 67.5 and got the row
        i1, i2 = both('50.5', '67.5')
        led = 'b %d\n' % (NOW - 16)
        self.assertEqual(go(None, i1, i2, ledger=led).info['host'], 'worker_b')   # the bash picker: the busier host
        d = go(ON, i1, i2, ledger=led)
        self.assertEqual((d.rc, d.info['host']), (0, 'worker_a'))
        self.assertTrue(any(s.startswith('PLACE: worker_b projected 67.50 is more than 5 over worker_a (60.50)') for s in d.says()), d.says())
        self.assertFalse(any(s.startswith('PACE:') for s in d.says()))            # no start-gap exclusion was made

    def test_inside_the_spacing_the_busier_host_waits_for_the_lighter(self):
        i1, i2 = both('50.5', '67.5')
        d = go(ON, i1, i2, ledger='b %d\n' % (NOW - 5), env={'SLOTPICK_HOLD_OK': '1'})
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertEqual(ledger_lines(d), [])                                     # nothing started, nothing charged
        text = d.says()[-1]
        self.assertTrue(text.startswith('HOLD: PACE: worker_a(1 start(s) in the last 15s) worker_b(worker_a is in its 15s spacing and lighter'), text)

    def test_inside_the_spacing_a_host_within_the_margin_takes_it(self):
        i1, i2 = both('50.0', '62.0')                                             # worker_a projected 60 with its charge
        d = go(ON, i1, i2, ledger='b %d\n' % (NOW - 5))
        self.assertEqual((d.rc, d.info['host']), (0, 'worker_b'))

    def test_a_host_with_no_room_is_not_waited_for(self):
        i1, i2 = both('78.0', '40.0')                                             # worker_a: 78 + 10 charged: no room at all
        d = go(ON, i1, i2, ledger='b %d\n' % (NOW - 5))
        self.assertEqual((d.rc, d.info['host']), (0, 'worker_b'))

    def test_both_over_the_target_is_a_hold(self):
        i1, i2 = both('76.0', '79.0')
        d = go(ON, i1, i2, env={'SLOTPICK_HOLD_OK': '1'})
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertIn('over target 80', d.says()[-1])
        self.assertTrue(d.says()[-1].startswith('HOLD: PACE: worker_a(projected 76.00'))

    def test_without_the_rule_those_two_hosts_would_have_started_a_row(self):
        i1, i2 = both('76.0', '79.0')
        self.assertEqual(go(None, i1, i2).rc, 0)                                  # the control: the hold above is the rule's

    def test_the_one_minute_load_counts(self):
        # 6 Dec: worker_b's 1-minute load was 96 from 09:44Z while its 5-minute load was still under the hold
        i1, i2 = both('70.0', '60.0', l1_2='96.0')
        d = go(ON, i1, i2)
        self.assertEqual(d.info['host'], 'worker_a')
        self.assertFalse(d.info['place']['hosts']['worker_b']['cand'])

    def test_within_the_margin_the_slot_score_decides_as_before(self):
        i1 = host({'b': 1, 'c': 1}, load5='50.0')
        i2 = host({'9': 0, '4': 0}, load5='53.0')
        d = go(ON, i1, i2)
        self.assertEqual(d.info['host'], 'worker_b')                              # an empty slot beats a held one
        self.assertFalse(any(s.startswith('PLACE:') for s in d.says()))

    def test_the_start_gap_no_longer_bars_a_light_host(self):
        i1, i2 = both('60.0', '60.0')                                             # (under 40 the bash gap is 20 s, so 60 here)
        led = 'b %d\n9 %d\n' % (NOW - 30, NOW - 40)                               # both inside the 120 s gap, outside 15 s
        self.assertEqual(go(None, i1, i2, ledger=led, env={'SLOTPICK_HOLD_OK': '1'}).rc, 4)
        self.assertEqual(go(ON, i1, i2, ledger=led, env={'SLOTPICK_HOLD_OK': '1'}).rc, 0)

    def test_charges_bound_a_burst(self):
        # a host at 50 with four rows started in the last 5 minutes and still on their slots (4 x 10) has no room for a fifth
        i1 = host({'b': 1, 'c': 1, 'd': 1, 'e': 1, 'f': 0}, load5='50.0')
        led = ''.join('%s %d\n' % (x, NOW - 20 - 30 * k) for k, x in enumerate('bcde'))
        d = run(['b', 'c', 'd', 'e', 'f'], i1, None, {'SLOTPICK_HOLD_OK': '1'}, ledger=led, lk_kw={'place': ON})
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertIn('projected 90.00', d.says()[-1])

    def test_a_row_that_has_ended_is_not_charged(self):
        # the same four starts, but their slots are empty again (the rows were short): the host is at 50 and takes the pick
        i1 = host({'b': 0, 'c': 0, 'd': 0, 'e': 0, 'f': 0}, load5='50.0')
        led = ''.join('%s %d\n' % (x, NOW - 40 - 30 * k) for k, x in enumerate('bcde'))
        d = run(['b', 'c', 'd', 'e', 'f'], i1, None, {'SLOTPICK_HOLD_OK': '1'}, ledger=led, lk_kw={'place': ON})
        self.assertEqual(d.rc, 0)
        self.assertEqual((d.info['place']['hosts']['worker_a']['charged'], d.info['place']['hosts']['worker_a']['pl']), (0.0, 50.0))
        # the bash picker's own rule holds here: 50 + 4 x 10 = 90 is not over 90, so one more start makes the control
        led5 = led + 'f %d\n' % (NOW - 200)
        self.assertEqual(run(['b', 'c', 'd', 'e', 'f'], i1, None, {'SLOTPICK_HOLD_OK': '1'}, ledger=led5).rc, 4)
        self.assertEqual(run(['b', 'c', 'd', 'e', 'f'], i1, None, {'SLOTPICK_HOLD_OK': '1'}, ledger=led5, lk_kw={'place': ON}).rc, 0)

    def test_a_pick_under_30_s_old_is_charged_though_its_slot_looks_empty(self):
        i1 = host({'b': 0, 'c': 0}, load5='50.0')
        d = go(ON, i1, None, ledger='b %d\n' % (NOW - 29))
        self.assertEqual(d.info['place']['hosts']['worker_a']['charged'], 10.0)
        d = go(ON, i1, None, ledger='b %d\n' % (NOW - 30))
        self.assertEqual(d.info['place']['hosts']['worker_a']['charged'], 0.0)

    def test_two_picks_on_a_slot_that_holds_one_row_charge_once(self):
        i1 = host({'b': 1, 'c': 0}, load5='50.0')
        d = go(ON, i1, None, ledger='b %d\nb %d\n' % (NOW - 250, NOW - 100))
        self.assertEqual(d.info['place']['hosts']['worker_a']['charged'], 10.0)

    def test_the_row_still_on_a_slot_is_its_newest_pick(self):
        i1 = host({'b': 1, 'c': 0}, load5='50.0')
        led = '# %d CHARGE b 4\nb %d\n# %d CHARGE b 15\nb %d\n' % (NOW - 250, NOW - 250, NOW - 100, NOW - 100)
        d = go(ON, i1, None, ledger=led, lk_kw={'charge_by_kind': '5 nothing-matches\n'})
        self.assertEqual(d.info['place']['hosts']['worker_a']['charged'], 15.0)

    def test_a_slot_that_was_not_read_is_charged_in_full(self):
        i1 = host({'b': 0}, load5='50.0')                                         # slot c is not in the reading
        d = run(['b'], i1, None, {}, ledger='c %d\nc %d\n' % (NOW - 250, NOW - 100), lk_kw={'place': ON})
        self.assertEqual(d.info['place']['hosts']['worker_a']['charged'], 20.0)

    def test_the_charge_table_values_are_used(self):
        i1 = host({'b': 1, 'c': 1, 'd': 0}, load5='50.0')
        led = '# %d CHARGE b 4\nb %d\n# %d CHARGE c 15\nc %d\n' % (NOW - 100, NOW - 100, NOW - 60, NOW - 60)
        d = run(['b', 'c', 'd'], i1, None, {}, ledger=led, lk_kw={'place': ON, 'charge_by_kind': '5 nothing-matches\n'})
        self.assertEqual(d.info['place']['hosts']['worker_a']['charged'], 19.0)

    def test_the_load_hold_still_applies(self):
        i1, i2 = both('95.0', '20.0')
        d = go(ON + 'target 90\n', i1, i2)
        self.assertEqual(d.info['host'], 'worker_b')
        self.assertTrue(any(s.startswith('LOAD-HOLD 90') for s in d.says()))

    def test_a_lowered_load_hold_still_bars_a_host_the_rule_would_admit(self):
        # rr/LOAD-HOLD lowered to 60 by a person: 50 + two rows still running (20) = 70 is over the hold, though 70 + 10 is at the target
        i1 = host({'b': 2, 'c': 0}, load5='50.0')
        led = 'b %d\nb %d\n' % (NOW - 100, NOW - 200)
        d = go(ON, i1, None, ledger=led, env={'SLOTPICK_HOLD_OK': '1'}, hs_kw={'load_hold': '60\n'})
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertIn('over hold 60', d.says()[-1])
        self.assertEqual(go(ON, i1, None, ledger=led, env={'SLOTPICK_HOLD_OK': '1'}).rc, 0)   # control: at the usual hold it starts

    def test_a_host_with_no_load_reading_keeps_the_bash_rule(self):
        i1 = host({'b': 0, 'c': 0}, load5=None)
        i2 = host({'9': 0, '4': 0}, load5='70.0')
        d = go(ON, i1, i2, ledger='b %d\n' % (NOW - 30))                          # worker_a unread load: its 120 s gap holds
        self.assertEqual(d.info['host'], 'worker_b')
        self.assertNotIn('worker_a', d.info['place']['hosts'])


RED = 'mode redirect\n'
BUSIER_FIRST = ['9', '4', 'e', 'f']      # the picker takes the first of equally good slots: here one on worker_b. All four are
LIGHTER_FIRST = ['e', 'f', '9', '4']     # light slots (b and c of SLOTS are heavy: a light row leaves them while a light slot is empty)


def both2(l5_1, l5_2, l1_1=None, l1_2=None, q1=(0, 0), q2=(0, 0)):
    return (host({'e': q1[0], 'f': q1[1]}, load5=l5_1, load1=l1_1), host({'9': q2[0], '4': q2[1]}, load5=l5_2, load1=l1_2))


def spike(l1_2='90.0', q1=(0, 0), q2=(0, 0)):
    """The case the redirect is for. worker_b's 5-minute load is the LOWER (55 against 60), so the picker prefers it: its
    score adds a minute to every slot of the host with the higher 5-minute load. But worker_b's 1-minute load has just
    jumped (rows started on it a moment ago are compiling), so its projected load is the higher."""
    return both2('60.0', '55.0', l1_1='55.0', l1_2=l1_2, q1=q1, q2=q2)


def gor(place, i1, i2, ledger=None, env=None, args=BUSIER_FIRST, **kw):
    lk = {'place': place}
    lk.update(kw.pop('lk_kw', {}))
    return run(args, i1, i2, env or {}, ledger=ledger, lk_kw=lk, **kw)


RCASES = [(spike(), None), (spike(), 'e %d\n' % (NOW - 16)), (spike(), 'e %d\n9 %d\n' % (NOW - 16, NOW - 20)), (spike(), '9 %d\n' % (NOW - 16)),
          (spike(q1=(1, 0)), None), (spike(q1=(2, 3)), None), (spike(q2=(1, 1)), None), (spike('64.0'), None), (spike('66.0'), None),
          (both2('50.0', '67.5'), None), (both2('50.0', '67.5'), 'e %d\n' % (NOW - 16)), (both2('85.0', '67.5'), 'e %d\n' % (NOW - 200)),
          (both2('91.0', '20.0'), None), (both2('67.5', '50.0'), None), (both2('30.0', '89.0'), None), (both2('89.0', '30.0'), None),
          (both2('50.0', '67.5', l1_1='95.0'), None), (both2('67.5', '50.0', l1_2='95.0'), None), (both2('88.0', '50.0', l1_2='99.0'), 'e %d\n' % (NOW - 200))]


class Redirect(unittest.TestCase):
    """mode redirect (the observer, 8 Dec 2026): the picker decides as it always does; the start is moved to the other
    host only when that host is open to this caller under every one of the picker's own rules, has a slot no worse than
    the picker's, and is lighter by more than the margin. It never holds, never delays, never uses a host the picker
    would have refused. (9.3 hours in observe: the rule as built would have HELD 27% of starts; this form holds none.)"""

    def test_the_setting(self):
        self.assertEqual(pick.place_params(RED)['mode'], 'redirect')

    def test_the_picker_already_prefers_the_host_with_the_lower_five_minute_load(self):
        # so with two equal slots and nothing else to tell the hosts apart, there is nothing to redirect
        for args in (BUSIER_FIRST, LIGHTER_FIRST):
            i1, i2 = both2('50.0', '67.5')
            a, d = gor(None, i1, i2, args=args), gor(RED, i1, i2, args=args)
            self.assertEqual(a.info['host'], 'worker_a')
            self.assertTrue(same_answer(a, d))

    def test_both_hosts_open_and_the_picker_took_the_busier_the_start_moves(self):
        i1, i2 = spike()
        a = gor(None, i1, i2)
        self.assertEqual((a.out, a.rc, a.info['host']), ('9', 0, 'worker_b'))                  # the picker: the lower 5-minute load
        d = gor(RED, i1, i2)
        self.assertEqual((d.out, d.rc, d.info['host']), ('e', 0, 'worker_a'))
        self.assertEqual(ledger_lines(d), ['e %d' % NOW])                                      # one start, charged to the host that got it
        self.assertTrue(any(s.startswith('PLACE-REDIRECT: worker_a (projected 60.00) is more than 5 lighter than worker_b (90.00): '
                                         'slot e takes the start the picker gave to 9') for s in d.says()), d.says())
        self.assertEqual(d.info['place']['redirect'], {'from': '9', 'to': 'e', 'from_host': 'worker_b', 'to_host': 'worker_a', 'from_pl': 90.0, 'to_pl': 60.0})
        self.assertEqual(d.info['place']['open'], ['worker_a', 'worker_b'])

    def test_observe_records_the_redirect_and_answers_as_the_picker(self):
        i1, i2 = spike()
        a, o = gor(None, i1, i2), gor(OBS, i1, i2)
        self.assertTrue(same_answer(a, o))
        self.assertEqual((o.info['place']['redirect']['from'], o.info['place']['redirect']['to']), ('9', 'e'))
        self.assertEqual(gor(RED, i1, i2).out, o.info['place']['redirect']['to'])              # observe says what redirect does

    def test_within_the_margin_nothing_moves(self):
        for l1 in ('50.0', '60.0', '64.9', '65.0'):                                            # worker_a is at 60 projected
            i1, i2 = spike(l1)
            a, d = gor(None, i1, i2), gor(RED, i1, i2)
            self.assertEqual(a.out, '9', l1)
            self.assertTrue(same_answer(a, d), l1)
            self.assertIsNone(d.info['place']['redirect'], l1)
        i1, i2 = spike('65.1')                                                                 # 5.1 lighter: it moves
        self.assertEqual(gor(RED, i1, i2).out, 'e')

    def test_the_picker_already_took_the_lighter_host_nothing_moves(self):
        i1, i2 = both2('67.5', '50.0')
        a, d = gor(None, i1, i2), gor(RED, i1, i2)
        self.assertEqual(a.out, '9')
        self.assertTrue(same_answer(a, d))

    def test_a_lighter_host_inside_its_start_gap_is_not_used(self):
        # the difference from mode on: 6 Dec's overload case stays exactly as the picker decides it
        i1, i2 = spike()
        led = 'e %d\n' % (NOW - 16)
        a, d = gor(None, i1, i2, ledger=led), gor(RED, i1, i2, ledger=led)
        self.assertEqual((a.rc, a.info['host']), (0, 'worker_b'))
        self.assertTrue(same_answer(a, d), (a.effects, d.effects))
        self.assertEqual(d.info['place']['open'], ['worker_b'])
        self.assertEqual(gor(ON, i1, i2, ledger=led).info['host'], 'worker_a')                 # mode on would have crossed the gap

    def test_it_never_holds_and_never_starts_what_the_picker_holds(self):
        i1, i2 = both2('60.0', '60.0')
        led = 'e %d\n9 %d\n' % (NOW - 30, NOW - 40)                                            # both inside the 120 s gap
        env = {'SLOTPICK_HOLD_OK': '1'}
        a, d = gor(None, i1, i2, ledger=led, env=env), gor(RED, i1, i2, ledger=led, env=env)
        self.assertEqual((a.rc, a.out), (4, 'HOLD'))
        self.assertTrue(same_answer(a, d))
        self.assertEqual(gor(ON, i1, i2, ledger=led, env=env).rc, 0)                           # mode on would have started one
        i1, i2 = both2('79.0', '79.0')                                                         # over the rule's target, under the hold: on HOLDS
        self.assertEqual(gor(ON, i1, i2, env=env).rc, 4)
        a, d = gor(None, i1, i2, env=env), gor(RED, i1, i2, env=env)
        self.assertEqual(a.rc, 0)
        self.assertTrue(same_answer(a, d))

    def test_a_lighter_host_over_the_load_hold_is_not_used(self):
        i1 = host({'e': 0, 'f': 0}, load5='85.0')                                              # 85 + a flat charge of 10 for its last pick = 95 over the hold of 90
        i2 = host({'9': 0, '4': 0}, load5='88.0', load1='99.0')                                # the rule's projected load is far higher here
        led = 'e %d\n' % (NOW - 200)
        a, d = gor(None, i1, i2, ledger=led), gor(RED, i1, i2, ledger=led)
        self.assertEqual(a.info['host'], 'worker_b')
        self.assertTrue(same_answer(a, d))

    def test_only_a_slot_no_worse_than_the_pickers_is_taken(self):
        # the lighter host has only slots with a row waiting: the picker took an EMPTY slot on the busier host. Moving the
        # start behind a waiting row would make it later than the picker's, so it stays.
        i1, i2 = spike(q1=(1, 1))
        a, d = gor(None, i1, i2), gor(RED, i1, i2)
        self.assertEqual(a.out, '9')
        self.assertTrue(same_answer(a, d))
        self.assertIsNone(d.info['place']['redirect'])
        i1, i2 = spike(q1=(1, 0))                                                              # one empty slot there: that one is taken
        self.assertEqual(gor(RED, i1, i2).out, 'f')
        i1, i2 = spike(q1=(1, 1), q2=(1, 1))                                                   # the picker's own slot has a row waiting too: equal, so it moves
        self.assertEqual(gor(None, i1, i2).out, '9')
        self.assertEqual(gor(RED, i1, i2).out, 'e')

    def test_a_light_row_is_not_moved_onto_a_heavy_slot(self):
        # found by this file's first fixture: the picker keeps a light row off the heavy slots while a light slot is empty
        # anywhere. b and c are heavy slots on worker_a: the lighter host has nothing the picker's own choice would accept.
        i1 = host({'b': 0, 'c': 0}, load5='60.0', load1='55.0')
        i2 = host({'9': 0, '4': 0}, load5='55.0', load1='90.0')
        a, d = gor(None, i1, i2, args=['9', '4', 'b', 'c']), gor(RED, i1, i2, args=['9', '4', 'b', 'c'])
        self.assertEqual(a.out, '9')
        self.assertTrue(same_answer(a, d))
        self.assertIsNone(d.info['place']['redirect'])

    def test_a_caller_with_slots_on_one_host_gets_the_pickers_answer(self):
        i1, i2 = spike()
        a, d = gor(None, i1, i2, args=['9', '4']), gor(RED, i1, i2, args=['9', '4'])
        self.assertEqual(a.out, '9')
        self.assertTrue(same_answer(a, d))

    def test_a_host_that_was_not_read_changes_nothing(self):
        i2 = host({'9': 0, '4': 0}, load5='67.5')
        a, d = gor(None, 'UNREAD', i2), gor(RED, 'UNREAD', i2)
        self.assertTrue(same_answer(a, d))

    def test_never_worse_than_the_picker_over_the_fixture_cases(self):
        env = {'SLOTPICK_HOLD_OK': '1'}
        n_moved = 0
        for args in (LIGHTER_FIRST, BUSIER_FIRST, SLOTS):
            for (i1, i2), led in RCASES + (AbsentAndObserve.CASES if args is SLOTS else []):
                a, o, d = (gor(pl, i1, i2, ledger=led, env=env, args=args) for pl in (None, OBS, RED))
                self.assertEqual(d.rc, a.rc, (args, led))
                if a.rc != 0:
                    self.assertTrue(same_answer(a, d), (args, led))                            # a hold or a refusal: the picker's, byte for byte
                    continue
                if d.out == a.out:
                    self.assertTrue(same_answer(a, d), (args, led))
                    continue
                n_moved += 1
                pl = o.info['place']
                frm, to = a.info['host'], d.info['host']
                self.assertNotEqual(frm, to)
                self.assertIn(to, pl['open'])                                                  # a host the picker itself had open
                self.assertTrue(pl['hosts'][to]['parity_cand'])
                self.assertGreater(pl['hosts'][frm]['pl'] - pl['hosts'][to]['pl'], pl['margin'])
                self.assertEqual(ledger_lines(d), ['%s %d' % (d.out, NOW)])                    # one start, as the picker's
        self.assertGreater(n_moved, 2)

    def test_the_overload_bar_sets_the_file_aside_in_this_mode_too(self):
        i1, i2 = both2('92.5', '40.0')
        d = gor(RED, i1, i2)
        self.assertTrue(any(e[0] == 'revert' and e[1] == 'SCHED-V3-PLACE' for e in d.effects), d.effects)


class ObserveSaysWhatOnDoes(unittest.TestCase):
    """The observe hour is only worth something if "would" is what mode on really does. A grid of loads, start ages and
    slot states: for each, the observe line's "would" must be the host mode on picks (or HOLD when it holds)."""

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
            env = {'SLOTPICK_HOLD_OK': '1'}
            obs = go(OBS, i1, i2, ledger=led, env=env)
            on = go(ON, i1, i2, ledger=led, env=env)
            if 'place' not in obs.info:                   # a host over the rule's own bar: the file is set aside, no rule
                self.assertTrue(any(e[0] == 'revert' for e in obs.effects))
                continue
            would = obs.info['place']['would']
            got = on.info['host'] if on.rc == 0 else 'HOLD'
            n += 1
            holds += got == 'HOLD'
            moves += got != 'HOLD' and obs.rc == 0 and obs.info['host'] != got
            if would == 'either':
                self.assertIn(got, ('worker_a', 'worker_b'), (l1, l2, age1, age2, held1, l1min))
            else:
                self.assertEqual(would, got, (l1, l2, age1, age2, held1, l1min, obs.info['place']))
            self.assertEqual(on.info['place']['would'], would)
        self.assertGreater(n, 800)
        self.assertGreater(holds, 50)                     # the grid reaches holds,
        self.assertGreater(moves, 50)                     # and picks the bash picker would have placed on the other host

    def test_the_line_carries_what_is_needed_to_judge_another_target(self):
        i1, i2 = both('74.0', '79.0')
        pl = go(OBS, i1, i2).info['place']
        self.assertEqual((pl['target'], pl['my'], pl['mingap'], pl['margin'], pl['hold']), (80.0, 10.0, 15, 5.0, 90.0))
        h = pl['hosts']['worker_a']
        self.assertEqual((h['pl'], h['load5'], h['charged'], h['recent'], h['over_hold'], h['cand']), (74.0, 74.0, 0.0, 0, False, False))
        self.assertEqual(pl['would'], 'HOLD')             # 74 + 10 and 79 + 10 are both over 80 ...
        self.assertEqual(go('mode observe\ntarget 85\n', i1, i2).info['place']['would'], 'worker_a')   # ... and at 85 worker_a takes it


class Revert(unittest.TestCase):
    def test_a_host_over_the_bar_sets_the_file_aside_and_the_answer_is_the_bash_pickers(self):
        i1, i2 = both('50.5', '93.0')
        led = 'b %d\n' % (NOW - 16)
        a = go(None, i1, i2, ledger=led)
        d = go(ON, i1, i2, ledger=led)
        rev = [e for e in d.effects if e[0] == 'revert']
        self.assertEqual([(e[1], e[2][:44]) for e in rev], [('SCHED-V3-PLACE', 'PLACE-REVERT: worker_b load5 93.0 is over re')])
        self.assertEqual((d.out, d.rc), (a.out, a.rc))
        self.assertEqual([e for e in d.effects if e[0] != 'revert'], a.effects)
        self.assertNotIn('place', d.info)

    def test_in_hand_over_mode_it_is_set_aside_too_and_is_not_a_fault(self):
        i1, i2 = both('50.5', '93.0')
        d = go(ON, i1, i2, inp_kw={'handover': True})
        self.assertIsNone(d.fault)
        self.assertEqual([e[1] for e in d.effects if e[0] == 'revert'], ['SCHED-V3-PLACE'])

    def test_observe_mode_reverts_as_well(self):
        i1, i2 = both('50.5', '93.0')
        self.assertEqual([e[1] for e in go(OBS, i1, i2).effects if e[0] == 'revert'], ['SCHED-V3-PLACE'])

    def test_at_the_bar_exactly_nothing_is_set_aside(self):
        i1, i2 = both('50.5', '92.0')
        self.assertEqual([e for e in go(ON + 'target 90\n', i1, i2).effects if e[0] == 'revert'], [])


if __name__ == '__main__':
    unittest.main()
