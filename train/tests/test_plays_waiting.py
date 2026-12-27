"""plays_waiting.py: the figure of the observer's 30-minute measure, and the hold that outlived its play."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin', 'measure'))
import plays_waiting as P

PAGE = ('l8-REDIS-PLAY-RESULT-9964.md', '# L8: the play with REQUIRE_REDIS=true on 9964: PASS at every step\n#90921, head 4ce0f3bff4', 2000)


class Plays(unittest.TestCase):
    def test_the_text_of_20921_asks_for_a_play(self):
        self.assertTrue(P.asks_for_a_play('9a89fb6f: L9 CLEAN, rows green. Missing: the play on a lab server (L8), then the name. reader: L8'))

    def test_other_reasons_do_not(self):
        self.assertFalse(P.asks_for_a_play("named, L9 CLEAN; ORDER after #91087. reader: L9"))
        self.assertFalse(P.asks_for_a_play('out of release 44 by the operator\'s word (cluster), no play. reader: L9'))
        self.assertFalse(P.asks_for_a_play('named; row l9un is green, then it lands (played on 9964, PASS). reader: L9'))

    def test_a_page_after_the_hold_is_found_by_number_and_by_head(self):
        self.assertEqual(P.outlived('20921', '9a89fb6f', 1000, [PAGE]), PAGE[0])
        self.assertEqual(P.outlived('1', '9a89fb6f', 1000, [PAGE]), PAGE[0])

    def test_an_older_page_another_change_or_a_failed_play_is_not(self):
        self.assertIsNone(P.outlived('20921', '9a89fb6f', 3000, [PAGE]))
        self.assertIsNone(P.outlived('2092', 'aaaaaaaa', 1000, [PAGE]))
        self.assertIsNone(P.outlived('20921', '9a89fb6f', 1000, [(PAGE[0], PAGE[1] + '\nstep 3 FAIL', 2000)]))

    def test_a_plan_of_plays_that_mentions_a_pass_is_not_a_result(self):
        plan = ('l8-hours-of-28DEC.md', '# L8: the missing hours of 28 December\n#90921 is played at 10:00; the noon update: PASS', 2000)
        self.assertIsNone(P.outlived('20921', '9a89fb6f', 1000, [plan]))

    def test_an_hour_after_the_word_play_is_planned_and_the_hour_of_a_name_is_not(self):
        self.assertEqual(P.planned('INTERNAL: PLAY 22:30 on 9944, then the word'), '22:30')
        self.assertIsNone(P.planned('named 07:01, STAYS until L8 has played two restores'))

    def test_ready_counts_from_the_later_time_and_not_while_a_row_runs(self):
        self.assertEqual(P.ready_minutes(0, [(0, 600)], 1800), 20)
        self.assertEqual(P.ready_minutes(900, [(0, 600)], 1800), 15)
        self.assertIsNone(P.ready_minutes(0, [(0, 600), (700, None)], 1800))


if __name__ == '__main__':
    unittest.main()
