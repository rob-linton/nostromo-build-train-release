#!/usr/bin/env python3
"""wholecrate-due.py <PR> <head40> [--record]: is this commit due its ONE whole-crate test run (docs/TEST-SCOPE-B.md, phase 1)?

Read-only on the train. It holds no rule of its own about what "ready" means: it loads the signer as a module (as
rr/armcover-list.py does) and asks lane 9's function `whole_crate_view(pr, head40)`, which answers for this change at
this head with the full test-suite requirement left out. This script only turns that answer into one of three exits:

  0  DUE        the signer would sign this head but for the whole-crate run, and nothing else is running, red or held
  1  NOT-DUE    with the reasons
  2  COULD-NOT-LOOK   the signer could not be loaded, has no such function, raised, or said it could not look.
                      Never DUE on a failed look.

It also works out a second answer, "early" (the arm is green and nothing at this head is red; other rows may still be
running), which nothing acts on: with --record both answers are appended to the record, one line per change of answer,
so that the choice between the two definitions can be made from wasted rows against lead time (the observer, 7 Dec).

What lane 9's function returns (a dict; a missing key is a failed look, so a renamed key can never read as "clear"):
  looked            True when the signer could read everything it needs for this head
  head_is_current   True when <head40> is the change's head now
  held              True for a draft, a hold label, a conflict with its base
  needs_whole_crate the crates for which a green whole-crate run at this head is still missing (empty: nothing to launch)
  other_refusals    every reason the signer would refuse for, other than that missing run and other than rows still running
  running           rows at this head still queued or running, other than a whole-crate row
  red               rows at this head whose newest result is red
  arm               'green', 'red' or 'none' (no finished arm at this head)
  key               a text that changes when what the whole-crate run would test changes: the head, and the base it would
                    be merged into (a retargeted base makes a commit due again, once)
Optional keys, recorded when present and never judged: oneoff_whole_crate (the XO's one-off lines at this head that
removed the whole-crate requirement; then needs_whole_crate is empty), class, why (lane 9's own wording).

One line on stdout: WHOLECRATE-DUE #<PR> <head8> due=<yes|no|unknown> early=<yes|no|unknown> key=<key> why=<text>
"""
import importlib.util
import json
import os
import sys
import time

SIGNER = os.environ.get('WHOLECRATE_SIGNER', '/var/tmp/lane-nine/autosign-l9.py')
RECORD = os.environ.get('WHOLECRATE_RECORD', os.path.expanduser('~/train-v3/wholecrate-record.jsonl'))
STATE = os.environ.get('WHOLECRATE_STATE', os.path.expanduser('~/train-v3/wholecrate-record.state.json'))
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
        return None, None, 'the signer could not look'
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
    due = not why
    return due, early, ('; '.join(why) or 'the signer would sign this head but for the whole-crate run of ' + ' '.join(map(str, v['needs_whole_crate'])))


def ask(pr, head, signer=None):
    """-> (view or None, error text or None). Any failure is a failed look."""
    path = signer or SIGNER
    try:
        spec = importlib.util.spec_from_file_location('autosign', path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    except (Exception, SystemExit) as e:            # any failure to load is a failed look; an exit inside the signer must not become this script's exit 0
        return None, 'the signer could not be loaded (%s: %s)' % (type(e).__name__, str(e)[:120])
    f = getattr(m, 'whole_crate_view', None)
    if not callable(f):
        return None, 'the signer has no whole_crate_view (lane 9\'s part has not landed)'
    try:
        return f(pr, head), None
    except (Exception, SystemExit) as e:
        return None, 'whole_crate_view raised %s: %s' % (type(e).__name__, str(e)[:120])


def record(pr, head, v, due, early, why, now=None, path=None, state=None):
    """append one line when the answer for (change, head, key) differs from the last one recorded. -> True when written."""
    path, state = path or RECORD, state or STATE
    key = (v or {}).get('key') if isinstance(v, dict) else None
    ans = {'due': due, 'early': early}
    try:
        st = json.load(open(state))
    except (OSError, ValueError):
        st = {}
    k = '%s %s %s' % (pr, head, key)
    if st.get(k) == ans:
        return False
    line = {'t': int(now or time.time()), 'pr': str(pr), 'head': head, 'key': key, 'due': due, 'early': early, 'why': why[:300]}
    if isinstance(v, dict):
        line.update(arm=v.get('arm'), running=len(v.get('running') or ()), red=len(v.get('red') or ()),
                    other=len(v.get('other_refusals') or ()), needs=v.get('needs_whole_crate'),
                    oneoff=len(v.get('oneoff_whole_crate') or ()) if isinstance(v.get('oneoff_whole_crate'), (list, tuple)) else None,
                    signer_class=v.get('class') if isinstance(v.get('class'), str) else None)
    with open(path, 'a') as fh:
        fh.write(json.dumps(line) + '\n')
    st[k] = ans
    if len(st) > 4000:                              # oldest first out; the record itself is the history
        for old in list(st)[:len(st) - 4000]:
            del st[old]
    tmp = state + '.new'
    with open(tmp, 'w') as fh:
        json.dump(st, fh)
    os.replace(tmp, state)
    return True


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('--')]
    if len(args) != 2 or len(args[1]) != 40:
        print('usage: wholecrate-due.py <PR> <head40> [--record]', file=sys.stderr)
        return 2
    pr, head = args[0].lstrip('#'), args[1]
    v, err = ask(pr, head)
    due, early, why = (None, None, err) if err else judge(v)
    yn = lambda x: 'unknown' if x is None else ('yes' if x else 'no')
    key = v.get('key') if isinstance(v, dict) and isinstance(v.get('key'), str) else '-'
    print('WHOLECRATE-DUE #%s %s due=%s early=%s key=%s why=%s' % (pr, head[:8], yn(due), yn(early), key, why))
    if '--record' in argv:
        try:
            record(pr, head, v, due, early, why)
        except OSError as e:
            print('WHOLECRATE-DUE record not written: %s' % e, file=sys.stderr)
    return 2 if due is None else (0 if due else 1)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
