#!/usr/bin/env python3
"""xo_model_guard.py against a pretend XO. Nothing here reaches a real pane, broker or session."""
import importlib.util
import time
import pathlib
import unittest

spec = importlib.util.spec_from_file_location('g', pathlib.Path(__file__).resolve().parent.parent / 'bin/xo_model_guard.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
RULE = '─' * 60
DROP = {'type': 'system', 'subtype': 'model_refusal_fallback', 'uuid': 'u1', 'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime(1e6 - 30)), 'originalModel': 'claude-opus-5-6',
        'fallbackModel': 'claude-opus-4-8', 'apiRefusalCategory': 'cyber'}


class Fake:
    def __init__(self, **k):
        self.model, self.status, self.sid, self.line, self.t, self.sent, self.pages = 'Opus 4.8', 'idle', 'old-session', '', 1e6, [], []
        self.default, self.user, self.drop, self.clear_works, self.model_works, self.esc_works, self.panes = 'claude-opus-5-6', False, [DROP], True, True, True, 1
        self.__dict__.update(k)

    def controllers(self):
        return [{'pane_id': 'P', 'model': self.model, 'user_active': self.user, 'console_active': False, 'paused': False}] * self.panes

    def session(self, pid):
        return {'sessionId': self.sid, 'status': self.status, 'cwd': '/x'}

    def default_model(self):
        return self.default

    def drops(self, s):
        return self.drop if s['sessionId'] == 'old-session' else []

    def screen(self, pid):
        return f'words\n{RULE}\n❯ {self.line}\n{RULE}\n  status line'

    def text(self, pid, text):
        self.sent.append(text)
        self.line = text

    def key(self, pid, key):
        self.sent.append(key)
        if key == 'esc':
            self.status = 'idle' if self.esc_works else self.status
            return
        text, self.line = self.line, ''
        if text == '/clear' and self.clear_works:
            self.sid = 'new-session'
        elif text.startswith('/model ') and self.model_works:
            self.model = 'Opus 5.6'
        elif text.startswith('[xo-model-guard]'):
            self.status = 'busy'

    def page(self, text):
        self.pages.append(text)
        return 'sent'

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


def go(w, state=None, dry=False):
    log = []
    state = {} if state is None else state
    return g.Guard(w, state, log.append).run(dry=dry), log, state


class T(unittest.TestCase):
    def test_a_drop_is_cleared_put_back_and_restarted_in_that_order(self):
        w = Fake()
        r, log, st = go(w)
        self.assertEqual(r, 'restarted')
        self.assertEqual(w.sent, ['/clear', 'enter', '/model claude-opus-5-6', 'enter', g.RESTART.format(model='claude-opus-5-6'), 'enter'])
        self.assertIn('RESTARTED', log[-1])
        self.assertNotIn('{', w.sent[4])
        self.assertIn('/model claude-opus-5-6,', w.sent[4])   # the lanes too, by the full name
        self.assertEqual(len(w.pages), 1)
        self.assertIn('Nothing for you to do', w.pages[0])
        self.assertEqual(st['handled'], ['u1'])

    def test_nothing_is_sent_without_a_drop_or_when_it_is_undone_or_chosen_by_hand(self):
        for w in (Fake(drop=[]), Fake(model='Opus 5.6'), Fake(model='Fable 5.2'), Fake(model='Opus 5.6', default=''), Fake(panes=2), Fake(panes=0), Fake(model=None)):
            self.assertNotEqual(go(w)[0], 'restarted')
            self.assertEqual(w.sent, [])

    def test_an_old_drop_that_was_undone_does_not_fire_when_that_model_is_chosen_by_hand(self):
        w = Fake(model='Opus 5.6')
        _, _, st = go(w)
        w.t += 7200
        go(w, st)
        w.model = 'Opus 4.8'
        go(w, st)
        self.assertEqual(w.sent, [])
        w = Fake(t=1e6 + 7200)   # first pass ever, a drop of two hours ago
        go(w)
        self.assertEqual(w.sent, [])

    def test_a_dry_run_sends_and_logs_nothing(self):
        w = Fake()
        r, log, st = go(w, dry=True)
        self.assertIn('would clear', r)
        self.assertEqual((w.sent, log), ([], []))

    def test_it_waits_for_the_person_and_for_text_on_the_line(self):
        for w in (Fake(user=True), Fake(line='half a sentence')):
            r, _, st = go(w)
            self.assertIn('waits', r)
            self.assertEqual(w.sent, [])
            self.assertEqual(st['handled'], [])   # tried again at the next pass

    def test_a_running_turn_gets_three_minutes_then_esc(self):
        w = Fake(status='busy')
        r, _, st = go(w)
        self.assertIn('waits for the turn', r)
        self.assertEqual(w.sent, [])
        w.t += g.BUSY_SECS + 1
        self.assertEqual(go(w, st)[0], 'restarted')
        self.assertEqual(w.sent[:3], ['esc', '/clear', 'enter'])

    def test_a_turn_that_will_not_end_is_never_typed_into(self):
        w = Fake(status='busy', esc_works=False)
        st = {'seen': {'u1': w.t - 1000}}
        self.assertIn('did not end', go(w, st)[0])
        self.assertEqual(w.sent, ['esc'])

    def test_after_clear_a_failed_proof_is_paged_and_the_xo_is_still_started(self):
        w = Fake(clear_works=False)
        r, log, st = go(w)
        self.assertEqual(r, 'restarted')
        self.assertEqual(len(w.sent), 6)
        self.assertIn('NOT PROVEN: /clear showed no new session', log[-1])
        self.assertIn('Please look at it', w.pages[0])
        w.model, w.status = 'Opus 4.8', 'idle'
        go(w, st)
        self.assertEqual(len(w.sent), 6)   # that drop is not tried again

    def test_a_restart_text_that_starts_nothing_is_paged(self):
        class Dead(Fake):
            def key(self, pid, key):
                super().key(pid, key)
                self.status = 'idle'
        w = Dead()
        r, log, _ = go(w)
        self.assertEqual(r, 'stopped')
        self.assertIn('/nostromo-standup', w.pages[0])

    def test_a_person_at_the_pane_after_the_clear_only_delays_it(self):
        class Person(Fake):
            def sleep(self, s):
                super().sleep(s)
                self.user = self.sid == 'new-session' and self.t < self.until
        w = Person(until=1e6 + 60)
        self.assertEqual(go(w)[0], 'restarted')
        w = Person(until=1e9)
        self.assertEqual(go(w)[0], 'stopped')
        self.assertEqual(len(w.pages), 1)

    def test_fifteen_minutes_without_a_restart_are_said_once(self):
        w, st = Fake(user=True), {}
        for _ in range(3):
            go(w, st)
            self.assertEqual(w.pages, [])
            w.t += 299
        for _ in range(3):
            w.t += 60
            go(w, st)
        self.assertEqual(len(w.pages), 1)

    def test_a_model_that_does_not_change_is_said_and_the_xo_still_starts(self):
        w = Fake(model_works=False)
        r, log, _ = go(w)
        self.assertEqual(r, 'restarted')
        self.assertIn('does not show claude-opus-5-6', log[0])

    def test_the_brakes(self):
        for past in ([1e6 - 60], [1e6 - 80000, 1e6 - 60000, 1e6 - 40000, 1e6 - 20000]):
            w = Fake()
            st = {'restarts': list(past)}
            r, log, st = go(w, st)
            self.assertIn('BRAKE', r)
            self.assertEqual(w.sent, [])
            self.assertEqual(len(log), 1)
            self.assertEqual(go(w, st)[1], [])   # said once
            self.assertEqual(len(w.pages), 1)
        w = Fake()
        self.assertEqual(go(w, {'restarts': [1e6 - 2000]})[0], 'restarted')

    def test_the_input_line(self):
        self.assertEqual(g.input_line(Fake().screen('P')), '')
        self.assertEqual(g.input_line(Fake(line='clear').screen('P')), 'clear')
        self.assertIsNone(g.input_line('no rules here'))
        self.assertIsNone(g.input_line(f'{RULE}\n1. a question with choices\n{RULE}'))


if __name__ == '__main__':
    unittest.main()
