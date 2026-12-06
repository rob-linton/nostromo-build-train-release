#!/usr/bin/env python3
"""test_head.py: the asking-head rule (rr/SCHED-V3-HEAD, docs/HEAD-RULE.md) through the PURE decision function.
Every clause both ways; with the file absent or in observe mode every answer is the bash picker's.
python3 tests/test_head.py"""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pick  # noqa: E402
from test_decide import run, host, wline, waiters, NOW, NOPACE  # noqa: E402

CLASSES = {'class-release.txt': '111\n', 'class-members.txt': '222\n', 'class-onething.txt': '333\n'}
TL = 'l1tl85926 #85926'                       # a full test-suite row by its hint, as the picker reads it
ON, OBS = 'mode on\n', 'mode observe\n'


def call(wid, hint, wfile, head=None, tl=(0, 0), cap='5\n', env=None, ledger=None, load=('20.0', '20.0'), i2=True, alive=('778',)):
    e = dict(NOPACE, SLOTPICK_WAITER_ID=wid, SLOTPICK_TAGHINT=hint, SLOTPICK_HOLD_OK='1', SLOTPICK_WAITER_PID='778')
    e.update(env or {})
    h1 = host({'b': 0, 'c': 1}, load[0], tl=tl[0])
    h2 = host({'9': 0, '4': 1}, load[1], tl=tl[1]) if i2 else None
    return run(['b', 'c', '9', '4'] if i2 else ['b', 'c'], h1, h2, e, ledger=ledger, inp_kw={'ordered': True, 'class_files': CLASSES},
               hs_kw={'tl_cap': cap}, lk_kw={'waiters': wfile, 'head': head}, alive=alive)


def ids(d):
    return [ln.split('\t')[0] for ln in waiters(d)]


class Params(unittest.TestCase):
    def test_absent_is_none_and_defaults(self):
        self.assertIsNone(pick.head_params(None))
        self.assertEqual(pick.head_params(''), {'mode': 'observe', 'asking': 105})
        self.assertEqual(pick.head_params('mode on\nasking 90 # why\n'), {'mode': 'on', 'asking': 90})

    def test_bad_values_keep_the_default(self):
        for text in ('mode loud\n', 'asking 59\n', 'asking 120\n', 'asking 1e2\n', 'asking\n', 'asking -90\n', '# mode on\n'):
            self.assertEqual(pick.head_params(text), {'mode': 'observe', 'asking': 105}, text)
        self.assertEqual(pick.head_params('asking 60\n')['asking'], 60)
        self.assertEqual(pick.head_params('asking 119\n')['asking'], 119)


class Walk(unittest.TestCase):
    """head_effective alone."""
    def w(self, *specs):
        by = {}
        for wid, seen_ago, hint in specs:
            by[wid] = [wid, '5', str(NOW - 500), str(NOW - seen_ago), '777', '0', hint]
        return [s[0] for s in specs], by

    def test_boundary_of_asking(self):
        r, by = self.w(('a', 105, 'x'), ('me', 0, 'x'))
        self.assertEqual(pick.head_effective(r, by, 'me', NOW, 105, False)[0], 'a')       # exactly 105 s: still asking
        r, by = self.w(('a', 106, 'x'), ('me', 0, 'x'))
        eff, passed = pick.head_effective(r, by, 'me', NOW, 105, False)
        self.assertEqual((eff, [p[0] for p in passed]), ('me', ['a']))

    def test_capped_only_when_cap_full_and_a_test_suite_hint(self):
        r, by = self.w(('a', 0, TL), ('me', 0, 'x'))
        self.assertEqual(pick.head_effective(r, by, 'me', NOW, 105, True)[0], 'me')
        self.assertEqual(pick.head_effective(r, by, 'me', NOW, 105, False)[0], 'a')
        r, by = self.w(('a', 0, 'gated85000 #85000'), ('me', 0, 'x'))
        self.assertEqual(pick.head_effective(r, by, 'me', NOW, 105, True)[0], 'a')

    def test_the_picker_s_own_hint_test(self):
        for hint, tl in (('l1tl85926 #85926', True), ('q.sh abc cover1g scripts/check-tests-lane.sh', True), ('l1tl85926b', True),
                         ('xl1tl85926', False), ('l1tl159', False), ('l1t85926f', False), ('cover85926gf384', False), ('', False)):
            r, by = self.w(('a', 0, hint), ('me', 0, 'x'))
            self.assertEqual(pick.head_effective(r, by, 'me', NOW, 105, True)[0], 'me' if tl else 'a', hint)

    def test_stops_at_the_first_waiter_that_is_asking_and_able(self):
        r, by = self.w(('a', 110, 'x'), ('b', 0, TL), ('c', 3, 'x'), ('d', 200, 'x'), ('me', 0, 'x'))
        eff, passed = pick.head_effective(r, by, 'me', NOW, 105, True)
        self.assertEqual((eff, [p[0] for p in passed]), ('c', ['a', 'b']))               # d is never looked at

    def test_an_unreadable_line_is_never_passed_over(self):
        r, by = self.w(('a', 200, 'x'), ('me', 0, 'x'))
        by['a'][3] = 'soon'
        self.assertEqual(pick.head_effective(r, by, 'me', NOW, 105, True)[0], 'a')
        by['a'] = by['a'][:6]
        self.assertEqual(pick.head_effective(r, by, 'me', NOW, 105, True)[0], 'a')
        del by['a']
        self.assertEqual(pick.head_effective(r, by, 'me', NOW, 105, True)[0], 'a')

    def test_me_first_and_me_absent(self):
        r, by = self.w(('me', 0, 'x'), ('a', 0, 'x'))
        self.assertEqual(pick.head_effective(r, by, 'me', NOW, 105, True), ('me', []))
        r, by = self.w(('a', 200, 'x'), ('b', 0, 'x'))
        self.assertEqual(pick.head_effective(r, by, 'zz', NOW, 105, True)[0], 'b')
        self.assertEqual(pick.head_effective([], {}, 'zz', NOW, 105, True), (None, []))


class Rule(unittest.TestCase):
    """through decide(): what a caller is answered."""
    QUIET = wline('lau', 2, 600, seen_ago=110, hint='l5g91x85913 #222') + '\n'            # a launcher that went quiet
    LIVE = wline('lau', 2, 600, seen_ago=100, hint='l5g91x85913 #222') + '\n'
    CAPPED = wline('tl', 2, 600, seen_ago=3, hint='l1tl85926 #222') + '\n'

    def test_absent_and_observe_answer_as_the_picker_does(self):
        for wf, tl in ((self.QUIET, (0, 0)), (self.CAPPED, (5, 5))):
            base = call('me', 'cover1 #555', wf, None, tl)
            obs = call('me', 'cover1 #555', wf, OBS, tl)
            self.assertEqual((base.out, base.rc), ('HOLD', 4))
            self.assertEqual((obs.out, obs.rc, obs.says(), obs.effects), (base.out, base.rc, base.says(), base.effects))
            self.assertNotIn('head', base.info)
            self.assertTrue(obs.info['head']['would_go_on'])
            self.assertEqual(obs.info['head']['mode'], 'observe')

    def test_a_yielding_head_is_passed_over_and_is_the_head_again_when_it_asks(self):
        d = call('me', 'cover1 #555', self.QUIET, ON)
        self.assertEqual(d.rc, 0)
        self.assertIn(d.out, ('b', '9'))
        self.assertEqual(ids(d), ['lau'])                       # the passed-over waiter keeps its line...
        self.assertEqual(waiters(d)[0].split('\t')[2], str(NOW - 600))   # ...and its enqueue time
        self.assertIn('HEAD: me goes ahead of 1 better-ranked waiter(s): lau (not asking: last seen 110s ago)', ' '.join(d.says()))
        back = call('lau', 'l5g91x85913 #222', self.QUIET + wline('me', 5, 50) + '\n', ON)
        self.assertEqual(back.rc, 0)                            # it asks: it is the head, as today

    def test_a_slow_but_live_head_is_not_jumped(self):
        d = call('me', 'cover1 #555', self.LIVE, ON)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertIn('WAIT: head is lau', ' '.join(d.says()))
        self.assertFalse(d.info['head']['would_go_on'])
        self.assertEqual(call('me', 'cover1 #555', self.LIVE, 'mode on\nasking 99\n').rc, 0)     # the figure is the file's

    def test_a_capped_head_is_passed_over_only_while_every_host_is_at_the_cap(self):
        self.assertEqual(call('me', 'gated1 #555', self.CAPPED, ON, tl=(5, 5)).rc, 0)
        self.assertEqual(call('me', 'gated1 #555', self.CAPPED, ON, tl=(5, 4)).rc, 4)            # a host has room for it: order holds
        self.assertEqual(call('me', 'gated1 #555', self.CAPPED, ON, tl=(4, 5)).rc, 4)
        self.assertEqual(call('me', 'gated1 #555', self.CAPPED, ON, tl=(5, 5), cap='0\n').rc, 4)  # no cap in force
        self.assertEqual(call('me', 'gated1 #555', self.CAPPED, ON, tl=(5, 5), cap=None).rc, 4)
        # when a host drops under the cap the test-suite row is the head and starts next
        d = call('tl', 'l1tl85926 #222', self.CAPPED + wline('me', 5, 50) + '\n', ON, tl=(5, 4))
        self.assertEqual((d.rc, d.out), (0, '9'))

    def test_missing_data_never_lets_a_caller_jump(self):
        self.assertEqual(call('me', 'gated1 #555', self.CAPPED, ON, tl=(5, 5), i2=False).rc, 4)  # worker_b was not read
        d = run(['b', 'c', '9', '4'], host({'b': 0, 'c': 1}, tl=5), 'UNREAD',
                dict(NOPACE, SLOTPICK_WAITER_ID='me', SLOTPICK_TAGHINT='gated1 #555', SLOTPICK_HOLD_OK='1', SLOTPICK_WAITER_PID='778'),
                inp_kw={'ordered': True, 'class_files': CLASSES}, hs_kw={'tl_cap': '5\n'}, lk_kw={'waiters': self.CAPPED, 'head': ON}, alive=('778',))
        self.assertEqual(d.rc, 4)
        notl = host({'b': 0, 'c': 1}).replace('TLCOUNT 0\n', '')                                 # a host read without its count
        self.assertNotIn('TLCOUNT', notl)
        d = run(['b', 'c', '9', '4'], notl, host({'9': 0, '4': 1}, tl=5),
                dict(NOPACE, SLOTPICK_WAITER_ID='me', SLOTPICK_TAGHINT='gated1 #555', SLOTPICK_HOLD_OK='1', SLOTPICK_WAITER_PID='778'),
                inp_kw={'ordered': True, 'class_files': CLASSES}, hs_kw={'tl_cap': '5\n'}, lk_kw={'waiters': self.CAPPED, 'head': ON}, alive=('778',))
        self.assertEqual(d.rc, 4)

    def test_two_capped_rows_in_a_row_and_a_test_suite_row_behind_them(self):
        wf = self.CAPPED + wline('tl2', 2, 500, seen_ago=5, hint='q.sh abc cover85894gf384 scripts/check-tests-lane.sh') + '\n'
        d = call('me', 'gated1 #555', wf, ON, tl=(5, 5))
        self.assertEqual(d.rc, 0)
        self.assertEqual(d.info['head']['n_passed'], 2)
        self.assertEqual(ids(d), ['tl', 'tl2'])
        # a test-suite row behind a capped test-suite head is refused at the cap like any head, and is not a start gained
        d = call('tl3', 'l3tl85916 #555', wf, ON, tl=(5, 5))
        self.assertEqual(d.rc, 4)
        self.assertIn('HOLD: TL-CAP', ' '.join(d.says()))
        self.assertNotIn('head', d.info)

    def test_a_head_held_for_everyone_is_not_jumped(self):
        # the pace: every host inside its start gap -> the caller itself is held at the pace, before the head test
        led = 'b %d\n9 %d\n' % (NOW - 10, NOW - 10)
        d = call('me', 'gated1 #555', self.QUIET, ON, env={'SLOTPICK_HOST_GAP_S': '120'}, ledger=led)
        self.assertEqual(d.rc, 4)
        self.assertIn('HOLD: PACE', ' '.join(d.says()))
        # the load hold
        d = call('me', 'gated1 #555', self.QUIET, ON, load=('95.0', '95.0'))
        self.assertEqual(d.rc, 4)
        self.assertIn('LOAD-HOLD', ' '.join(d.says()))

    def test_the_jumper_is_itself_subject_to_the_limits(self):
        # one host over the hold: the jumper may only use the other
        d = call('me', 'gated1 #555', self.QUIET, ON, load=('95.0', '20.0'))
        self.assertEqual((d.rc, d.out), (0, '9'))
        # a jumper that is a test-suite row with one host at the cap goes to the other host only
        d = call('me', 'l2tl85917 #555', self.QUIET, ON, tl=(5, 0))
        self.assertEqual((d.rc, d.out), (0, '9'))

    def test_class_order_among_asking_startable_waiters_is_today_s(self):
        wf = self.QUIET + wline('c3', 3, 100, seen_ago=2, hint='x #333') + '\n'
        d = call('me', 'gated1 #555', wf, ON)
        self.assertEqual(d.rc, 4)                               # the quiet class-2 head is passed over, but c3 is asking and able
        self.assertEqual(d.info['head']['eff_head'], 'c3')
        self.assertEqual(call('c3', 'x #333', self.QUIET + wline('me', 5, 300) + '\n', ON).rc, 0)
        # an older waiter of the caller's own class that is asking still goes first
        wf = self.QUIET + wline('old5', 5, 900, seen_ago=2, hint='x #556') + '\n'
        self.assertEqual(call('me', 'gated1 #555', wf, ON).rc, 4)

    def test_not_ordered_or_no_file_changes_nothing(self):
        e = dict(NOPACE, SLOTPICK_TAGHINT='gated1 #555', SLOTPICK_HOLD_OK='1')
        d = run(['b', 'c'], host({'b': 0, 'c': 1}), None, e, lk_kw={'waiters': self.QUIET, 'head': ON})
        self.assertEqual(d.rc, 0)
        self.assertNotIn('head', d.info)

    def test_the_log_view(self):
        d = call('me', 'cover1 #555', self.CAPPED, OBS, tl=(5, 5))
        h = d.info['head']
        self.assertEqual((h['head'], h['eff_head'], h['cap_full'], h['n_passed'], h['asking']), ('tl', 'me', True, 1, 105))
        self.assertEqual(h['passed'][0], ['tl', 'a full test-suite row and every host is at the cap'])
        self.assertEqual(h['slots_left'], 4)
        self.assertEqual((d.info['waiters_ahead'], d.info['waiters_behind']), (1, 0))
        hd = call('tl', 'l1tl85926 #222', self.CAPPED + wline('me', 5, 50) + '\n' + wline('me2', 5, 40) + '\n', OBS, tl=(5, 5))
        self.assertEqual((hd.rc, hd.info['waiters_ahead'], hd.info['waiters_behind']), (4, 0, 2))   # a refused head, two behind it
        d = call('tl', 'l1tl85926 #222', self.CAPPED + wline('me', 5, 50) + '\n', OBS, tl=(0, 0))   # the real head
        self.assertEqual((d.rc, d.info['head']['would_go_on'], d.info['head']['n_passed']), (0, False, 0))


class ObserveSaysWhatOnDoes(unittest.TestCase):
    """across a grid: observe never changes an answer, and on starts a row exactly when observe said would_go_on."""
    def test_grid(self):
        n = went = 0
        for head_seen in (0, 60, 105, 106, 119):
            for head_hint in ('l5g91x85913 #222', TL):
                for tl in ((0, 0), (5, 5), (5, 3)):
                    for second in (None, ('s', 3, 3, 'x #333'), ('s', 3, 110, 'x #333'), ('s', 5, 4, 'l3tl85916 #556')):
                        for me_hint in ('gated1 #555', 'l2tl85917 #555'):
                            for load in (('20.0', '20.0'), ('95.0', '20.0')):
                                wf = wline('hd', 2, 600, seen_ago=head_seen, hint=head_hint) + '\n'
                                if second:
                                    wf += wline(second[0], second[1], 300, seen_ago=second[2], hint=second[3]) + '\n'
                                base = call('me', me_hint, wf, None, tl, load=load)
                                obs = call('me', me_hint, wf, OBS, tl, load=load)
                                on = call('me', me_hint, wf, ON, tl, load=load)
                                n += 1
                                self.assertEqual((obs.out, obs.rc, obs.says(), obs.effects), (base.out, base.rc, base.says(), base.effects))
                                would = bool((obs.info.get('head') or {}).get('would_go_on'))
                                if would:
                                    went += 1
                                    self.assertEqual(base.rc, 4)
                                    self.assertEqual(on.rc, 0, (head_seen, head_hint, tl, second, me_hint, load))
                                else:
                                    self.assertEqual((on.out, on.rc, on.effects), (base.out, base.rc, base.effects))
        self.assertGreater(n, 400)
        self.assertGreater(went, 30)
        self.assertLess(went, n // 2)


if __name__ == '__main__':
    unittest.main()
