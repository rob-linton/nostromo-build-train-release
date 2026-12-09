#!/usr/bin/env python3
"""test_tlname.py: named rows ask the full test-suite cap (rr/SCHED-V3-TLNAME, docs/TLNAME-RULE.md) through the PURE
decision function. With the file absent or in observe mode every answer, every line said and every effect is as without
the rule.
python3 tests/test_tlname.py"""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pick  # noqa: E402
from test_decide import run, host  # noqa: E402

ON, OBS = 'mode on\n', 'mode observe\n'
NOPACE = {'SLOTPICK_HOST_GAP_S': '0', 'SLOTPICK_PICK_CHARGE': '0'}
TL = 'cover85442gf384 scripts/check-tests-lane.sh #85442'      # a full test-suite row by its hint
ORD = 'cover1 scripts/check-api-only-build.sh #555'            # an ordinary row


def named(tl1, tl2, rule, hint='l3s1tl mcp', cap='5\n', kind=None):
    """worker_a has the better slot (e, empty); worker_b's slot 9 already holds one row. So without the rule the row goes
    to worker_a whenever worker_a may take it."""
    e = dict(NOPACE, SLOTPICK_TAGHINT=hint)
    if kind:
        e['SLOTPICK_KIND'] = kind
    return run(['e', '9'], host({'e': 0}, '20.0', tl=tl1), host({'9': 1}, '20.0', tl=tl2), e, ledger='', hs_kw={'tl_cap': cap, 'tl_name': rule})


def same(a, b):
    return (a.out, a.rc, a.fault, a.effects) == (b.out, b.rc, b.fault, b.effects)


class NamedRows(unittest.TestCase):
    def test_params(self):
        self.assertIsNone(pick.tlname_params(None))
        self.assertEqual(pick.tlname_params(''), {'mode': 'observe'})
        self.assertEqual(pick.tlname_params('mode on # why\n'), {'mode': 'on'})
        for text in ('mode loud\n', '# mode on\n', 'on\n'):
            self.assertEqual(pick.tlname_params(text), {'mode': 'observe'}, text)

    def test_the_name_forms(self):
        for name, want in (('l3s1tl', True), ('l3s1tlf', True), ('l4lotl', True), ('l2lktl', True), ('l6tls', True),
                           ('l6tls86087', True), ('l3tls84961', True), ('l3tls84961r', True),
                           ('l6tls1', False), ('l6tls1234567', False), ('a86105tls', False), ('l5lkt', False), ('cover1tl', False),
                           ('l3s1tlfx', False), ('xl3s1tl', False), ('l3s1tl2', False), ('l1tl85926', False), ('gfe86105', False)):
            self.assertEqual(named(5, 0, OBS, hint=name + ' mcp').info['tlname']['named'], want, name)
        # a hint that names the script, or the tests-lane kind, is a full test-suite row already: not "named" by this rule
        self.assertEqual(named(5, 0, OBS, hint='l3s1tl check-tests-lane').info['tlname']['named'], False)
        self.assertEqual(named(5, 0, OBS, hint='l3s1tl mcp', kind='tests-lane').info['tlname']['named'], False)

    def test_the_two_rows_of_9_dec_that_made_eight_under_six(self):
        # 04:40:12Z l2lktl and 04:42:17Z l3tls84961, both with the hint '<name> mcp', started on worker_b at 6 of 6
        for hint in ('l2lktl mcp', 'l3tls84961 mcp'):
            a = named(6, 0, None, hint=hint, cap='6\n')
            self.assertEqual(a.info['host'], 'worker_a', hint)                 # without the rule: a seventh on the host at its cap
            self.assertNotIn('tlname', a.info)
            d = named(6, 0, ON, hint=hint, cap='6\n')
            self.assertEqual((d.out, d.info['host'], d.info['tlname']), ('9', 'worker_b', {'mode': 'on', 'named': True, 'cap': 6, 'at_cap': ['worker_a']}), hint)
            self.assertTrue(any('TL-CAP: worker_a(6/6): no more check-tests-lane rows there' in s for s in d.says()), d.says())
            w = named(6, 6, ON, hint=hint, cap='6\n')
            self.assertEqual(w.rc, 4, hint)                                    # both hosts at the cap: it waits like the others
            self.assertTrue(any(s.startswith('HOLD: TL-CAP: worker_a(6/6) worker_b(6/6): every host already runs') for s in w.says()), w.says())
            self.assertEqual(named(6, 6, None, hint=hint, cap='6\n').rc, 0)    # without the file it starts, a seventh
            o = named(6, 0, OBS, hint=hint, cap='6\n')
            self.assertTrue(same(a, o), hint)                                  # observe changes nothing
            self.assertEqual(o.info['tlname'], {'mode': 'observe', 'named': True, 'cap': 6, 'at_cap': ['worker_a']})

    def test_on_under_the_cap_nothing_changes(self):
        for hint in ('l3s1tl mcp', 'l3tls84961 mcp'):
            self.assertTrue(same(named(4, 0, None, hint=hint), named(4, 0, ON, hint=hint)), hint)

    def test_a_row_marked_tlscope_none_is_never_capped_by_its_name(self):
        # lane 6's uncapped form, by design (the observer approved it): "<tag> tlscope=none #<PR>". It runs no crate.
        for hint in ('l6tls86094 tlscope=none #86094', 'l3s1tl tlscope=none #1', 'l2lktl tlscope=none', 'tlscope=none'):
            d = named(6, 6, ON, hint=hint, cap='6\n')
            self.assertEqual((d.rc, d.info['tlname']['named']), (0, False), hint)       # both hosts at the cap: it still starts
            self.assertTrue(same(named(6, 6, None, hint=hint, cap='6\n'), d), hint)
        for hint in ('l6tls86094 tlscope=nonesuch', 'l6tls86094 xtlscope=none'):          # the word must stand alone
            self.assertEqual(named(6, 6, ON, hint=hint, cap='6\n').rc, 4, hint)

    def test_an_ordinary_row_and_a_hinted_row_are_untouched_by_it(self):
        for hint in (ORD, TL, 'l1tl85926 #222', 'gfe86105 #86105', ''):
            for tls in ((5, 0), (3, 1), (5, 5)):
                self.assertTrue(same(named(tls[0], tls[1], None, hint=hint), named(tls[0], tls[1], ON, hint=hint)), (hint, tls))

    def test_a_hinted_row_still_asks_the_cap_whatever_the_file_says(self):
        for rule in (None, OBS, ON):
            for hint, kind in ((TL, None), ('l1tl85926 #222', None), ('anything', 'tests-lane')):
                d = named(5, 0, rule, hint=hint, kind=kind)
                self.assertEqual(d.info['host'], 'worker_b', (rule, hint))          # worker_a is at its cap of 5
                self.assertEqual(named(5, 5, rule, hint=hint, kind=kind).rc, 4, (rule, hint))

    def test_the_cap_off_it_asks_nothing(self):
        self.assertTrue(same(named(9, 0, None, cap='0\n'), named(9, 0, ON, cap='0\n')))

    def test_a_host_that_was_not_read_counts_as_at_the_cap_for_a_named_row_too(self):
        e = dict(NOPACE, SLOTPICK_TAGHINT='l3s1tl mcp')
        d = run(['e', '9'], None, host({'9': 1}, '20.0', tl=0), e, ledger='', hs_kw={'tl_cap': '5\n', 'tl_name': ON})
        self.assertEqual(d.info.get('host'), 'worker_b')

    def test_observe_grid(self):
        n = 0
        for tl1 in (0, 4, 5, 6):
            for tl2 in (0, 5):
                for hint in ('l3s1tl mcp', 'l4lotl lakeon', 'l3s1tlf mcp', 'l3tls84961 mcp', 'l6tls86094 tlscope=none', ORD, TL):
                    self.assertTrue(same(named(tl1, tl2, None, hint=hint), named(tl1, tl2, OBS, hint=hint)), (tl1, tl2, hint)); n += 1
        self.assertEqual(n, 56)


if __name__ == '__main__':
    unittest.main(verbosity=0)
