#!/usr/bin/env python3
"""xo_model_guard.py: one pass of the check that puts the XO back on its own model.

Why (the Captain, 26 Dec 2026, 01:02 AEDT): "I had to clear the XO it flagged a message and dropped to opus 4.8. Create a
check for this to clear the XO session and then to swap the model back to opus and restart". On 25 December the
safeguards of Opus 5.6 flagged a message at 20:41 AEDT, Claude Code moved the XO to Opus 4.8 for the rest of that
session, and the terminal app passed that model on to the lanes. It stood so for over four hours.

A DROP is all three of: the broker shows a model for the one controller pane; the XO's own session record holds a
"model_refusal_fallback" entry this check has not handled; and the pane shows the model that entry fell back to. A model
somebody chose by hand is never touched: the entry must be newer than the last pass that saw the pane on another model.

What it then does, one step at a time, each with its proof:
  1. waits for the XO's turn to end; after BUSY_SECS it presses Esc, which ends the turn (its files stay as they are)
  2. sends /clear; proof: the session register (~/.claude/sessions/<pid>.json) shows a new session id (measured 26 Dec 2026 on a
     throwaway session: after about 1 s; its CronCreate loop went on firing, and it kept the model it was on, so step 3 is needed)
  3. sends /model <the model it had>; proof: the pane shows that model
  4. sends the restart text: rebuild from the files on disk, then start only the loops that are missing
It writes nothing while the Captain types in that pane (user_active) or while text stands on its input line.

After /clear there is no way back, so a proof that fails from there on is logged and paged and the next step still goes out (the
observer's review, 26 Dec 2026): a blank XO that nobody starts is the worst state. That drop is not tried again.

The Captain is told on the -ask channel (the observer repo's bin/nostromo-guard-page.py): RESTARTED, STOPPED, BRAKE, and a drop not
restarted after 15 minutes. Brakes: at least COOLDOWN between two restarts, at most DAY_MAX in 24 hours. Off:
~/train-v3/XO-MODEL-GUARD-OFF. Not seen: a drop to a model that somebody also saved as the default for new sessions reads "ok".

USAGE  xo_model_guard.py            one pass (xo-model-guard.timer, every minute)
       xo_model_guard.py --dry-run  reads only, prints what it would do, sends and writes nothing
FILES  ~/train-v3/xo-model-guard.log, ~/train-v3/xo-model-guard-state.json    Test: train/tests/test_xo_model_guard.py
"""
import calendar
import fcntl
import glob
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

HOME = os.path.expanduser('~')
BUSY_SECS, COOLDOWN, DAY_MAX = 180, 1800, 4
RESTART = (
    "[xo-model-guard] The safeguards flagged a message in your last session and Claude Code moved you to another model. By the Captain's "
    "order of 26 December this check cleared that session and put your model back. You are NOSTROMO, the XO of this repo, and you have "
    "lost all memory of the conversation; the files on disk are your only source. Before any action: (1) read CLAUDE.md and load the "
    "skills it names, starting with pane-ops; (2) read ORCHESTRATOR_STATUS.md and the current parts of MASTER_PLAN.md; (3) read the "
    "newest files under reports/orchestrator/ (orchestrator-*.jsonl, tick-prelude/, next-job-held.txt); (4) look at every lane through "
    "the broker (list_panes, get_pane_status); (5) bring ORCHESTRATOR_STATUS.md up to date, then run CronList and start only the loops "
    "that are missing (/nostromo-standup starts all three; never two /tick loops). Tell the observer that you were restarted and "
    "ask what was sent to you in the last 30 minutes. (6) The terminal app passed the lower model on to the lanes: set every lane to "
    "{model} with that full name (/model {model}, never the short name), and prove it from each lane's next reply."
)


def norm(model):
    """'Opus 4.8' and 'claude-opus-4-8' are one model."""
    return re.sub(r'[^a-z0-9]+', ' ', (model or '').lower().replace('claude-', '')).strip()


def stamp(t=None):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))


def when(drop):
    try:
        return calendar.timegm(time.strptime((drop.get('timestamp') or '')[:19], '%Y-%m-%dT%H:%M:%S'))
    except ValueError:
        return 0


class World:
    """Everything outside: the broker, the session register and the clock. The test puts its own in its place."""

    def __init__(self):
        self.url = (os.environ.get('OBSERVER_TERM_BROKER_URL') or 'http://127.0.0.1:8910').rstrip('/')
        self.token = os.path.join(os.environ.get('OBSERVER_TERM_DIR') or HOME + '/.observer-term', 'token')

    def call(self, path, body=None):
        with open(self.token, encoding='utf-8') as fh:   # the token goes into a header here: never on a command line, never printed
            head = {'Authorization': 'Bearer ' + fh.read().strip(), 'Content-Type': 'application/json'}
        req = urllib.request.Request(self.url + path, data=None if body is None else json.dumps(body).encode(), headers=head)
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=15) as r:
            raw = r.read()
        return json.loads(raw) if raw.strip() else {}

    def controllers(self):
        d = self.call('/panes')
        return [p for p in (d if isinstance(d, list) else d['panes']) if p.get('role') == 'controller' and p.get('connected')]

    def screen(self, pid):
        return self.call(f'/panes/{pid}/screen').get('text') or ''

    def text(self, pid, text):
        self.call(f'/panes/{pid}/input', {'text': text, 'allow_controller': True, 'press_enter': False})

    def key(self, pid, key):
        self.call(f'/panes/{pid}/control', {'key': key, 'allow_controller': True})

    def session(self, pane_id):
        """The register's entry of the process that runs in this pane, found by the pane id in its environment."""
        for f in glob.glob(HOME + '/.claude/sessions/*.json'):
            try:
                d = json.load(open(f, encoding='utf-8'))
                env = open(f"/proc/{int(d['pid'])}/environ", 'rb').read()
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if d.get('kind') == 'interactive' and pane_id.encode() in env:   # not an agent the XO started: it inherits the pane id
                return d
        return None

    def drops(self, session):
        """The model_refusal_fallback entries of this session's own record, oldest first."""
        name = re.sub(r'[^A-Za-z0-9]', '-', session['cwd'])
        out = []
        try:
            with open(f"{HOME}/.claude/projects/{name}/{session['sessionId']}.jsonl", encoding='utf-8', errors='replace') as fh:
                for line in fh:
                    if '"model_refusal_fallback"' not in line:
                        continue
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if d.get('type') == 'system' and d.get('subtype') == 'model_refusal_fallback':   # not a line that only quotes one
                        out.append(d)
        except OSError:
            return []
        return out

    def default_model(self):
        """The model new sessions start on. While the pane shows it there is no drop, and the record (500 MB) is not read."""
        try:
            return json.load(open(HOME + '/.claude/settings.json', encoding='utf-8')).get('model') or ''
        except (OSError, ValueError):
            return ''

    def page(self, text):
        """One line to the Captain's -ask channel. The helper reads the token itself and prints why it could not send."""
        try:
            r = subprocess.run([sys.executable, HOME + '/src/example-observer/bin/nostromo-guard-page.py', text],
                               capture_output=True, text=True, timeout=60)
            return (r.stdout or r.stderr).strip()[:120]
        except (OSError, subprocess.SubprocessError) as exc:
            return f'page failed: {type(exc).__name__}'

    now = staticmethod(time.time)
    sleep = staticmethod(time.sleep)


def input_line(screen):
    """The text on the input line (between the last two rules), or None when there is no input line on the screen."""
    rows = [r.strip() for r in screen.split('\n')]
    rules = [i for i, r in enumerate(rows) if len(r) > 20 and set(r) <= set('─━')]
    if len(rules) < 2:
        return None
    body = ' '.join(rows[rules[-2] + 1:rules[-1]]).strip()
    return body.lstrip('❯>').strip() if body[:1] in ('❯', '>') else None


class Guard:
    def __init__(self, world, state, log, save=lambda: None):
        self.w, self.state, self.log, self.save = world, state, log, save

    def find(self):
        """(pane, session, drop) or a sentence that says why there is nothing to do."""
        panes = self.w.controllers()
        if len(panes) != 1:
            return f'{len(panes)} connected controller panes'
        p = panes[0]
        if not norm(p.get('model')):
            return 'the pane shows no model'
        if norm(p['model']) == norm(self.w.default_model()):
            self.state['ok_at'] = self.w.now()
            return f"ok, {p['model']}"
        s = self.w.session(p['pane_id'])
        if not s:
            return 'no session of this pane in the register'
        since = self.state.get('ok_at', self.w.now() - 3600) - 120   # an older drop was undone; a hand-picked model is not one
        drops = [d for d in self.w.drops(s) if d.get('uuid') not in self.state.setdefault('handled', []) and when(d) >= since]
        if not drops:
            self.state['ok_at'] = self.w.now()
            return f"ok, {p['model']}"
        d = drops[-1]
        if norm(p['model']) != norm(d.get('fallbackModel')):
            self.state['ok_at'] = self.w.now()
            return f"ok, {p['model']}: a drop of {d.get('timestamp')} is already undone"
        if not re.fullmatch(r'claude-[a-z0-9-]+', d.get('originalModel') or ''):
            return 'a drop without a readable first model'
        return p, s, d

    def wait(self, what, seconds):
        end = self.w.now() + seconds
        while True:
            if what():
                return True
            if self.w.now() >= end:
                return False
            self.w.sleep(2)

    def idle(self, pane_id):
        s = self.w.session(pane_id)
        return bool(s) and s.get('status') == 'idle'

    def send(self, pane_id, text):
        """Type and press Enter, only on an empty input line with nobody at the keyboard."""
        p = next((x for x in self.w.controllers() if x['pane_id'] == pane_id), None)
        if not p or p.get('user_active') or p.get('console_active') or p.get('paused'):
            return 'somebody is at the pane'
        if input_line(self.w.screen(pane_id)) != '':
            return 'the input line is not empty'
        self.w.text(pane_id, text)
        self.w.sleep(1)
        self.w.key(pane_id, 'enter')
        return None

    def run(self, dry=False):
        found = self.find()
        if isinstance(found, str):
            return found
        p, s, d = found
        pid, want = p['pane_id'], d['originalModel']
        what = f"DROP {d.get('timestamp')} {want} -> {d.get('fallbackModel')} ({d.get('apiRefusalCategory')}), session {s['sessionId'][:8]}"
        now = self.w.now()
        done = [t for t in self.state.get('restarts', []) if now - t < 86400]
        if done and now - done[-1] < COOLDOWN or len(done) >= DAY_MAX:
            why = f'{len(done)} restarts in 24 h' if len(done) >= DAY_MAX else f'the last restart was {int((now - done[-1]) / 60)} min ago'
            return self.once(d, f'{what}: BRAKE, {why}; it needs a person', dry)
        if dry:
            return f'{what}: would clear, set {want} and restart'
        seen = self.state.setdefault('seen', {}).setdefault(d['uuid'], now)
        self.save()
        if now - seen > 900:
            self.once(d, f'{what}: not restarted after {int((now - seen) / 60)} min (somebody at the pane, text on the input line, or a turn that will not end)', dry)
        if p.get('user_active') or p.get('console_active') or p.get('paused'):
            return f'{what}: waits, somebody is at the pane'
        if s.get('status') != 'idle':
            if now - seen < BUSY_SECS:
                return f'{what}: waits for the turn to end'
            self.w.key(pid, 'esc')
            if not self.wait(lambda: self.idle(pid), 20):
                return f'{what}: waits, the turn did not end on Esc'
            self.log(f'{what}: ended the running turn after {int(now - seen)} s')
        why = self.send(pid, '/clear')
        if why:
            return f'{what}: waits, {why}'
        # From here on the drop counts as handled: a pass that dies does not clear a second time.
        self.state['handled'] = (self.state['handled'] + [d['uuid']])[-50:]
        self.state['restarts'] = done + [now]
        self.save()
        faults = []
        if not self.wait(lambda: (self.w.session(pid) or s)['sessionId'] != s['sessionId'], 30):
            faults.append('/clear showed no new session in 30 s')
        self.wait(lambda: self.idle(pid) and input_line(self.w.screen(pid)) == '', 30)
        why = self.send_soon(pid, f'/model {want}')
        if why or not self.wait(lambda: norm((self.w.controllers() or [{}])[0].get('model')) == norm(want), 40):
            faults.append(f'the pane does not show {want} ({why or "no change in 40 s"})')
        self.wait(lambda: self.idle(pid) and input_line(self.w.screen(pid)) == '', 30)
        why = self.send_soon(pid, RESTART.format(model=want))
        if why:
            return self.stop(what, '; '.join(faults + [f'cleared, but the restart text was not sent: {why}']))
        if not self.wait(lambda: not self.idle(pid), 30):
            return self.stop(what, '; '.join(faults + ['the restart text started no turn']))
        shown = (self.w.controllers() or [{}])[0].get('model')
        self.tell(f"{what}: RESTARTED, session {(self.w.session(pid) or s)['sessionId'][:8]}, model {shown}" + (f"; NOT PROVEN: {'; '.join(faults)}" if faults else ''),
                  f'The safeguards flagged a message and moved the XO to {norm(d.get("fallbackModel")).title()}. Its session was cleared and restarted; it now shows '
                  f'{shown}.' + (f" Please look at it: {'; '.join(faults)}." if faults else ' Nothing for you to do.'))
        return 'restarted'

    def send_soon(self, pane_id, text):
        """send(), tried again for two minutes: the session is blank by now and must not stay so."""
        last = []

        def once():
            last[:] = [self.send(pane_id, text)]
            return last[0] is None
        self.wait(once, 120)
        return last[0]

    def tell(self, text, page):
        self.log(f'{text} [{self.w.page(page)}]')

    def stop(self, what, why):
        self.tell(f'{what}: STOPPED, {why}; it needs a person',
                  f'The XO needs you: its session was cleared after a safeguard drop, but the restart is not proven ({why}). Type /nostromo-standup in it.')
        return 'stopped'

    def once(self, d, text, dry):
        if not dry and self.state.get('said') != d['uuid']:
            self.state['said'] = d['uuid']
            self.tell(text, 'The XO needs you: the safeguards moved it to a lower model and the check has not restarted it. ' + text.split(': ', 1)[-1])
        return text


def main():
    if sys.argv[1:] not in ([], ['--dry-run']):
        print(__doc__.split('USAGE')[1], file=sys.stderr)
        return 2
    dry, base = bool(sys.argv[1:]), HOME + '/train-v3/'
    if os.path.exists(base + 'XO-MODEL-GUARD-OFF'):
        print('off: XO-MODEL-GUARD-OFF')
        return 0
    try:
        state = json.load(open(base + 'xo-model-guard-state.json', encoding='utf-8'))
    except (OSError, ValueError):
        state = {}

    def log(text):
        print(text)
        if not dry:
            with open(base + 'xo-model-guard.log', 'a', encoding='utf-8') as fh:
                fh.write(f'{stamp()} {text}\n')

    def save():
        if dry:
            return
        tmp = base + 'xo-model-guard-state.json.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(state, fh)
        os.replace(tmp, base + 'xo-model-guard-state.json')

    if dry:
        print(Guard(World(), state, log).run(dry=True))
        return 0
    with open(base + 'xo-model-guard.lock', 'w', encoding='utf-8') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0
        g = Guard(World(), state, log, save)
        try:
            print(g.run())
        except Exception as exc:  # noqa: BLE001: a broker that is away is no reason to fail the unit each minute
            log(f'ERROR {type(exc).__name__}: {str(exc)[:200]}')
        finally:
            save()
    return 0


if __name__ == '__main__':
    sys.exit(main())
