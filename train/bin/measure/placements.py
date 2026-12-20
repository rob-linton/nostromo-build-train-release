#!/usr/bin/env python3
"""placements.py: read rr/placements.log, the one line every placement of a row ends in (lane 6's launcher half, 8 Dec
2026; text agreed with the observer in /var/tmp/train-v3-placements-text-20261208.md), and say which rows that were
asked for were NOT launched and are still owed.

    <UTC> LAUNCHED <tag> <host> <slot> pr=<n|-> head=<h8>
    <UTC> NOT-LAUNCHED <tag> pr=<n|-> head=<h8> why=<word> :: <first refusing line verbatim>
    <UTC> RULED <tag> pr=<n|-> head=<h8> :: <who and why>

A RULED line withdraws the NOT-LAUNCHED lines written BEFORE it for the same tag and commit (a line written in error:
8 Dec 2026, a launcher's backstop wrote "gated-b659833b why=error" for a row that had launched under another name).
It is appended only on the XO's or the observer's word, never by a launcher (lane 6's condition). Its reason must name
who gave the word (the XO or the observer) and a clock time, or the line is counted as unreadable and withdraws nothing.
For a day the status page shows each withdrawal with the text of the lines it withdrew.

<tag> is the row's stem and head, "<stem>-<h8>", the same string in both forms; the slot is its own field. One line per
ATTEMPT. The file is only ever appended to; a rotated part keeps the name rr/placements.log.1.

Read-only. The watchdog (train/bin/watchdog.py) calls read_lines() and judge(); run by hand it prints the open lines:
    python3 train/bin/measure/placements.py
"""
import calendar
import collections
import os
import re
import sqlite3
import sys
import time

RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
WINDOW_S = 7 * 86400      # an open line is a page for this long (the observer's ruling, 8 Dec: not 2 h, which lets an owed
                          # row clear its own page, and not 24 h, which is the same fault a day later)
OLD_S = 14 * 86400        # between 7 and 14 days an open line is no longer a page; it is counted in the dropped-rows warning
COUNT_S = 2 * 3600        # the window of the counts line on the status page
REPEAT_S = 3600           # the same row (name and commit) LAUNCHED this often inside this window is a relaunch loop:
REPEAT_WARN, REPEAT_PAGE = 3, 6   # 8 Dec 2026: lane 9's union launcher misread a launch as a failure and launched one
                          # union 7 times in 25 minutes; 19 copies ran and took 16 of 18 starts before anyone read the store
OWED = ('no-pick', 'refused', 'error')                 # a launch that was owed did not happen
QUIET = ('head-moved', 'not-due', 'duplicate', 'nothing-to-run')   # the train doing what it was told
FIXED_OWED = ('head-moved', 'not-due')                 # ... except on a release row at a fixed commit (pr=-, release tag line)
WORDS = OWED + QUIET
# 9 Dec 2026 (the observer, via the XO): a launcher that wrote "error" with the picker's own HOLD / PACE / LOAD-HOLD /
# WAIT answer as its text was told "not yet", not refused: 85 of the day's error lines were that, and lane 6 ruled most of
# them false (the row launched later under its longer name, or its launcher went on waiting). Such a line is a RETRY for
# RETRY_S: not owed, counted apart; past RETRY_S with no launch of the row it is owed again as "error". The picker's own
# give-up after its four-hour wait (HELD-NOT-LAUNCHED) is not matched and stays an error.
RETRY_S = 1800
_RETRY_TEXT = re.compile(r'^slotpick: (?:HOLD(?:-FASTPOLL)?: |PACE: |LOAD-HOLD \d|WAIT: head is |WAIT-UNLOCKED: )')   # WAIT-UNLOCKED: lane 6's herd cut (B), 9 Dec
# 10 Dec 2026 (the observer's ruling, replacing "the four-hour give-up stays an error at once", set before the re-placers
# existed): a launcher's give-up after its wait for a slot is re-placed by lane 6's l6-old-giveup (old 480-try picks) and
# l6-wx-replace (WAIT-EXPIRED records, slotdefault's HELD-NOT-LAUNCHED), each every 10 min and both watched by the watchdog
# (TIMER-STOPPED / TIMER-RUN-FAILED). Such a line (why no-pick or error) is a RETRY for RETRY_S like the picker-hold texts;
# a row not launched or waiting again by then is owed and pages as before: the worst case is a page 30 min later, never none.
_GIVEUP_TEXT = re.compile(r'^(?:pick gave up: no slot after the |WAIT-EXPIRED |(?:NO LAUNCH LINE \()?HELD-NOT-LAUNCHED)')

_T = r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)'
_LA = re.compile('^' + _T + r' LAUNCHED (\S+) (\S+) (\S+) pr=(\d+|-) head=([0-9a-f]{6,40})\s*$')
_NL = re.compile('^' + _T + r' NOT-LAUNCHED (\S+) pr=(\d+|-) head=([0-9a-f]{6,40}) why=(\S+) ::(?: (.*))?$')
_RU = re.compile('^' + _T + r' RULED (\S+) pr=(\d+|-) head=([0-9a-f]{6,40}) :: (\S.*)$')      # the reason is required
# ... and it names who gave the word and when, as the other one-off lines do (the observer, 8 Dec): the XO or the
# observer, and a clock time. A RULED line without both is a line that could not be read, and withdraws nothing.
# A REPLACED line: lane 6 put a not-launched row back under another name (20 Dec 2026: #87643's l1ai17643-024ded3a went back as
# the PR-less l1ub-024ded3a at 00:21Z and launched at 00:36Z, but its page stayed open 70 min: the line was not read at all).
_RP = re.compile('^' + _T + r' REPLACED (\S+) .*?-> (\S+)')
_WHO = re.compile(r'\b(XO|observer)\b', re.I)
_WHEN = re.compile(r'\b\d{1,2}:\d[\dx]')   # 16 Dec (observer): '09:3xZ', a minute known to the ten, is a clock time too
BAD_NEW_S = 86400         # unreadable lines written this recently are named in the dropped-rows warning (16 Dec, the observer:
                          # the same 9 Dec lines named on every page meant nothing); older ones are counted by the CLI only
RULED_SHOW_S = 86400      # a withdrawal is shown on the status page, with the text it withdrew, for this long


def parse(line):
    """Pure. One line of the file -> dict, or None when it is not one of the two forms."""
    m = _LA.match(line)
    if m:
        t, tag, host, slot, pr, head = m.groups()
        kind, why, text = 'LAUNCHED', None, ''
    else:
        m = _NL.match(line)
        if m:
            t, tag, pr, head, why, text = m.groups()
            kind, host, slot = 'NOT-LAUNCHED', None, None
        else:
            m = _RU.match(line)
            if not m:
                m = _RP.match(line)
                if not m:
                    return None
                t, tag, new = m.groups()
                hm = re.search(r'-([0-9a-f]{8})$', tag) or re.search(r'-([0-9a-f]{8})$', new)
                if not hm:
                    return None
                try:
                    t = calendar.timegm(time.strptime(t, '%Y-%m-%dT%H:%M:%SZ'))
                except ValueError:
                    return None
                return {'t': t, 'kind': 'REPLACED', 'tag': tag, 'host': None, 'slot': None, 'pr': '-', 'head': hm.group(1), 'why': None, 'text': new}
            t, tag, pr, head, text = m.groups()
            if not (_WHO.search(text) and _WHEN.search(text)):
                return None
            kind, host, slot, why = 'RULED', None, None, None
    try:
        t = calendar.timegm(time.strptime(t, '%Y-%m-%dT%H:%M:%SZ'))
    except ValueError:
        return None
    return {'t': t, 'kind': kind, 'tag': tag, 'host': host, 'slot': slot, 'pr': pr, 'head': head[:8], 'why': why, 'text': (text or '').strip()}


def _tail(paths, nbytes):
    """The last nbytes of the files taken as one (paths newest first; the result is oldest first), cut to whole lines.
    -> (text, True when nothing older was left unread). Raises OSError only for the first (live) file."""
    parts, left, whole = [], nbytes, True
    for i, p in enumerate(paths):
        try:
            size = os.path.getsize(p)
            if left <= 0:
                whole = whole and size == 0
                break
            cut = size > left
            with open(p, 'rb') as fh:
                if cut:
                    fh.seek(size - left)
                    data = fh.read()
                    data = data.split(b'\n', 1)[1] if b'\n' in data else b''      # drop the line the cut landed in
                else:
                    data = fh.read()
        except OSError:
            if i == 0:
                raise
            continue                      # no rotated part: nothing older exists
        if data and not data.endswith(b'\n'):
            data += b'\n'
        parts.insert(0, data)
        left -= size
        if cut:
            whole = False
            break
    return b''.join(parts).decode('utf-8', 'replace'), whole


def read_lines(path, now, reach_s=OLD_S, start=4 << 20, cap=32 << 20):
    """The file's lines, oldest first, read from its end as far back as reach_s (following <path>.1). The read starts at
    `start` bytes and is widened fourfold, up to `cap`, until it reaches that far or the whole file is read.
    -> (lines, None), or (None, reason) when the file cannot be read: the caller then says the rule is blind."""
    n = start
    while True:
        try:
            text, whole = _tail([path, path + '.1'], n)
        except OSError as e:
            return None, e.strerror or str(e)
        lines = text.split('\n')
        if whole or n >= cap:
            break
        first = next((p for p in (parse(x) for x in lines[:50]) if p), None)
        if first and first['t'] <= now - reach_s:
            break
        n = min(n * 4, cap)
    return [x for x in lines if x.strip()], None


def release_class(path):
    """rr/class-release.txt as the live picker reads it: a bare number a line, or "tag:<prefix>"; '#' starts a comment.
    -> {'prs': set of str, 'tags': [prefix]} (both empty when the file cannot be read)."""
    out = {'prs': set(), 'tags': []}
    try:
        for ln in open(path, errors='replace'):
            f0 = ln.split('#', 1)[0].split()
            if not f0:
                continue
            if f0[0].isdigit():
                out['prs'].add(f0[0])
            elif f0[0].startswith('tag:') and len(f0[0]) > 4:
                out['tags'].append(f0[0][4:])
    except OSError:
        pass
    return out


def exempt_prs(path):
    """rr/HOLD-INTEGRATION's EXEMPT lines. Its reader is rr/automerge-l9.sh's `grep -qxF "EXEMPT $P"`: the whole line,
    exactly "EXEMPT <n>". -> set of str (empty when there is no such file)."""
    try:
        return {m.group(1) for m in (re.match(r'^EXEMPT (\d+)$', ln.rstrip('\n')) for ln in open(path, errors='replace')) if m}
    except OSError:
        return set()


WORD_COVER_S = 5          # a launch under <stem>-<word>-<commit> this long before a NOT-LAUNCHED <stem>-<commit> line still closes it


def word_form(tag, head):
    """Pure. For a row name that ends in its commit (<stem>-<8 hex>), the pattern of the same row launched with ONE word
    between the stem and the commit (<stem>-<word>-<8 hex>); None for a name that does not end in the commit."""
    h = (head or '')[:8]
    if len(h) < 8 or not tag.endswith('-' + h) or len(tag) <= len(h) + 1:
        return None
    return re.compile('^' + re.escape(tag[:-len(h) - 1]) + '-[a-z][a-z0-9]{0,15}-' + re.escape(h) + '$')


def judge(lines, now, changes, launched, release, bottoms, exempt, window_s=WINDOW_S, old_s=OLD_S, count_s=COUNT_S, done=None,
          launched_pr=None, waiting_prs=None):
    """Pure. Which NOT-LAUNCHED lines are still open, and the counts for the status page.
      lines     raw lines, oldest first (file order is the order of events)
      changes   {change number (str): (state, head)} from the event store
      launched  {"<stem>-<h8>": the latest time the store shows a row of that stem and head placed or started}
      release   release_class(); bottoms {change (int): open changes stacked on it} or None when unknown; exempt set of str
    A line is OPEN when (1) its word is owed: no-pick, refused, error, a word outside the seven (treated as error), or, for
    a release row at a fixed commit only (pr=-, tag on a release tag line), head-moved or not-due; (2) its change is open at
    that head, or it is such a release row; (3) no LAUNCHED line of the same second or later has the
    same tag and head (the tag as written, or with the commit appended once more); (4) the store shows no row of that tag
    (either form) and head placed or started at or after the line's second; (5) (16 Dec 2026, the observer: two false
    pages in two hours, #86898 and #86920, each refused by the draft rule and re-placed by its lane under a NEW name at the
    same head) -- this one only marks the row 'answered', for the ROWS-DROPPED-AND-OWED warning -- no row of the same change at the same head, under any name, was launched (a LAUNCHED line, or the store's
    launched_pr {(change, h8): time}) at or after the line's second, and no row of that change waits at the slot picker
    (waiting_prs). A refused row's steps are never recorded (the refusal comes before its launch record), and a draft
    re-place is narrower by design, so the steps cannot be compared: the re-place under any name answers the line.
    Also 'repeats': rows (tag = name and commit) with REPEAT_WARN or more LAUNCHED lines in the last REPEAT_S, a relaunch loop.
    -> {'bad', 'bad_first', 'counts' {LAUNCHED and each word: n in the last count_s}, 'notdue' [changes], 'open' [...],
        'old' [...] (open, older than window_s: counted, not paged)}; each open item is one row (tag and head) with its
        first line's time, word and text, the number of attempts, and 'page'/'cls' when the row is one that pages."""
    recs, bad, bad_first, bad_new, bad_new_first, ruled_void = [], 0, None, 0, None, 0
    for raw in lines:
        if not raw.strip():
            continue
        p = parse(raw)
        if p is None:
            if _RU.match(raw):
                ruled_void += 1            # a RULED line naming no XO/observer word and clock time: read, withdraws nothing (16 Dec)
                continue
            bad += 1
            bad_first = bad_first or raw[:160]
            m = re.match(_T, raw)        # an undated line cannot be placed in time: it counts as new
            if not m or calendar.timegm(time.strptime(m.group(1), '%Y-%m-%dT%H:%M:%SZ')) >= now - BAD_NEW_S:
                bad_new += 1               # written in the last day: something is writing bad lines NOW
                bad_new_first = bad_new_first or raw[:160]
            continue
        recs.append(p)
    last_launch_t = {}                     # (tag, head) -> time of its last LAUNCHED line
    again = collections.OrderedDict()      # tag -> times of its LAUNCHED lines in the last REPEAT_S
    last_ruled = {}                        # (tag, head) -> index of its last RULED line
    pr_launch_t = dict(launched_pr or {})  # (change, h8) -> latest launch of ANY row of that change at that head
    for p in recs:
        if p['kind'] == 'LAUNCHED' and p['pr'] != '-':
            k = (p['pr'], p['head'][:8])
            pr_launch_t[k] = max(p['t'], pr_launch_t.get(k, 0))
    replaced = collections.defaultdict(list)   # (old tag, head) -> [(index, time, new tag)] (REPLACED lines, 20 Dec)
    for i, p in enumerate(recs):
        if p['kind'] == 'REPLACED':
            replaced[(p['tag'], p['head'])].append((i, p['t'], p['text']))
        if p['kind'] == 'RULED':
            last_ruled[(p['tag'], p['head'])] = i
        if p['kind'] == 'LAUNCHED':
            last_launch_t[(p['tag'], p['head'])] = max(p['t'], last_launch_t.get((p['tag'], p['head']), 0))
            if p['t'] >= now - REPEAT_S:
                again.setdefault(p['tag'], []).append(p['t'])
    # 11 Dec 2026 (#86069, a release-class docs-only change): once a launcher refuses a change's row as DOCS-ONLY-NO-ROW at
    # a head, the change gets no host rows at that head by design (lane 6's docs rule, Captain 9 Dec), so its EARLIER
    # owed lines at that head (a tl row's give-up, a cover's no-pick) are no longer owed: nothing would ever launch them.
    docs_only = {(p['pr'], p['head'][:8]) for p in recs
                 if p['kind'] == 'NOT-LAUNCHED' and p['pr'] != '-' and (p['text'] or '').startswith('DOCS-ONLY-NO-ROW')}
    counts = collections.Counter()
    notdue, rows = set(), collections.OrderedDict()
    for i, p in enumerate(recs):
        fixed = p['pr'] == '-' and any(p['tag'].startswith(x) for x in release['tags'])
        if p['kind'] in ('LAUNCHED', 'RULED', 'REPLACED'):
            if p['t'] >= now - count_s:
                counts[p['kind']] += 1
            continue
        word = p['why'] if p['why'] in WORDS else 'error'
        if word == 'error' and (p['text'] or '').startswith('DOCS-ONLY-NO-ROW'):
            word = 'nothing-to-run'        # lane 6's docs rule: a documentation-only change gets no host rows by design (9 Dec)
        if word == 'error' and _RETRY_TEXT.match(p['text'] or '') and p['t'] >= now - RETRY_S:
            word = 'retry'                 # the picker's "not yet": not owed for RETRY_S (see RETRY_TEXT above)
        if word in ('error', 'no-pick') and _GIVEUP_TEXT.match(p['text'] or '') and now - p['t'] <= RETRY_S:
            word = 'retry'                 # a give-up the re-placers put back within minutes (see GIVEUP_TEXT above)
        if p['t'] >= now - count_s:
            counts[word] += 1
            if word == 'not-due' and p['pr'] != '-':
                notdue.add(p['pr'])
        if not (word in OWED or (fixed and word in FIXED_OWED)):
            continue
        if p['pr'] == '-':
            if not fixed:
                continue                   # no change and not a release row: nothing could ever close it; counted only
        else:
            st, head = changes.get(p['pr'], ('OPEN', None))      # a change the store has not seen yet is taken as open
            if (p['pr'], p['head'][:8]) in docs_only:
                continue                   # a docs-only change at this head: no row is owed (see docs_only above)
            if (p['pr'], p['head'][:8]) in (done or ()):
                continue                   # signed, or in the merge queue, at this head: whatever the row was for is done (9 Dec)
            if st != 'OPEN' or (head is not None and not head.startswith(p['head'])):
                continue
        # The row's launch closes the line when its LAUNCHED line carries the same second or a later one, whatever the order
        # of the two lines in the file (a hold answered and the retry launched inside one second), under the line's own name or under that name
        # with the commit appended once more (the launcher appends the commit to a name that already carries it). Found
        # 9 Dec 2026 00:01:12Z: l4ch16080-c3cab0d1 not-launched, l4ch16080-c3cab0d1-c3cab0d1 launched one line earlier.
        names = (p['tag'], '%s-%s' % (p['tag'], p['head'][:8]))
        if any(last_launch_t.get((n, p['head']), 0) >= p['t'] or launched.get(n, 0) >= p['t'] for n in names):
            continue
        # A third form, 9 Dec 2026 03:53Z (three false pages on release rows): the front-end test launcher starts the row as
        # <stem>-<one word>-<commit> (l4d1kfe-file-9d39f0c7, l3s2fe-analyze-de1a2985) and then writes NOT-LAUNCHED for
        # <stem>-<commit> with the picker's pacing chatter as its text, in the same second or the next. A launch under that
        # longer name WORD_COVER_S before the line or any time after it closes the line.
        wf = word_form(p['tag'], p['head'])
        if wf is not None and (any(h == p['head'] and t >= p['t'] - WORD_COVER_S and wf.match(n) for (n, h), t in last_launch_t.items())
                               or any(t >= p['t'] - WORD_COVER_S and wf.match(n) for n, t in launched.items())):
            continue
        if last_ruled.get((p['tag'], p['head']), -1) > i:
            continue                       # withdrawn by a later RULED line for this row and commit
        # Put back under another name by a later REPLACED line: closed once the new row is launched at this head; until then
        # answered and not a page (the new row is owed under its own name; the picker's waiting rules see it).
        rp = [(t, nt) for j, t, nt in replaced.get((p['tag'], p['head']), ()) if j > i]
        if any(last_launch_t.get((nt, p['head']), 0) >= t or launched.get(nt, 0) >= t for t, nt in rp):
            continue
        # (5) above: re-placed under another name at this head, or waiting at the picker. The row stays OPEN (it still pages
        # through ROW-NOT-LAUNCHED when it is one that pages) and is marked 'answered': the ROWS-DROPPED-AND-OWED warning
        # leaves it out (the observer, 16 Dec: that warning said nobody had put such rows back, twice, wrongly).
        ans = p['pr'] != '-' and (pr_launch_t.get((p['pr'], p['head'][:8]), 0) >= p['t'] or p['pr'] in (waiting_prs or ()))
        if p['t'] < now - old_s:
            continue
        k = (p['pr'], p['tag'])
        if k not in rows:
            cls = None
            if fixed:
                cls = 'a release row at a fixed commit'
            elif p['pr'] in release['prs'] or any(p['tag'].startswith(x) for x in release['tags']):
                cls = 'release class'
            elif p['pr'].isdigit() and (bottoms or {}).get(int(p['pr'])):
                cls = 'the bottom of a stack: %d open change(s) sit on it' % bottoms[int(p['pr'])]
            elif p['pr'] in exempt:
                cls = 'named on an EXEMPT line of rr/HOLD-INTEGRATION'
            rows[k] = {'pr': p['pr'], 'tag': p['tag'], 'head': p['head'], 'why': word, 'said': p['why'], 't': p['t'], 'text': p['text'],
                       'n': 0, 'cls': cls, 'page': bool(cls) and not rp, 'answered': ans or bool(rp)}
        rows[k]['n'] += 1
        rows[k]['answered'] = rows[k]['answered'] and (ans or bool(rp))   # every attempt answered, or the row is still owed
        if rp:
            rows[k]['page'] = False
    allrows = list(rows.values())
    # each withdrawal of the last day, with the text of the lines it withdrew: as easy to audit as the lines themselves
    ruled = []
    for i, p in enumerate(recs):
        if p['kind'] == 'RULED' and p['t'] >= now - RULED_SHOW_S:
            took = ['why=%s :: %s' % (q['why'], q['text'][:160]) for q in recs[:i] if q['kind'] == 'NOT-LAUNCHED' and (q['tag'], q['head']) == (p['tag'], p['head'])]
            ruled.append({'t': p['t'], 'tag': p['tag'], 'pr': p['pr'], 'reason': p['text'][:200], 'withdrew': took})
    repeats = [{'tag': t, 'n': len(ts), 'first': ts[0], 'last': ts[-1], 'page': len(ts) >= REPEAT_PAGE} for t, ts in again.items() if len(ts) >= REPEAT_WARN]
    return {'bad': bad, 'bad_first': bad_first, 'bad_new': bad_new, 'bad_new_first': bad_new_first, 'ruled_void': ruled_void, 'counts': dict(counts), 'notdue': sorted(notdue), 'repeats': repeats, 'ruled': ruled,
            'open': [r for r in allrows if r['t'] >= now - window_s], 'old': [r for r in allrows if r['t'] < now - window_s]}


def write_fails(path, now, window_s=86400):
    """rr/placements.log.fail: one line for every placement line a launcher could NOT write to the log (lane 6's
    detached-rr.py and placed.sh write there, and only there, since 8 Dec 2026; the launch itself goes on). Each such
    line is a placement the log does not hold, so the rule is blind to it. -> {'n': lines in the file, 'recent': True
    when the file was written in the last window_s, 'last': its last line}, or None when there is no such file."""
    try:
        t = os.path.getmtime(path)
        lines = [l.rstrip('\n') for l in open(path, errors='replace') if l.strip()]
    except OSError:
        return None
    return {'n': len(lines), 'recent': bool(lines) and now - t <= window_s, 'last_t': int(t), 'last': (lines[-1] if lines else '')[:200]}


def store_facts(now, state=None):
    """From the event store, read-only: the changes' state and head, the latest placing or start of each row name at each
    head, and how many rows were placed or started in the last day. -> (changes, launched, rows in the last 24 h)"""
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(state or STATE, 'state.db'), uri=True, timeout=5)
    try:
        changes = {str(pr): (st, head or '') for pr, st, head in c.execute('select pr, state, head from changes')}
        launched, day, launched_pr = {}, 0, {}
        for stem, sha, t in c.execute('select stem, sha, max(max(coalesce(started_at, 0)), max(coalesce(launched_at, 0)), max(coalesce(queued_at, 0))) '
                                      'from rows where stem is not null and sha is not null group by stem, substr(sha, 1, 8)'):
            launched['%s-%s' % (stem, sha[:8])] = t or 0
        for pr, sha, t in c.execute('select pr, sha, max(max(coalesce(started_at, 0)), max(coalesce(launched_at, 0)), max(coalesce(queued_at, 0))) '
                                    'from rows where pr is not null and sha is not null group by pr, substr(sha, 1, 8)'):
            launched_pr[(str(pr), sha[:8])] = t or 0
        day = c.execute('select count(*) from rows where coalesce(started_at, launched_at, queued_at, 0) > ?', (now - 86400,)).fetchone()[0]
    finally:
        c.close()
    return changes, launched, day, launched_pr


def waiting_prs(path):
    """Read only. The change numbers waiting at the slot picker (rr/slotpick-waiters.tsv: "<stem> #<pr>|<pid>\\t..."), a set
    of str; empty when the list cannot be read (then nothing is taken as waiting, so a line stays owed)."""
    try:
        return {m.group(1) for ln in open(path, errors='replace') for m in [re.search(r'#(\d+)', ln.split('\t', 1)[0])] if m}
    except OSError:
        return set()


def done_heads(state=None):
    """Read only. {(pr as str, head8)} of the changes signed at their current head (signer_last SIGN) or in the merge
    queue at it: a NOT-LAUNCHED line of such a change at that head is no longer owed (the XO and the observer, 9 Dec)."""
    out = set()
    try:
        c = sqlite3.connect('file:%s?mode=ro' % os.path.join(state or STATE, 'state.db'), uri=True, timeout=5)
    except sqlite3.Error:
        return out
    try:
        for q in ("select pr, head from signer_last where verdict='SIGN'", 'select pr, head from queue'):
            try:
                out |= {(str(pr), (h or '')[:8]) for pr, h in c.execute(q)}
            except sqlite3.Error:
                pass                       # a store without the table (older or a test's): nothing is taken as done, so lines stay owed
        return out
    finally:
        c.close()


def facts(now, rr=None, state=None, bottoms=None):
    """Everything the watchdog needs, or {'unread': reason} when the file cannot be read."""
    rr = rr or RR
    path = os.path.join(rr, 'placements.log')
    lines, why = read_lines(path, now)
    if lines is None:
        return {'unread': why}
    changes, launched, day, launched_pr = store_facts(now, state)
    waiting = waiting_prs(os.path.join(rr, 'slotpick-waiters.tsv'))
    res = judge(lines, now, changes, launched, release_class(os.path.join(rr, 'class-release.txt')), bottoms, exempt_prs(os.path.join(rr, 'HOLD-INTEGRATION')),
                done=done_heads(state), launched_pr=launched_pr, waiting_prs=waiting)
    res['waiting_prs'] = sorted(waiting)
    res['last_write'] = int(os.path.getmtime(path))
    res['write_fails'] = write_fails(path + '.fail', now)
    res['store_rows_24h'] = day
    res['lines'] = len(lines)
    return res


def main():
    now = time.time()
    r = facts(now)
    if 'unread' in r:
        print('rr/placements.log could not be read: %s' % r['unread'])
        return 1
    wf = r.get('write_fails')
    if wf and wf['n']:
        print('rr/placements.log.fail: %d placement line(s) could NOT be written to the log; the last: %s' % (wf['n'], wf['last']))
    c = r['counts']
    print('rr/placements.log: %d line(s) read, %d could not be read; last 2 h: %d launched; not launched: %s' % (
        r['lines'], r['bad'], c.get('LAUNCHED', 0), ', '.join('%s %d' % (w, c.get(w, 0)) for w in WORDS))
        + ('; ruled (lines withdrawn on the XO\'s or the observer\'s word): %d' % c['RULED'] if c.get('RULED') else ''))
    for o in r.get('ruled') or []:
        print('RULED %.1f h ago: %s pr=%s (%s) withdrew %d line(s): %s' % ((now - o['t']) / 3600.0, o['tag'], o['pr'], o['reason'], len(o['withdrew']), ' | '.join(o['withdrew'])[:300] or 'none'))
    for o in r.get('repeats') or []:
        print('LAUNCHED %d TIMES in the last hour%s: %s (first %.0f min ago, last %.0f min ago)' % (o['n'], ' (PAGE)' if o['page'] else '', o['tag'], (now - o['first']) / 60.0, (now - o['last']) / 60.0))
    for name, rows in (('OPEN (asked for, not launched, still owed)', r['open']), ('OPEN and older than 7 days (counted, no longer a page)', r['old'])):
        print('%s: %d row(s)' % (name, len(rows)))
        for o in rows:
            print('  %s %s pr=%s %s x%d, %.1f h ago%s :: %s' % ('PAGE' if o['page'] else '    ', o['tag'], o['pr'], o['why'], o['n'], (now - o['t']) / 3600.0,
                                                               ' (%s)' % o['cls'] if o['cls'] else '', o['text'][:160]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
