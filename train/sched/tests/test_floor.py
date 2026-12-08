#!/usr/bin/env python3
"""test_floor.py: the class floor (rr/SCHED-V3-FLOOR, docs/FLOOR-RULE.md) through the PURE decision function.
Both halves of every clause; with the file absent or in observe mode every answer is today's.
python3 tests/test_floor.py"""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pick  # noqa: E402
from test_decide import run, host, wline, waiters, ledger_lines, NOW, NOPACE  # noqa: E402

CLASSES = {'class-release.txt': '111\n', 'class-members.txt': '222\n', 'class-onething.txt': '333\n'}
TL = 'l1tl85926 #85926'                       # a full test-suite row by its hint, as the picker reads it
ON, OBS = 'mode on\n', 'mode observe\n'
H2 = 7201                                     # one second past the default two hours
TWO = 'b %d\n9 %d\n' % (NOW - 400, NOW - 300)   # a ledger with two ordinary starts and no floor start: a floor start is due
ONE = 'b %d\n' % (NOW - 300)                    # one ordinary start: not yet due at one in three


def call(wid, hint, wfile, floor=None, ledger=TWO, head=None, tl=(0, 0), cap='5\n', env=None, alive=('778',)):
    e = dict(NOPACE, SLOTPICK_WAITER_ID=wid, SLOTPICK_TAGHINT=hint, SLOTPICK_HOLD_OK='1', SLOTPICK_WAITER_PID='778')
    e.update(env or {})
    h1 = host({'b': 0, 'c': 1}, '20.0', tl=tl[0])
    h2 = host({'9': 0, '4': 1}, '20.0', tl=tl[1])
    return run(['b', 'c', '9', '4'], h1, h2, e, ledger=ledger, inp_kw={'ordered': True, 'class_files': CLASSES},
               hs_kw={'tl_cap': cap}, lk_kw={'waiters': wfile, 'head': head, 'floor': floor}, alive=alive)


HEAD2 = wline('young', 2, 60, seen_ago=3, hint='l5g91x85913 #222') + '\n'      # a class 2 row that has just arrived: today's head
OLD = wline('me', 5, H2, seen_ago=0, hint='cover1 #555') + '\n'                # this caller: class 5, past two hours


class Params(unittest.TestCase):
    def test_absent_is_none_and_defaults(self):
        self.assertIsNone(pick.floor_params(None))
        self.assertEqual(pick.floor_params(''), {'mode': 'observe', 'every': 3, 'over': 7200})
        self.assertEqual(pick.floor_params('mode on\nevery 4 # why\nover 3600\n'), {'mode': 'on', 'every': 4, 'over': 3600})

    def test_bad_values_keep_the_default(self):
        for text in ('mode loud\n', 'every 1\n', 'every 21\n', 'every x\n', 'every -3\n', 'over 1799\n', 'over 14401\n', 'over 2h\n', '# mode on\n', 'every\n'):
            self.assertEqual(pick.floor_params(text), {'mode': 'observe', 'every': 3, 'over': 7200}, text)
        self.assertEqual(pick.floor_params('every 2\nover 1800\n'), {'mode': 'observe', 'every': 2, 'over': 1800})
        self.assertEqual(pick.floor_params('every 20\nover 14400\n'), {'mode': 'observe', 'every': 20, 'over': 14400})


class Due(unittest.TestCase):
    def led(self, text):
        return [pick.awk_fields(r) for r in pick.awk_records(text)]

    def test_counts_starts_since_the_last_floor_start(self):
        self.assertEqual(pick.floor_due(self.led(''), 3), (False, 0))
        self.assertEqual(pick.floor_due(self.led('b 100\n'), 3), (False, 1))
        self.assertEqual(pick.floor_due(self.led('b 100\n9 200\n'), 3), (True, 2))            # the (N-1)th ordinary start makes the Nth a floor start
        self.assertEqual(pick.floor_due(self.led('b 100\n9 200\n'), 4), (False, 2))
        self.assertEqual(pick.floor_due(self.led('b 100\n9 200\nc 300\n# 300 FLOOR me\n'), 3), (False, 0))   # the floor start's own line is before its mark
        self.assertEqual(pick.floor_due(self.led('b 100\n9 200\nc 300\n# 300 FLOOR me\nb 400\n'), 3), (False, 1))
        self.assertEqual(pick.floor_due(self.led('c 300\n# 300 FLOOR me\nb 400\n9 500\n'), 3), (True, 2))

    def test_only_start_lines_count(self):
        led = self.led('# 100 HOLD: PACE: worker_a(1 start(s) in the last 20s)\n# 100 CHARGE b 4\nb 100\n# 150 FLOOR-TURN: x takes\nb soon\n\n# 200 WAIT: head is\n')
        self.assertEqual(pick.floor_due(led, 3), (False, 1))       # comments, a CHARGE line, a say line that only starts with FLOOR, a torn line: none is a start or a mark


class Row(unittest.TestCase):
    """floor_row alone."""
    def w(self, *specs):
        by = {}
        for wid, cls, waited, seen_ago, hint in specs:
            by[wid] = [wid, str(cls), str(NOW - waited), str(NOW - seen_ago), '777', '0', hint]
        return [s[0] for s in specs], by

    def test_the_oldest_row_past_the_time_and_the_boundary(self):
        r, by = self.w(('a', 2, 60, 0, 'x'), ('b', 5, 7200, 0, 'x'), ('c', 5, 7201, 0, 'x'), ('d', 3, 9000, 0, 'x'))
        self.assertEqual(pick.floor_row(r, by, NOW, 7200, 105, False), ('d', []))           # the oldest, whatever its class below 1
        r, by = self.w(('a', 2, 60, 0, 'x'), ('b', 5, 7200, 0, 'x'))
        self.assertEqual(pick.floor_row(r, by, NOW, 7200, 105, False), (None, []))          # exactly two hours is not over it
        r, by = self.w(('a', 2, 7300, 0, 'x'), ('b', 5, 7250, 0, 'x'))
        self.assertEqual(pick.floor_row(r, by, NOW, 7200, 105, False)[0], 'a')              # a class 2 row can be the floor row too

    def test_never_while_a_release_row_waits(self):
        for cls in (0, 1):
            r, by = self.w(('rel', cls, 30, 0, 'x'), ('old', 5, 9000, 0, 'x'))
            got, why = pick.floor_row(r, by, NOW, 7200, 105, False)
            self.assertIsNone(got, cls)
            self.assertIn('a release row (class %d) is waiting' % cls, why[0][1])
        r, by = self.w(('old', 5, 9000, 0, 'x'), ('rel', 1, 30, 500, 'x'))                  # even one that is not asking, even ranked behind
        self.assertIsNone(pick.floor_row(r, by, NOW, 7200, 105, False)[0])

    def test_a_row_not_asking_is_skipped_for_the_next_oldest(self):
        r, by = self.w(('a', 5, 9000, 106, 'x'), ('b', 5, 8000, 105, 'x'), ('c', 5, 7500, 0, 'x'))
        got, passed = pick.floor_row(r, by, NOW, 7200, 105, False)
        self.assertEqual((got, [p[0] for p in passed]), ('b', ['a']))                       # 105 s is still asking, 106 is not

    def test_a_whole_crate_row_takes_it_unless_every_host_is_at_the_cap(self):
        r, by = self.w(('a', 5, 9000, 0, TL), ('b', 5, 8000, 0, 'x'))
        self.assertEqual(pick.floor_row(r, by, NOW, 7200, 105, False)[0], 'a')              # TL-CAP has room: the oldest goes
        got, passed = pick.floor_row(r, by, NOW, 7200, 105, True)
        self.assertEqual((got, passed[0][0]), ('b', 'a'))                                   # every host at the cap: the next-oldest

    def test_missing_data_never_lets_a_row_jump(self):
        for breakit in (lambda f: f.__setitem__(1, 'five'), lambda f: f.__setitem__(2, 'soon'), lambda f: f.__setitem__(3, ''), lambda f: f.pop()):
            r, by = self.w(('a', 2, 60, 0, 'x'), ('old', 5, 9000, 0, 'x'))
            breakit(by['a'])
            self.assertIsNone(pick.floor_row(r, by, NOW, 7200, 105, False)[0])
        r, by = self.w(('old', 5, 9000, 0, 'x'))
        self.assertIsNone(pick.floor_row(r + ['ghost'], by, NOW, 7200, 105, False)[0])      # a ranked id with no line
        self.assertEqual(pick.floor_row([], {}, NOW, 7200, 105, False), (None, []))


class Rule(unittest.TestCase):
    """through decide(): what a caller is answered."""
    def test_absent_and_observe_answer_as_today(self):
        base = call('me', 'cover1 #555', HEAD2 + OLD, None)
        obs = call('me', 'cover1 #555', HEAD2 + OLD, OBS)
        self.assertEqual((base.out, base.rc), ('HOLD', 4))                                  # today: a class 5 row waits behind class 2
        self.assertEqual((obs.out, obs.rc, obs.says(), obs.effects), (base.out, base.rc, base.says(), base.effects))
        self.assertNotIn('floor', base.info)
        self.assertEqual((obs.info['floor']['mode'], obs.info['floor']['due'], obs.info['floor']['row'], obs.info['floor']['would_go_on']),
                         ('observe', True, 'me', True))

    def test_a_row_past_two_hours_gets_the_nth_start_and_not_the_one_before(self):
        d = call('me', 'cover1 #555', HEAD2 + OLD, ON, ledger=TWO)
        self.assertEqual(d.rc, 0)
        self.assertIn(d.out, ('b', '9'))
        led = ledger_lines(d)
        self.assertEqual(led[-1], '# %d FLOOR me' % NOW)                                    # the mark, after its own start line
        self.assertEqual(led[-2], '%s %d' % (d.out, NOW))
        self.assertIn('FLOOR-TURN: me (waiting %ss) takes the 1-in-3 start ahead of 1 better-ranked waiter(s); head is young' % H2, ' '.join(d.says()))
        self.assertEqual([ln.split('\t')[0] for ln in waiters(d)], ['young'])               # the head keeps its line and its place
        early = call('me', 'cover1 #555', HEAD2 + OLD, ON, ledger=ONE)                      # only one ordinary start since: not its turn
        self.assertEqual((early.out, early.rc), ('HOLD', 4))
        self.assertEqual((early.info['floor']['due'], early.info['floor']['since']), (False, 1))
        just = call('me', 'cover1 #555', HEAD2 + OLD, ON, ledger=TWO + '# %d FLOOR other\n' % (NOW - 200))   # a floor start was just made
        self.assertEqual((just.out, just.rc), ('HOLD', 4))

    def test_the_turn_after_a_floor_start_needs_two_more_ordinary_starts(self):
        led = TWO + 'c %d\n# %d FLOOR other\n' % (NOW - 200, NOW - 200)
        self.assertEqual(call('me', 'cover1 #555', HEAD2 + OLD, ON, ledger=led).rc, 4)
        self.assertEqual(call('me', 'cover1 #555', HEAD2 + OLD, ON, ledger=led + 'b %d\n' % (NOW - 100)).rc, 4)
        self.assertEqual(call('me', 'cover1 #555', HEAD2 + OLD, ON, ledger=led + 'b %d\n9 %d\n' % (NOW - 100, NOW - 50)).rc, 0)

    def test_a_row_under_two_hours_changes_nothing(self):
        young = wline('me', 5, 7200, seen_ago=0, hint='cover1 #555') + '\n'
        base = call('me', 'cover1 #555', HEAD2 + young, None)
        d = call('me', 'cover1 #555', HEAD2 + young, ON)
        self.assertEqual((d.out, d.rc, d.says(), d.effects), (base.out, base.rc, base.says(), base.effects))
        self.assertEqual(d.info['floor']['row'], '')

    def test_a_waiting_release_row_is_never_passed_over(self):
        for hint, cls in (('l1g91x1 #111', 1),):
            rel = wline('rel', cls, 30, seen_ago=3, hint=hint) + '\n'
            base = call('me', 'cover1 #555', rel + OLD, None)
            d = call('me', 'cover1 #555', rel + OLD, ON)
            self.assertEqual((d.out, d.rc), ('HOLD', 4))
            self.assertEqual((d.says(), d.effects), (base.says(), base.effects))
            self.assertFalse(d.info['floor']['would_go_on'])
            self.assertIn('a release row (class 1) is waiting', d.info['floor']['passed'][0][1])
        union = wline('uni', 0, 30, seen_ago=3, hint='queue-X-l9union.sh abc') + '\n'
        self.assertEqual(call('me', 'cover1 #555', union + OLD, ON).rc, 4)
        # ...and a release row that is itself the caller starts as today, floor or no floor
        r = call('rel', 'l1g91x1 #111', wline('rel', 1, 30, seen_ago=0, hint='l1g91x1 #111') + '\n' + OLD.replace('\t' + str(NOW) + '\t', '\t' + str(NOW - 3) + '\t'), ON)
        self.assertEqual(r.rc, 0)
        self.assertNotIn('FLOOR', ' '.join(ledger_lines(r)))

    def test_only_the_floor_row_goes_not_a_younger_one(self):
        older = wline('older', 5, H2 + 600, seen_ago=3, hint='cover0 #554') + '\n'
        d = call('me', 'cover1 #555', HEAD2 + older + OLD, ON)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))                                        # the older row is the floor row
        self.assertEqual(d.info['floor']['row'], 'older')
        quiet = wline('older', 5, H2 + 600, seen_ago=110, hint='cover0 #554') + '\n'   # over 105 s unseen, under the picker's 120 s prune
        d = call('me', 'cover1 #555', HEAD2 + quiet + OLD, ON)
        self.assertEqual(d.rc, 0)                                                           # the older one is not asking: the next-oldest takes the turn
        self.assertEqual(d.info['floor']['passed'][0][0], 'older')

    def test_the_head_starts_as_today_while_a_floor_start_is_due(self):
        d = call('young', 'l5g91x85913 #222', wline('young', 2, 60, seen_ago=0, hint='l5g91x85913 #222') + '\n' + OLD.replace('\t' + str(NOW) + '\t', '\t' + str(NOW - 3) + '\t'), ON)
        self.assertEqual(d.rc, 0)                                                           # ordinary heads are not blocked
        self.assertNotIn('FLOOR', ' '.join(ledger_lines(d)))                                # and it is not a floor start

    def test_the_floor_row_that_is_already_the_head_is_an_ordinary_start(self):
        d = call('me', 'cover1 #555', OLD, ON)
        self.assertEqual(d.rc, 0)
        self.assertNotIn('FLOOR', ' '.join(ledger_lines(d)))
        self.assertNotIn('FLOOR-TURN', ' '.join(d.says()))

    def test_everything_else_still_applies_to_a_floor_start(self):
        # the load hold: a floor row waits like anyone when both hosts are over the hold
        e = dict(NOPACE, SLOTPICK_WAITER_ID='me', SLOTPICK_TAGHINT='cover1 #555', SLOTPICK_HOLD_OK='1', SLOTPICK_WAITER_PID='778')
        d = run(['b', 'c', '9', '4'], host({'b': 0, 'c': 1}, '95.0'), host({'9': 0, '4': 1}, '95.0'), e, ledger=TWO,
                inp_kw={'ordered': True, 'class_files': CLASSES}, hs_kw={'tl_cap': '5\n'}, lk_kw={'waiters': HEAD2 + OLD, 'floor': ON}, alive=('778',))
        self.assertEqual(d.rc, 4)
        self.assertNotIn('FLOOR', ' '.join(ledger_lines(d)))
        # a whole-crate floor row with every host at the cap does not start
        tl_old = wline('me', 5, H2, seen_ago=0, hint=TL) + '\n'
        d = call('me', TL, HEAD2 + tl_old, ON, tl=(5, 5))
        self.assertEqual(d.rc, 4)
        d = call('me', TL, HEAD2 + tl_old, ON, tl=(0, 0))
        self.assertEqual(d.rc, 0)                                                           # with room under the cap it may be the floor start
        d = call('me', TL, HEAD2 + tl_old, ON, tl=(5, 0))
        self.assertEqual(d.rc, 0)                                                           # one host at the cap is not "every host": it starts on the other
        self.assertEqual(d.out, '9')

    def test_the_file_is_not_read_by_an_unordered_picker(self):
        e = dict(NOPACE, SLOTPICK_WAITER_ID='me', SLOTPICK_TAGHINT='cover1 #555', SLOTPICK_HOLD_OK='1', SLOTPICK_WAITER_PID='778')
        kw = dict(ledger=TWO, inp_kw={'class_files': CLASSES}, hs_kw={'tl_cap': '5\n'}, alive=('778',))
        hosts = (host({'b': 0, 'c': 1}), host({'9': 0, '4': 1}))
        base = run(['b', 'c', '9', '4'], *hosts, e, lk_kw={'waiters': HEAD2 + OLD}, **kw)
        d = run(['b', 'c', '9', '4'], *hosts, e, lk_kw={'waiters': HEAD2 + OLD, 'floor': ON}, **kw)
        self.assertEqual((d.out, d.rc, d.says(), d.effects), (base.out, base.rc, base.says(), base.effects))
        self.assertNotIn('floor', d.info)

    def test_settings_are_read(self):
        self.assertEqual(call('me', 'cover1 #555', HEAD2 + OLD, 'mode on\nevery 4\n', ledger=TWO).rc, 4)      # one in four: two starts are not enough
        self.assertEqual(call('me', 'cover1 #555', HEAD2 + OLD, 'mode on\nevery 2\n', ledger=ONE).rc, 0)
        self.assertEqual(call('me', 'cover1 #555', HEAD2 + OLD, 'mode on\nover 9000\n').rc, 4)                # not past this file's time
        hour = wline('me', 5, 3601, seen_ago=0, hint='cover1 #555') + '\n'
        self.assertEqual(call('me', 'cover1 #555', HEAD2 + hour, 'mode on\nover 3600\n').rc, 0)

    def test_with_the_head_rule_on_a_head_start_is_not_counted_as_a_floor_start(self):
        quiet_head = wline('young', 2, 60, seen_ago=110, hint='l5g91x85913 #222') + '\n'
        d = call('me', 'cover1 #555', quiet_head + OLD, ON, head='mode on\n')
        self.assertEqual(d.rc, 0)
        self.assertNotIn('FLOOR', ' '.join(ledger_lines(d)))                                # it went as the asking head, which costs no floor turn
        self.assertIn('HEAD: me goes ahead', ' '.join(d.says()))


if __name__ == '__main__':
    unittest.main()
