import unittest

from train.sched import pick
from train.sched.tests.test_decide import run, host

ON, OBS = 'mode on\n', 'mode observe\n'
NOPACE = {'PICK_HOST_GAP_S': '0', 'PICK_PICK_CHARGE': '0'}
TL = 'batch91004demo full-suite #91004'
ORD = 'batch1 compile #555'


def named(tl1, tl2, rule, hint='w2redqa example', cap='5\n', kind=None):
    e = dict(NOPACE, PICK_TAGHINT=hint)
    if kind:
        e['PICK_KIND'] = kind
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
        for name, want in (('w2redqa', True), ('w2redqaf', True), ('w3greenqa', True), ('w1blueqa', True), ('w4qas', True),
                           ('w4qas91011', True), ('w3qas91001', True), ('w3qas91001r', True),
                           ('w4qas1', False), ('w4qas1234567', False), ('a90002qas', False), ('w4work', False), ('batch1qa', False),
                           ('w2redqafx', False), ('xw2redqa', False), ('w2redqa2', False), ('w1qa91009', False), ('check91014', False)):
            self.assertEqual(named(5, 0, OBS, hint=name + ' example').info['tlname']['named'], want, name)
        self.assertEqual(named(5, 0, OBS, hint='w2redqa full-suite').info['tlname']['named'], False)
        self.assertEqual(named(5, 0, OBS, hint='w2redqa example', kind='suite').info['tlname']['named'], False)

    def test_named_suite_at_capacity(self):
        for hint in ('w1blueqa example', 'w3qas91001 example'):
            a = named(3, 0, None, hint=hint, cap='3\n')
            self.assertEqual(a.info['host'], 'worker-a', hint)
            self.assertNotIn('tlname', a.info)
            d = named(3, 0, ON, hint=hint, cap='3\n')
            self.assertEqual((d.out, d.info['host'], d.info['tlname']), ('9', 'worker-b', {'mode': 'on', 'named': True, 'cap': 3, 'at_cap': ['worker-a']}), hint)
            self.assertTrue(any('SUITE-CAP: worker-a(3/3): no more full-suite rows there' in s for s in d.says()), d.says())
            w = named(3, 3, ON, hint=hint, cap='3\n')
            self.assertEqual(w.rc, 4, hint)
            self.assertTrue(any(s.startswith('HOLD: SUITE-CAP: worker-a(3/3) worker-b(3/3): every host already runs') for s in w.says()), w.says())
            self.assertEqual(named(3, 3, None, hint=hint, cap='3\n').rc, 0)
            o = named(3, 0, OBS, hint=hint, cap='3\n')
            self.assertTrue(same(a, o), hint)
            self.assertEqual(o.info['tlname'], {'mode': 'observe', 'named': True, 'cap': 3, 'at_cap': ['worker-a']})

    def test_on_under_the_cap_nothing_changes(self):
        for hint in ('w2redqa example', 'w3qas91001 example'):
            self.assertTrue(same(named(4, 0, None, hint=hint), named(4, 0, ON, hint=hint)), hint)

    def test_explicit_scope_exemption(self):
        for hint in ('w4qas91012 scope=none #91012', 'w2redqa scope=none #1', 'w1blueqa scope=none', 'scope=none'):
            d = named(3, 3, ON, hint=hint, cap='3\n')
            self.assertEqual((d.rc, d.info['tlname']['named']), (0, False), hint)
            self.assertTrue(same(named(3, 3, None, hint=hint, cap='3\n'), d), hint)
        for hint in ('w4qas91012 scope=nonesuch', 'w4qas91012 xscope=none'):
            self.assertEqual(named(3, 3, ON, hint=hint, cap='3\n').rc, 4, hint)

    def test_an_ordinary_row_and_a_hinted_row_are_untouched_by_it(self):
        for hint in (ORD, TL, 'w1qa91009 #222', 'check91014 #91014', ''):
            for tls in ((5, 0), (3, 1), (5, 5)):
                self.assertTrue(same(named(tls[0], tls[1], None, hint=hint), named(tls[0], tls[1], ON, hint=hint)), (hint, tls))

    def test_a_hinted_row_still_asks_the_cap_whatever_the_file_says(self):
        for rule in (None, OBS, ON):
            for hint, kind in ((TL, None), ('w1qa91009 #222', None), ('anything', 'suite')):
                d = named(5, 0, rule, hint=hint, kind=kind)
                self.assertEqual(d.info['host'], 'worker-b', (rule, hint))
                self.assertEqual(named(5, 5, rule, hint=hint, kind=kind).rc, 4, (rule, hint))

    def test_the_cap_off_it_asks_nothing(self):
        self.assertTrue(same(named(9, 0, None, cap='0\n'), named(9, 0, ON, cap='0\n')))

    def test_a_host_that_was_not_read_counts_as_at_the_cap_for_a_named_row_too(self):
        e = dict(NOPACE, PICK_TAGHINT='w2redqa example')
        d = run(['e', '9'], None, host({'9': 1}, '20.0', tl=0), e, ledger='', hs_kw={'tl_cap': '5\n', 'tl_name': ON})
        self.assertEqual(d.info.get('host'), 'worker-b')

    def test_observe_grid(self):
        n = 0
        for tl1 in (0, 4, 5, 3):
            for tl2 in (0, 5):
                for hint in ('w2redqa example', 'w3greenqa extra', 'w2redqaf example', 'w3qas91001 example', 'w4qas91012 scope=none', ORD, TL):
                    self.assertTrue(same(named(tl1, tl2, None, hint=hint), named(tl1, tl2, OBS, hint=hint)), (tl1, tl2, hint)); n += 1
        self.assertEqual(n, 56)


if __name__ == '__main__':
    unittest.main(verbosity=0)
