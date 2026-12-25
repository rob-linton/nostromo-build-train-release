#!/usr/bin/env python3
import importlib.util
import pathlib
import time
import unittest

spec = importlib.util.spec_from_file_location('f', pathlib.Path(__file__).resolve().parent.parent / 'bin/measure/fill_check.py')
f = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f)


def lanes(*idle):
    return [(f'L{i}', 'x', 'local', 'IDLE', m, '', []) for i, m in enumerate(idle)] + [('B', 'x', 'local', 'BUSY', 0, '', [])] * (21 - len(idle))


def past(now, idle, n=12):
    return [[time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now - 600 * k)), str(idle)] for k in range(n)]


class T(unittest.TestCase):
    def test_the_night_of_26_december_would_have_been_a_miss_long_before_he_asked(self):
        m = f.judge(lanes(18, 5, 5, 5, 4, 2, 1), 22, 5.4, 218, ['L10', 'L14', 'L15'])
        self.assertEqual(set(m), {'LANES', 'LIST', 'HELD', 'SLOTS'})
        self.assertEqual(set(f.judge(lanes(), 40, 0.5, 95, [])), {'LIST'})      # the stock runs out before the lanes do

    def test_a_dead_lane_is_a_miss_and_never_full(self):
        x = lanes()
        x[9] = x[9][:3] + ('GONE',) + tuple(x[9][4:])
        m = f.judge(x, 40, 1.0, 10, [])
        self.assertEqual(set(m), {'DEAD'})
        self.assertIn(x[9][0], m['DEAD'])
        self.assertIn('idle 1 of', f.say(0, (x, [], None, 10, [], m))[0])
        mute = [r[:3] + ('NOT READ',) + tuple(r[4:]) if i < 2 else r for i, r in enumerate(lanes())]      # one slow machine is no death yet
        self.assertEqual(f.judge(mute, 40, 1.0, 10, []), {})
        mute[2] = mute[2][:3] + ('NOT READ',) + tuple(mute[2][4:])
        self.assertEqual(set(f.judge(mute, 40, 1.0, 10, [])), {'DEAD'})

    def test_full_is_filled(self):
        self.assertEqual(f.judge(lanes(6, 2, 1, 0, 0), 40, 1.5, 40, ['L7']), {})

    def test_an_hour_of_short_gaps_is_a_miss_too(self):
        self.assertIn('LANES', f.judge(lanes(1, 1), 40, 5.0, 10, []))

    def test_a_missing_list_or_no_record(self):
        self.assertIn('LIST', f.judge(lanes(), 40, None, None, []))
        self.assertEqual(f.judge(lanes(), None, None, 5, []), {})

    def test_a_cause_wakes_once_then_again_and_a_new_one_at_once(self):
        told = {}
        self.assertEqual(f.due({'LANES': ''}, told, 1000), ['LANES'])
        self.assertEqual(f.due({'LANES': '', 'LIST': ''}, told, 1200), ['LIST'])
        self.assertEqual(f.due({'LANES': ''}, told, 1000 + f.AGAIN['LANES']), ['LANES'])
        f.due({}, told, 5000)
        self.assertEqual(f.due({'LANES': ''}, told, 5001), ['LANES'])      # it ended and came back

    def test_he_is_told_only_after_two_hours_and_once_in_six(self):
        now = 1.7e9
        self.assertTrue(f.page_due(past(now, 7), now, 0))
        self.assertFalse(f.page_due(past(now, 4), now, 0))
        self.assertFalse(f.page_due(past(now, 7, 8), now, 0))
        self.assertFalse(f.page_due(past(now, 7), now, now - 3600))
        self.assertFalse(f.page_due(past(now, 7)[:-1] + [[past(now, 7)[-1][0], '1']], now, 0))


if __name__ == '__main__':
    unittest.main()
