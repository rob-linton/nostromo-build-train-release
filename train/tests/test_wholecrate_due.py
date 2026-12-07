#!/usr/bin/env python3
"""Tests for train/patches/wholecrate/wholecrate-due.py: both ways for every clause, and no DUE on a failed look."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, '..', 'patches', 'wholecrate', 'wholecrate-due.py')
spec = importlib.util.spec_from_file_location('wcd', SCRIPT)
wcd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wcd)

H = 'a' * 40


def view(**kw):
    v = {'looked': True, 'head_is_current': True, 'held': False, 'needs_whole_crate': ['sample_project-api'],
         'other_refusals': [], 'running': [], 'red': [], 'arm': 'green', 'key': 'aaaaaaaa:main:d0a22d5b'}
    v.update(kw)
    if 'class' not in v:      # as lane 9's whole_crate_split computes it (red rows are among its other refusals; here they are apart)
        v['class'] = wcd.WHOLECRATE_CLASS if (v['needs_whole_crate'] and not v['other_refusals'] and not v['running'] and not v['held']
                                              and v['arm'] == 'green' and v['looked']) else ''
    return v


class Judge(unittest.TestCase):
    def test_due_when_only_the_whole_crate_run_is_missing(self):
        self.assertEqual(wcd.judge(view())[:2], (True, True))

    def test_each_clause_alone_stops_due(self):
        for kw in ({'head_is_current': False}, {'held': True}, {'needs_whole_crate': []}, {'red': ['cover1g0b91-aaaaaaaa-y.log']},
                   {'arm': 'none'}, {'arm': 'red'}, {'other_refusals': ['T: unit x: no green step']}, {'running': ['l1cl1f-aaaaaaaa-r.log']}):
            with self.subTest(kw=kw):
                due, early, why = wcd.judge(view(**kw))
                self.assertIs(due, False)
                self.assertTrue(why)

    def test_a_row_still_running_is_not_due_but_is_early(self):
        self.assertEqual(wcd.judge(view(running=['l1cl1f-aaaaaaaa-r.log']))[:2], (False, True))

    def test_a_missing_row_is_not_due_but_is_early(self):
        self.assertEqual(wcd.judge(view(other_refusals=['CLIPPY: no green clippy step at this head']))[:2], (False, True))

    def test_red_arm_held_or_old_head_are_not_early_either(self):
        for kw in ({'red': ['x.log']}, {'arm': 'red'}, {'arm': 'none'}, {'held': True}, {'head_is_current': False}, {'needs_whole_crate': []}):
            with self.subTest(kw=kw):
                self.assertEqual(wcd.judge(view(**kw))[:2], (False, False))

    def test_a_failed_look_is_never_due(self):
        self.assertEqual(wcd.judge(view(looked=False))[:2], (None, None))
        self.assertEqual(wcd.judge(None)[:2], (None, None))
        self.assertEqual(wcd.judge('SIGN')[:2], (None, None))
        self.assertEqual(wcd.judge(view(key=''))[:2], (None, None))
        self.assertEqual(wcd.judge(view(arm='ok'))[:2], (None, None))

    def test_a_missing_or_retyped_key_is_a_failed_look(self):
        for k in wcd.KEYS:
            v = view()
            del v[k]
            with self.subTest(missing=k):
                self.assertEqual(wcd.judge(v)[:2], (None, None))
        self.assertEqual(wcd.judge(view(red=None))[:2], (None, None))          # None must not read as "no red"
        self.assertEqual(wcd.judge(view(running='none'))[:2], (None, None))
        self.assertEqual(wcd.judge(view(held=0))[:2], (None, None))
        v = view(); del v['class']
        self.assertEqual(wcd.judge(v)[:2], (None, None))                       # no class: a failed look, not "not due"
        self.assertEqual(wcd.judge(view(**{'class': None}))[:2], (None, None))

    def test_the_class_and_the_fields_must_agree(self):
        # lane 9's stable class says due, a field says not: NOT due, and said aloud
        due, early, why = wcd.judge(view(red=['x.log']))                       # the helper's class does not look at red
        self.assertIs(due, False)
        self.assertIn('DISAGREE: the class says due, the fields say not due', why)
        # the fields say due, the class is another text (reworded, or empty): NOT due
        for cls in ('', 'W: waiting only for the whole crate run', 'S: would sign'):
            due, early, why = wcd.judge(view(**{'class': cls}))
            self.assertIs(due, False, cls)
            self.assertIn('DISAGREE: the class says not due, the fields say due', why)
        # the class constant on an old head: not due by both readings (no disagreement)
        due, early, why = wcd.judge(view(head_is_current=False))
        self.assertIs(due, False)
        self.assertNotIn('DISAGREE', why)


class EndToEnd(unittest.TestCase):
    def run_with(self, signer_text, *extra):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__('shutil').rmtree(d, ignore_errors=True))
        sp = os.path.join(d, 'autosign-fake.py')
        if signer_text is not None:
            open(sp, 'w').write(signer_text)
        env = dict(os.environ, WHOLECRATE_SIGNER=sp, WHOLECRATE_RECORD=os.path.join(d, 'rec.jsonl'), WHOLECRATE_STATE=os.path.join(d, 'st.json'),
                   WHOLECRATE_CALLS=os.path.join(d, 'calls.jsonl'), WHOLECRATE_CACHE='0', WHOLECRATE_READY='-')
        r = subprocess.run([sys.executable, '-B', SCRIPT, '15000', H, *extra], capture_output=True, text=True, env=env)
        self.env = env
        return r, d

    def again(self, *extra):
        return subprocess.run([sys.executable, '-B', SCRIPT, *extra], capture_output=True, text=True, env=self.env)

    FAKE = "def whole_crate_view(p, h):\n    return %r\n"

    def test_exit_codes(self):
        r, _ = self.run_with(self.FAKE % (view(),))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.strip(), '15000 %s DUE key=aaaaaaaa:main:d0a22d5b class=%s why=the signer would sign this head but for the whole-crate run of sample_project-api' % (H, wcd.WHOLECRATE_CLASS))
        r, _ = self.run_with(self.FAKE % (view(running=['a.log']),))
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.startswith('15000 %s NOT-DUE key=aaaaaaaa:main:d0a22d5b class=- why=still running: a.log' % H), r.stdout)

    def test_could_not_look_is_exit_2_in_every_form(self):
        for text in (None, 'this is not python (', 'x = 1\n', "def whole_crate_view(p, h):\n    raise RuntimeError('gh down')\n",
                     "def whole_crate_view(p, h):\n    return None\n", self.FAKE % (view(looked=False),),
                     "import sys\ndef whole_crate_view(p, h):\n    sys.exit(0)\n"):
            with self.subTest(text=(text or 'no file')[:40]):
                r, _ = self.run_with(text)
                self.assertEqual(r.returncode, 2, (text, r.stdout, r.stderr))
                self.assertIn(' NO-LOOK key=', r.stdout)
                self.assertNotIn(' DUE ', r.stdout)

    def test_a_signer_that_names_another_class_text_is_a_failed_look(self):
        r, _ = self.run_with("WHOLECRATE_CLASS = 'W: ready for the whole-crate run'\n" + self.FAKE % (view(**{'class': 'W: ready for the whole-crate run'}),))
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn('NO-LOOK', r.stdout)
        r, _ = self.run_with("WHOLECRATE_CLASS = %r\n" % wcd.WHOLECRATE_CLASS + self.FAKE % (view(),))
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_the_signer_is_loaded_with_its_own_argv(self):
        # the signer's top level reads sys.argv (its dry tools load it with ['x']): it must never see OUR arguments
        fake = "import sys\nA = list(sys.argv)\n" + "def whole_crate_view(p, h):\n    v = %r\n    v['looked'] = (A == ['x'])\n    return v\n" % (view(),)
        r, _ = self.run_with(fake)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_one_launch_per_key_and_due_again_once_when_the_base_is_retargeted(self):
        r, d = self.run_with(self.FAKE % (view(),), '--record')
        self.assertEqual(r.returncode, 0)
        r = self.again('--launched', '15000', H)                                # lane 6: the row is launched
        self.assertEqual((r.returncode, r.stdout.strip()), (0, '15000 %s LAUNCHED key=aaaaaaaa:main:d0a22d5b recorded' % H))
        r = self.again('15000', H, '--record')                                  # asked again (the row is running; lane 9's view still says W)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn('NOT-DUE', r.stdout)
        self.assertIn('already launched for this key at ', r.stdout)
        r = self.again('--launched', '15000', H)                                # a second report of the same launch: one record
        self.assertIn('already recorded', r.stdout)
        open(self.env['WHOLECRATE_SIGNER'], 'w').write(self.FAKE % (view(key='aaaaaaaa:integration:9999ffff'),))   # the base is retargeted
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 0, r.stdout)                             # due again
        self.again('--launched', '15000', H)
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 1, r.stdout)                             # and only once
        open(self.env['WHOLECRATE_SIGNER'], 'w').write(self.FAKE % (view(key='bbbbbbbb:integration:9999ffff'),))   # lane 9's key carries the head
        r = self.again('15000', 'b' * 40, '--record')                           # a new head: the old commit's row does not count for it
        self.assertEqual(r.returncode, 0, r.stdout)
        lines = [json.loads(l) for l in open(os.path.join(d, 'rec.jsonl'))]
        self.assertEqual([l['key'] for l in lines if l.get('event') == 'launched'], ['aaaaaaaa:main:d0a22d5b', 'aaaaaaaa:integration:9999ffff'])
        self.assertEqual(sum(1 for l in lines if l.get('would_launch')), 3)       # one per key: two for head a (its base moved), one for head b
        self.assertTrue(all(l['after_due'] and not l['hand'] for l in lines if l.get('event') == 'launched'))

    def test_a_launch_this_script_never_answered_for_is_a_hand_row(self):
        r, d = self.run_with(self.FAKE % (view(),))                             # sets the files up; no --record
        r = self.again('--launched', '15001', 'c' * 40)
        self.assertEqual(r.returncode, 0)
        l = json.loads(open(os.path.join(d, 'rec.jsonl')).read().splitlines()[-1])
        self.assertEqual((l['event'], l['hand'], l['after_due'], l['key']), ('launched', True, False, 'c' * 40 + ':?'))

    def test_every_failed_look_is_a_line_with_its_count_and_every_call_is_timed(self):
        r, d = self.run_with("def whole_crate_view(p, h):\n    raise RuntimeError('refused: union-status.sh')\n", '--record')
        self.assertEqual(r.returncode, 2)
        self.again('15000', H, '--record'); self.again('15000', H, '--record')
        lines = [json.loads(l) for l in open(os.path.join(d, 'rec.jsonl'))]
        self.assertEqual([l.get('fail_n') for l in lines], [1, 2, 3])
        open(self.env['WHOLECRATE_SIGNER'], 'w').write(self.FAKE % (view(running=['a.log']),))
        self.again('15000', H, '--record')                                      # a look that works resets the count
        open(self.env['WHOLECRATE_SIGNER'], 'w').write("def whole_crate_view(p, h):\n    raise RuntimeError('x')\n")
        self.again('15000', H, '--record')
        lines = [json.loads(l) for l in open(os.path.join(d, 'rec.jsonl'))]
        self.assertEqual(lines[-1]['fail_n'], 1)
        calls = [json.loads(l) for l in open(os.path.join(d, 'calls.jsonl'))]
        self.assertEqual([c['a'] for c in calls], ['NO-LOOK', 'NO-LOOK', 'NO-LOOK', 'NOT-DUE', 'NO-LOOK'])
        self.assertTrue(all(isinstance(c['ms'], int) and c['h8'] == H[:8] for c in calls))

    def test_a_not_due_answer_is_reused_for_a_while_and_due_and_failed_looks_never(self):
        r, d = self.run_with(self.FAKE % (view(running=['a.log']),))
        self.env['WHOLECRATE_CACHE'] = '1'
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 1)
        self.assertNotIn('reused', r.stdout)
        open(self.env['WHOLECRATE_SIGNER'], 'w').write(self.FAKE % (view(),))    # it becomes due, but within the 300 s the old answer stands
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 1)
        self.assertIn('reused', r.stdout)
        st = json.load(open(self.env['WHOLECRATE_STATE']))                       # age the kept answer past its time
        st['cache']['15000 ' + H][0] -= 301
        json.dump(st, open(self.env['WHOLECRATE_STATE'], 'w'))
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 0, r.stdout)                              # graded afresh: DUE
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 0)                                        # DUE is never reused (graded again)
        self.assertNotIn('reused', r.stdout)
        self.again('--launched', '15000', H)
        r = self.again('15000', H, '--record')                                   # after the launch: graded afresh, "already launched"
        self.assertIn('already launched', r.stdout)
        self.assertNotIn('reused', r.stdout)
        r = self.again('15000', H, '--record')                                   # and that answer is reused (900 s)
        self.assertIn('reused', r.stdout)
        open(self.env['WHOLECRATE_SIGNER'], 'w').write("def whole_crate_view(p, h):\n    raise RuntimeError('x')\n")
        r = self.again('15000', 'd' * 40, '--record'); r = self.again('15000', 'd' * 40, '--record')
        self.assertEqual(r.returncode, 2)                                        # a failed look is asked again every time
        calls = [json.loads(l) for l in open(os.path.join(d, 'calls.jsonl'))]
        self.assertEqual([bool(c.get('reused')) for c in calls][-8:], [False, True, False, False, False, True, False, False])

    def test_an_early_launch_under_record_is_recorded_and_changes_no_answer(self):
        # under `record` today's logic launches the row before the commit is ready (lane 6's review, 7 Dec): reported with
        # --launched-today, it must not stop the record seeing the commit become due later
        r, d = self.run_with(self.FAKE % (view(running=['a.log']),), '--record')
        self.assertEqual(r.returncode, 1)
        r = self.again('--launched-today', '15000', H)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, '15000 %s LAUNCHED-TODAY key=aaaaaaaa:main:d0a22d5b recorded' % H))
        open(self.env['WHOLECRATE_SIGNER'], 'w').write(self.FAKE % (view(),))    # the other rows finish: the commit is ready
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 0, r.stdout)                              # DUE: the early launch did not turn it NOT-DUE
        lines = [json.loads(l) for l in open(os.path.join(d, 'rec.jsonl'))]
        self.assertEqual([l.get('event') or ('would' if l.get('would_launch') else 'answer') for l in lines], ['answer', 'launched-today', 'would'])
        self.assertLess(lines[1]['t'] - 1, lines[2]['t'])                        # the record holds both times: early launch, then would-launch

    def test_a_row_that_ended_with_no_green_is_due_again_exactly_once(self):
        r, d = self.run_with(self.FAKE % (view(),), '--record')
        self.again('--launched', '15000', H)
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 1)                                        # not voided: not due (the row is the commit's row)
        r = self.again('--void', '15000', H)                                     # lane 6 voids the row (stopped, host lost, red a re-run clears)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, '15000 %s VOID key=aaaaaaaa:main:d0a22d5b cleared' % H))
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 0, r.stdout)                              # due again
        self.again('--launched', '15000', H)
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 1)
        r = self.again('--void', '15000', H)                                     # the second row fails too: no second way back
        self.assertEqual(r.returncode, 1)
        self.assertIn('already voided once', r.stdout)
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 1, r.stdout)
        r = self.again('--void', '15002', 'e' * 40)                              # nothing was launched for this commit
        self.assertEqual(r.returncode, 1)
        self.assertIn('no launch is recorded', r.stdout)
        ev = [l.get('event') for l in map(json.loads, open(os.path.join(d, 'rec.jsonl'))) if l.get('event')]
        self.assertEqual(ev, ['launched', 'void', 'launched'])

    def test_a_fallback_or_hand_row_counts_as_the_row_for_the_first_real_key(self):
        r, d = self.run_with("def whole_crate_view(p, h):\n    raise RuntimeError('x')\n", '--record')   # looks fail: no key is known
        self.again('--launched', '15000', H)                                     # lane 6's fallback launch after three failed looks
        open(self.env['WHOLECRATE_SIGNER'], 'w').write(self.FAKE % (view(),))    # the look works now and the commit reads as due
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 1, r.stdout)                              # the fallback row IS its row: no second launch
        self.assertIn('already launched', r.stdout)
        st = json.load(open(self.env['WHOLECRATE_STATE']))
        self.assertEqual(list(st['launched']), ['aaaaaaaa:main:d0a22d5b'])       # the placeholder was adopted by the real key

    def test_two_writers_at_once_both_land(self):
        # without the lock: two read-change-writes that overlap lose one entry (shown first, with the script's own pieces)
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__('shutil').rmtree(d, ignore_errors=True))
        st = os.path.join(d, 's.json')
        a = wcd._state(st); b = wcd._state(st)                                   # both read before either writes
        a['launched']['k1'] = 1; wcd._save(st, a)
        b['launched']['k2'] = 2; wcd._save(st, b)
        self.assertEqual(sorted(wcd._state(st)['launched']), ['k2'])             # k1 is lost: the fault the lock is for
        # with the lock, through the real entry points, from 24 processes started together
        r, d = self.run_with(self.FAKE % (view(),))
        procs = []
        for i in range(24):
            args = ['--launched' if i % 3 == 0 else ('--launched-today' if i % 3 == 1 else '--record'), str(16000 + i), ('%02d' % i) * 20]
            if args[0] == '--record':
                args = [args[1], args[2], '--record']
            procs.append(subprocess.Popen([sys.executable, '-B', SCRIPT, *args], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=self.env))
        errs = [p.communicate()[1] for p in procs]
        self.assertEqual([e for e in errs if e], [])
        s = json.load(open(self.env['WHOLECRATE_STATE']))
        self.assertEqual((len(s['launched']), len(s['today'])), (8, 8))
        lines = [json.loads(l) for l in open(os.path.join(d, 'rec.jsonl'))]      # every line whole, none lost
        self.assertEqual(sorted(l.get('event') or 'answer' for l in lines), ['answer'] * 8 + ['launched'] * 8 + ['launched-today'] * 8)

    # ---- the signer's per-round ready list (the XO's GO, 7 Dec): unlisted = no call; listed = ONE question; stale = a failed look
    COUNTING = "import os\ndef whole_crate_view(p, h):\n    open(os.environ['WCD_COUNT'], 'a').write('x')\n    return %r\n"

    def with_list(self, signer_view, ready, t_off=0, early=None, raw=None, judged=None):
        r, d = self.run_with(self.COUNTING % (signer_view,))                     # sets the files up (direct mode, not counted below)
        self.env['WCD_COUNT'] = os.path.join(d, 'count'); open(self.env['WCD_COUNT'], 'w').close()
        self.env['WHOLECRATE_READY'] = os.path.join(d, 'ready.json')
        if raw is not None:
            open(self.env['WHOLECRATE_READY'], 'w').write(raw)
        elif ready is not None:
            live = __import__('hashlib').sha256(open(self.env['WHOLECRATE_SIGNER'], 'rb').read()).hexdigest()[:16]   # as a round of the live signer writes it
            doc = {'t': int(__import__('time').time()) + t_off, 't_collect': 1, 'signer': live, 'complete': True, 'ready': ready,
                   'judged': (list(ready) + ['15000 ' + H]) if judged is None else judged}
            if early is not None:
                doc['early'] = early
            json.dump(doc, open(self.env['WHOLECRATE_READY'], 'w'))
        return d

    def asked(self):
        return len(open(self.env['WCD_COUNT']).read())

    def test_unlisted_is_not_due_with_no_call_to_the_signer(self):
        d = self.with_list(view(), {'15999 ' + 'f' * 40: 'k'})                   # another commit is listed; ours is not
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("judged by the signer's last round (0 min ago) and not in the whole-crate class: not asked", r.stdout)
        self.assertEqual(self.asked(), 0)                                        # NOT asked, though the fake signer would have said DUE
        c = json.loads(open(os.path.join(d, 'calls.jsonl')).read().splitlines()[-1])
        self.assertEqual((c['a'], c['asked']), ('NOT-DUE', False))

    def test_listed_gets_one_question_and_only_that_says_due(self):
        d = self.with_list(view(), {'15000 ' + H: 'aaaaaaaa:main:d0a22d5b'})
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.asked(), 1)
        # listed, but the fresh question says a row is still running (the list is a round old): NOT due
        d = self.with_list(view(running=['a.log']), {'15000 ' + H: 'aaaaaaaa:main:d0a22d5b'})
        r = self.again('15000', H, '--record')
        self.assertEqual((r.returncode, self.asked()), (1, 1))
        self.assertIn('still running', r.stdout)
        # listed, and the question fails: a failed look, never DUE on the list alone
        d = self.with_list(view(looked=False), {'15000 ' + H: 'aaaaaaaa:main:d0a22d5b'})
        r = self.again('15000', H, '--record')
        self.assertEqual((r.returncode, self.asked()), (2, 1))
        self.assertIn('NO-LOOK key=aaaaaaaa:main:d0a22d5b', r.stdout)            # the list's key is kept: the record knows the base
        l = json.loads(open(os.path.join(d, 'rec.jsonl')).read().splitlines()[-1])
        self.assertEqual((l['due'], l['key'], l['fail_n']), (None, 'aaaaaaaa:main:d0a22d5b', 1))

    def test_a_listed_commit_whose_row_is_launched_is_not_asked_again(self):
        d = self.with_list(view(), {'15000 ' + H: 'aaaaaaaa:main:d0a22d5b'})
        self.assertEqual(self.again('15000', H, '--record').returncode, 0)
        self.again('--launched', '15000', H)
        r = self.again('15000', H, '--record'); r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 1)
        self.assertIn('already launched for this key', r.stdout)
        self.assertEqual(self.asked(), 1)                                        # only the confirming question; none while the row runs
        doc = json.load(open(self.env['WHOLECRATE_READY'])); doc['ready']['15000 ' + H] = 'aaaaaaaa:integration:9999ffff'
        json.dump(doc, open(self.env['WHOLECRATE_READY'], 'w'))                  # the base is retargeted: the list carries the new key
        open(self.env['WHOLECRATE_SIGNER'], 'w').write(self.COUNTING % (view(key='aaaaaaaa:integration:9999ffff'),))
        r = self.again('15000', H, '--record')
        self.assertEqual((r.returncode, self.asked()), (0, 2))                   # asked once more, due again

    def test_a_missing_stale_torn_or_misshapen_list_is_a_failed_look_with_no_call(self):
        for name, kw in (('missing', dict(ready=None)), ('61 minutes old', dict(ready={'15000 ' + H: 'k'}, t_off=-3660)),
                         ('torn', dict(ready=None, raw='{"round": 226, "t": 17')), ('a list, not a table', dict(ready=None, raw='[1, 2]')),
                         ('no time', dict(ready=None, raw='{"judged": [], "ready": {}}')), ('time is true', dict(ready=None, raw='{"judged": [], "t": true, "ready": {}}')),
                         ('ready is a list', dict(ready=None, raw='{"judged": [], "t": 1, "ready": []}')),
                         ('no judged list', dict(ready=None, raw='{"t": %d, "ready": {}}' % __import__('time').time())),
                         ('dated in the future', dict(ready={'15000 ' + H: 'k'}, t_off=600)),
                         ('an empty key', dict(ready={'15000 ' + H: ''}))):
            with self.subTest(name=name):
                d = self.with_list(view(), **kw)
                r = self.again('15000', H, '--record')
                self.assertEqual((r.returncode, self.asked()), (2, 0), (name, r.stdout))
                self.assertIn('NO-LOOK', r.stdout)
        d = self.with_list(view(), {'15000 ' + H: 'aaaaaaaa:main:d0a22d5b'}, t_off=-3500)     # 58 minutes old: still good (rounds are up to 46 min apart)
        self.assertEqual(self.again('15000', H, '--record').returncode, 0)

    def test_a_commit_the_round_did_not_judge_is_asked_directly_never_not_due_on_the_list_alone(self):
        # a commit pushed since the round read the logs, or one a timed-out round never reached (lane 9, 7 Dec)
        d = self.with_list(view(), {}, judged=['15999 ' + 'f' * 40])
        r = self.again('15000', H, '--record')
        self.assertEqual((r.returncode, self.asked()), (0, 1), r.stdout)         # asked, and DUE on the fresh answer
        d = self.with_list(view(running=['a.log']), {}, judged=[])
        r = self.again('15000', H, '--record')
        self.assertEqual((r.returncode, self.asked()), (1, 1))
        self.assertIn('still running', r.stdout)

    def test_a_list_written_by_another_signer_after_the_live_one_was_installed_is_a_failed_look(self):
        # 7 Dec 23:55Z: a staged signer's fixture wrote its list to the live path. Such a file must never be read as a round.
        import hashlib, time as _t
        d = self.with_list(view(), {'15000 ' + H: 'aaaaaaaa:main:d0a22d5b'})
        sp = self.env['WHOLECRATE_SIGNER']
        live = hashlib.sha256(open(sp, 'rb').read()).hexdigest()
        def put(signer, t_off=0):
            json.dump({'t': int(_t.time()) + t_off, 'signer': signer, 'complete': True, 'judged': ['15000 ' + H],
                       'ready': {'15000 ' + H: 'aaaaaaaa:main:d0a22d5b'}}, open(self.env['WHOLECRATE_READY'], 'w'))
        # "installed" is when the file was put in place (its inode change time), not its modification time: a touch back
        # to an old modification time changes nothing, the file was still put there a moment ago
        put('311ab4a69084faf2', t_off=5)                                         # another signer writes the list after the install
        os.utime(sp, (_t.time() - 3600, _t.time() - 3600))
        r = self.again('15000', H, '--record')
        self.assertEqual((r.returncode, self.asked()), (2, 0), r.stdout)
        self.assertIn('written by another signer (311ab4a69084faf2)', r.stdout)
        put(live[:16])                                                           # the live signer's own list: good
        self.assertEqual(self.again('15000', H, '--record').returncode, 0)
        put('311ab4a69084faf2', t_off=-900)                                      # the PREVIOUS signer's last round, before the swap: still good
        self.assertEqual(self.again('15000', H, '--record').returncode, 0)
        # the observer's case: the new signer was prepared an hour ago and RENAMED into place now; the previous signer's
        # list, written between those two times, must stay good until the next round rewrites it
        staged = sp + '.staged'
        open(staged, 'w').write(open(sp).read() + '# the next version\n')
        os.utime(staged, (_t.time() - 3600, _t.time() - 3600))                   # prepared an hour ago
        put(live[:16], t_off=-600)                                               # the previous (until now live) signer's round, 10 minutes ago
        os.rename(staged, sp)                                                    # the swap: by rename, the old modification time is kept
        self.assertLess(os.path.getmtime(sp), _t.time() - 3000)
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 0, r.stdout)                              # good: written before the swap
        put(live[:16], t_off=5)                                                  # but the OLD signer writing again after the swap is refused
        r = self.again('15000', H, '--record')
        self.assertEqual(r.returncode, 2, r.stdout)
        put('')                                                                  # no signer named: nothing to compare, accepted
        self.assertEqual(self.again('15000', H, '--record').returncode, 0)

    def test_the_early_answer_comes_from_the_lists_early_table_when_it_has_one(self):
        d = self.with_list(view(), {}, early={'15000 ' + H: 'aaaaaaaa:main:d0a22d5b'})
        self.again('15000', H, '--record')
        l = json.loads(open(os.path.join(d, 'rec.jsonl')).read().splitlines()[-1])
        self.assertEqual((l['due'], l['early']), (False, True))
        d = self.with_list(view(), {}, early={})
        self.again('15000', H, '--record')
        self.assertEqual(json.loads(open(os.path.join(d, 'rec.jsonl')).read().splitlines()[-1])['early'], False)
        d = self.with_list(view(), {})                                           # no early table in the file: unknown, not "no"
        self.again('15000', H, '--record')
        self.assertIsNone(json.loads(open(os.path.join(d, 'rec.jsonl')).read().splitlines()[-1])['early'])

    def test_the_signers_note_that_helper_results_were_reused_is_carried_and_changes_no_answer(self):
        note = 'reused from the round (same head, base tip unchanged): precheck-doclinks.sh, union-status.sh'
        r, d = self.run_with(self.FAKE % (view(why=['A: something', note]),), '--record')
        self.assertEqual(r.returncode, 0, r.stdout)                              # still DUE
        self.assertIn('DUE key=', r.stdout)
        self.assertIn('; ' + note, r.stdout)
        self.assertNotIn('A: something', r.stdout)                               # only the reuse note is carried, not the view's other lines
        self.assertIn(note, json.loads(open(os.path.join(d, 'rec.jsonl')).read().splitlines()[-1])['why'])
        r, d = self.run_with(self.FAKE % (view(running=['a.log'], why=[note]),))
        self.assertEqual(r.returncode, 1)                                        # still NOT-DUE, with both reasons
        self.assertIn('still running: a.log; ' + note, r.stdout)
        r, d = self.run_with(self.FAKE % (view(why=['no note here']),))
        self.assertEqual(r.stdout.strip().split(' why=')[1], 'the signer would sign this head but for the whole-crate run of sample_project-api')
        r, d = self.run_with(self.FAKE % (view(looked=False, why=['could not look: a writer was needed: x', note]),))
        self.assertEqual(r.returncode, 2)                                        # a failed look stays a failed look
        self.assertIn('could not look: a writer was needed', r.stdout)

    def test_a_launch_report_says_whether_the_commit_was_asked_about_first(self):
        # answered from the list with no call (no key on file), then launched by today's logic: asked first, NOT a hand row
        d = self.with_list(view(), {'15999 ' + 'f' * 40: 'k'})
        self.assertEqual(self.again('15000', H, '--record').returncode, 1)
        self.again('--launched-today', '15000', H)
        self.again('--launched-today', '15001', 'c' * 40)                        # a commit never asked about (the placer under record)
        ev = [json.loads(l) for l in open(os.path.join(d, 'rec.jsonl')) if '"event"' in l]
        self.assertEqual([(e['pr'], e['asked_before'], e['hand']) for e in ev], [('15000', True, False), ('15001', False, True)])

    def test_usage(self):
        r = subprocess.run([sys.executable, '-B', SCRIPT, '15000', 'abc'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        r = subprocess.run([sys.executable, '-B', SCRIPT, '15000', H, '--recrod'], capture_output=True, text=True)   # an unknown flag is refused, never a look
        self.assertEqual(r.returncode, 2)

    def test_record_one_line_per_change_of_answer(self):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__('shutil').rmtree(d, ignore_errors=True))
        rec, st = os.path.join(d, 'r.jsonl'), os.path.join(d, 's.json')
        v = view(running=['a.log'])
        self.assertTrue(wcd.record('1', H, v, False, True, 'w', now=100, path=rec, state=st))
        self.assertFalse(wcd.record('1', H, v, False, True, 'w', now=160, path=rec, state=st))        # same answer: no line
        self.assertTrue(wcd.record('1', H, view(), True, True, 'w', now=220, path=rec, state=st))       # became due
        self.assertFalse(wcd.record('1', H, view(), True, True, 'w', now=280, path=rec, state=st))
        v2 = view(key='aaaaaaaa:integration:9999ffff')                                                  # base retargeted: a new key
        self.assertTrue(wcd.record('1', H, v2, True, True, 'w', now=340, path=rec, state=st))
        self.assertFalse(wcd.record('1', H, v2, True, True, 'w', now=400, path=rec, state=st))          # and only once
        lines = [json.loads(l) for l in open(rec)]
        self.assertEqual([(l['t'], l['due'], l['early']) for l in lines], [(100, False, True), (220, True, True), (340, True, True)])
        self.assertEqual(len({l['key'] for l in lines}), 2)
        v3 = view(needs_whole_crate=[], oneoff_whole_crate=['xo-go 3 Dec'], **{'class': 'x', 'why': ['y']})
        self.assertEqual(wcd.judge(v3)[:2], (False, False))                                             # unknown keys are not judged
        self.assertTrue(wcd.record('2', H, v3, False, False, 'w', now=500, path=rec, state=st))
        self.assertEqual(json.loads(open(rec).read().splitlines()[-1])['oneoff'], 1)                   # and the one-off count is recorded

    def test_record_flag_writes_and_plain_run_does_not(self):
        r, d = self.run_with(self.FAKE % (view(),))
        self.assertFalse(os.path.exists(os.path.join(d, 'rec.jsonl')))
        r, d = self.run_with(self.FAKE % (view(),), '--record')
        self.assertEqual(len(open(os.path.join(d, 'rec.jsonl')).read().splitlines()), 1)


if __name__ == '__main__':
    unittest.main()
