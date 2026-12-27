"""green_unopened.py: which finished heads are named, and which are not."""
import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin', 'measure'))
import green_unopened as G

A, B, C = 'a' * 40, 'b' * 40, 'c' * 40
OK, RED = json.dumps([[0, 'T:x']]), json.dumps([[0, 'T:x'], [101, 'T:y']])


class Green(unittest.TestCase):
    def test_a_row_counts_by_its_steps(self):
        rows = G.row_ends([(A, 200, OK), (B, 200, RED), (C, 200, '[]'), (C, 50, OK)], 100)
        self.assertEqual(rows, {A: (200.0, []), B: (0, ['T:y'])})

    def test_a_line_in_a_page_and_a_line_in_a_name(self):
        lines = G.reader_lines([(5, 'l15-page.md', 'SECOND_READ %s high=0 med=1' % A), (6, 'l2-READ-bbbbbbbbbb-no-HIGH.md', '')])
        self.assertEqual(lines['aaaaaaaa'], [(5, 'l15', 0)])
        self.assertEqual(lines['bbbbbbbb'], [(6, 'l2', 0)])

    def test_ten_high_is_not_no_high(self):
        self.assertFalse(G.reader_lines([(6, 'l2-READ-bbbbbbbbbb-10-HIGH.md', '')]))

    def test_named_only_with_both_and_no_high_from_anybody(self):
        rows = {A: (200.0, []), B: (0, ['T:y']), C: (200.0, [])}
        lines = {'aaaaaaaa': [(300, 'l15', 0)], 'bbbbbbbb': [(1, 'l2', 0)], 'cccccccc': [(1, 'l2', 0), (2, 'l9', 1)]}
        self.assertEqual(list(G.candidates(rows, lines, set())), [(A, 300, 'l15')])
        self.assertEqual(list(G.candidates(rows, lines, {'aaaaaaaa'})), [])

    def test_a_page_says_what_was_replaced(self):
        text = '`%s` takes the place of `aaaaaaaaaa` and `bbbbbbbbbb`.' % C
        self.assertEqual(G.replaced_ids([(1, 'x.md', text)]), {'aaaaaaaa', 'bbbbbbbb'})

    def test_where_the_lines_are(self):
        lines = {'f': ['one', 'two', 'three', 'four']}
        main = lambda have: (lambda name: set(have))
        self.assertEqual(G.place(lines, main(['one', 'two', 'three', 'four']), {})[0], 'MAIN')
        self.assertEqual(G.place(lines, main(['one']), {7: {'f': {'two', 'three', 'four'}}})[:2], ('PR', 7))
        self.assertEqual(G.place(lines, main(['one']), {7: {'g': {'two', 'three', 'four'}}}), ('LEFT', 3, 4))


if __name__ == '__main__':
    unittest.main()
