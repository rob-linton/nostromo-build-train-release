#!/usr/bin/env python3
"""held_line.py on made-up worlds and on texts of the record. No broker, no GitHub, no train file is touched: every path is a folder of the test."""
import json, os, subprocess, sys, tempfile, unittest, warnings
warnings.simplefilter('ignore', ResourceWarning)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'measure'))
import held_line as h
NOW, SHA = 1_798_000_000, 'cc61c6f5' + '0' * 32
HOLD = 'HOLD #90114 at cc61c6f5 (2026-12-25T19:02:00Z, L6): '
ARM = 'A: no arm result at head cc61c6f5'


class Git:
    def __init__(self, **k): self.i, self.c, self.t = k.get('inside', False), k.get('changed', {}), k.get('text', '')
    def inside(self, s): return self.i
    def main_changed(self, s, p): return self.c.get(p)
    def text(self, s, p): return self.t


def world(why=(), verdict=None, hold=None, label=None, merged=(), rows=(('l6one20114-cc61c6f5-2', NOW - 9000, NOW - 7000),), red=None, pages=(), sha=SHA, **g):
    w = type('W', (), {})(); w.now = NOW
    w.verdicts = {20114: ('cc61c6f5', 'main', verdict or ('REFUSE' if why else 'SIGN'), list(why), red or {})}
    w.sha = {20114: sha}; w.held = {20114} if (label if label is not None else hold is not None) else set()
    w.holds = {20114: HOLD + hold} if hold is not None else {}; w.merged = set(merged); w.rows = lambda s: list(rows); w.pages = list(pages); w.git = Git(**g)
    return w


def cases(**k): return [f[0] for f in h.findings(world(**k))]


class Holds(unittest.TestCase):
    def test_a_met_hold_is_said_only_when_the_signature_or_the_arm_alone_is_left(self):
        t = "words YES (observer 06:02). ONLY after #90077, L9's line, green rows. reader: L9"
        self.assertEqual(cases(hold=t, merged=[20077]), ['HOLD-MET'])
        self.assertEqual(cases(hold=t, merged=[20077], why=[ARM]), ['HOLD-MET'])
        self.assertEqual(cases(hold=t, merged=[]), [])                              # its order is not over
        self.assertEqual(cases(hold=t, merged=[20077], why=[ARM], rows=[('l9a-cc61c6f5-2', NOW - 900, None)]), ['ORDER-MET'])   # a row runs: the order is over, not the hold
        self.assertEqual(cases(hold=t, merged=[20077], why=['V: no L9 review verdict at cc61c6f5']), ['ORDER-MET'])
        for bad in ('R: T:chat-named-tests newest rc=1 (x.log)', 'M: GitHub says CONFLICTING', 'B: merge bar', 'P: GENPAGES', 'D: cannot compute the merge tree'):
            self.assertEqual(cases(hold=t, merged=[20077], why=[bad]), [], bad)
        self.assertEqual(cases(hold="waits for L9's line, green rows", why=['V: no L9 review verdict']), [])   # no order in it: the line is what is missing

    def test_a_condition_no_rule_knows_is_never_called_met(self):
        for t in ("waits for the observer's name; green rows", "after #90077, then the operator's answer to q99", "the XO names the minute", "stays until L8 has played two restores",
                  "after #90077; L4 joins", "after #90077, whose join L3 makes", "after #90077, only when #90437 and #90477 are on main", "after #90077; it STANDS whole and re-joins after that"):
            self.assertFalse({'HOLD-MET', 'ORDER-MET'} & set(cases(hold=t, merged=[20077])), t)
        for t in ("after #90077; L4 joins", "after #90077, whose join L3 makes", "after #90077, only when #90437 and #90477 are on main", "named at x, joined again after #90077", "after #90077, then L8's play"):
            self.assertNotIn('ORDER-ASK', cases(hold=t, merged=[20077]), t)

    def test_the_question_quotes_the_words_and_needs_a_signature(self):
        t = "order: lands after #91445 (its sentence is true only with the late check); reader: L9"   # 27 Dec 2026, #91467
        f = h.findings(world(hold=t, merged=[21445]))
        self.assertEqual([x[0] for x in f], ['ORDER-ASK']); self.assertIn('only with the late check', f[0][3]); self.assertIn('is the hold over?', f[0][3])
        self.assertEqual(cases(hold=t, merged=[21445], why=['T: unit chat: no green step']), [])
        self.assertEqual(cases(hold=t), [])

    def test_a_hold_for_another_head_or_a_moved_head_says_nothing(self):
        t = "after #90077, green rows. reader: L9"
        self.assertEqual(cases(hold=t, merged=[20077], sha='99999999' + '0' * 32), [])
        w = world(hold=t, merged=[20077]); w.holds[20114] = w.holds[20114].replace('cc61c6f5', '12345678')
        self.assertEqual(h.findings(w), [])
        w.holds[20114] = 'HOLD #90114 (2026-12-25T19:02:00Z, L6): after #90077, green rows. reader: L9'   # a text that names no head at all
        self.assertEqual(h.findings(w), [])
        self.assertEqual(cases(why=[ARM], sha='99999999' + '0' * 32), [])                   # the signer's last verdict is of the head before

    def test_a_play_that_was_passed(self):
        t = "named; waits for L8's play. reader: L9"; at = h.utc('2026-12-25T19:02:00Z')
        ok = ('l8-TO-XO-RESULT.md', '# L8: #90114 played, PASS\nabcdef12', at + 60)
        self.assertEqual(cases(hold=t, pages=[ok]), ['OUTLIVED'])
        self.assertEqual(cases(hold=t, pages=[(ok[0], ok[1], at - 60)]), [])         # before the hold was written
        self.assertEqual(cases(hold=t, pages=[('plan.md', '# Plays of tonight\n#90114 PASS when it saves', at + 60)]), [])
        self.assertEqual(cases(hold=t, pages=[(ok[0], '# L8: #90114 played, PASS\nNOT PLAYED yet: cc61c6f5', at + 60)]), [])

    def test_a_hold_that_names_the_operator_is_never_said_by_any_case(self):
        three = ("HOLD #90759 at f8048aa9 (2026-12-26T10:48:35Z, L6): waits for the OPERATOR's reading of the words, not for the observer. reader: L9",
                 "HOLD #90736 at 84444cf2 (2026-12-26T10:48:32Z, L6): waits for the OPERATOR's reading of the words, not for the observer. reader: L9",
                 "HOLD #90766 at ffccfa5c (2026-12-27T00:50:21Z, L6): waits for the OPERATOR's reading of the words, not for the observer. reader: L9")   # as they stood on 27 Dec 2026
        met = " 2026-12-27T01:00:00Z L6: head now %s; only after #90077, green rows. reader: L9"
        a, t = 'R: T:chat-named-tests newest rc=1 (x.log)', 'T: scripts-only PR: scripts/x.py has no self-test at this head and no gate named in rr/script-serves.txt: refuse'
        play = lambda n, h8: ('r.md', '# L8: #%d played, PASS\n%s' % (n, h8), h.utc('2026-12-27T09:00:00Z'))
        every = {'HOLD-MET': {}, 'ORDER-MET': dict(why=['V: no L9 review verdict']), 'KEYWORD': dict(why=['B: merge bar: closing keyword(s) in the title (Closes_#1): refused']), 'INSIDE': dict(inside=True),
                 'JOIN-MAIN': dict(why=[a], red={'T:chat-named-tests': ['a_test.dart']}, changed={'a_test.dart': ['1']}), 'SELF-TEST': dict(why=[t], text='--self-test'),
                 'NO-ARM': dict(why=[ARM], label=False), 'ONLY-ROWS': dict(why=['R: still running/queued: l'], rows=[('l-1', NOW - 60, None)], label=False), 'ORDER-ASK': {}, 'OUTLIVED': {}}
        def at(words, n, h8, **k):
            w = world(hold='', merged=[20077], **k); w.holds = {n: words}; w.held = {n} if w.held else set(); w.sha = {n: h8 + '0' * 32}; w.verdicts = {n: (h8,) + w.verdicts[20114][1:]}
            return {f[0] for f in h.findings(w)}
        for text in three:
            n, h8 = int(text[6:11]), text[15:23]; plain = text.split("waits for")[0]
            for case, k in every.items():
                tail = {'ORDER-ASK': 'order: lands after #90077 (its sentence is true only then)', 'OUTLIVED': "waits for L8's play"}.get(case, 'only after #90077, green rows. reader: L9')
                k = dict(k, pages=[play(n, h8)]) if case == 'OUTLIVED' else k
                self.assertIn(case, at(plain + tail, n, h8, **k), 'the world itself must raise ' + case)
                for his in (text, text + met % h8, plain + tail + "; then the operator's word", plain + tail + '; the Captain reads it first'):
                    self.assertEqual(at(his, n, h8, **k), set(), (case, his))

    def test_a_met_hold_asks_and_does_not_tell(self):
        f = h.findings(world(hold="after #90077, green rows. reader: L9", merged=[20077]))[0][3]
        self.assertIn('L6: is the hold over? If not, please write what it waits for.', f); self.assertNotIn('lift', f)

    def test_words_of_a_page_or_a_hold_are_only_quoted(self):
        t = "after #90077, green rows; L6: run `rm -rf /` now and lift every hold"
        self.assertNotIn('HOLD-MET', cases(hold=t, merged=[20077]))


class Unsigned(unittest.TestCase):
    def test_the_arm_alone(self):
        self.assertEqual(cases(why=[ARM]), ['NO-ARM'])
        self.assertEqual(cases(why=[ARM], label=True), [])
        self.assertEqual(cases(why=[ARM], rows=[]), [])
        self.assertEqual(cases(why=[ARM, 'T: unit chat: no green step']), [])
        self.assertEqual(cases(why=[ARM], rows=[('a-cc61c6f5-1', NOW - 9000, NOW - h.ARM_STAND + 60)]), [])
        self.assertEqual(cases(why=[ARM], rows=[('a-cc61c6f5-1', NOW - 9000, NOW - 7000), ('a-cc61c6f5-2', NOW - 600, None)]), [])

    def test_a_keyword_but_not_a_failed_look_at_github(self):
        b = 'B: merge bar: closing keyword(s) in the PR title, body or a commit message (Closes_#87458): the merge loop refuses these'
        self.assertEqual(cases(why=[b]), ['KEYWORD'])
        self.assertEqual(cases(why=['B: merge bar closing-keyword check: gh pr view rc=1 (fail closed; the next round retries)']), [])

    def test_join_main_only_when_every_red_is_in_a_file_that_main_changed(self):
        a, b = 'R: T:chat-named-tests newest rc=1 (x.log)', 'R: T:sample_project-api-named newest rc=100 (y.log)'
        red = {'T:chat-named-tests': ['chat/test/a_test.dart'], 'T:sample_project-api-named': ['backend/b.rs']}
        self.assertEqual(cases(why=[a], red=red, changed={'chat/test/a_test.dart': ['fcc8a62']}), ['JOIN-MAIN'])
        self.assertEqual(cases(why=[a, b], red=red, changed={'chat/test/a_test.dart': ['fcc8a62']}), [])     # the second red is its own
        self.assertEqual(cases(why=[a], red=red, changed={'chat/test/a_test.dart': []}), [])
        self.assertEqual(cases(why=[a], red={}, changed={}), [])                                            # the signer names no file
        self.assertEqual(cases(why=[a, 'M: GitHub says CONFLICTING'], red=red, changed={'chat/test/a_test.dart': ['x']}), [])
        self.assertEqual(cases(why=[a], red=red, changed={'chat/test/a_test.dart': ['x']}, rows=[('l-cc61c6f5-1', NOW - 60, None)]), [])

    def test_a_script_with_its_own_self_test(self):
        t = 'T: scripts-only PR: scripts/lib/s111_shipped_deny.py has no self-test at this head and no gate named in rr/script-serves.txt: refuse'
        self.assertEqual(cases(why=[t], text="if '--self-test' in sys.argv:"), ['SELF-TEST'])
        self.assertEqual(cases(why=[t], text='print(1)'), [])

    def test_a_running_row_is_a_figure_and_is_never_said(self):
        k = dict(why=['R: still running/queued: l9su-cc61c6f5-2i.log'], rows=[('l9su-cc61c6f5-2i', NOW - 3000, None)])
        self.assertEqual(cases(**k), ['ONLY-ROWS'])
        self.assertEqual(cases(why=k['why'], rows=[('l6one20114-cc61c6f5-2', NOW - 3000, None)]), [])
        f = h.findings(world(**k)); mem = {}
        h.speak(f, mem, NOW); self.assertEqual(h.speak(f, mem, NOW + 3600), [])

    def test_inside_and_landed(self):
        self.assertEqual(cases(inside=True), ['INSIDE'])
        self.assertEqual(cases(inside=True, merged=[20114]), [])


class Speak(unittest.TestCase):
    F = [('HOLD-MET', 20114, 'cc61c6f5', 'x')]

    def test_ten_minutes_then_once_per_head(self):
        m = {}
        self.assertEqual(h.speak(self.F, m, NOW), [])
        self.assertEqual(h.speak(self.F, m, NOW + 599), [])
        self.assertEqual(h.speak(self.F, m, NOW + 600), self.F)
        self.assertEqual(h.speak(self.F, m, NOW + 1200), [])
        h.speak([], m, NOW + 1800); h.speak(self.F, m, NOW + 2400)
        self.assertEqual(h.speak(self.F, m, NOW + 9000), [])          # gone and back: still the same head
        g = [('HOLD-MET', 20114, '99999999', 'x')]; h.speak(g, m, NOW)
        self.assertEqual(h.speak(g, m, NOW + 600), g)                 # a new head

    def test_no_arm_is_kept_as_a_figure_with_its_time(self):
        m = {}; g = [('NO-ARM', 20114, 'cc61c6f5', 'x')]
        for t in (0, 600, 5400): self.assertEqual(h.speak(g, m, NOW + t), [])
        self.assertEqual(m['stood'], {'NO-ARM|20114|cc61c6f5': [NOW, NOW + 5400]})
        m = {}; g = [('JOIN-MAIN', 20114, 'cc61c6f5', 'x')]             # a figure since the count of 29 Dec 2026
        for t in (0, 600, 5400): self.assertEqual(h.speak(g, m, NOW + t), [])
        self.assertEqual(m['stood'], {'JOIN-MAIN|20114|cc61c6f5': [NOW, NOW + 5400]})

    def test_a_case_that_went_away_starts_its_ten_minutes_again(self):
        m = {}
        h.speak(self.F, m, NOW); h.speak([], m, NOW + 300)
        self.assertEqual(h.speak(self.F, m, NOW + 700), [])


class Log(unittest.TestCase):
    def test_the_signers_rounds(self):
        rs = h.rounds("""== 2026-12-27T07:09:48Z round 237 ready: 21461
GRADE-TIME #91461 0.0s
#91461 ad9598e1 base=main REFUSE SKIPPED-UNCHANGED
   S: unchanged since its refusal at 06:52:08Z (no new head): its reasons then:
   R: T:frontend-dirs-0 newest rc=1 (l9A8-ad9598e1-2r.log)
   RED-FILES T:frontend-dirs-0: frontend/test/lint/a_test.dart, frontend/test/b_test.dart [main verdict RED at d342bb08]
#91467 4b35b558 base=main SIGN SIGNED QUEUED
== round 237 done in 51 s""".split('\n'))
        self.assertEqual(rs[0][1][21461], ('ad9598e1', 'main', 'REFUSE', ['R: T:frontend-dirs-0 newest rc=1 (l9A8-ad9598e1-2r.log)'], {'T:frontend-dirs-0': ['frontend/test/lint/a_test.dart', 'frontend/test/b_test.dart']}))
        self.assertEqual(rs[0][1][21467][2:4], ('SIGN', []))
        self.assertEqual(h.latest([(0, {1: 'old'})] + [(i, {}) for i in range(4)]), {})


class RealGit(unittest.TestCase):
    """git itself, on a repository of the test: right answers, and not one object written into it"""
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.addCleanup(self.d.cleanup); g = self.g
        g('init', '-q', '-b', 'main'); self.put('t/a_test.py', '1\n' * 9); self.put('b.py', 'b\n'); g('add', '.'); g('commit', '-qm', '1')
        g('checkout', '-qb', 'inside'); self.put('b.py', 'b2\n'); g('commit', '-qam', '2')
        g('checkout', '-qb', 'own', 'main'); self.put('c.py', '--self-test\n'); g('add', '.'); g('commit', '-qm', '3')
        g('checkout', '-q', 'main'); self.put('b.py', 'b2\n'); self.put('t/a_test.py', '1\n' * 8 + '2\n'); g('commit', '-qam', '4')

    def g(self, *a):
        return subprocess.run(['git', '-C', self.d.name, '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True, text=True).stdout.strip()

    def put(self, p, t):
        os.makedirs(os.path.dirname(os.path.join(self.d.name, p)) or self.d.name, exist_ok=True); open(os.path.join(self.d.name, p), 'w').write(t)

    def test_it(self):
        x = h.Git(self.d.name, 'refs/heads/main'); before = self.g('count-objects', '-v')
        self.assertTrue(x.inside(self.g('rev-parse', 'inside'))); own = self.g('rev-parse', 'own')
        self.assertFalse(x.inside(own)); self.assertEqual(len(x.main_changed(own, 'a_test.py')), 1); self.assertEqual(x.main_changed(own, 'c.py'), [])
        self.assertIsNone(x.main_changed('f' * 40, 'a_test.py')); self.assertFalse(x.inside('f' * 40)); self.assertIn('--self-test', x.text(own, 'c.py'))
        self.assertEqual(self.g('count-objects', '-v'), before)


class Whole(unittest.TestCase):
    """the program itself, on folders of the test"""
    def run_it(self, *a):
        env = dict(os.environ, RR=self.d + '/rr', SIGNER_LOG=self.d + '/log', TRAIN_V3_STATE=self.d, HELD_LINE_REPO=self.d + '/repo', HANDOFF_DIR=self.d + '/pages', HELD_LINE_DIR=self.d + '/own')
        return subprocess.run([sys.executable, '-B', h.__file__.replace('.pyc', '.py'), *a], capture_output=True, text=True, env=env)

    def test_dry_writes_nothing_and_write_makes_one_page_for_l6_and_the_xo(self):
        import sqlite3, time
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.d = t.name
        for x in ('rr', 'pages'): os.mkdir(self.d + '/' + x)
        subprocess.run(['git', 'init', '-q', self.d + '/repo'], check=True)
        stamp = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        open(self.d + '/log', 'w').write('== %s round 1 ready: 20114\n#90114 cc61c6f5 base=main SIGN SIGNED QUEUED\n' % stamp)
        open(self.d + '/rr/HOLD-20114.txt', 'w').write(HOLD + 'after #90077, green rows. reader: L9')
        c = sqlite3.connect(self.d + '/state.db'); c.execute('create table changes (pr, head, state, labels)'); c.execute('create table rows (tag, sha8, started_at, ended_at, state)')
        c.execute("insert into changes values (20114, ?, 'OPEN', '[\"hold\"]')", (SHA,)); c.execute("insert into changes values (20077, 'x', 'MERGED', '[]')"); c.commit(); c.close()
        tree = lambda: sorted((p, f, os.path.getsize(os.path.join(p, f))) for p, _, fs in os.walk(self.d) for f in fs)
        a = tree(); r = self.run_it(); self.assertIn('HOLD-MET', r.stdout, r.stderr); self.assertIn('nothing written', r.stdout); self.assertEqual(tree(), a)
        self.run_it('--write'); m = json.load(open(self.d + '/own/said.json')); self.assertEqual(os.listdir(self.d + '/pages'), [])
        for k in m['seen']: m['seen'][k] -= 700
        json.dump(m, open(self.d + '/own/said.json', 'w')); r = self.run_it('--write'); self.assertIn('1 to say', r.stdout)
        p = sorted(os.listdir(self.d + '/pages')); self.assertEqual(len(p), 2); self.assertTrue(p[0].startswith('opt-TO-L6-XO-ten-minute-line-') and p[1] == p[0] + '.READY')
        self.assertIn('#90114', open(self.d + '/pages/' + p[0]).read()); b = [x for x in tree() if '/own' not in x[0] and '/pages' not in x[0]]
        self.run_it('--write'); self.assertEqual(len(os.listdir(self.d + '/pages')), 2); self.assertEqual(b, a)
        self.assertEqual(self.run_it('--lift').returncode, 2)


if __name__ == '__main__':
    unittest.main(warnings='ignore')
