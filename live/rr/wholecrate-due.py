#!/usr/bin/env python3
"""wholecrate-due.py <PR> <head40> [--record]: is this commit due its ONE whole-crate test run (docs/TEST-SCOPE-B.md, phase 1)?
   wholecrate-due.py --launched <PR> <head40>         a whole-crate row was launched for this commit after a DUE answer, or
                                                       as a fallback or hand row once `on`: no second row for this key
   wholecrate-due.py --launched-today <PR> <head40>   under `record`: today's logic launched the row early (before the commit
                                                       was ready). Recorded; later answers are NOT changed by it
   wholecrate-due.py --void <PR> <head40>             the launched row ended with no green (voided, stopped, host lost): the
                                                       launch mark is cleared ONCE, so the commit is due again exactly once

Read-only on the train (it writes only its own record files under ~/train-v3). It holds no rule of its own about what
"ready" means: it loads the signer as a module (sys.argv = ['x'], as the signer's dry tools do) and asks lane 9's
function `whole_crate_view(pr, head40)`. The contract agreed with lanes 9 and 6 on 7 Dec:

  exit 0  DUE      looked and head_is_current and class == 'W: waiting only for the whole-crate run' (lane 9's stable
                   class, never reworded), AND this script's own reading of the view's fields agrees, AND no whole-crate
                   row has been launched for this key yet
  exit 1  NOT-DUE  with the reasons
  exit 2  NO-LOOK  the signer could not be loaded, has no such function, raised, said it could not look, returned a view
                   this script cannot read, or names a different class constant. Never DUE on a failed look. Lane 6 treats
                   any other exit code (a timeout's 124 included) as a failed look too.

One line on stdout:  <PR> <head40> DUE|NOT-DUE|NO-LOOK key=<key or -> class=<class or -> why=<text>

Where the answer comes from (the XO's GO of 7 Dec, after the direct question was measured at 3 to 5 GitHub GraphQL points
and 6 to 10 s each, against about 168 ready changes and a shared limit of 5,000 points an hour): the signer writes, at the
end of each of its rounds, one small file of the commits whose class is the whole-crate class in that round
(WHOLECRATE_READY, default /var/tmp/lane-nine/wholecrate-ready.json, lane 9's shape: {"t": epoch the round ended,
"t_collect": ..., "signer": ..., "complete": true|false, "judged": ["<PR> <head40>", ...], "ready": {"<PR> <head40>": key},
optionally "early": {...}}). This script then
  - answers NOT-DUE with NO call to the signer for a commit the round JUDGED and did not put on the ready list;
  - asks the signer ONE direct question to confirm a commit that is on the list: only that can answer DUE (the list is a
    superset: the round does not know a conflict or the signer's own hold; the question does);
  - asks the signer directly, with the usual reuse of a NOT-DUE answer, about a commit the round did NOT judge (a commit
    pushed since the round read the logs, or one a timed-out round never reached): never NOT-DUE on the list alone;
  - answers NO-LOOK (a failed look) when the file is missing, unreadable, misshapen, or older than WHOLECRATE_READY_MAX_S
    (3600 s: lane 9 measured the signer's normal gaps between rounds at up to 46 minutes, median 10).
A whole-crate run therefore starts up to one signer round later than it could (10 to 13 minutes on a run of about an
hour); the XO accepted that. WHOLECRATE_READY=- asks the signer directly for every commit (tests, and a hand check).

Two readings, on purpose: lane 9's class and the fields it is computed from are checked against each other here. When
they disagree the answer is NOT-DUE and the line says DISAGREE (the safe side: no launch), and the record keeps it.

One launch per key (the design's rows "One per commit" and "Base retargeted"): the key is lane 9's text that changes
when what the run would test changes (the head, and the base it would be merged into). `--launched` records key -> time;
while a key is in that record the answer is NOT-DUE ("already launched"). A retargeted base gives a new key, so the
commit is due again, once. Under `record` (nothing acts on the answer) the first DUE for a key is written as the launch
that WOULD have happened, and counted the same way, so the XO's two conditions for `on` can be read from real heads:
at most one due launch per commit, and none on a head the signer then refused for another reason.

A second answer, "early" (the arm is green and nothing at this head is red; other rows may still be running), is worked
out and recorded beside the first; nothing acts on it (the observer, 7 Dec: choose between them from the record).

Files (all under ~/train-v3; WHOLECRATE_* environment variables move them for tests):
  wholecrate-record.jsonl    one line per CHANGE of answer per (change, head, key); every failed look is a line, with
                             its count of consecutive failed looks (the XO, 7 Dec: a look that always fails must be seen)
  wholecrate-calls.jsonl     one short line per call: time, change, head8, answer, milliseconds (the load question)
  wholecrate-record.state.json   last answer and failed-look count per (change, head, key); launches per key
Every read-change-write of the state file is made under an exclusive lock on <state file>.lock (the observer and the
XO, 7 Dec: two calls at once must both land), and the record's lines are appended under the same lock.
"""
import contextlib
import fcntl
import hashlib
import importlib.util
import json
import os
import sys
import time

SIGNER = os.environ.get('WHOLECRATE_SIGNER', '/var/tmp/lane-nine/autosign-l9.py')
RECORD = os.environ.get('WHOLECRATE_RECORD', os.path.expanduser('~/train-v3/wholecrate-record.jsonl'))
STATE = os.environ.get('WHOLECRATE_STATE', os.path.expanduser('~/train-v3/wholecrate-record.state.json'))
CALLS = os.environ.get('WHOLECRATE_CALLS', os.path.expanduser('~/train-v3/wholecrate-calls.jsonl'))
# One question is a full grade by the signer (5.4 to 6.9 s and one GitHub call, measured on five real heads, 7 Dec), and
# lane 6's cover loop asks for every held commit on every pass. A NOT-DUE answer is therefore reused for a short time:
# 300 s when rows are still running, 600 s for any other reason, 900 s once the row for this key is launched (a retargeted
# base is then seen within 15 minutes). DUE and NO-LOOK are never reused. WHOLECRATE_CACHE=0 turns reuse off.
CACHE_ON = os.environ.get('WHOLECRATE_CACHE', '1') != '0'
READY = os.environ.get('WHOLECRATE_READY', '/var/tmp/lane-nine/wholecrate-ready.json')
try:
    READY_MAX_S = int(os.environ.get('WHOLECRATE_READY_MAX_S', '3600'))
except ValueError:
    READY_MAX_S = 3600
TTL_RUNNING, TTL_OTHER, TTL_LAUNCHED = 300, 600, 900
# L6 9 Dec (observer order via XO; L9 agrees no signer change): a CLASS-1 change (release 39: its PR number is the first
# token of a line in rr/class-release.txt, the picker's own class file) is due at "early" (arm green, nothing red at this
# head, a whole-crate run missing, not held; rows may still run). Every other class stays at "ready". The early answer
# still rests on the ONE confirming whole_crate_view call (L9: the round's early list has no mergeable and no signer
# hold), never on the file alone; a DISAGREE, a failed look, held, conflicting or red stays not due.
CLASS1 = os.environ.get('WHOLECRATE_CLASS1', '/var/tmp/example-lane/rr/class-release.txt')


def class1(pr):
    """True when the change's number is the first token of a line in the class-1 file. An unreadable file is False."""
    try:
        with open(CLASS1) as fh:
            return any(ln.split()[:1] == [str(pr)] for ln in fh)
    except OSError:
        return False
WHOLECRATE_CLASS = 'W: waiting only for the whole-crate run'      # lane 9's stable class; pinned here: a signer that names another text is a failed look
KEYS = {'looked': bool, 'head_is_current': bool, 'held': bool, 'needs_whole_crate': list, 'other_refusals': list,
        'running': list, 'red': list, 'arm': str, 'key': str}


def judge(v):
    """the signer's view -> (due, early, why). due/early are True, False, or None for a failed look. Pure."""
    if not isinstance(v, dict):
        return None, None, 'the signer returned %s, not a view' % type(v).__name__
    for k, t in KEYS.items():
        if k not in v:
            return None, None, 'the view lacks %r' % k
        if not isinstance(v[k], t):
            return None, None, 'the view\'s %r is %s, not %s' % (k, type(v[k]).__name__, t.__name__)
    if v['arm'] not in ('green', 'red', 'none'):
        return None, None, 'the view\'s arm is %r' % v['arm']
    if not v['looked']:
        said = v.get('why')                         # lane 9's own wording of what it could not read, when it gives one
        said = '; '.join(map(str, said))[:240] if isinstance(said, (list, tuple)) else (str(said)[:240] if said else '')
        return None, None, 'the signer could not look' + (': ' + said if said else '')
    if not v['key']:
        return None, None, 'the view has an empty key'
    why = []
    if not v['head_is_current']: why.append('not the change\'s head now')
    if v['held']: why.append('held (draft, hold label or conflict)')
    if not v['needs_whole_crate']: why.append('no whole-crate run is missing at this head')
    if v['red']: why.append('red: ' + ' '.join(map(str, v['red']))[:160])
    if v['arm'] != 'green': why.append('arm %s' % v['arm'])
    blocked_both = bool(why)                       # each of these stops both definitions
    if v['other_refusals']: why.append('other refusal(s): ' + '; '.join(map(str, v['other_refusals']))[:200])
    early = not blocked_both
    if v['running']: why.append('still running: ' + ' '.join(map(str, v['running']))[:160])
    fields_due = not why
    cls = v.get('class')
    if not isinstance(cls, str):
        return None, None, "the view's 'class' is missing or not text"
    class_due = v['head_is_current'] and cls == WHOLECRATE_CLASS
    if fields_due != class_due:
        # the two readings of the same view disagree: never a launch; said aloud so the record shows it
        return False, early, 'DISAGREE: the class says %s, the fields say %s (%s)' % (
            'due' if class_due else 'not due', 'due' if fields_due else 'not due', '; '.join(why) or 'every field clear')
    return fields_due, early, ('; '.join(why) or 'the signer would sign this head but for the whole-crate run of ' + ' '.join(map(str, v['needs_whole_crate'])))


def ready_list(pr, head, now=None, path=None):
    """The signer's per-round list -> (what, detail):
      ('direct', None)                 no list is configured (WHOLECRATE_READY=-): ask the signer for every commit
      ('nolook', why)                  the file is missing, unreadable, not in the agreed shape, or too old
      ('listed', (key, age_s, early))      the round put this commit in the whole-crate class
      ('unlisted', (None, age_s, early))   the round judged this commit and did not
      ('unjudged', (None, age_s, early))   the round did not judge this commit at all: ask the signer directly
    early is True/False when the file carries an "early" table, else None. Pure but for reading the file."""
    path = READY if path is None else path
    if path == '-':
        return 'direct', None
    try:
        with open(path) as fh:
            d = json.load(fh)
    except OSError as e:
        return 'nolook', "the signer's ready list could not be read (%s)" % (e.strerror or e)
    except ValueError:
        return 'nolook', "the signer's ready list is not JSON (a torn write?)"
    if not isinstance(d, dict) or isinstance(d.get('t'), bool) or not isinstance(d.get('t'), (int, float)) \
            or not isinstance(d.get('ready'), dict) or not isinstance(d.get('judged'), list):
        return 'nolook', "the signer's ready list is not in the agreed shape"
    age = (now if now is not None else time.time()) - d['t']
    if age > READY_MAX_S:
        return 'nolook', "the signer's ready list is %d min old: the signer's rounds have stopped or are slow" % (age // 60)
    if age < -120:
        return 'nolook', "the signer's ready list is dated %d s in the future" % -age
    # Written by a signer that is not the live one, AFTER the live one was put in place: a fixture or a staged copy wrote
    # to the live path (it happened on 7 Dec 23:55Z, before anything read the file). A list from the previous signer,
    # written before a swap, stays good until the next round rewrites it.
    try:
        live = hashlib.sha256(open(SIGNER, 'rb').read()).hexdigest()
        # "put in place" is the inode change time, which a rename into place and a copy both set to now; the modification
        # time is not (a file prepared earlier and renamed in keeps its old one, and so does a rollback copy made with its
        # times preserved): with it the previous signer's good list would read as written "after install" (observer, 7 Dec)
        swapped = os.stat(SIGNER).st_ctime
    except OSError:
        live, swapped = None, None
    by = d.get('signer')
    if live and isinstance(by, str) and by and not live.startswith(by) and d['t'] > swapped:
        return 'nolook', "the signer's ready list was written by another signer (%s), not the live one (%s), after the live one was installed" % (by[:16], live[:16])
    kf = '%s %s' % (pr, head)
    early = (kf in d['early']) if isinstance(d.get('early'), dict) else None
    if kf in d['ready']:
        key = d['ready'][kf]
        if not isinstance(key, str) or not key:
            return 'nolook', "the signer's ready list has no key for this commit"
        return 'listed', (key, int(age), early)
    if kf in d['judged']:
        return 'unlisted', (None, int(age), early)
    return 'unjudged', (None, int(age), early)


def ask(pr, head, signer=None):
    """-> (view or None, error text or None). Any failure is a failed look."""
    path = signer or SIGNER
    argv = sys.argv
    try:
        sys.argv = ['x']                            # as the signer's dry tools load it: its top level must not read OUR arguments
        try:
            spec = importlib.util.spec_from_file_location('autosign', path)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
        except (Exception, SystemExit) as e:        # any failure to load is a failed look; an exit inside the signer must not become this script's exit 0
            return None, 'the signer could not be loaded (%s: %s)' % (type(e).__name__, str(e)[:120])
        f = getattr(m, 'whole_crate_view', None)
        if not callable(f):
            return None, 'the signer has no whole_crate_view (lane 9\'s part has not landed)'
        named = getattr(m, 'WHOLECRATE_CLASS', WHOLECRATE_CLASS)
        if named != WHOLECRATE_CLASS:
            return None, 'the signer names its class %r, not the agreed text' % (named,)
        try:
            return f(pr, head), None
        except (Exception, SystemExit) as e:
            return None, 'whole_crate_view raised %s: %s' % (type(e).__name__, str(e)[:120])
    finally:
        sys.argv = argv


@contextlib.contextmanager
def locked(state):
    """exclusive lock for one read-change-write of the state file (and the record lines that go with it)."""
    fh = open(state + '.lock', 'a')
    try:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fh, fcntl.LOCK_UN)
        finally:
            fh.close()


KEYS_STATE = ('ans', 'fails', 'launched', 'would', 'cache', 'lastkey', 'today', 'voided', 'asked')


def _state(state):
    try:
        st = json.load(open(state))
    except (OSError, ValueError):
        st = {}
    if not isinstance(st, dict) or 'ans' not in st:          # the first version kept answers at the top level
        st = {'ans': st if isinstance(st, dict) else {}, 'fails': {}, 'launched': {}, 'would': {}}
    for k in KEYS_STATE:
        st.setdefault(k, {})
    return st


def _save(state, st):
    for k in KEYS_STATE:          # oldest first out; the record itself is the history
        if len(st.get(k, {})) > 4000:
            for old in list(st[k])[:len(st[k]) - 4000]:
                del st[k][old]
    tmp = state + '.new'
    with open(tmp, 'w') as fh:
        json.dump(st, fh)
    os.replace(tmp, state)


def launched_at(key, state=None):
    """-> the epoch a whole-crate row was launched for this key (lane 6's --launched), or None."""
    return _state(state or STATE)['launched'].get(key) if key else None


def mark_launched(pr, head, key=None, now=None, path=None, state=None, by='launcher', today=False):
    """A whole-crate row was launched for this commit. The key is the one this script last answered for (change, head);
    a launch for a commit it never answered is recorded under '<head>:?' and as a HAND row (the first real key seen later
    for that commit adopts it, so it cannot cause a second row).
    today=True (--launched-today, under `record`): today's logic launched the row early; it is recorded with its time and
    changes no later answer, so the record still shows when the commit WOULD have become due.
    -> (key, first time or None when it was already recorded)."""
    path, state = path or RECORD, state or STATE
    with locked(state):
        st = _state(state)
        kf = '%s %s' % (pr, head)
        known = st['lastkey'].get(kf)
        key = key or known or '%s:?' % head
        book = st['today'] if today else st['launched']
        if key in book:
            return key, None
        t = int(now or time.time())
        book[key] = t
        if not today:
            st['cache'].pop(kf, None)                # the next question is graded afresh (and answers "already launched")
        with open(path, 'a') as fh:
            # asked_before: this script was asked about this commit (any answer) before the launch was reported. A launch
            # with asked_before false came by a path that does not ask first (under `record` the tests-lane placer, by
            # design). 'hand' kept its first meaning until 7 Dec and was misleading: it said "no keyed answer on file",
            # which is true of every commit answered from the list with no call. It now means: never asked at all.
            asked_before = kf in st['asked']
            fh.write(json.dumps({'t': t, 'pr': str(pr), 'head': head, 'key': key, 'event': 'launched-today' if today else 'launched',
                                 'by': by, 'asked_before': asked_before, 'hand': not asked_before, 'after_due': key in st['would']}) + '\n')
        _save(state, st)
        return key, t


def void_launch(pr, head, now=None, path=None, state=None):
    """The launched whole-crate row for this commit ended with no green (voided, stopped, host lost, or a red a re-run
    clears): clear the launch mark so the commit is due again. ONCE per key: a second void of the same key is refused
    (then only a hand row the XO names can run it again). -> (key, 'cleared' | 'no launch is recorded' | 'already voided once')."""
    path, state = path or RECORD, state or STATE
    with locked(state):
        st = _state(state)
        kf = '%s %s' % (pr, head)
        key = st['lastkey'].get(kf)
        if key not in st['launched']:
            key = '%s:?' % head if '%s:?' % head in st['launched'] else key
        if not key or key not in st['launched']:
            return key, 'no launch is recorded'
        if key in st['voided']:
            return key, 'already voided once'
        t = int(now or time.time())
        st['voided'][key] = t
        was = st['launched'].pop(key)
        st['cache'].pop(kf, None)
        with open(path, 'a') as fh:
            fh.write(json.dumps({'t': t, 'pr': str(pr), 'head': head, 'key': key, 'event': 'void', 'launched_at': was}) + '\n')
        _save(state, st)
        return key, 'cleared'


def adopt_placeholder(pr, head, key, state=None):
    """A row launched for this commit before any key was known (a fallback after failed looks, a hand row) counts as the
    row for the first real key seen. -> the launch time now recorded for `key`, or None."""
    state = state or STATE
    with locked(state):
        st = _state(state)
        ph = '%s:?' % head
        if key and key not in st['launched'] and ph in st['launched'] and key not in st['voided']:
            st['launched'][key] = st['launched'].pop(ph)
            _save(state, st)
        return st['launched'].get(key) if key else None


def record(pr, head, v, due, early, why, now=None, path=None, state=None):
    """Append one line when the answer for (change, head, key) differs from the last one recorded; a failed look is
    always a line, with its count of consecutive failed looks; the first DUE for a key is marked would_launch (the launch
    that would have happened: under `record` nothing acts on it). -> True when a line was written."""
    path, state = path or RECORD, state or STATE
    with locked(state):
        return _record(pr, head, v, due, early, why, now, path, state)


def _record(pr, head, v, due, early, why, now, path, state):
    key = (v or {}).get('key') if isinstance(v, dict) else None
    ans = {'due': due, 'early': early}
    st = _state(state)
    k = '%s %s %s' % (pr, head, key)
    kf = '%s %s' % (pr, head)
    if key:
        st['lastkey'][kf] = key
    if due is None:
        st['fails'][kf] = st['fails'].get(kf, 0) + 1
    else:
        st['fails'].pop(kf, None)
    first_due = bool(due) and bool(key) and key not in st['would']
    if first_due:
        st['would'][key] = int(now or time.time())
    if st['ans'].get(k) == ans and due is not None and not first_due:
        _save(state, st)
        return False
    line = {'t': int(now or time.time()), 'pr': str(pr), 'head': head, 'key': key, 'due': due, 'early': early, 'why': why[:300]}
    if due is None:
        line['fail_n'] = st['fails'][kf]
    if first_due:
        line['would_launch'] = True
    if isinstance(v, dict):
        line.update(arm=v.get('arm'), running=len(v.get('running') or ()), red=len(v.get('red') or ()),
                    other=len(v.get('other_refusals') or ()), needs=v.get('needs_whole_crate'),
                    oneoff=len(v.get('oneoff_whole_crate') or ()) if isinstance(v.get('oneoff_whole_crate'), (list, tuple)) else None,
                    signer_class=v.get('class') if isinstance(v.get('class'), str) else None)
    with open(path, 'a') as fh:
        fh.write(json.dumps(line) + '\n')
    st['ans'][k] = ans
    _save(state, st)
    return True


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('--')]
    flags = [a for a in argv[1:] if a.startswith('--')]
    if len(args) != 2 or len(args[1]) != 40 or any(f not in ('--record', '--launched', '--launched-today', '--void') for f in flags) \
            or (len(flags) > 1):
        print('usage: wholecrate-due.py <PR> <head40> [--record] | --launched <PR> <head40> | --launched-today <PR> <head40> | --void <PR> <head40>', file=sys.stderr)
        return 2
    pr, head = args[0].lstrip('#'), args[1]
    if '--launched' in flags or '--launched-today' in flags:
        today = '--launched-today' in flags
        try:
            key, t = mark_launched(pr, head, today=today)
        except OSError as e:
            print('%s %s LAUNCH-NOT-RECORDED why=%s' % (pr, head, e))
            return 2
        print('%s %s %s key=%s %s' % (pr, head, 'LAUNCHED-TODAY' if today else 'LAUNCHED', key, 'recorded' if t else 'already recorded'))
        return 0
    if '--void' in flags:
        try:
            key, what = void_launch(pr, head)
        except OSError as e:
            print('%s %s VOID-NOT-RECORDED why=%s' % (pr, head, e))
            return 2
        print('%s %s VOID key=%s %s' % (pr, head, key or '-', what))
        return 0 if what == 'cleared' else 1
    t0 = time.time()
    kf = '%s %s' % (pr, head)
    if CACHE_ON:
        try:
            c = _state(STATE)['cache'].get(kf)
        except OSError:
            c = None
        if c and t0 - c[0] < c[1]:
            print('%s %s NOT-DUE key=%s class=%s why=%s (answer of %d s ago, reused)' % (pr, head, c[2] or '-', c[3], c[4], t0 - c[0]))
            try:
                with open(CALLS, 'a') as fh:
                    fh.write(json.dumps({'t': int(t0), 'pr': str(pr), 'h8': head[:8], 'a': 'NOT-DUE', 'ms': int((time.time() - t0) * 1000), 'reused': True}) + '\n')
            except OSError:
                pass
            return 1
    what, det = ready_list(pr, head, now=t0)
    asked = False
    if what == 'nolook':
        v, err = None, det
    elif what == 'unlisted' and det[2] is True and class1(pr):
        # class 1 and on the round's early list: ask the signer to confirm (never launch from the file alone)
        v, err = ask(pr, head)
        asked = True
    elif what == 'unlisted':
        # no call: the signer's own last round did not put this commit in the whole-crate class
        v, err = {'key': None, '_unlisted': True}, None
    elif what == 'listed' and launched_at(det[0]):
        v, err = {'key': det[0], '_launched': launched_at(det[0])}, None     # its row exists: no call while it runs
    else:
        v, err = ask(pr, head)
        asked = True
    if err:
        due, early, why = None, None, err
    elif isinstance(v, dict) and v.get('_unlisted'):
        due, early, why = False, det[2], "judged by the signer's last round (%d min ago) and not in the whole-crate class: not asked" % (det[1] // 60)
    elif isinstance(v, dict) and v.get('_launched'):
        due, early, why = False, det[2], 'already launched for this key at %s' % time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(v['_launched']))
    else:
        due, early, why = judge(v)
        if due is False and early is True and not str(why).startswith('DISAGREE') and class1(pr):
            due, why = True, 'class 1, due at early (observer 9 Dec): ' + str(why)
    key = v.get('key') if isinstance(v, dict) and isinstance(v.get('key'), str) and v.get('key') else None
    cls = v.get('class') if isinstance(v, dict) and isinstance(v.get('class'), str) and v.get('class') else '-'
    if isinstance(v, dict) and (v.get('_unlisted') or v.get('_launched')):
        v = None if v.get('_unlisted') else {'key': key}
    if key is None and what == 'listed':
        # the confirming question failed for a LISTED commit: keep the list's key, so the record shows which base the
        # failed look belongs to (7 Dec: every main-based commit failed its confirm; the report splits by base)
        key = det[0]
        v = {'key': key} if not isinstance(v, dict) else dict(v, key=key)
    if due:
        try:
            at = launched_at(key) or adopt_placeholder(pr, head, key)
        except OSError:
            at = None
        if at:
            due, why = False, 'already launched for this key at %s' % time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(at))
    ttl = 0 if (due is not False or not asked) else (TTL_LAUNCHED if str(why).startswith('already launched') else
                                                     TTL_RUNNING if isinstance(v, dict) and v.get('running') else TTL_OTHER)
    # lane 9's note that the two helper results (doc-links, union status) came from the signer's round and were not run
    # afresh ("reused from the round (same head, base tip unchanged): ...") is carried into the line and the record, so a
    # DUE that rests on a reused result says so. It changes no answer (7 Dec, lane 9's hr3).
    notes = [w for w in (v.get('why') if isinstance(v, dict) and isinstance(v.get('why'), (list, tuple)) else []) if isinstance(w, str) and w.startswith('reused from the round')]
    if notes and due is not None:
        why = '%s; %s' % (why, '; '.join(notes)[:300])
    word = 'NO-LOOK' if due is None else ('DUE' if due else 'NOT-DUE')
    print('%s %s %s key=%s class=%s why=%s' % (pr, head, word, key or '-', cls, ' '.join(str(why).split())))
    try:
        if '--record' in flags:
            record(pr, head, v, due, early, str(why))
        with locked(STATE):
            st = _state(STATE)
            if CACHE_ON and ttl:
                st['cache'][kf] = [int(t0), ttl, key, cls, ' '.join(str(why).split())[:300]]
            else:
                st['cache'].pop(kf, None)
            if key:
                st['lastkey'][kf] = key
            st['asked'].setdefault(kf, int(t0))          # the first time this commit was asked about, whatever the answer
            _save(STATE, st)
        with open(CALLS, 'a') as fh:
            fh.write(json.dumps({'t': int(t0), 'pr': str(pr), 'h8': head[:8], 'a': word, 'ms': int((time.time() - t0) * 1000), 'asked': asked}) + '\n')
    except OSError as e:
        print('wholecrate-due: record not written: %s' % e, file=sys.stderr)
    return 2 if due is None else (0 if due else 1)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
