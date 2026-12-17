"""guests.py: the ONE definition of two rules about guest changes, used by the status page (train/bin/live.py), the
planner of a guest's own rows (train/bin/guest_rows.py) and the watchdog (train/bin/watchdog.py).

1. Who is a guest. author_kind(): an outside author, anyone other than the fleet's own logins ($TRAIN_FLEET_AUTHORS,
   comma-separated, default demo-maintainer) or a robot. And HOLD_LABEL, the one pattern for a hold label.

2. What became of each of the guest arm's standard checks. Before any of a guest change's own tests, the train's guest
   arm runs a set of quick checks on it (script gates, mostly). The arm does NOT write rows into the store: its record
   is one JSON file for each change and host in the arm_worker folder ($TRAIN_ARM_WORKER), l6-<change>-res-<host>-par.json, a
   list with one item for each check: {'key': the check, 'rc': 0 or its exit code, or a word such as 'NOT-RUN' for a
   check the arm left alone, 'secs', 'cargo_blocked', 'tail'}. The file's time is when the arm finished. Only key, rc
   and cargo_blocked are read; 'tail' (the checks' own output) is searched for ONE literal marker and is never kept.
   The arm runs on a box where cargo is blocked on purpose: a check that needs cargo is stubbed there, ends non-zero,
   counts its blocked calls in 'cargo_blocked' and leaves the marker L6-CARGO-BLOCKED in its tail. That is not a
   failure: the check "needs a build host".
     classify()      ONE classifier of the items: passed / passed although cargo was blocked / needs a build host /
                     fails on main too / failed / not run, and a count of items it could not read
     arm_result()    the page's figures from it (short names); arm_keys() the full keys by class (the planner)
     read_arm()      the newest result file of a change, read and classified (read_arm_full() keeps the keys too)
     arm_state()     does that result count for the change's present commit
     known_red(), read_known()   the hand-kept list of checks that fail on main too
     arm_log_tail()  the last line of the arm's own log for a change, made safe to print

Plain Python, standard library only. Nothing here writes."""
import collections
import json
import os
import re
import time

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
ARM_WORKER = os.environ.get('TRAIN_ARM_WORKER', '/var/tmp/example-lane/arm_worker')   # the guest arm's own record of the standard checks (read only)
RED_ON_MAIN = os.environ.get('TRAIN_ARM_RED_ON_MAIN', os.path.join(STATE, 'ARM-RED-ON-MAIN.tsv'))   # standard checks judged, by hand, to fail on main too

# ---------------------------------------------------------------------------------------------------------------------
# Guests. A guest is an outside author: anyone other than the fleet's own account(s) or a robot. author_kind() is the
# one rule. Logins and labels are other people's text: whoever prints one escapes it.
NOT_KNOWN = 'not known'
TRAIN_LABELS = ('train', 'train2')
HOLD_LABEL = re.compile(r'(^|[-_ ])hold$|^hold([-_ ]|$)', re.I)


def fleet_authors(text=None):
    """Pure. The fleet's own logins from the TRAIN_FLEET_AUTHORS setting (comma-separated) -> a tuple, lower case.
    Unset or empty means the default, demo-maintainer."""
    return tuple(x.strip().lower() for x in (text or '').split(',') if x.strip()) or ('demo-maintainer',)


FLEET = fleet_authors(os.environ.get('TRAIN_FLEET_AUTHORS'))


def author_kind(login, fleet=None):
    """Pure. THE rule for who wrote a change, from its author's GitHub login -> 'fleet' (the login is one of the fleet's
    own), 'bot' (it ends in '[bot]', as GitHub writes a robot, or starts with 'app/', as the store does), 'guest' (anyone
    else: an outside author) or 'not known' (no login on record: never a guest)."""
    s = str(login or '').strip().lower()
    if not s:
        return NOT_KNOWN
    if s in (FLEET if fleet is None else fleet):
        return 'fleet'
    if s.endswith('[bot]') or s.startswith('app/'):
        return 'bot'
    return 'guest'


# ---------------------------------------------------------------------------------------------------------------------
# The name of a guest's row. Lane 9's guest verdict writer finds a guest's runs ONLY by the name of their job log on the
# build hosts: its hostread.sh lists files named ^[a-z]+<PR>([a-z][a-z0-9]*)?-<sha8>-[a-z0-9]+\.log$ (letters, the change
# number, an optional letter-led suffix, the commit's first 8 hex, the slot). A row under any other name runs and is
# never shown to the guest (9 Dec 2026: lane 6 placed #86108's rows as l5yk16108r/g/c, the '5' put them outside the
# pattern, and the controller caught it by eye). ONE copy of the pattern, for the launch path's check of every tag before
# it is used. The watchdog's GUEST-ROW-UNSEEN asks the writer's own, wider rule instead (row_seen() below, 17 Dec).

def guest_row_stem(pr):
    """Pure. The pattern text of a guest row's name BEFORE the commit and the slot are added: letters, the change number,
    an optional letter-led suffix."""
    return r'[a-z]+%d(?:[a-z][a-z0-9]*)?' % int(pr)


def row_stem_ok(stem, pr):
    """Pure. Is this the name a launcher may be given for a guest row of change `pr` (before -<commit>-<slot>)?"""
    return isinstance(stem, str) and re.fullmatch(guest_row_stem(pr), stem) is not None


# 17 Dec 2026 (observer ruling via the XO): row_seen() takes lane 9's verdict writer's OWN rule, not the stricter launch
# pattern above (row_stem_ok() keeps that one for the names the launch path makes). Since 9 Dec (observer order after -54
# lost rows named l<N>tls<PR>, gfe<PR>-file-, gatedef-) the writer (lane-nine/ca2/train-verdict.py, its collect step, over the
# files hostread.sh lists) finds a guest's row by its HEAD COMMIT: a name that starts with a letter, then letters, digits or
# dashes, then -<the commit's first 8>-<slot>. The change number is only its second key: the stem (the name before
# -<commit>-<slot>) holds the change's number, not inside a longer number, or holds no number as long as the change's.
# This check kept the letters-only form until 17 Dec and so warned GUEST-ROW-UNSEEN on every auto-one row of a guest
# change (l6one17221, l6one17234), rows the writer did find and show.
SEEN_TAG = re.compile(r'[a-z][a-z0-9-]*-([0-9a-f]{8})-[a-z0-9]+')


def row_seen(tag, pr, head):
    """Pure. Will the guest verdict writer find the row named `tag` (as the store holds it: <stem>-<sha8>-<slot>) for
    change `pr` at commit `head`? Its name is SEEN_TAG with the commit's first 8 as the commit field, and its stem holds
    the change's number (not inside a longer number) or no number as long as it."""
    h8 = str(head or '')[:8]
    if not isinstance(tag, str) or len(h8) != 8:
        return False
    m = SEEN_TAG.fullmatch(tag)
    if m is None or m.group(1) != h8:
        return False
    try:
        n = str(int(pr))
    except (TypeError, ValueError):
        return False
    stem = tag.rsplit('-', 2)[0]
    return re.search(r'(?<![0-9])%s(?![0-9])' % n, stem) is not None or re.search(r'[0-9]{%d,}' % len(n), stem) is None


# ---------------------------------------------------------------------------------------------------------------------
# The standard checks.
ARM_MAX = 200000             # a result file larger than this is not read: its checks are "not known"
ARM_FILE = re.compile(r'^l6-(\d+)-res-[A-Za-z0-9_.-]+-par\.json$')
PLAIN_NAMES = {'run', 'test', 'tests', 'check', 'main', 'selftest', 'build'}      # file names that say nothing without their folder
CARGO_MARK = 'L6-CARGO-BLOCKED'                      # the one thing looked for in a check's output
KINDS = ('passed', 'passed_blocked', 'blocked', 'main_red', 'failed', 'not_run')


def short_key(key, limit=60):
    """Pure. A check's key as its script's file name, keeping its arguments: 'scripts/check-as-built-refs.sh' ->
    'check-as-built-refs.sh'; 'Documentation/verification/check-anchors.py' -> 'check-anchors.py';
    'bench/clearance-leak/run.sh selftest' -> 'clearance-leak/run.sh selftest' (a file called run, test or the like keeps
    its folder); 'L9:check-migration-order.sh' -> 'check-migration-order.sh'. Still someone else's text: page() escapes it."""
    words = str(key or '').split()
    if not words:
        return ''
    parts = [x for x in re.sub(r'^[A-Za-z]\d+:', '', words[0]).split('/') if x] or [words[0]]
    name = parts[-1]
    if len(parts) > 1 and name.rsplit('.', 1)[0].lower() in PLAIN_NAMES:
        name = parts[-2] + '/' + name
    return ' '.join([name] + words[1:])[:limit]


def cargo_blocked(x):
    """Pure. Did this check stop because cargo is blocked where the guest arm runs? Its 'cargo_blocked' count is 1 or
    more, or its output carries the marker. (Only asked of a check that ended with a number.)"""
    n = x.get('cargo_blocked')
    try:
        counted = not isinstance(n, bool) and n is not None and float(n) >= 1
    except (TypeError, ValueError):
        counted = False
    return counted or CARGO_MARK in str(x.get('tail') or '')


def classify(items, known=None):
    """Pure. THE classifier of the guest arm's result list -> {'checks': [(key, kind)], 'unread': n}; None when `items`
    is not a list. key: the check's key as the arm records it ('' when it has none). kind, in this order:
      rc 0, cargo not blocked               'passed'
      rc 0, cargo blocked                   'passed_blocked': it passed although cargo was blocked there
      rc another number, cargo blocked      'blocked': it needs a build host (cargo_blocked(): not a failure, on the list or not)
      rc another number, or the word TIMEOUT   'main_red' (fails on main too) when its key is in `known`; else 'failed'
      rc any other word (NOT-RUN, N/A), no rc, or true/false   'not_run': neither passed nor failed
    known: the checks someone has shown to fail on main itself, by key exactly as the arm records it (a set, or
    known_red()'s {key: note}). unread: the items that are not a {...} at all; they are in no class.
    Nothing of a check's output is kept: the tail is searched for the marker and dropped."""
    if not isinstance(items, list):
        return None
    known = known or {}
    out, unread = [], 0
    for x in items:
        if not isinstance(x, dict):
            unread += 1
            continue
        rc = x.get('rc')
        key = str(x.get('key') or '')
        number = isinstance(rc, int) and not isinstance(rc, bool)
        if not number and str(rc).strip().upper() != 'TIMEOUT':
            kind = 'not_run'
        elif number and rc == 0:
            kind = 'passed_blocked' if cargo_blocked(x) else 'passed'
        elif number and cargo_blocked(x):
            kind = 'blocked'
        elif key.strip() in known:
            kind = 'main_red'
        else:
            kind = 'failed'
        out.append((key, kind))
    return {'checks': out, 'unread': unread}


MAIN_NOTE = 'being fixed on main'                    # said of a check on the list whose entry has an empty note
RED_MAX = 65536                                      # at most this much of the list file is read


def _note(known, key):
    return (known.get(key.strip()) if isinstance(known, dict) else None) or MAIN_NOTE


def arm_result(items, when=None, known=None):
    """Pure. The guest arm's result list as the page's figures -> {'run': checks the arm ran, 'passed': how many of them
    ended 0, 'failed': [the short keys of those that really failed], 'main_red': [(short key, note) of those that fail on
    main too], 'blocked': [the short keys of those that need a build host], 'skipped': checks listed but left alone by
    the arm, 'when': the file's time}; None when `items` is not a list. The classes are classify()'s; a check that passed
    although cargo was blocked is counted with the passed.
    run = passed + failed + those that fail on main too + those that need a build host."""
    c = classify(items, known)
    if c is None:
        return None
    out = {'run': 0, 'passed': 0, 'failed': [], 'main_red': [], 'blocked': [], 'skipped': 0, 'when': when}
    for key, kind in c['checks']:
        name = short_key(key) or 'a check with no name'
        if kind == 'not_run':
            out['skipped'] += 1
            continue
        out['run'] += 1
        if kind in ('passed', 'passed_blocked'):
            out['passed'] += 1
        elif kind == 'blocked':
            out['blocked'].append(name)
        elif kind == 'main_red':
            out['main_red'].append((name, _note(known or {}, key)))
        else:
            out['failed'].append(name)
    return out


def arm_keys(checks, known=None):
    """Pure. classify()'s answer (or a result list, classified here) -> the checks' FULL keys by class, for a program
    that acts on them: {'blocked': [...], 'not_run': [...], 'failed': [...], 'main_red': [...], 'passed_blocked': [...],
    'passed': how many passed, 'unread': how many items could not be read}. None in, or not a list: every class empty."""
    c = checks if isinstance(checks, dict) else classify(checks, known)
    out = {'blocked': [], 'not_run': [], 'failed': [], 'main_red': [], 'passed_blocked': [], 'passed': 0, 'unread': 0}
    if not c:
        return out
    out['unread'] = c.get('unread', 0)
    for key, kind in c.get('checks') or []:
        if kind == 'passed':
            out['passed'] += 1
        else:
            out[kind].append(key)
    return out


def known_red(text):
    """Pure. The hand-kept list of standard checks that fail on main too -> {key: note}. One entry a line, three fields
    separated by tabs: the check's key exactly as the guest arm records it; a short note in plain words (may be empty);
    who judged it and when, with the evidence. A line starting with '#' is a comment. A line without all three fields,
    or with no key or no third field, is ignored. The note is other people's text: page() escapes it."""
    out = {}
    for ln in (text or '').split('\n'):
        if not ln.strip() or ln.lstrip().startswith('#'):
            continue
        f = [x.strip() for x in ln.rstrip('\r').split('\t')]
        if len(f) >= 3 and f[0] and f[2]:
            out[f[0]] = f[1]
    return out


_RED = {'key': None, 'v': {}}            # the list as last parsed: read again only when the file changes


def read_known(path=None):
    """The list of standard checks that fail on main too (known_red()), from <state>/ARM-RED-ON-MAIN.tsv or the file
    $TRAIN_ARM_RED_ON_MAIN names. A missing or unreadable file is no entries. At most RED_MAX bytes are read (a line cut
    by that limit is dropped), and the file is parsed again only when its time or size changes. Nothing is written."""
    path = path or RED_ON_MAIN
    try:
        st = os.stat(path)
        key = (path, st.st_mtime_ns, st.st_size)
        if _RED['key'] != key:
            with open(path, 'rb') as fh:
                text = fh.read(RED_MAX + 1).decode('utf-8', 'replace')
            if len(text.encode('utf-8', 'replace')) > RED_MAX:
                text = text[:RED_MAX].rsplit('\n', 1)[0]
            _RED.update(key=key, v=known_red(text))
        return _RED['v']
    except OSError:
        return {}


def arm_state(res, since, head=''):
    """Pure. THE rule for "does this result count for the change's present commit" -> 'none' (no result file);
    'unknown' (one that could not be read); 'here' (the checks ran on the present commit: the result file is later than
    the commit, or the arm's log names this commit); 'earlier' (the file is older than the commit, or the log names
    another commit); 'undated' (nothing says when the present commit appeared).
    res: read_arm()'s answer; since: when the change's PRESENT commit appeared (the store's head_since, else GitHub's
    created_at); head: that commit. When the arm's own log names a commit and the present commit is known, the log
    decides, whatever the times say."""
    if res is None:
        return 'none'
    if not res.get('ok'):
        return 'unknown'
    named, head = (res.get('head') or '').lower(), (head or '').lower()
    if named and head:
        return 'here' if head.startswith(named) else 'earlier'
    if since:
        return 'here' if (res.get('when') or 0) > since else 'earlier'
    return 'undated'


def arm_at_head(res, since, head=''):
    """Pure. One change's standard checks as the card uses them -> {'state', 'run', 'passed', 'failed', 'main_red', 'blocked', 'skipped', 'when'}.
    res: read_arm()'s answer (None = no result file; {'ok': False} = one that could not be read; else arm_result()'s
    figures plus 'head', the commit the arm's own log names, or '').
    since: when the change's PRESENT commit appeared (the store's head_since, else GitHub's created_at); head: that commit.
    state: arm_state()'s word."""
    state = arm_state(res, since, head)
    if state == 'none':
        return {'state': 'none', 'run': 0, 'passed': 0, 'failed': [], 'main_red': [], 'blocked': [], 'skipped': 0, 'when': None}
    if state == 'unknown':
        return {'state': 'unknown', 'run': 0, 'passed': 0, 'failed': [], 'main_red': [], 'blocked': [], 'skipped': 0, 'when': res.get('when')}
    return {'state': state, 'run': res['run'], 'passed': res['passed'], 'failed': list(res['failed']), 'main_red': [tuple(x) for x in (res.get('main_red') or [])],
            'blocked': list(res.get('blocked') or []), 'skipped': res['skipped'], 'when': res.get('when')}


_ARM = {'dir': None, 'names': {}, 'files': {}}       # the folder's listing (kept while the folder is unchanged) and each file as last parsed


def _read_arm(pr, folder, known):
    """-> (the page's answer, the same with the keys kept). See read_arm() and read_arm_full()."""
    folder = folder or ARM_WORKER
    try:
        at = os.stat(folder)
        key = (folder, at.st_mtime_ns)
        if _ARM['dir'] != key or time.time() - at.st_mtime < 2:      # list the folder again only when a file was added or removed (or may be, this second)
            names = collections.defaultdict(list)
            for n in os.listdir(folder):
                m = ARM_FILE.match(n)
                if m:
                    names[int(m.group(1))].append(n)
            _ARM.update(dir=key, names=names, files={})
    except OSError:
        out = {'ok': False, 'when': None}
        return out, out
    best = None
    for n in _ARM['names'].get(int(pr), ()):
        try:
            st = os.stat(os.path.join(folder, n))
        except OSError:
            continue
        if best is None or st.st_mtime > best[1].st_mtime:
            best = (n, st)
    if best is None:
        return None, None
    path, st = os.path.join(folder, best[0]), best[1]
    key = (st.st_mtime_ns, st.st_size, tuple(sorted(known.items())) if isinstance(known, dict) else tuple(sorted(known or ())))     # a change to the list is a change to the answer
    if (_ARM['files'].get(path) or (None,))[0] == key:
        return _ARM['files'][path][1], _ARM['files'][path][2]
    out = full = {'ok': False, 'when': st.st_mtime}
    try:
        if st.st_size <= ARM_MAX:
            with open(path, 'rb') as fh:
                items = json.loads(fh.read(ARM_MAX + 1).decode('utf-8', 'replace'))
            got = arm_result(items, st.st_mtime, known)
            if got is not None:
                out = dict(got, ok=True, head='')
                log = os.path.join(folder, 'run-%d-par.log' % int(pr))
                if abs(os.stat(log).st_mtime - st.st_mtime) <= 120:      # the log of this same arm, not of a later attempt
                    with open(log, 'rb') as fh:
                        m = re.match(r'%d ARM %d head=([0-9a-f]{8})\b' % (int(pr), int(pr)), fh.read(400).decode('utf-8', 'replace'))
                    out['head'] = m.group(1) if m else ''
    except (OSError, ValueError):
        pass
    full = out
    if out.get('ok'):
        c = classify(items, known)
        full = dict(out, checks=c['checks'], unread=c['unread'])
    if time.time() - st.st_mtime >= 2:                   # a file written this second may still be being written: read it again next round
        _ARM['files'][path] = (key, out, full)
    return out, full


def read_arm(pr, folder=None, known=None):
    """The guest arm's newest result for one change -> None when there is no result file for it; {'ok': False, 'when'}
    when the newest cannot be used (over ARM_MAX bytes, not JSON, not a list) or the folder cannot be read; else
    arm_result()'s figures with 'ok': True and 'head': the commit named by the arm's log (run-<change>-par.log, when it
    begins with an ARM line and was written with the result file; a later refused attempt overwrites the log, and then
    it says nothing). With a file for each of two hosts the newer is the one used. known: see classify. Nothing is written."""
    return _read_arm(pr, folder, known)[0]


def read_arm_full(pr, folder=None, known=None):
    """read_arm(), and for a result that could be read also 'checks': classify()'s [(key, kind)] with the FULL keys, and
    'unread'. The same one read of the same one file."""
    return _read_arm(pr, folder, known)[1]


LOG_TAIL_MAX = 2048          # at most this much of the end of the arm's log is read
LOG_LINE_MAX = 160           # at most this much of its last line is shown


def safe_line(text, limit=LOG_LINE_MAX):
    """Pure. Other people's text made safe for one printed line: every character that is not printable (a newline, a
    tab, an escape, a control or a direction mark) is written as its \\x.. or \\u.... form, and the line is cut at
    `limit` characters."""
    out = ''.join(ch if ch.isprintable() else ch.encode('unicode_escape').decode('ascii') for ch in str(text or ''))
    return out[:limit]


def arm_log_tail(pr, folder=None):
    """The last non-empty line of the guest arm's own log for a change (run-<change>-par.log), made safe to print
    (safe_line), or '' when there is no log or it cannot be read. At most LOG_TAIL_MAX bytes are read, from its end. It
    is the arm's own text, not a secret, but it is other people's text."""
    try:
        path = os.path.join(folder or ARM_WORKER, 'run-%d-par.log' % int(pr))
        with open(path, 'rb') as fh:
            size = os.fstat(fh.fileno()).st_size
            fh.seek(max(0, size - LOG_TAIL_MAX))
            text = fh.read(LOG_TAIL_MAX).decode('utf-8', 'replace')
    except (OSError, ValueError):
        return ''
    lines = [ln.strip() for ln in re.split(r'[\r\n]+', text) if ln.strip()]
    return safe_line(lines[-1]) if lines else ''
