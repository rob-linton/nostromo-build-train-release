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


class EndToEnd(unittest.TestCase):
    def run_with(self, signer_text, *extra):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__('shutil').rmtree(d, ignore_errors=True))
        sp = os.path.join(d, 'autosign-fake.py')
        if signer_text is not None:
            open(sp, 'w').write(signer_text)
        env = dict(os.environ, WHOLECRATE_SIGNER=sp, WHOLECRATE_RECORD=os.path.join(d, 'rec.jsonl'), WHOLECRATE_STATE=os.path.join(d, 'st.json'))
        r = subprocess.run([sys.executable, '-B', SCRIPT, '15000', H, *extra], capture_output=True, text=True, env=env)
        return r, d

    FAKE = "def whole_crate_view(p, h):\n    return %r\n"

    def test_exit_codes(self):
        r, _ = self.run_with(self.FAKE % (view(),))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('due=yes early=yes', r.stdout)
        r, _ = self.run_with(self.FAKE % (view(running=['a.log']),))
        self.assertEqual(r.returncode, 1)
        self.assertIn('due=no early=yes', r.stdout)

    def test_could_not_look_is_exit_2_in_every_form(self):
        for text in (None, 'this is not python (', 'x = 1\n', "def whole_crate_view(p, h):\n    raise RuntimeError('gh down')\n",
                     "def whole_crate_view(p, h):\n    return None\n", self.FAKE % (view(looked=False),),
                     "import sys\ndef whole_crate_view(p, h):\n    sys.exit(0)\n"):
            with self.subTest(text=(text or 'no file')[:40]):
                r, _ = self.run_with(text)
                self.assertEqual(r.returncode, 2, (text, r.stdout, r.stderr))
                self.assertNotIn('due=yes', r.stdout)

    def test_usage(self):
        r = subprocess.run([sys.executable, '-B', SCRIPT, '15000', 'abc'], capture_output=True, text=True)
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
