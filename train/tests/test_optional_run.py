import json, os, sqlite3, subprocess, sys, tempfile, time, unittest
B = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin'); P = os.path.join(B, 'optional_run.py')


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); t = self.t.name; self.p = lambda *a: os.path.join(t, *a)
        for d in ('st', 'rr', 'bin'): os.mkdir(self.p(d))
        g = lambda *a, c='o': subprocess.run(['git', '-C', self.p(c), '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True, text=True).stdout.strip()
        self.g = g; subprocess.run(['git', 'init', '-q', '-b', 'main', self.p('o')], check=True); self.merge(1, 'backend/a.rs'); subprocess.run(['git', 'clone', '-q', self.p('o'), self.p('c')], check=True)
        c = sqlite3.connect(self.p('db')); c.execute('CREATE TABLE rows (tag TEXT, host TEXT, state TEXT, steps TEXT, notrun TEXT, launched_at INT, updated_at INT)'); c.commit(); c.close()
        open(self.p('on'), 'w').close(); open(self.p('avoid'), 'w').close(); self.busy(50)
        self.sh('bin/systemd-run', 'printf "%s\\n" "$@" > $OUTDIR/launched'); self.sh('bin/systemctl', 'echo "$@" >> $OUTDIR/systemctl')
        self.sh('rr/ec2-stop-started.sh', 'echo "$@" >> $OUTDIR/stopped; echo STOPPED'); self.sh('rcmd', 'cat $OUTDIR/names 2>/dev/null')
        self.env = dict(os.environ, PATH=self.p('bin') + ':' + os.environ['PATH'], OUTDIR=t, OPTRUN_STATE=self.p('st'), OPTRUN_ON=self.p('on'), OPTRUN_RR=self.p('rr'), OPTRUN_LOAD=self.p('load'), PAIRWATCH_REPO=self.p('c'), PAIRWATCH_DB=self.p('db'),
                        PAIRWATCH_AVOID=self.p('avoid'), PAIRWATCH_RCMD=self.p('rcmd'), PAIRWATCH_ROWS='ROWS'); self.env.pop('PAIRWATCH_STATE', None)
    def tearDown(self): self.t.cleanup()
    def sh(self, n, body): open(self.p(n), 'w').write('#!/bin/bash\n' + body + '\n'); os.chmod(self.p(n), 0o755)
    def merge(self, pr, f):
        os.makedirs(os.path.dirname(self.p('o', f)) or '.', exist_ok=True); open(self.p('o', f), 'a').write('x\n'); self.g('add', '.'); self.g('commit', '-qm', f'c (#{20000 + pr})'); return self.g('rev-parse', 'HEAD')
    def rows(self, *R):
        c = sqlite3.connect(self.p('db')); c.execute('DELETE FROM rows'); c.executemany('INSERT INTO rows VALUES (?,?,?,?,?,1,1)', [(t, 'worker_b', s, json.dumps(x), None) for t, s, x in R]); c.commit(); c.close()
    def fill(self, n, *more): self.rows(*[(f'l{i}-x', 'running', []) for i in range(n)], *more)
    def tick(self, *a):
        r = subprocess.run([sys.executable, '-B', P, 'tick', *a], env=self.env, capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); return r.stdout
    def read(self, n):
        try: return open(self.p(n)).read()
        except OSError: return ''
    def st(self, **k):
        s = json.loads(self.read('st/state.json') or '{}'); s.update(k); json.dump(s, open(self.p('st/state.json'), 'w')); return s
    def test_off_reads_nothing(self):
        os.remove(self.p('on')); self.assertIn('off', self.tick()); self.assertEqual(self.read('launched'), '')
    def busy(self, n, ago=60): open(self.p('load'), 'w').write(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - ago)) + f' worker_b LOAD 50.0 x CPU busy={n}%\n')
    def test_not_over_90_percent_busy_nor_when_that_is_not_read(self):
        self.busy(90); self.assertIn('NO-PLACE: processors 90% busy now', self.tick()); self.busy(40, 900); self.assertIn('NO-PLACE: processors not read', self.tick()); self.assertEqual(self.read('launched'), '')
        self.busy(89); self.assertIn('LAUNCH moaa', self.tick())
    def test_starts_only_in_free_places(self):
        self.fill(49); self.assertIn('NO-PLACE', self.tick()); self.rows(('q', 'queued', [])); self.assertIn('NO-PLACE', self.tick())
        self.rows(); open(self.p('rr/slotpick-waiters.tsv'), 'w').write('id\t1\t1\t%d\t5\t0\thint\n' % time.time()); self.assertIn('NO-PLACE', self.tick()); os.remove(self.p('rr/slotpick-waiters.tsv'))
        os.rename(self.p('db'), self.p('db2')); self.assertIn('NO-PLACE', self.tick()); os.rename(self.p('db2'), self.p('db'))      # not readable: no place is known to be free
        open(self.p('rr/SLOTS-RETIRED'), 'w').write('# note\n2a\n2b\n'); self.fill(47); self.assertIn('NO-PLACE', self.tick()); os.remove(self.p('rr/SLOTS-RETIRED')); self.assertEqual(self.read('launched'), '')
        self.fill(48); self.assertIn('LAUNCH moaa', self.tick('--dry')); self.assertEqual((self.read('launched'), self.read('st/state.json')), ('', ''))
        self.assertIn('LAUNCH moaa', self.tick()); L = self.read('launched'); self.assertIn('\nROWS\nmoaa\n' + self.g('rev-parse', 'HEAD') + '\nT:opt-sampleci-mcp|', L); self.assertIn('T:opt-sampleci-agent|', L); self.assertEqual(L.count('|'), 2)
    def start(self): self.rows(); self.tick(); return json.loads(self.read('st/state.json'))['running']['prefix'] + '-12345678-2'
    def end(self, a=0, b=0): self.rows((self.tag, 'ended', [[a, 'T:opt-sampleci-mcp'], [b, 'T:opt-sampleci-agent']])); return self.tick()
    def test_once_an_hour_and_only_for_new_backend_code(self):
        self.tag = self.start(); self.end(); self.assertIn('GREEN', self.read('st/runs.log')); self.merge(2, 'backend/b.rs'); self.assertIn('NOT-YET', self.tick())
        s = self.st(at=0); self.merge(3, 'backend/c.rs'); self.assertIn('LAUNCH moab', self.tick()); self.tag = 'moab-1-2'; self.end(); self.st(at=0); self.merge(4, 'docs/x.md'); self.assertIn('SAME-CODE', self.tick()); self.assertEqual(self.read('st/results.log'), '')
    def test_a_red_names_test_and_merges_repeats_and_is_cured(self):
        self.tag = self.start(); self.end(); self.merge(5, 'backend/d.rs'); self.merge(6, 'docs/y.md'); self.st(at=0); self.tag = self.start(); first = self.tag
        open(self.p('names'), 'w').write('failed test: sampleci-mcp::url tests::one\nfailed test: sampleci-mcp::url tests::one\n'); self.end(100); r = self.read('st/results.log')
        self.assertRegex(r, rf'Z RESULT {first} \w{{10}} RED: T:opt-sampleci-mcp rc=100 [|] merges #90005 [|] failed sampleci-mcp::url tests::one\n$')
        self.merge(7, 'backend/e.rs'); self.st(at=0); self.tag = self.start(); self.end(100); self.assertIn(f'STILL-RED {first} in {self.tag} at', self.read('st/results.log')); self.assertEqual(self.read('st/results.log').count('RESULT'), 1)
        self.merge(8, 'backend/f.rs'); self.st(at=0); self.tag = self.start(); self.end(); self.assertIn(f'CURED {first} by {self.tag} at', self.read('st/results.log'))
        os.environ['TRAIN_WD_OPTIONAL_RESULTS'] = self.p('st/results.log'); sys.path.insert(0, B); import watchdog as W
        a = W.rule_pair_red({'pair_reds': W.pairwatch_reds(time.time(), self.p('st/results.log'))}); self.assertEqual([(x.sev if hasattr(x, 'sev') else x[1]) for x in a], ['info'])
    def test_the_step_names_the_failed_tests_as_nextest_prints_them(self):
        sys.path.insert(0, B); import optional_run as O; w = self.p('w', 'scripts'); os.makedirs(w); os.mkdir(self.p('w', 'backend'))
        for rc, text, want in ((100, '        PASS [   0.1s] (   1/1239) sampleci-mcp::a t::ok\n        FAIL [   0.997s] ( 922/1239) sampleci-mcp::b no_envelope\n     TIMEOUT [  60.0s] sampleci-mcp::c slow(1)\n  2 failed\n', ['sampleci-mcp::b no_envelope', 'sampleci-mcp::c slow(1)']), (0, '  Summary 3 passed\n', [])):
            self.sh('w/scripts/nextest-lanes.sh', f"echo \"$@\" > {self.p('args')}; printf '%s' '{text}'; exit {rc}")
            r = subprocess.run(['bash', '-c', O.step('sampleci-mcp').split('|', 1)[1]], cwd=self.p('w', 'backend'), capture_output=True, text=True)
            self.assertEqual((r.returncode, [l[13:] for l in r.stdout.splitlines() if l.startswith('failed test: ')]), (rc, want)); self.assertIn(text, r.stdout); self.assertIn('-p sampleci-mcp --features mcp-server', self.read('args'))
    def test_a_red_before_any_green_blames_nobody(self):
        self.tag = self.start(); self.end(0, 100); r = self.read('st/results.log'); self.assertIn('| merges not named: no green run yet, the cause is not narrowed | failed names not read', r); self.assertNotIn('#', r)
        sys.path.insert(0, B); import watchdog as W; m = lambda: W.rule_pair_red({'pair_reds': W.pairwatch_reds(time.time(), self.p('st/results.log'))})[0].message
        self.assertIn('no lane is blamed', m()); self.assertNotIn('broke it', m()); open(self.p('st/results.log'), 'w').write(r.replace('not named: no green run yet, the cause is not narrowed', '#90001 #90002')); self.assertIn('One of the merges named broke it', m())
    def test_a_change_that_waits_on_a_full_machine_stops_it(self):
        self.tag = self.start(); me = (self.tag, 'running', []); self.rows(me)
        self.busy(90); self.assertIn('RUNNING', self.tick()); self.assertEqual(self.read('stopped'), '')      # nobody waits: full processors alone stop nothing
        self.rows(me, ('l1-q', 'queued', [])); self.busy(89); self.assertIn('RUNNING', self.tick()); self.busy(90); self.assertIn('WOULD-STOP', self.tick('--dry'))
        self.busy(40, 900); self.assertIn('WOULD-STOP', self.tick('--dry')); self.assertEqual(self.read('stopped'), ''); self.busy(90); self.tick(); self.assertEqual(self.read('stopped'), f'{self.tag} optional-gives-way\n')
    def test_gives_way(self):
        self.tag = self.start(); me = (self.tag, 'running', []); self.fill(62, me); self.assertIn('RUNNING', self.tick()); self.assertEqual(self.read('stopped'), '')
        self.fill(63, me); self.assertIn('WOULD-STOP', self.tick('--dry')); self.assertEqual(self.read('stopped'), ''); self.assertIn('GAVE-WAY', self.tick()); self.assertEqual(self.read('stopped'), f'{self.tag} optional-gives-way\n')
        self.rows((self.tag, 'queued', [])); self.assertIn('RUNNING', self.tick())      # my own row in the queue is no change that waits
        self.rows((self.tag, 'notrun', [])); self.tick(); self.assertEqual((self.read('st/results.log'), json.loads(self.read('st/state.json'))['running']), ('', None))
    def test_more_changes_waiting_than_places_stop_it_and_a_launch_without_a_row_is_stopped(self):
        self.tag = self.start(); self.rows((self.tag, 'running', []), ('l1-q', 'queued', [])); self.assertIn('RUNNING', self.tick()); self.assertEqual(self.read('stopped'), '')      # one waits, 62 places are free
        self.rows((self.tag, 'running', []), *[(f'l{i}-x', 'running', []) for i in range(61)], ('l1-q', 'queued', []), ('l2-q', 'queued', [])); self.tick(); self.assertIn(self.tag, self.read('stopped'))
        self.st(running=None, at=0); self.merge(9, 'backend/g.rs'); self.start(); self.assertIn('RUNNING', self.tick()); s = self.st(); s['running']['at'] -= 700; self.st(running=s['running']); self.tick(); self.assertIn('--user stop optional-run-', self.read('systemctl'))


if __name__ == '__main__': unittest.main()
