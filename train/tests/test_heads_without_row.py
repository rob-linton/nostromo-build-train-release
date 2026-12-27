"""heads_without_row.py: a finished head without a row is shown; replaced, held back or started ones are not."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin', 'measure'))
import heads_without_row as H

A, B, C = 'aaaaaaaa11', 'bbbbbbbb22', 'cccccccc33'


def run(files, have=(), win=2700):
    return [(h, p) for m, h, g, p in H.waiting(files, lambda n: files[n], have, 10000, win)]


def head(stem, h, t): return {f'{stem}-{h}.bundle': t, f'{stem}-{h}.bundle.READY': t}


class Heads(unittest.TestCase):
    def test_a_finished_head_is_shown_with_its_page(self):
        f = {**head('l5-one', A, 9000), f'l5-TO-L9-L6-one-{A}.md': 9000}
        self.assertEqual(run(f), [(A[:8], f'l5-TO-L9-L6-one-{A}.md')])

    def test_a_head_with_a_row_is_not(self):
        self.assertEqual(run(head('l5-one', A, 9000), have=[A[:8]]), [])

    def test_only_the_newest_id_of_a_name(self):
        self.assertEqual([h for h, p in run({**head('l5-one', A, 8000), **head('l5-one', B, 9000)})], [B[:8]])

    def test_not_ready_replaced_or_held_back(self):
        f = {f'l5-one-{A}.bundle': 9000, **head('l5-two', B, 9000), f'l5-x-{C}-in-place-of-{B[:8]}.md': 9000, **head('l5-RED-SIDE-NEVER-PUSH', C, 9000)}
        self.assertEqual(run(f), [])

    def test_keep_and_never_hide_a_head_only_as_the_lanes_mark(self):
        for name in ('l13-a-text-file-keeps-its-bytes', 'l11-a-switch-for-never-ask'):
            self.assertEqual([h for h, p in run(head(name, A, 9000))], [A[:8]], name)
        for name in ('l10-KEEP-the-old-one', 'l17-JOIN-NEVER-PUSH', 'l9-draft-of-it', 'l14-after-44-it'):
            self.assertEqual(run(head(name, A, 9000)), [], name)

    def test_older_than_two_hours_when_asked(self):
        self.assertEqual(len(run(head('l5-one', A, 0), win=11000)), 1)
        self.assertEqual(run(head('l5-one', A, 0), win=7200), [])

    def test_older_than_the_window(self):
        self.assertEqual(run(head('l5-one', A, 7000)), [])
        self.assertEqual(len(run(head('l5-one', A, 7000), win=3600)), 1)

    def test_by_content_whole_in_main_or_an_open_change_is_done(self):
        L = {f'line {i}' for i in range(100)}
        self.assertEqual(H.verdict(L, L, {}), 'ON-MAIN')
        self.assertEqual(H.verdict(L, set(), {7: L, 8: set()}), 'IN #7')
        self.assertEqual(H.verdict(L, set(), {7: {f'line {i}' for i in range(80)}}), 'START (100 lines, 80 of them in #7)')
        self.assertEqual(H.verdict(L, {'line 1'}, {}), 'START (100 lines)')


if __name__ == '__main__':
    unittest.main()
