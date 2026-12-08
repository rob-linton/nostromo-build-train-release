#!/usr/bin/env python3
"""test_caphead.py: the confined head (rr/SCHED-V3-CAPHEAD, docs/CAPHEAD-RULE.md) through the PURE decision function.
Both halves of every clause; with the file absent or in observe mode every answer is as without the rule.
python3 tests/test_caphead.py"""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pick  # noqa: E402
from test_decide import run, host, wline, ledger_lines, NOW  # noqa: E402

CLASSES = {'class-release.txt': '111\n', 'class-members.txt': '222\n', 'class-onething.txt': '333\n'}
TL = 'l1tl85926 #222'                         # a full test-suite row by its hint, class 2
ON, OBS = 'mode on\n', 'mode observe\n'
GAP = {'SLOTPICK_HOST_GAP_S': '120', 'SLOTPICK_PICK_CHARGE': '0'}     # the start gap is asked; no points
PACED1 = 'b %d\n' % (NOW - 5)                 # worker_a started a row 5 s ago: inside any gap, so worker_a is paced
NONE = ''                                     # no recent start anywhere: both hosts open


def call(wid, hint, wfile, caphead=None, head=ON, ledger=PACED1, tl=(0, 5), cap='5\n', floor=None, h2=None):
    e = dict(GAP, SLOTPICK_WAITER_ID=wid, SLOTPICK_TAGHINT=hint, SLOTPICK_HOLD_OK='1', SLOTPICK_WAITER_PID='778')
    h1 = host({'b': 0, 'c': 1}, '20.0', tl=tl[0])
    h2 = h2 if h2 is not None else host({'9': 0, '4': 1}, '20.0', tl=tl[1])
    return run(['b', 'c', '9', '4'], h1, h2, e, ledger=ledger, inp_kw={'ordered': True, 'class_files': CLASSES},
               hs_kw={'tl_cap': cap}, lk_kw={'waiters': wfile, 'head': head, 'floor': floor, 'caphead': caphead}, alive=('778',))


TLHEAD = wline('tlhead', 2, 600, seen_ago=3, hint=TL) + '\n'                   # the head: a full test-suite row, asking
ME = wline('me', 5, 900, seen_ago=0, hint='cover1 #555') + '\n'                # this caller: an ordinary class 5 row


class Params(unittest.TestCase):
    def test_absent_is_none_and_the_modes(self):
        self.assertIsNone(pick.caphead_params(None))
        self.assertEqual(pick.caphead_params(''), {'mode': 'observe'})
        self.assertEqual(pick.caphead_params('mode on  # why\n'), {'mode': 'on'})
        for text in ('mode loud\n', '# mode on\n', 'mode\n', 'on\n'):
            self.assertEqual(pick.caphead_params(text), {'mode': 'observe'}, text)


class Confined(unittest.TestCase):
    def test_the_fault_itself_without_the_file_the_capped_host_stays_shut(self):
        d = call('me', 'cover1 #555', TLHEAD + ME)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertNotIn('caphead', d.info)
        self.assertEqual(ledger_lines(d), [])

    def test_on_an_ordinary_row_starts_on_the_host_at_its_cap(self):
        d = call('me', 'cover1 #555', TLHEAD + ME, caphead=ON)
        self.assertEqual((d.out, d.rc, d.info['host']), ('9', 0, 'worker_b'))
        self.assertEqual(d.info['caphead'], {'mode': 'on', 'open': ['worker_b'], 'capped': ['worker_b'], 'confined': True,
                                             'eff_head': 'me', 'n_passed': 1, 'would_go_on': True})
        self.assertTrue(any('CAPHEAD: me starts on worker_b' in x for x in d.says()))
        self.assertEqual(ledger_lines(d), ['9 %d' % NOW])

    def test_observe_answers_as_without_the_file_and_records_it(self):
        d = call('me', 'cover1 #555', TLHEAD + ME, caphead=OBS)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertTrue(d.info['caphead']['would_go_on'])
        self.assertEqual(d.info['caphead']['mode'], 'observe')
        self.assertEqual(ledger_lines(d), [])

    def test_one_under_the_cap_is_not_confined(self):
        d = call('me', 'cover1 #555', TLHEAD + ME, caphead=ON, tl=(0, 4))
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertEqual((d.info['caphead']['confined'], d.info['caphead']['capped']), (False, []))

    def test_the_other_host_open_too_is_not_confined_the_head_can_start_there(self):
        d = call('me', 'cover1 #555', TLHEAD + ME, caphead=ON, ledger=NONE)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertEqual((d.info['caphead']['open'], d.info['caphead']['capped'], d.info['caphead']['confined']),
                         (['worker_a', 'worker_b'], ['worker_b'], False))

    def test_the_capped_host_paced_as_well_is_a_pacing_refusal_as_before(self):
        d = call('me', 'cover1 #555', TLHEAD + ME, caphead=ON, ledger=PACED1 + '9 %d\n' % (NOW - 5))
        self.assertEqual(d.rc, 4)
        self.assertNotIn('caphead', d.info)                # the pace refused before the ordered stage: the rule is not reached

    def test_no_cap_file_means_no_host_is_at_a_cap(self):
        d = call('me', 'cover1 #555', TLHEAD + ME, caphead=ON, cap=None)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertFalse(d.info['caphead']['confined'])

    def test_a_count_that_was_not_read_is_not_at_the_cap(self):
        h2 = '\n'.join(x for x in host({'9': 0, '4': 1}, '20.0', tl=5).split('\n') if not x.startswith('TLCOUNT'))
        d = call('me', 'cover1 #555', TLHEAD + ME, caphead=ON, h2=h2)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertEqual(d.info['caphead']['capped'], [])

    def test_a_better_ranked_ordinary_row_that_is_asking_is_still_ahead(self):
        other = wline('other', 2, 300, seen_ago=3, hint='l5g91x85913 #222') + '\n'
        d = call('me', 'cover1 #555', TLHEAD + other + ME, caphead=ON)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertEqual((d.info['caphead']['eff_head'], d.info['caphead']['would_go_on']), ('other', False))
        d = call('other', 'l5g91x85913 #222', TLHEAD + wline('other', 2, 300, seen_ago=0, hint='l5g91x85913 #222') + '\n' + wline('me', 5, 900, seen_ago=3, hint='cover1 #555') + '\n', caphead=ON)
        self.assertEqual((d.out, d.rc), ('9', 0))          # and that row, asking, is the one that starts

    def test_a_better_ranked_ordinary_row_that_is_not_asking_is_passed_as_the_head_rule_passes_it(self):
        gone = wline('gone', 2, 300, seen_ago=118, hint='l5g91x85913 #222') + '\n'
        self.assertEqual(call('me', 'cover1 #555', TLHEAD + gone + ME, caphead=ON, head='mode on\nasking 119\n').rc, 4)
        gone = wline('gone', 2, 300, seen_ago=110, hint='l5g91x85913 #222') + '\n'
        d = call('me', 'cover1 #555', TLHEAD + gone + ME, caphead=ON)                    # default asking 105
        self.assertEqual((d.out, d.rc, d.info['caphead']['n_passed']), ('9', 0, 2))

    def test_a_release_row_that_is_ordinary_is_never_passed(self):
        rel = wline('rel', 1, 30, seen_ago=3, hint='l1k111 #111') + '\n'
        d = call('me', 'cover1 #555', rel + TLHEAD + ME, caphead=ON)
        self.assertEqual((d.out, d.rc, d.info['caphead']['eff_head']), ('HOLD', 4, 'rel'))

    def test_a_release_full_test_suite_head_cannot_use_the_capped_host_either(self):
        relTL = wline('reltl', 1, 30, seen_ago=3, hint='l1tl85111 #111') + '\n'
        d = call('me', 'cover1 #555', relTL + ME, caphead=ON)
        self.assertEqual((d.out, d.rc), ('9', 0))

    def test_a_full_test_suite_caller_never_goes_by_this_rule(self):
        w = TLHEAD + wline('me', 2, 100, seen_ago=0, hint='l2tl15000 #222') + '\n'
        d = call('me', 'l2tl15000 #222', w, caphead=ON)
        self.assertEqual(d.rc, 4)
        self.assertFalse((d.info.get('caphead') or {}).get('would_go_on', False))

    def test_without_the_asking_head_file_the_rule_is_not_read(self):
        d = call('me', 'cover1 #555', TLHEAD + ME, caphead=ON, head=None)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertNotIn('caphead', d.info)

    def test_with_the_asking_head_rule_only_observing_it_records_and_does_not_act(self):
        d = call('me', 'cover1 #555', TLHEAD + ME, caphead=ON, head=OBS)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertTrue(d.info['caphead']['would_go_on'])

    def test_every_host_at_the_cap_is_the_asking_head_rules_own_case(self):
        d = call('me', 'cover1 #555', TLHEAD + ME, caphead=ON, tl=(5, 5), ledger=NONE)
        self.assertEqual(d.rc, 0)
        self.assertEqual((d.info['head']['cap_full'], d.info['head']['would_go_on'], d.info['caphead']['would_go_on']), (True, True, False))
        self.assertFalse(any('CAPHEAD' in x for x in d.says()))

    def test_an_ordinary_head_starts_as_the_head_and_not_by_this_rule(self):
        w = wline('me', 2, 600, seen_ago=0, hint='l5g91x85913 #222') + '\n' + wline('tl2', 2, 300, seen_ago=3, hint=TL) + '\n'
        d = call('me', 'l5g91x85913 #222', w, caphead=ON)
        self.assertEqual((d.out, d.rc), ('9', 0))
        self.assertFalse(d.info['caphead']['would_go_on'])
        self.assertFalse(any('CAPHEAD' in x for x in d.says()))

    def test_a_start_the_asking_head_rule_already_gives_is_not_counted_as_this_rules(self):
        gone = wline('gone', 2, 300, seen_ago=110, hint='l5g91x85913 #222') + '\n'      # not asking: the head rule passes it
        d = call('me', 'cover1 #555', gone + ME, caphead=ON)
        self.assertEqual((d.out, d.rc), ('9', 0))
        self.assertEqual((d.info['head']['would_go_on'], d.info['caphead']['would_go_on']), (True, False))
        self.assertFalse(any('CAPHEAD' in x for x in d.says()))

    def test_the_head_itself_is_untouched(self):
        w = wline('tlhead', 2, 600, seen_ago=0, hint=TL) + '\n' + wline('me', 5, 900, seen_ago=3, hint='cover1 #555') + '\n'
        a = call('tlhead', TL, w, caphead=ON)
        b = call('tlhead', TL, w)
        self.assertEqual((a.out, a.rc, a.says()), (b.out, b.rc, b.says()))     # paced on its only host: the same refusal with and without the file

    def test_with_the_floor_on_a_floor_start_is_still_marked_as_one(self):
        old = wline('me', 5, 7201, seen_ago=0, hint='cover1 #555') + '\n'
        led = 'b %d\nc %d\n' % (NOW - 400, NOW - 5)                    # two ordinary starts (a floor start is due); worker_a paced
        d = call('me', 'cover1 #555', TLHEAD + old, caphead=ON, floor=ON, ledger=led)
        self.assertEqual(d.rc, 0)
        self.assertIn('# %d FLOOR me' % NOW, ledger_lines(d))
        self.assertFalse(any('CAPHEAD' in x for x in d.says()))


if __name__ == '__main__':
    unittest.main(verbosity=0)
