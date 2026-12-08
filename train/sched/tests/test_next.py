#!/usr/bin/env python3
"""test_next.py: the fast poll for the rows next to start (rr/SCHED-V3-NEXT, docs/NEXT-RULE.md) through the PURE decision
function. Both halves of every clause; with the file absent or in observe mode every answer is as without the rule; and
with it on, WHO may start never changes.
python3 tests/test_next.py"""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pick  # noqa: E402
from test_decide import run, host, wline, ledger_lines, waiters, NOW, NOPACE  # noqa: E402

CLASSES = {'class-release.txt': '111\n', 'class-members.txt': '222\n', 'class-onething.txt': '333\n'}
ON, OBS = 'mode on\n', 'mode observe\n'
GAP = {'SLOTPICK_HOST_GAP_S': '120', 'SLOTPICK_PICK_CHARGE': '0'}
BOTH_PACED = 'b %d\n9 %d\n' % (NOW - 5, NOW - 5)          # both hosts started a row 5 s ago: a pacing hold for everyone
HINT = 'l5g91x85913 #222'


def queue(me_pos, n=6, me_seen=0, quiet=()):
    """n class 2 rows r1..rn, oldest first (so r1 is the head); the caller is r<me_pos>; rows named in `quiet` were last
    seen 110 s ago: not asking (over the 105 s), and not yet pruned from the list (120 s)."""
    out = ''
    for i in range(1, n + 1):
        wid = 'r%d' % i
        out += wline(wid, 2, 1000 - i * 10, seen_ago=(me_seen if i == me_pos else (110 if wid in quiet else 3)),
                     pid=('778' if i == me_pos else '777'), hint=HINT) + '\n'
    return out


def call(me_pos, nxt=None, fast='1', ledger='', env=None, head=None, n=6, quiet=()):
    e = dict(NOPACE if not ledger else GAP, SLOTPICK_WAITER_ID='r%d' % me_pos, SLOTPICK_TAGHINT=HINT, SLOTPICK_HOLD_OK='1', SLOTPICK_WAITER_PID='778')
    if fast is not None:
        e['SLOTPICK_FASTPOLL_OK'] = fast
    e.update(env or {})
    return run(['b', 'c', '9', '4'], host({'b': 0, 'c': 1}, '20.0'), host({'9': 0, '4': 1}, '20.0'), e, ledger=ledger,
               inp_kw={'ordered': True, 'class_files': CLASSES}, lk_kw={'waiters': queue(me_pos, n, quiet=quiet), 'head': head, 'nxt': nxt}, alive=('778',))


class Params(unittest.TestCase):
    def test_absent_is_none_and_defaults(self):
        self.assertIsNone(pick.next_params(None))
        self.assertEqual(pick.next_params(''), {'mode': 'observe', 'rows': 4})
        self.assertEqual(pick.next_params('mode on\nrows 2  # why\n'), {'mode': 'on', 'rows': 2})

    def test_bad_values_keep_the_default(self):
        for text in ('mode loud\n', 'rows 0\n', 'rows 9\n', 'rows x\n', 'rows -2\n', '# mode on\n# rows 2\n', 'rows\n'):
            self.assertEqual(pick.next_params(text), {'mode': 'observe', 'rows': 4}, text)
        self.assertEqual(pick.next_params('rows 1\n')['rows'], 1)
        self.assertEqual(pick.next_params('rows 8\n')['rows'], 8)


class Rows(unittest.TestCase):
    def by(self, *specs):
        d = {}
        for wid, seen_ago in specs:
            d[wid] = [wid, '2', str(NOW - 500), str(NOW - seen_ago), '777', '0', HINT]
        return [s[0] for s in specs], d

    def test_the_first_n_asking_rows_in_order(self):
        r, by = self.by(('a', 3), ('b', 200), ('c', 3), ('d', 105), ('e', 106), ('f', 0))
        self.assertEqual(pick.next_rows(r, by, NOW, 105, 4), ['a', 'c', 'd', 'f'])      # 105 s ago is still asking, 106 is not
        self.assertEqual(pick.next_rows(r, by, NOW, 105, 2), ['a', 'c'])
        self.assertEqual(pick.next_rows(r, by, NOW, 105, 8), ['a', 'c', 'd', 'f'])
        self.assertEqual(pick.next_rows([], {}, NOW, 105, 4), [])

    def test_a_line_that_cannot_be_read_means_nobody(self):
        r, by = self.by(('a', 3), ('b', 3), ('c', 3))
        by['b'] = ['b', '2', 'x']
        self.assertEqual(pick.next_rows(r, by, NOW, 105, 4), [])
        del by['b']
        self.assertEqual(pick.next_rows(r, by, NOW, 105, 4), [])
        by['b'] = ['b', '2', str(NOW - 500), 'soon', '777', '0', HINT]
        self.assertEqual(pick.next_rows(r, by, NOW, 105, 4), [])


class AtAWait(unittest.TestCase):
    """A host is open; the caller is not the head and is told to wait behind it."""
    def test_no_file_the_answer_is_hold_and_nothing_is_recorded(self):
        d = call(3)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertNotIn('next', d.info)

    def test_on_a_row_among_the_next_four_is_told_to_poll_soon(self):
        for pos in (2, 3, 4):
            d = call(pos, nxt=ON)
            self.assertEqual((d.out, d.rc), ('HOLD-FASTPOLL', 4), pos)
            self.assertEqual(d.info['next'], {'mode': 'on', 'rows': 4, 'pos': pos, 'would_fastpoll': True})
        d = call(5, nxt=ON)
        self.assertEqual((d.out, d.rc, d.info['next']['pos']), ('HOLD', 4, 0))

    def test_rows_sets_how_deep(self):
        self.assertEqual(call(2, nxt='mode on\nrows 2\n').out, 'HOLD-FASTPOLL')
        self.assertEqual(call(3, nxt='mode on\nrows 2\n').out, 'HOLD')
        self.assertEqual(call(5, nxt='mode on\nrows 5\n').out, 'HOLD-FASTPOLL')
        self.assertEqual(call(2, nxt='mode on\nrows 1\n').out, 'HOLD')            # rows 1 is the head alone: today's hint

    def test_observe_answers_hold_and_records_who_would_be_told(self):
        d = call(3, nxt=OBS)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertEqual(d.info['next'], {'mode': 'observe', 'rows': 4, 'pos': 3, 'would_fastpoll': True})

    def test_only_a_caller_that_asks_for_it_gets_the_word(self):
        self.assertEqual(call(3, nxt=ON, fast=None).out, 'HOLD')
        self.assertEqual(call(3, nxt=ON, fast='0').out, 'HOLD')
        d = call(3, nxt=ON, fast=None, env={'SLOTPICK_HOLD_OK': '0'})
        self.assertEqual((d.out, d.rc), (None, 4))                                 # a caller that did not ask for HOLD gets nothing, as before

    def test_rows_that_are_not_asking_do_not_take_a_place(self):
        d = call(6, nxt=ON, quiet=('r2', 'r3'))
        self.assertEqual((d.out, d.info['next']['pos']), ('HOLD-FASTPOLL', 4))    # r1, r4, r5, then this row
        d = call(6, nxt=ON, quiet=('r2',))
        self.assertEqual((d.out, d.info['next']['pos']), ('HOLD', 0))

    def test_who_may_start_never_changes(self):
        for pos in (2, 3, 4, 5):
            a, b = call(pos, nxt=ON), call(pos)
            self.assertEqual((a.rc, ledger_lines(a), waiters(a)), (b.rc, ledger_lines(b), waiters(b)), pos)
        a, b = call(1, nxt=ON), call(1)
        self.assertEqual((a.out, a.rc, ledger_lines(a)), (b.out, b.rc, ledger_lines(b)))     # the head starts exactly as before
        self.assertEqual((a.out, a.rc), ('9', 0))
        self.assertNotIn('next', a.info)                                            # a start never reaches the rule


class AtAPacingHold(unittest.TestCase):
    """No host would take a start; everyone is refused by the pace."""
    def test_the_head_gets_todays_hint_with_or_without_the_file(self):
        for nxt in (None, OBS, ON):
            d = call(1, nxt=nxt, ledger=BOTH_PACED)
            self.assertEqual((d.out, d.rc), ('HOLD-FASTPOLL', 4), nxt)
            self.assertIn('HEAD-FASTPOLL: r1 is the head', ' '.join(d.says()))
            self.assertNotIn('NEXT-FASTPOLL', ' '.join(d.says()))
        self.assertEqual(call(1, nxt=ON, ledger=BOTH_PACED, fast=None).out, 'HOLD')

    def test_the_head_is_recorded_as_the_head_not_as_a_next_row(self):
        d = call(1, nxt=ON, ledger=BOTH_PACED)
        self.assertEqual(d.info['next'], {'mode': 'on', 'rows': 4, 'pos': 1, 'would_fastpoll': False})

    def test_no_file_a_row_behind_the_head_gets_hold(self):
        d = call(2, ledger=BOTH_PACED)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertNotIn('FASTPOLL', ' '.join(d.says()))
        self.assertNotIn('next', d.info)

    def test_on_a_row_among_the_next_four_is_told_and_the_line_says_why(self):
        d = call(3, nxt=ON, ledger=BOTH_PACED)
        self.assertEqual((d.out, d.rc), ('HOLD-FASTPOLL', 4))
        self.assertIn('NEXT-FASTPOLL: r3 is asking row 3 of the 4 next to start, re-poll in 5 s', ' '.join(d.says()))
        self.assertEqual(call(5, nxt=ON, ledger=BOTH_PACED).out, 'HOLD')
        self.assertEqual(call(3, nxt=ON, ledger=BOTH_PACED, fast=None).out, 'HOLD')

    def test_a_caller_that_does_not_ask_gets_the_same_lines_as_without_the_file(self):
        for fast in (None, '0'):
            a, b = call(3, nxt=ON, ledger=BOTH_PACED, fast=fast), call(3, ledger=BOTH_PACED, fast=fast)
            self.assertEqual((a.out, a.rc, a.says(), ledger_lines(a), waiters(a)), (b.out, b.rc, b.says(), ledger_lines(b), waiters(b)), fast)
            self.assertNotIn('NEXT-FASTPOLL', ' '.join(a.says()))
            self.assertTrue(a.info['next']['would_fastpoll'])          # the record still says it is a next row
            a, b = call(3, nxt=ON, fast=fast), call(3, fast=fast)      # and at a wait behind the head
            self.assertEqual((a.out, a.rc, a.says(), ledger_lines(a), waiters(a)), (b.out, b.rc, b.says(), ledger_lines(b), waiters(b)), fast)

    def test_observe_changes_no_answer_and_no_line(self):
        a, b = call(3, nxt=OBS, ledger=BOTH_PACED), call(3, ledger=BOTH_PACED)
        self.assertEqual((a.out, a.rc, a.says(), ledger_lines(a)), (b.out, b.rc, b.says(), ledger_lines(b)))
        self.assertTrue(a.info['next']['would_fastpoll'])


class Unordered(unittest.TestCase):
    def test_outside_the_ordered_picker_a_pacing_hold_is_answered_as_before(self):
        e = dict(GAP, SLOTPICK_TAGHINT=HINT, SLOTPICK_HOLD_OK='1', SLOTPICK_FASTPOLL_OK='1')
        d = run(['b', 'c', '9', '4'], host({'b': 0, 'c': 1}, '20.0'), host({'9': 0, '4': 1}, '20.0'), e, ledger=BOTH_PACED, lk_kw={'nxt': ON})
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertNotIn('next', d.info)

    def test_outside_the_ordered_picker_the_file_is_not_read(self):
        e = dict(NOPACE, SLOTPICK_TAGHINT=HINT, SLOTPICK_HOLD_OK='1', SLOTPICK_FASTPOLL_OK='1')
        d = run(['b', 'c', '9', '4'], host({'b': 0, 'c': 1}, '20.0'), host({'9': 0, '4': 1}, '20.0'), e, lk_kw={'nxt': ON})
        self.assertEqual(d.rc, 0)
        self.assertNotIn('next', d.info)


if __name__ == '__main__':
    unittest.main(verbosity=0)
