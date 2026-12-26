import importlib.util, os, unittest
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'measure', 'bundles_waiting.py')
S = importlib.util.spec_from_file_location('bw', P); bw = importlib.util.module_from_spec(S); S.loader.exec_module(bw)
A, B, C, D = 'a' * 40, 'b' * 40, 'c' * 40, 'd' * 40
D_ = '/var/tmp/xo-handoff/'


class T(unittest.TestCase):
    def w(self, bundles, closed=()): return [b[2] for b in bw.waiting(bundles, set(closed), 100000, 14)]

    def test_listed(self): self.assertEqual(self.w([(99000, 'h', A, D_ + 'l17-job-buttons.bundle')]), [A])
    def test_in_a_pull_request(self): self.assertEqual(self.w([(99000, 'h', A, D_ + 'l17-job-buttons.bundle')], [A]), [])
    def test_only_the_newest_of_a_line(self):
        self.assertEqual(self.w([(98000, 'h', A, D_ + 'l17-whyrose.bundle'), (99000, 'h', B, D_ + 'l17-whyrose2.bundle')]), [B])
        self.assertEqual(self.w([(98000, 'h', A, D_ + 'l14-share-aaaaaaaaaa.bundle'), (99000, 'h', B, D_ + 'l14-share-bbbbbbbbbb.bundle')]), [B])
    def test_the_copiers_newer_name_is_the_same_line(self):
        self.assertEqual(self.w([(98000, 'local', A, D_ + 'l17-rise-reason.bundle'), (99000, 'local', B, D_ + 'l17-rise-reason.NEWER-192.0.2.138-2231.bundle')]), [B])
    def test_a_newer_one_already_opened_retires_the_older(self):
        self.assertEqual(self.w([(98000, 'h', A, D_ + 'l17-whyrose.bundle'), (99000, 'h', B, D_ + 'l17-whyrose2.bundle')], [B]), [])
    def test_two_pieces_of_work_stay_two(self):
        self.assertEqual(sorted(self.w([(98000, 'h', C, D_ + 'l11-index.bundle'), (99000, 'h', D, D_ + 'l11-purview-list.bundle')])), [C, D])
    def test_proofs_are_not_work(self):
        for n in ('l5-ls-red-cccccccc.bundle', 'l2-page-pics.bundle', 'l1-focusprobe-cccccccc.bundle', 'l5-x.SUPERSEDED.bundle'): self.assertEqual(self.w([(99000, 'h', C, D_ + n)]), [], n)
    def test_a_word_holding_red_is_work(self): self.assertEqual(self.w([(99000, 'h', C, D_ + 'l3-shared-folders.bundle')]), [C])
    def test_too_old(self): self.assertEqual(self.w([(100000 - 15 * 3600, 'h', A, D_ + 'l3-x.bundle')]), [])
    def test_a_lanes_mark_takes_it_out(self):
        m = bw.marked([D_ + 'l16-own-library-kept-fb95a10c12.SUPERSEDED', D_ + 'l15-one-chat.bundle.SUPERSEDED-by-L20-0c868167', D_ + 'l1-x.bundle', D_ + 'l5-share.SUPERSEDED.body.md', D_ + 'l14-small.bundle.superseded', D_ + 'l9-y.bundle.replaced-by-dc1f2988'])
        self.assertEqual(m, {'l16-own-library-kept-fb95a10c12', 'l15-one-chat', 'l5-share', 'l14-small', 'l9-y'})
        b = [(99000, 'h', A, D_ + 'l16-own-library-kept-fb95a10c12.bundle'), (99100, 'local', A, D_ + 'copy-of-it.bundle'), (99000, 'h', B, D_ + 'l1-x.bundle')]
        self.assertEqual([x[2] for x in bw.waiting(b, set(), 100000, 14, m)], [B])
    def test_the_scan_finds_the_marks(self):
        import subprocess, tempfile
        with tempfile.TemporaryDirectory() as d:
            for n in ('a.SUPERSEDED', 'b.bundle.SUPERSEDED-by-x', 'c.HELD', 'd.bundle', 'eSUPERSEDED', 'f.bundle.superseded'): open(os.path.join(d, n), 'w').close()
            s = bw.SCAN % (60, bw.MARK.replace('\\', '[').replace('[.', '[.]', 1))
            o = subprocess.run(['bash', '-c', s.replace('/var/tmp/xo-handoff /var/tmp/l6-share', d)], capture_output=True, text=True).stdout
            self.assertEqual(sorted(os.path.basename(l) for l in o.splitlines() if l.startswith('MARK|')), ['a.SUPERSEDED', 'b.bundle.SUPERSEDED-by-x', 'c.HELD', 'f.bundle.superseded'])
            self.assertIn('SCAN-END', o)
    def test_the_scan_reads_each_head_as_git_does(self):
        import subprocess, tempfile
        g = lambda d, *a: subprocess.run(['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@t', *a], capture_output=True, text=True, check=True).stdout.strip()
        with tempfile.TemporaryDirectory() as d:
            r = os.path.join(d, 'r'); os.mkdir(r); g(r, 'init', '-q', '-b', 'x'); want = {}
            for i in range(3): g(r, 'commit', '-q', '--allow-empty', '-m', 'c%d' % i)
            for n, a in (('whole', ['x']), ('since', ['HEAD~1..x']), ('two-behind', ['HEAD~2..x'])):   # the last two begin with "-<older id>" lines
                g(r, 'bundle', 'create', os.path.join(d, n + '.bundle'), *a); want[n + '.bundle'] = g(r, 'bundle', 'list-heads', os.path.join(d, n + '.bundle')).split()[0]
            open(os.path.join(d, 'half.bundle'), 'w').write('# v2 git bundle\n')   # still being copied: no head, no line
            s = bw.SCAN % (60, bw.MARK.replace('\\', '[').replace('[.', '[.]', 1))
            o = subprocess.run(['bash', '-c', s.replace('/var/tmp/xo-handoff /var/tmp/l6-share', d)], capture_output=True, text=True).stdout
            got = {os.path.basename(p): h for t, h, p in bw.heads_of(o)}
            self.assertEqual(got, want); self.assertTrue(all(t > 1.7e9 for t, h, p in bw.heads_of(o)))
    def test_its_lane_says_current(self):
        import tempfile, time
        now = time.time()
        with tempfile.TemporaryDirectory() as d:
            for n, t in (('l1-a.CURRENT', A + '\n'), ('l2-b.bundle.CURRENT', ''), ('l4-d.CURRENT', ''), ('l5-e.CURRENT', B), ('l6-f.bundle.CURRENT', ''), ('l6-f.NEWER-192.0.2.138-2322.bundle', ''), ('l7-g.bundle.CURRENT', A)):
                open(os.path.join(d, n), 'w').write(t)
            v = [bw.current((made, 'h', A, D_ + n), d) for made, n in ((now + 99, 'l1-a.bundle'), (now - 99, 'l2-b.bundle'), (now - 99, 'l3-c.bundle'), (now + 99, 'l4-d.bundle'), (now - 99, 'l5-e.bundle'),
                                                                       (now - 99, 'l6-f.bundle'), (now + 99, 'l7-g.NEWER-192.0.2.138-2322.bundle'))]
            self.assertEqual([(x > 0) - (x < 0) for x in v], [1, 1, 0, -1, -1, -1, 1])
    def test_told_by_name_or_head(self):
        b = (99000, 'h', A, D_ + 'l17-job-buttons.bundle')
        self.assertEqual(bw.told(b, [(5, 'open l17-job-buttons please'), (3, 'nothing')]), 5)
        self.assertEqual(bw.told(b, [(7, 'head aaaaaaaa')]), 7); self.assertEqual(bw.told(b, [(7, 'your nine bundles')]), 0)


class Settled(unittest.TestCase):
    def test_an_answer_drops_its_own_head_only(self):
        a, b = 'a' * 40, 'aaaaaaab' + 'c' * 32
        self.assertEqual(bw.settled(['# head\twhy\n', 'aaaaaaaa\tL6: landed\n', '\n', 'aaaa\ttoo short\n'], [a, b]), {a})


if __name__ == '__main__': unittest.main()
