import json, os, sqlite3, subprocess, sys, tempfile, time, unittest
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin'); P = os.path.join(HERE, 'optional_looks.py'); EN = 'chat/assets/i18n/en.json'


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); t = self.t.name; self.p = lambda *a: os.path.join(t, *a)
        for d in ('st', 'rr', 'bin'): os.mkdir(self.p(d))
        subprocess.run(['git', 'init', '-q', '-b', 'main', self.p('o')], check=True)
        self.put('deploy/sampleci/package-manifest.tsv', 'deb\tf\t0644\tusr/x/a.service\n'); self.put('scripts/build-sampleci-package.sh', 'cp deploy/sampleci/a.service x\n'); self.put(EN, '{}'); self.main = self.commit()
        subprocess.run(['git', 'clone', '-q', self.p('o'), self.p('c')], check=True)
        c = sqlite3.connect(self.p('db')); c.execute('CREATE TABLE rows (tag TEXT, host TEXT, state TEXT, steps TEXT, notrun TEXT, launched_at INT, updated_at INT)'); c.commit(); c.close()
        open(self.p('on'), 'w').close(); open(self.p('avoid'), 'w').close(); self.open(); self.busy(50)
        self.sh('bin/systemd-run', 'printf "%s\\n" "$@" > $OUTDIR/launched'); self.sh('bin/systemctl', 'echo "$@" >> $OUTDIR/systemctl')
        self.sh('rr/ec2-stop-started.sh', 'echo "$@" >> $OUTDIR/stopped; echo STOPPED'); self.sh('rcmd', 'cat $OUTDIR/log 2>/dev/null')
        self.env = dict(os.environ, PATH=self.p('bin') + ':' + os.environ['PATH'], OUTDIR=t, OPTLOOK_STATE=self.p('st'), OPTLOOK_ON=self.p('on'), OPTRUN_LOAD=self.p('load'), OPTRUN_RR=self.p('rr'), PAIRWATCH_REPO=self.p('c'), PAIRWATCH_DB=self.p('db'),
                        PAIRWATCH_AVOID=self.p('avoid'), PAIRWATCH_RCMD=self.p('rcmd'), PAIRWATCH_ROWS='ROWS')

    def tearDown(self): self.t.cleanup()
    def sh(self, n, body): open(self.p(n), 'w').write('#!/bin/bash\n' + body + '\n'); os.chmod(self.p(n), 0o755)
    def git(self, *a): return subprocess.run(['git', '-C', self.p('o'), '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True, text=True).stdout.strip()
    def put(self, f, s): os.makedirs(os.path.dirname(self.p('o', f)), exist_ok=True); open(self.p('o', f), 'w').write(s)
    def commit(self): self.git('add', '-A'); self.git('commit', '-qm', 'c'); return self.git('rev-parse', 'HEAD')
    def change(self, **files):
        """a change on main's tip, fetched into the clone as lane 6's loops do"""
        self.git('checkout', '-q', '-f', '--detach', self.main)
        for f, s in files.items(): self.put(f.replace('__', '/').replace('_dot_', '.'), s)
        h = self.commit(); self.git('update-ref', 'refs/heads/x' + h[:8], h); self.git('checkout', '-q', 'main'); subprocess.run(['git', '-C', self.p('c'), 'fetch', '-q', 'origin'], check=True); return h
    def words(self, s): return self.change(chat__assets__i18n__en_dot_json=s)
    def open(self, *prs): open(self.p('rr/pr-heads.tsv'), 'w').write('# written\n' + ''.join(f'{p}\t{h}\n' for p, h in prs))
    def rows(self, *R):
        c = sqlite3.connect(self.p('db')); c.execute('DELETE FROM rows'); c.executemany('INSERT INTO rows VALUES (?,?,?,?,?,1,1)', [(t, 'worker_b', s, json.dumps(x), None) for t, s, x in R]); c.commit(); c.close()
    def busy(self, n, ago=60): open(self.p('load'), 'w').write(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - ago)) + f' worker_b LOAD 50.0 x CPU busy={n}%\n')
    def tick(self, *a):
        r = subprocess.run([sys.executable, '-B', P, 'tick', *a], env=self.env, capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); return r.stdout
    def read(self, n):
        try: return open(self.p(n)).read()
        except OSError: return ''
    def state(self, **k):
        s = json.loads(self.read('st/state.json') or '{}'); s.update(k); json.dump(s, open(self.p('st/state.json'), 'w')); return s
    def end(self, log): open(self.p('log'), 'w').write(log); self.rows((self.state()['running']['prefix'] + '-1-2', 'ended', [[0, 'T:opt-words']])); return self.tick()

    def test_off_reads_and_starts_nothing(self):
        os.remove(self.p('on')); self.open((1, self.words('{"a":1}'))); self.assertIn('off', self.tick()); self.assertEqual((self.read('launched'), self.read('st/state.json')), ('', ''))
    def test_one_row_at_mains_tip_for_the_changes_of_the_texts_only(self):
        a, b, c = self.words('{"a":1}'), self.words('{"b":1}'), self.change(docs__x_dot_md='x'); self.open((1, a), (2, b), (3, c))
        self.assertIn('WOULD-LAUNCH mwaa', self.tick('--dry')); self.assertEqual((self.read('launched'), self.read('st/state.json')), ('', ''))
        self.tick(); L = self.read('launched'); self.assertIn(f'\nROWS\nmwaa\n{self.main}\nT:opt-words|', L); self.assertIn(a, L); self.assertIn(b, L); self.assertNotIn(c, L)
        self.end(''); os.remove(self.p('launched')); self.state(at=0); self.assertIn('NOTHING-NEW', self.tick()); self.assertEqual(self.read('launched'), '')      # a commit is looked at once
    def test_only_in_free_places_and_a_replaced_commit_is_dropped(self):
        a = self.words('{"a":1}'); self.open((1, a)); self.rows(*[(f'l{i}-x', 'running', []) for i in range(49)]); self.assertIn('NO-PLACE', self.tick()); self.rows(('q', 'queued', [])); self.assertIn('NO-PLACE', self.tick())
        self.assertEqual(self.state()['todo'], [[ '1', a]]); b = self.words('{"b":2}'); self.open((1, b)); self.rows(); self.tick(); L = self.read('launched'); self.assertIn(b, L); self.assertNotIn(a, L)
    def test_not_over_90_percent_busy_nor_when_that_is_not_read(self):
        self.open((1, self.words('{"a":1}'))); self.busy(90); self.assertIn('NO-PLACE: processors 90% busy now', self.tick()); self.busy(40, 900); self.assertIn('NO-PLACE: processors not read', self.tick())
        self.assertEqual(self.read('launched'), ''); self.busy(89); self.assertIn('LAUNCH mwaa', self.tick())
    def test_a_change_that_waits_on_a_full_machine_stops_it(self):
        self.open((1, self.words('{"a":1}'))); self.tick(); me = ('mwaa-1-2', 'running', []); self.rows(me)
        self.busy(90); self.assertIn('RUNNING', self.tick()); self.assertEqual(self.read('stopped'), '')      # nobody waits: full processors alone stop nothing
        self.rows(me, ('l9', 'queued', [])); self.assertIn('WOULD-STOP', self.tick('--dry')); self.busy(89); self.assertIn('RUNNING', self.tick()); self.busy(90); self.tick(); self.assertIn('optional-gives-way', self.read('stopped'))
    def test_gives_way_to_a_change(self):
        self.open((1, self.words('{"a":1}'))); self.tick(); tag = 'mwaa-1-2'; self.rows((tag, 'running', [])); self.assertIn('RUNNING', self.tick()); self.rows((tag, 'running', []), ('l9', 'queued', [])); self.assertIn('RUNNING', self.tick()); self.assertEqual(self.read('stopped'), '')     # places enough for both
        self.rows((tag, 'running', []), *[(f'l{i}-x', 'running', []) for i in range(63)]); self.tick()
        self.assertIn(f'{tag} optional-gives-way', self.read('stopped')); self.assertIn('GAVE-WAY', self.read('st/runs.log')); self.assertIsNotNone(self.state()['running'])
        self.rows((tag, 'ended', [])); self.tick(); self.assertIn('NO-RESULT', self.read('st/runs.log')); self.assertEqual([p for p, _ in self.state()['todo']], ['1'])      # not lost: the next row looks at it
        for n in (1, 2): self.rows(); self.state(at=0); self.tick(); self.rows((self.state()['running']['prefix'] + '-1-2', 'ended', [])); self.tick()
        self.assertEqual(self.state()['todo'], []); self.assertIn('let go', self.read('st/runs.log'))      # three rows without a result: no fourth
    def test_mains_own_red_is_told_apart(self):
        H = [self.words('{"%d":1}' % i) for i in range(5)]; self.open(*enumerate(H, 1)); self.tick(); m, h = self.main[:10], [x[:10] for x in H]; w = 'opt-words '
        self.end(f'{w}{m} tests failed\n{w}{m} failed test: sv: one word\n{w}{h[0]} all passed\n{w}{h[1]} tests failed\n{w}{h[1]} failed test: sv: one word\n'
                 f'{w}{h[2]} tests failed\n{w}{h[2]} failed test: it: one word\n{w}{h[2]} failed test: sv: one word\n{w}{h[3]} look failed: pub get\n')
        r = self.read('st/results.log')
        for n, x in ((1, 'CLEAN'), (2, 'MAIN-TOO: sv: one word'), (3, 'OWN-RED: it: one word'), (4, 'NOT-LOOKED: pub get'), (5, "NOT-LOOKED: no line in the row's log")): self.assertIn(f'WORDS #{n} {h[n-1]} {x} | mwaa-1-2\n', r)
    def test_a_red_is_nobodys_when_main_was_not_looked_at(self):
        a = self.words('{"a":1}'); self.open((1, a)); self.tick(); self.end(f'opt-words {self.main[:10]} look failed: pub get\nopt-words {a[:10]} tests failed\nopt-words {a[:10]} failed test: t\n')
        self.assertIn('NOT-LOOKED: main itself was not looked at; failed here: t', self.read('st/results.log'))
    def test_the_list_look_needs_no_row(self):
        a = self.change(deploy__sampleci__n_dot_service='x', scripts___x='y'); b = self.change(deploy__sampleci__m_dot_service='x', **{'scripts__build-sampleci-package_dot_sh': 'cp deploy/sampleci/a.service x\ncp deploy/sampleci/m.service x\n'})
        self.open((1, a), (2, b)); self.tick(); r = self.read('st/results.log'); self.assertIn(f'LIST #2 {b[:10]} MISSING: deploy/sampleci/m.service', r)
        self.assertIn(f'LIST #1 {a[:10]} CLEAN', r); self.assertEqual(self.read('launched'), '')
    def test_the_step_reads_the_names_flutter_prints(self):
        os.environ['OPTLOOK_STATE'] = self.p('st'); sys.path.insert(0, HERE); import optional_looks as L
        self.git('checkout', '-q', '-f', '--detach', self.main); self.put('chat/test/i18n_no_capitals_test.dart', ''); self.put('backend/x', ''); m = self.commit(); self.put(EN, '{"red":1}'); a = self.commit(); self.git('checkout', '-q', m)
        self.sh('bin/flutter', '''[ "$1" = --version ] && { echo Flutter 3.44.2; exit 0; }; [ "$1" = pub ] && exit 0
echo "$*" >> $HOME/asked
grep -q red assets/i18n/en.json || { echo "00:01 +1: All tests passed!"; exit 0; }
printf '00:09 +66 -1: test/i18n_one_word_test.dart: sv: one word for one thing [E]\\n00:09 +66 -1: Some tests failed.\\n'; exit 1''')
        os.makedirs(self.p('home'), exist_ok=True); run = lambda heads: subprocess.run(['systemd-run', '--user', '--collect', '--quiet', '--pipe', '--wait', '--setenv=HOME=' + self.p('home'), '--setenv=PATH=' + self.env['PATH'], '--working-directory=' + self.p('o', 'backend'),
            'bash', '-c', L.step(heads).split('|', 1)[1]], capture_output=True, text=True)      # as the row is launched: systemd-run changes a command line before the shell sees it
        r = run([a, 'f' * 40])
        self.assertEqual(r.stdout.splitlines(), [f'opt-words {m[:10]} all passed', f'opt-words {a[:10]} tests failed', f'opt-words {a[:10]} failed test: sv: one word for one thing', 'opt-words ffffffffff look failed: no commit'])
        self.assertEqual((r.returncode, self.git('rev-parse', 'HEAD')), (0, m))
        asked = self.read('home/asked').splitlines(); self.assertEqual(len(asked), 2); self.assertTrue(all(l.endswith('--reporter expanded test/i18n_no_capitals_test.dart') for l in asked), asked)
        self.git('rm', '-q', 'chat/test/i18n_no_capitals_test.dart'); none = self.commit(); self.git('checkout', '-q', m)
        self.assertEqual(run([none]).stdout.splitlines()[1:], [f'opt-words {none[:10]} look failed: no test file']); self.assertEqual(len(self.read('home/asked').splitlines()), 3)      # an empty list would run the whole suite
        self.sh('bin/flutter', '''[ "$1" = --version ] && { echo Flutter 3.44.2; exit 0; }; [ "$1" = pub ] && exit 0
exit 143''')
        self.assertEqual(run([a]).stdout.splitlines(), [f'opt-words {m[:10]} look failed: rc 143']); self.assertEqual(self.git('rev-parse', 'HEAD'), m)      # stopped: no next look
    def test_no_step_holds_a_name_in_braces(self):
        os.environ['OPTLOOK_STATE'] = self.p('st'); sys.path.insert(0, HERE); import optional_looks as L, optional_run as O
        for t in [L.step(['a' * 40])] + [O.step(c) for c in O.CRATES]: self.assertNotRegex(t, r'\$\{\w+\}')


if __name__ == '__main__': unittest.main()
