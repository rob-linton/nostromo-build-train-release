import os, re, subprocess, sys, tempfile, time, unittest
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'handoff_copy.py')


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.d = {k: os.path.join(self.t.name, k) for k in ('a', 'b', 'dest', 'st')}
        for v in self.d.values(): os.mkdir(v)
    def tearDown(self): self.t.cleanup()
    def put(self, where, name, text, age=300):
        p = os.path.join(self.d[where], name); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(text); os.utime(p, (time.time() - age,) * 2); return p
    def get(self, name):
        try: return open(os.path.join(self.d['dest'], name)).read()
        except OSError: return None
    def run_(self, *a):
        e = dict(os.environ, HANDOFF_DEST=self.d['dest'], HANDOFF_STATE=self.d['st'], HANDOFF_SRC='A=%(a)s,B=%(b)s' % self.d, HANDOFF_LANES='A=10+13,B=11')
        return subprocess.run([sys.executable, P, *a], env=e, capture_output=True, text=True)
    def log(self):
        try: return open(self.d['st'] + '/handoff-copy.log').read()
        except OSError: return ''
    def test_brings_new_files_and_logs_each_once(self):
        self.put('a', 'x.bundle', '1'); self.put('b', 'pics/two words.png', '22'); r = self.run_(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.get('x.bundle'), self.get('pics/two words.png')), ('1', '22'))
        self.run_(); L = [l for l in self.log().splitlines() if 'COPIED' in l]; self.assertEqual(len(L), 2); self.assertEqual(self.log().count('SENT'), 1); self.assertTrue(L[0].endswith('COPIED\tA\t1\tx.bundle')); self.assertIn('\tB\t2\tpics/two words.png', L[1])
    def test_never_changes_or_deletes(self):
        self.put('dest', 'x.md', 'mine'); self.put('dest', 'only-here', 'k'); s = self.put('a', 'x.md', 'theirs, longer'); self.run_(); self.run_()
        self.assertEqual((self.get('x.md'), self.get('only-here'), open(s).read()), ('mine', 'k', 'theirs, longer')); self.assertEqual(self.log().count('CHANGED-THERE'), 1)
    def test_same_name_on_both_first_one_stays(self):
        self.put('a', 'n', 'from a'); self.put('b', 'n', 'from b!'); self.run_(); self.assertEqual(self.get('n'), 'from a')
    def test_waits_for_a_file_being_written_and_skips_old_and_links(self):
        self.put('a', 'fresh', 'half', age=0); self.put('a', 'old', 'o', age=90000); os.symlink('/etc/hostname', self.d['a'] + '/link'); self.run_()
        self.assertEqual(os.listdir(self.d['dest']), ['COPY-DIFFERS.txt'])
    def test_a_newer_bundle_comes_beside_the_old_one(self):
        self.put('dest', 'd/x.bundle', 'old', age=900); self.put('a', 'd/x.bundle', 'newer', age=300); self.put('dest', 'q.bundle', 'ours', age=100); self.put('b', 'q.bundle', 'theirs older', age=900); self.run_(); self.run_()
        self.assertEqual((self.get('d/x.bundle'), self.get('q.bundle')), ('old', 'ours')); n = sorted(os.listdir(self.d['dest'] + '/d') + os.listdir(self.d['dest'])); x = [i for i in n if 'NEWER' in i]
        self.assertEqual(len(x), 1); self.assertRegex(x[0], r'^x\.NEWER-A-\d{4}\.bundle$'); self.assertEqual(self.get('d/' + x[0]), 'newer'); self.assertEqual(self.log().count('COPIED'), 1)
    def test_what_was_taken_away_here_stays_away(self):
        self.put('a', 'x.bundle', '1'); self.run_(); os.remove(self.d['dest'] + '/x.bundle'); self.run_(); self.assertIsNone(self.get('x.bundle'))
        self.put('a', 'x.bundle', '1', age=100); self.run_(); self.assertEqual(self.get('x.bundle'), '1')   # written again there: it is new work
    def test_a_mark_here_keeps_it_out_and_a_mark_there_comes(self):
        self.put('dest', 'y.bundle.SUPERSEDED', ''); self.put('dest', 'z.held', ''); self.put('a', 'y.bundle', '1'); self.put('a', 'z.bundle', '1'); self.put('a', 'y2.bundle', '1'); self.put('b', 'w.bundle', '1'); self.put('b', 'w.SUPERSEDED', 'why'); self.run_()
        self.assertEqual([self.get(n) for n in ('y.bundle', 'z.bundle', 'y2.bundle', 'w.bundle', 'w.SUPERSEDED')], [None, None, '1', '1', 'why'])
    def there(self, w, n):
        try: return open(os.path.join(self.d[w], n)).read()
        except OSError: return None
    def test_a_file_from_one_reaches_the_other_and_never_goes_back(self):
        self.put('a', 'from-a/n.txt', '1'); self.put('dest', 'mine.md', 'm'); self.put('b', 'mine.md', 'theirs'); self.run_()
        self.assertEqual((self.there('b', 'from-a/n.txt'), self.there('a', 'mine.md'), self.there('b', 'mine.md')), ('1', 'm', 'theirs')); self.assertIn('SENT\tB\t1\tfrom-a/n.txt', self.log())
        os.remove(self.d['a'] + '/from-a/n.txt'); os.remove(self.d['a'] + '/mine.md'); self.run_()
        self.assertEqual((self.there('a', 'from-a/n.txt'), self.there('a', 'mine.md')), (None, None))   # taken away there: neither comes back
    def test_what_is_not_sent(self):
        for n in ('p.png', 'x.deb', '.hidden', 'w.tar.gz', 'r.log'): self.put('dest', n, 'x')
        self.put('dest', 'four-hours-old.md', 'x', age=14400)
        self.put('dest', 'big', 'x' * 5_000_001); self.put('dest', 'k.txt', 'a gh' + 'p_' + 'A' * 36 + ' b'); self.put('dest', 'z.bundle', 'x'); self.put('a', 'z.SUPERSEDED', ''); self.run_()
        self.assertEqual(os.listdir(self.d['a']), ['z.SUPERSEDED']); self.assertEqual(sorted(os.listdir(self.d['b'])), ['z.SUPERSEDED']); L = self.log()
        self.assertEqual(L.count('KEPT-SECRET'), 2); self.assertNotIn('AAAA', L)
    def test_no_other_job_list_goes(self):
        for n in ('LANE-LISTS-26DEC-2.md', 'LANE-LISTS-25DEC.edition-0546.md', 'plain.md'): self.put('dest', n, 'x')
        self.run_(); self.assertEqual(sorted(os.listdir(self.d['b'])), ['plain.md'])
    def test_the_one_job_list_goes_out_whenever_it_is_newer_here(self):
        J = 'LANE-LISTS-25DEC.md'; self.put('dest', J, 'today', age=14400); self.put('a', J, 'of the night', age=60000); self.put('dest', 'LANE-LISTS-26DEC-5.md', 'x'); self.assertIn('WOULD-SEND', self.run_('--dry').stdout); self.assertEqual(self.there('a', J), 'of the night'); self.run_()
        self.assertEqual((self.there('a', J), self.there('b', J), self.old('a')), ('today', 'today', {J: 'of the night'})); self.assertIsNone(self.there('a', 'LANE-LISTS-26DEC-5.md')); self.run_(); self.assertEqual([l.split('\t')[2:4] for l in self.log().splitlines() if J in l], [['CHANGED-THERE', 'A'], ['SENT-UPDATE', 'A'], ['SENT', 'B']])      # each once
        os.remove(self.d['b'] + '/' + J); self.put('dest', J, 'later', age=200); self.run_(); self.assertEqual((self.there('a', J), self.there('b', J)), ('later', 'later'))
        self.put('a', J, 'a lane wrote here', age=100); self.run_(); self.assertEqual((self.get(J), self.there('a', J)), ('later', 'a lane wrote here'))      # one way only, and the newer one is not written over
        self.put('dest', J, 'half', age=0); self.run_(); self.assertEqual(self.there('b', J), 'later')      # still being written
        self.put('dest', J, 'gh' + 'p_' + 'A' * 36, age=70); self.run_(); self.assertEqual((self.there('a', J), self.there('b', J)), ('a lane wrote here', 'later'))
    def old(self, w):
        r = [x for x in os.listdir(self.t.name) if x.startswith(w + '-old-copies-')]
        return {re.sub(r'\.\d{4}$', '', os.path.relpath(os.path.join(p, n), os.path.join(self.t.name, r[0]))): open(os.path.join(p, n)).read() for p, _, N in os.walk(os.path.join(self.t.name, r[0])) for n in N} if r else {}
    def test_a_lanes_own_note_comes_again_when_it_is_newer_there(self):
        for n in ('l10-n.md', 'l13-x/ROW.md'): self.put('dest', n, 'old', age=900); self.put('a', n, 'new, longer', age=300)
        self.put('dest', 'l13-same.txt', 'aaa', age=900); self.put('a', 'l13-same.txt', 'bbb', age=300); self.run_()   # as long as before: the time says it
        self.assertEqual([self.get(n) for n in ('l10-n.md', 'l13-x/ROW.md', 'l13-same.txt')], ['new, longer', 'new, longer', 'bbb'])
        self.assertEqual(self.old('dest'), {'l10-n.md': 'old', 'l13-x/ROW.md': 'old', 'l13-same.txt': 'aaa'}); self.run_()
        self.assertEqual((self.log().count('UPDATED'), self.log().count('CHANGED-THERE')), (3, 0)); self.assertEqual(self.there('a', 'l10-n.md'), 'new, longer')
    def test_what_does_not_come_again(self):
        N = ('l11-other-machine.md', 'l1-ours.md', 'l100-no-lane.md', 'notes.md', 'l10-x.json', 'l10-x.HELD.md', 'l10-marked.md')
        for n in N: self.put('dest', n, 'old', age=900); self.put('a', n, 'newer there', age=300)
        self.put('dest', 'l10-marked.md.SUPERSEDED', ''); self.put('dest', 'l10-newer-here.md', 'ours', age=200); self.put('a', 'l10-newer-here.md', 'theirs, older', age=300); self.run_()
        self.assertEqual([self.get(n) for n in N], ['old'] * 7); self.assertEqual((self.get('l10-newer-here.md'), self.old('dest')), ('ours', {})); self.assertNotIn('UPDATED', self.log())
    def test_a_local_lanes_note_goes_out_again(self):
        for n in ('l6-a.md', 'l10-theirs.md', 'l6-k.txt', 'l6-h.HOLD.md', 'l6-p.log', 'plain.md', 'l6-back.md'): self.put('b', n, 'old', age=900); self.put('dest', n, 'new here', age=300)
        self.put('dest', 'l6-k.txt', 'a gh' + 'p_' + 'A' * 36, age=300); self.put('b', 'l6-back.md', 'newest there', age=100); self.run_(); self.run_()
        self.assertEqual([self.there('b', n) for n in ('l6-a.md', 'l10-theirs.md', 'l6-k.txt', 'l6-h.HOLD.md', 'l6-p.log', 'plain.md', 'l6-back.md')], ['new here'] + ['old'] * 5 + ['newest there'])
        self.assertEqual((self.old('b'), self.log().count('SENT-UPDATE'), self.get('l6-back.md')), ({'l6-a.md': 'old'}, 1, 'new here'))
    def differs(self): return [l.split('\t')[1::5] for l in (self.get('COPY-DIFFERS.txt') or '').splitlines()[2:]]
    def test_what_is_newer_there_and_not_brought_is_listed(self):
        for w, n, x, age in (('dest', 'kit.json', 'old', 900), ('a', 'kit.json', 'new, longer', 300), ('dest', 'same-length', 'aaa', 900), ('a', 'same-length', 'bbb', 300), ('dest', 'saved-again', 'ccc', 900), ('a', 'saved-again', 'ccc', 300),
                             ('dest', 'ours-newer', 'new', 300), ('a', 'ours-newer', 'older one', 900), ('dest', 'l10-n.md', 'old', 900), ('a', 'l10-n.md', 'comes', 300), ('dest', 'x.bundle', 'old', 900), ('a', 'x.bundle', 'newer', 300),
                             ('dest', 'LANE-LISTS-1.md', 'new edition', 90000), ('a', 'LANE-LISTS-1.md', 'old', 300), ('dest', 'week', 'old', 90000), ('a', 'week', 'also old', 88000), ('dest', 'two words\t.json', 'old', 900), ('b', 'two words\t.json', 'other', 300)): self.put(w, n, x, age=age)
        r = self.run_(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); want = ['kit.json', 'same-length', 'two words']
        self.assertEqual(sorted(l[1] for l in self.differs()), want); self.assertEqual((self.get('kit.json'), self.get('same-length')), ('old', 'aaa'))
        self.run_(); self.assertEqual(sorted(l[1] for l in self.differs()), want); self.assertIn(': 3 file(s)', self.get('COPY-DIFFERS.txt')); self.assertNotIn('COPY-DIFFERS.txt', os.listdir(self.d['a']) + os.listdir(self.d['b'])); self.assertNotIn('DIFFERS', self.log())
        self.put('dest', 'kit.json', 'new, longer', age=300); self.run_(); self.assertEqual(len(self.differs()), 2)      # copied by hand: the line goes
        for n in ('a.png', 'a.bundle.READY'): self.put('dest', n, 'old', age=900); self.put('a', n, 'other', age=100)
        self.run_(); self.assertEqual([l.split('\t')[0] for l in self.get('COPY-DIFFERS.txt').splitlines()[2:]], ['1 file', '1 file', '2 mark', '3 picture'])
        self.assertIn(': 4 file(s)', self.get('COPY-DIFFERS.txt')); self.assertIn('LINES: 2;', self.get('COPY-DIFFERS.txt'))
    def test_the_list_itself_stays_here(self):
        self.run_(); p = self.d['dest'] + '/COPY-DIFFERS.txt'; os.utime(p, (time.time() - 300,) * 2); self.run_()      # old enough to be sent
        self.assertEqual([os.listdir(self.d[k]) for k in 'ab'], [[], []])
        self.put('dest', 'd/SHA256SUMS', 'old', age=900); self.put('a', 'd/SHA256SUMS', 'other', age=300); self.run_(); self.assertIn('2 mark\tA\t', self.get('COPY-DIFFERS.txt'))
    def test_a_machine_that_was_not_read_is_named(self):
        import shutil; self.put('dest', 'k', 'old', age=900); self.put('b', 'k', 'newer', age=300); shutil.rmtree(self.d['a']); self.run_(); self.assertIn('NOT READ this pass: A', self.get('COPY-DIFFERS.txt')); self.assertEqual(len(self.differs()), 1); os.mkdir(self.d['a'])
    def test_a_file_gone_since_the_listing_is_no_warning(self):
        import importlib.util
        x = importlib.util.spec_from_file_location('h', P); h = importlib.util.module_from_spec(x); x.loader.exec_module(h); h.DEST = self.d['dest']
        self.put('dest', 'k', 'gh' + 'p_' + 'A' * 36); self.put('dest', 'n', 'x'); self.assertEqual((h.secret('k'), h.secret('n'), h.secret('gone')), (True, False, None))
    def refusing(self, times):   # an rsync that refuses the first <times> calls with a list, as 3.5.2 does now and then, and is the real one after that
        b = os.path.join(self.t.name, 'bin'); os.mkdir(b); n = os.path.join(b, 'n'); open(n, 'w').write('0'); real = subprocess.run(['which', 'rsync'], capture_output=True, text=True).stdout.strip()
        open(b + '/rsync', 'w').write('#!/bin/bash\ncase "$*" in *--files-from=-*"%s/"*"%s/") i=$(cat %s); echo $((i+1)) > %s; if [ $i -lt %d ]; then cat > /dev/null; echo "ERROR: rejecting unrequested file-list name: x.md" >&2; exit 4; fi;; esac\nexec %s "$@"\n' % (self.d['a'], self.d['dest'], n, n, times, real))
        os.chmod(b + '/rsync', 0o755); e = os.environ['PATH']; os.environ['PATH'] = b + ':' + e; self.addCleanup(os.environ.__setitem__, 'PATH', e); return n
    def test_a_refused_list_is_asked_once_more(self):
        self.put('a', 'x.md', '1'); n = self.refusing(1); r = self.run_(); self.assertEqual((r.returncode, self.get('x.md'), open(n).read().strip()), (0, '1', '2'), r.stdout + r.stderr); self.assertIn('asked again: code 0', r.stdout)
    def test_a_list_refused_twice_is_an_error_and_comes_in_the_next_pass(self):
        self.put('a', 'x.md', '1'); n = self.refusing(2); r = self.run_(); self.assertEqual((r.returncode, self.get('x.md'), open(n).read().strip()), (1, None, '2'), r.stdout + r.stderr); self.assertIn('rejecting unrequested', r.stdout)
        self.assertEqual((self.run_().returncode, self.get('x.md')), (0, '1'))
    def test_off_dry_and_unreadable(self):
        self.put('a', 'x', '1'); self.assertIn('WOULD-COPY', self.run_('--dry').stdout); self.assertEqual((self.get('x'), self.log()), (None, ''))
        open(self.d['st'] + '/HANDOFF-COPY-OFF', 'w').close(); self.run_(); self.assertIsNone(self.get('x')); os.remove(self.d['st'] + '/HANDOFF-COPY-OFF')
        os.rmdir(self.d['b']); r = self.run_(); self.assertEqual(r.returncode, 1); self.assertIn('B not read', r.stdout); self.assertEqual(self.get('x'), '1')


if __name__ == '__main__': unittest.main()
