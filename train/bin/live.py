#!/usr/bin/env python3
"""live.py: a live view of the two build servers: load, what every slot is running (in words, with the change's title
and how long it usually takes), what is waiting, the last hour's results and the merge queues.

  python3 live.py --once                     one text snapshot to the terminal
  python3 live.py --html ~/train-v3/live.html [--every 5] [--hours 12]
                                              keep rewriting a self-refreshing page (open it with file://)
  python3 live.py --html /tmp/x/live.html --rounds 1
                                              write the page once and stop (a preview)

It adds NO read of the build hosts: everything comes from what the train already records on this box. Loads, rows
running and disk from the event store's `hosts` and `rows` tables (the event recorder refreshes them every few seconds);
CPU and I/O pressure and the newest 5-minute load from the scheduler engine's last decision line; the launches waiting
for a slot from the picker's waiter file; what a row is from its launch file under rr/launch; each open change's title,
description, branches and the list of files it touches from ONE batched GitHub read (GraphQL, 40 changes a request) at
most every ten minutes (kept in pr-changes.json in the state folder, or in $TRAIN_V3_CACHE when set; the running page
makes that read beside the page, so the page is never kept waiting for GitHub). Each figure's age is shown, and a
figure over 60 s old is marked stale.

The page also says what each change is for: its title and description in plain words, the release it is headed for
(from the branch its stack of changes ends on) and its kind (master plan, bug fix for the next release, build train or
test tooling, other: kind_of() is the one rule). A "Changes" card at the top counts changes merged and opened by the
hour and the open ones by where they stand (GROUPS and status_of()). The release number is the first number in
<state>/NEXT-RELEASE, else the number most often after "rides " in rr/class-release.txt (release_number()).

A "Guest changes" card under it counts the changes written by outside authors and the test runs the train gave them,
with one row for each open one; a guest's change carries a "guest" chip on its slot and in the waiting list. A guest is
any author other than the fleet's own logins ($TRAIN_FLEET_AUTHORS, comma-separated, default demo-maintainer) or a robot
(author_kind() in train/lib/guests.py is the one rule). Authors come from the same GitHub read and from the store; the card adds four small
store reads and the last 400 KB of the automatic launcher's log (rr/autocover.log), never the whole file. The quick
"standard checks" the guest arm runs for such a change are not in the store: they are read from the arm's own result
files ($TRAIN_ARM_WORKER, default /var/tmp/example-lane/arm_worker; only each check's key, exit code and whether cargo was
blocked, for the open guest changes), so a change that has had them is not said to be untested, and a check that only
needs a build host is not said to have failed. A failed check named in <state>/ARM-RED-ON-MAIN.tsv (or the file
$TRAIN_ARM_RED_ON_MAIN names; kept by hand, read only) is shown as "fails on main too", not charged to the change.

What a change touches is worked out from that file list: "documentation only" when every path matches the ONE shared
pattern in rr/docs-at-once.ere ($TRAIN_DOCS_ERE; never copied here), and "touches the backend" by the page's own
reading (touches_backend()), used only to show an honest usual time on a whole-suite run's tile: such a run takes about
ten minutes when it finds nothing to test and well over an hour when it tests the backend (two_typicals(), suite_time()).
Read-only, except for the one page it writes and the GitHub cache."""
import calendar
import collections
import functools
import hashlib
import html
import json
import os
import re
import sqlite3
import sys
import time

if __name__ == "__main__" and os.environ.get("NOSTROMO_BUILD_TRAIN_LIVE_OPT_IN") != "1":
    print("This command is part of the historical build system. "
          "Use sandbox/WALKTHROUGH.md for the offline example.", file=sys.stderr)
    raise SystemExit(78)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
# Who is a guest, and what became of each of the guest arm's standard checks: ONE definition, in train/lib/guests.py,
# shared with the planner of a guest's own rows and the watchdog. The names are used below as they always were.
from guests import (NOT_KNOWN, HOLD_LABEL, FLEET, fleet_authors, author_kind,                       # noqa: E402,F401
                    ARM_WORKER, RED_ON_MAIN, ARM_MAX, ARM_FILE, CARGO_MARK, MAIN_NOTE, RED_MAX,
                    short_key, cargo_blocked, arm_result, known_red, read_known, arm_at_head, read_arm)

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
DOCS_ERE = os.environ.get('TRAIN_DOCS_ERE', os.path.join(RR, 'docs-at-once.ere'))    # THE pattern for a documentation file: one shared file, never copied here
CACHE = os.environ.get('TRAIN_V3_CACHE', STATE)      # where the GitHub cache (pr-changes.json) is kept; a trial points it at a scratch folder
CORES = 48   # the fallback only: gather() reads the host's own count (kv host.cores.<host>, from rowscan) each round, 21 Dec 2026


def host_cores(c, host, default):
    """The core count the host itself last reported (rowscan's HOST line, kept by evlog), or default when none is kept."""
    try:
        r = c.execute("select value from kv where key=?", ('host.cores.' + host,)).fetchone()
        n = int(r[0]) if r else 0
    except (sqlite3.Error, ValueError, TypeError):
        n = 0
    return n if n > 0 else default
SHOWN_HOSTS = ('worker_b',)   # worker_a is stopped and no longer used: not shown since 15 Dec 2026 (the Captain)
ALL_SLOTS = {'worker_a': 'h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e'.split(),
             'worker_b': 'l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g 2h 2i 2j 2k 2l 2m 2n 2o 2p 2q 2r 2s 2t 2u 2v 2w 2x 2y 2z 4a 4b 4c 4d 4e 4f 4g 4h 4i 4j 4k 4l 4m 4n 4o 4p 4q 4r 4s 4t 4u'.split()}   # train/sched/pick.py I1, I2
SLOTS = {h: list(ALL_SLOTS[h]) for h in SHOWN_HOSTS}


def kept_slots(retired_text, shown=None):
    """Pure. rr/SLOTS-RETIRED's text (L6: slot names the launcher no longer picks, '#' comments) -> {host: slots still in use}."""
    gone = set()
    for line in (retired_text or '').splitlines():
        gone.update(line.split('#', 1)[0].split())
    return {h: [x for x in ALL_SLOTS[h] if x not in gone] for h in (shown if shown is not None else SHOWN_HOSTS)}


def last_decision(path, back=400000):
    """The newest complete decision line that carries loads (the file is appended about three times a second)."""
    try:
        with open(path, 'rb') as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - back))
            lines = fh.read().decode('utf-8', 'replace').split('\n')
    except OSError:
        return None, []
    last, starts = None, []
    for ln in lines[1:]:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if r.get('loads'):
            last = r
        for h_, x_ in (r.get('psi') or {}).items():      # a decision reads only the hosts it may use: keep each host's newest reading
            if x_:
                LAST_PSI[h_] = (r.get('t', 0), x_)
        if r.get('rc') == 0:
            starts.append(r)
        if (r.get('reason') or '').startswith('HOLD: PACE'):
            LAST_PACE[0] = r
    return last, starts


LAST_PSI = {}                # host -> (epoch, [cpu 10 s, cpu 60 s, io 10 s]) from the newest decision that read that host
LAST_PACE = [None]          # the newest pacing refusal seen in the decision log's tail


def holding(host, v, pace, hold, waiting, now, last_start):
    """Pure. One sentence on what is holding the next start on a server.
    v: the server's figures; pace: the newest pacing refusal line (or None); last_start: epoch of the newest start here."""
    if not waiting:
        return 'Nothing is waiting, so nothing is being held back.'
    if not pace or now - pace.get('t', 0) > 30:
        return 'The scheduler has not refused a start in the last half minute: this server is free to take the next one.'
    text = pace.get('pace') or ''
    i = text.find(host + '(')
    if i < 0:
        return 'Free to take the next start; the launch at the head of the queue is being offered a slot.'
    j = text.find(' interim', i + 1)
    part = text[i:j if j > 0 else len(text)]
    g = re.search(r'in the last (\d+)s', part)
    over = re.search(r'load5 ([0-9.]+) \+ (.*?) = ([0-9.]+) over hold', part)
    out = []
    if g and last_start and now - last_start >= int(g.group(1)) and not over:
        return 'The gap after the last start has passed: this server can take the next start now.'
    if g:
        gap = int(g.group(1))
        ago = (now - last_start) if last_start else None
        left = max(0, gap - ago) if ago is not None else None
        out.append('Waiting out the gap between starts: one run may start here every %s%s%s.' % (
            '2 minutes' if gap == 120 else '%d seconds' % gap, (' (the last started %.0f s ago' % ago) if ago is not None else '',
            (', so the next can start in about %.0f s)' % left) if left is not None else (')' if ago is not None else '')))
    if over:
        out.append('%soad budget is full: 5-minute load %.0f plus %.0f points set aside for runs just started is over the limit of %.0f.' % (
            'Also, the l' if g else 'The l', float(over.group(1)), float(over.group(3)) - float(over.group(1)), hold))
    return ' '.join(out) or 'Held by the scheduler\'s pacing.'


def gather(now=None):
    now = now or time.time()
    d = {'now': now, 'hosts': {}, 'hold': 90.0}
    try:
        d['hold'] = float(open(os.path.join(RR, 'LOAD-HOLD')).read().split()[0])
    except (OSError, ValueError, IndexError):
        pass
    global SLOTS
    try:
        SLOTS = kept_slots(open(os.path.join(RR, 'SLOTS-RETIRED')).read())
    except OSError:
        SLOTS = kept_slots('')
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True, timeout=5)
    global CORES
    CORES = host_cores(c, SHOWN_HOSTS[0], CORES)
    for host, reach, l1, l5, l15, running, queued, disk, upd in c.execute('select host, reachable, load1, load5, load15, running, queued, disk_free_gb, updated_at from hosts'):
        if host not in SHOWN_HOSTS:
            continue
        d['hosts'][host] = {'reachable': str(reach) == '1', 'load1': float(l1 or 0), 'load5': float(l5 or 0), 'load15': float(l15 or 0), 'disk_free_gb': float(disk or 0),
                            'age': now - int(upd or 0), 'slots': {}, 'placed_waiting': int(queued or 0)}
    for host, slot, tag, pr, kind, s in c.execute("select host, slot, tag, pr, kind, started_at from rows where state='running'"):
        if host in d['hosts']:
            d['hosts'][host]['slots'][slot] = {'tag': tag or '', 'pr': pr, 'kind': kind or '', 'mins': (now - int(s)) / 60.0 if s else None}
    st = c.execute("select host, cast(started_at as integer) from rows where started_at is not null and cast(started_at as integer) > ?", (int(now) - 900,)).fetchall()
    c.close()
    last, _ = last_decision(os.path.join(STATE, 'sched-decisions.jsonl'))
    d['engine_age'] = (now - last['t']) if last else None
    for h, v in d['hosts'].items():
        p = (LAST_PSI.get(h) or (0, []))[1] if now - (LAST_PSI.get(h) or (0, []))[0] <= 120 else []
        v['cpu10'], v['cpu60'], v['io10'] = (list(p) + [None, None, None])[:3]
    mh, mrows = read_mem()
    for h, v in d['hosts'].items():
        v['mem'] = mh if (mh and h == 'worker_b' and now - (mh['t'] or 0) <= 300) else None
        for r in v['slots'].values():
            r['mem_g'] = mrows.get(r['tag']) if v['mem'] else None
    d['starts_15m'] = collections.Counter(h for h, t in st)          # from the event store: rows that began in the last 15 minutes
    d['last_start'] = {}
    for h, t in st:
        d['last_start'][h] = max(t, d['last_start'].get(h, 0))
    d['last_start_age'] = (now - max(t for h, t in st)) if st else None
    w = collections.defaultdict(list)
    try:
        for ln in open(os.path.join(RR, 'slotpick-waiters.tsv'), errors='replace'):
            hint, rest = ln.split('|', 1)
            f = rest.rstrip('\n').split('\t')
            if now - int(f[3]) <= 180:
                w[int(f[1])].append((now - int(f[2])) / 60.0)
    except (OSError, ValueError, IndexError):
        pass
    d['waiting'] = {k: (len(v), max(v)) for k, v in sorted(w.items())}
    d['engine'] = (open(os.path.join(RR, 'SCHED-V3-ON')).read()[:12] if os.path.exists(os.path.join(RR, 'SCHED-V3-ON')) else None)
    d['prtrack'] = read_prtrack(now)
    enrich(d, now)
    return d


# ---------------------------------------------------------------------------------------------------------------------
# What a row is, in words. A row's launch file (rr/launch/<tag>.json) carries the scripts or test steps it was given.
NAMES = {'check-tests-lane': 'Whole-crate tests for this change', 'check-tests-lane+--self-test': 'Test-suite self-test', 'check-bin-target-tests': 'Binary target tests',
         'check-vector-security-suites': 'Vector security suites', 'check-consumer-workspaces-test': 'Consumer workspaces tests',
         'check-consumer-workspaces-compile': 'Consumer workspaces compile', 'check-integration-targets-compile': 'Integration targets compile',
         'check-full-surface-classification': 'Full-surface classification', 'governance-safety-battery': 'Governance safety battery'}
KINDS = {'cover': 'Automatic check', 'lane': 'Lane check', 'gated': 'Feature-gated tests', 'union': 'Merged-result check', 'other': 'Other'}


LANE_CODES = {'tl': 'Whole-crate tests for this change', 'cl': 'Clippy (lint)', 'fc': 'Format and clippy', 't': 'Tests', 'c': 'Chat tests', 'ch': 'Chat checks'}


def clean(tok):
    """Pure. One launch-argument token as a script or step name: drops shell escapes, a step's command after '|', and
    a '+argument' suffix. -> (name, suffix)."""
    tok = re.split(r'\\?\|', tok or '')[0].rstrip('\\')
    base, _, extra = tok.partition('+')
    return base.rstrip('\\'), extra


def nice(name):
    """Pure. A script or step name as words: 'scripts/check-no-system-openssl.sh' -> 'No system openssl'."""
    base, extra = clean(name)
    n = re.sub(r'^(scripts/|Documentation/|T:)', '', base)
    n = re.sub(r'\.(sh|py)$', '', n)
    if n == 'check-tests-lane' and 'self-test' in extra:
        return 'Test-suite self-test'
    if n in NAMES:
        return NAMES[n]
    n = re.sub(r'^(check|test)-', '', n).replace('-', ' ').replace('_', ' ').strip()
    return (n[:1].upper() + n[1:]) if n else ''


def code_words(stem):
    """Pure. A lane row's sort from its tag when nothing better is known: 'l3tl15958' -> 'Full test suite'."""
    k = type_key(stem)
    if k in LANE_CODES:
        return LANE_CODES[k]
    if re.match(r'^g\d+x$', k):
        return 'Script gates'
    if k in ('crall', 'crcon') or (stem or '').startswith(('crall', 'crcon')):
        return 'RELEASE FULL RUN (whole suite, on the cut tip)'
    if k.startswith('cover'):
        return 'Automatic check'
    if k == 'gated':
        return 'Feature-gated tests'
    return 'Lane check'


def what_of(args, steps, kind, stem=''):
    """Pure. -> (headline, number of checks given or None, number done) from a row's launch arguments and steps so far."""
    parts = [x for x in (args or '').split() if x.startswith('scripts/') or x.startswith('T:')]
    try:
        done = json.loads(steps or '[]')
    except ValueError:
        done = []
    names = [nice(x) for x in parts] or [nice(x[1]) for x in done]
    names = [x for x in names if x]
    if not names:
        return (KINDS[kind] if kind in ('union', 'gated', 'cover') or not stem else code_words(stem)), None, len(done)
    head = names[0] if len(names) == 1 else '%s + %d more' % (names[0], len(names) - 1)
    return head, (len(parts) or None), len(done)


def type_key(stem):
    """Pure. Rows of the same sort share a key: 'l3tl15958' -> 'tl', 'cover15662gf384' -> 'cover:gf384', 'gated85871n' -> 'gated'."""
    m = re.match(r'^cover\d+(g[0-9a-f]{4})', stem or '')
    if m:
        return 'cover:' + m.group(1)
    m = re.match(r'^l\d([a-z]+(?:\d+x)?)\d{4,6}', stem or '')         # digits belong to the code only before an 'x' (g93x)
    if m:
        return m.group(1)
    m = re.match(r'^([a-z]+)\d', stem or '')
    return m.group(1) if m else (stem or '')


def steady_sort(key):
    """Pure. Is a "usual time" meaningful for this sort of row? Yes where the same work runs each time (the whole-crate
    run, an automatic check of one named gate, feature-gated tests, the merged-result check, clippy). No for a lane's
    script-gate and test rows, whose list of checks differs from change to change: on 8 Dec a 38-minute row of six
    checks was flagged "long" against a "usual" of one minute taken from other changes' shorter lists."""
    return key in ('tl', 'gated', 'cl', 'fc', 'tg') or key.startswith('cover:') or key.startswith('union')


def lane_of(tag):
    m = re.match(r'^l(\d)', tag or '')
    return ('lane %s' % m.group(1)) if m else ('automatic' if (tag or '').startswith('cover') else '')


def release_marks():
    """-> (change numbers, tag prefixes) named in the release class file."""
    nums, tags = set(), []
    try:
        for ln in open(os.path.join(RR, 'class-release.txt'), errors='replace'):
            for tok in ln.split('#', 1)[0].split():
                if tok.isdigit():
                    nums.add(tok)
                elif tok.startswith('tag:'):
                    tags.append(tok[4:])
    except OSError:
        pass
    return nums, tags


def class_note(comment):
    """Pure. A short label from a class-1 line's own comment, so the page says what the line says and never names a
    release the line does not (the Captain, 10 Dec 13:26: #86182 is NOT in 39, though its line is class 1). -> e.g.
    'next release', '39 pre-cut', 'main-red fix', 'release 39', or '' when the comment names none of these."""
    c = comment or ''
    m = re.search(r'\b(\d{2,3}) pre-cut\b', c)
    if m:
        return '%s pre-cut' % m.group(1)
    if re.search(r'\bnext release\b', c, re.I):
        return 'next release'
    if re.search(r'\bmain[- ]red\b', c, re.I):
        return 'main-red fix'
    m = re.search(r'\b(?:release|rides|in)\s+(\d{2,3})\b', c)
    return ('release %s' % m.group(1)) if m else ''


def release_notes(path=None):
    """-> {change number or 'tag:<prefix>': class_note(its line's comment)} from the release class file; {} when unread."""
    out = {}
    try:
        for ln in open(path or os.path.join(RR, 'class-release.txt'), errors='replace'):
            body, _, com = ln.partition('#')
            for tok in body.split():
                if tok.isdigit() or tok.startswith('tag:'):
                    out[tok] = class_note(com)
    except OSError:
        pass
    return out


# ---------------------------------------------------------------------------------------------------------------------
# The changes themselves: what each one is for, which release it is headed for, what kind of work it is, and where the
# open ones stand. Titles, descriptions and branch names come from ONE paginated GitHub read at most every ten minutes
# (kept in <cache>/pr-changes.json); everything else from the event store. All of it is other people's text: it is data,
# and page() escapes every piece of it.
MAIN = 'main'
AGENTS = 'integration/ExampleOrg-agents'
META_FILE = 'pr-changes.json'                  # the GitHub cache; the page's earlier cache, pr-meta.json, had no file lists and is only ever read
GQL = '''query($cursor: String) { repository(owner: "ExampleOrg", name: "sample_project") { pullRequests(states: OPEN, first: 40, after: $cursor) {
  pageInfo { hasNextPage endCursor }
  nodes { number title body isDraft mergeable baseRefName headRefName createdAt isCrossRepository changedFiles author { login __typename }
          labels(first: 20) { nodes { name } } files(first: 100) { nodes { path } } } } } }'''
_META = {'key': None, 'cur': None}       # the cache file as last parsed, so a 5 s page build does not parse it again
_ASK = {'beside': False, 'thread': None, 'got': None}      # the listing takes most of a minute: the page's loop reads it beside the page (main() sets 'beside')


def release_number(state=None, rr=None):
    """-> the number of the release now being cut, as text, or None when nothing says. In order: the first number in
    <state>/NEXT-RELEASE; else the number most often written after 'rides ' in rr/class-release.txt."""
    try:
        m = re.search(r'\d+', open(os.path.join(state or STATE, 'NEXT-RELEASE'), errors='replace').read())
        if m:
            return m.group(0)
    except OSError:
        pass
    try:
        seen = collections.Counter(re.findall(r'\brides\s+(\d+)', open(os.path.join(rr or RR, 'class-release.txt'), errors='replace').read()))
    except OSError:
        return None
    return seen.most_common(1)[0][0] if seen else None


def rel_name(relno, word='release'):
    """Pure. 'release 39', or 'release' when the number is not known."""
    return '%s %s' % (word, relno) if relno else word


def parse_listing(text):
    """Pure. One page of GitHub's GraphQL answer to GQL -> ([one dict for each change], the cursor of the next page or
    None). The dicts are in the form pr_meta() keeps: 'n', 't', 'b' (the first 6000 characters of the description),
    'base', 'head', 'draft', 'created' (GitHub's text), 'labels', 'user', 'own' (False = the branch is in a fork),
    'mergeable' (GitHub's word), 'files' (the paths it listed, at most 100) and 'nfiles' (how many files it says the
    change touches). A robot's login is written as REST writes it, 'dependabot[bot]' (GraphQL drops the '[bot]').
    Raises ValueError when the answer is not a listing or carries an error."""
    d = json.loads(text)
    if not isinstance(d, dict) or d.get('errors'):
        raise ValueError('GitHub answered with an error')
    try:
        prs = d['data']['repository']['pullRequests']
        nodes, info = prs['nodes'], prs['pageInfo']
    except (KeyError, TypeError):
        raise ValueError('not a listing')
    out = []
    for n in nodes or []:
        if not isinstance(n, dict) or not n.get('number'):
            continue
        who = n.get('author') or {}
        login = who.get('login') or ''
        files = [x.get('path') for x in ((n.get('files') or {}).get('nodes') or []) if isinstance(x, dict) and x.get('path')]
        out.append({'n': n['number'], 't': n.get('title') or '', 'b': (n.get('body') or '')[:6000], 'base': n.get('baseRefName') or '', 'head': n.get('headRefName') or '',
                    'draft': bool(n.get('isDraft')), 'created': n.get('createdAt') or '', 'labels': [x.get('name') for x in ((n.get('labels') or {}).get('nodes') or []) if isinstance(x, dict) and x.get('name')],
                    'user': (login + '[bot]') if (login and who.get('__typename') == 'Bot' and not login.endswith('[bot]')) else login, 'own': not n.get('isCrossRepository'),
                    'mergeable': n.get('mergeable') or '', 'files': files, 'nfiles': n.get('changedFiles') if isinstance(n.get('changedFiles'), int) else None})
    return out, (info.get('endCursor') if (info or {}).get('hasNextPage') else None)


def ask_github(cursor=None):
    """One GraphQL request for one page of the open changes -> its text, or None when GitHub did not answer."""
    import subprocess
    try:
        p = subprocess.run(['gh', 'api', 'graphql', '-f', 'query=' + GQL] + (['-f', 'cursor=' + cursor] if cursor else []), capture_output=True, text=True, timeout=60)
    except Exception:                                   # noqa: BLE001  (a view must not stop on a failed read)
        return None
    return p.stdout if p.returncode == 0 else None


def fetch_meta(ask=None):
    """ONE batched read of the open pull requests, 40 a page (about 11 requests for 413 changes) -> [dict per change]
    (see parse_listing), or None when any page did not answer: a part of the listing is never used as the whole."""
    out, cursor = [], None
    for _ in range(100):                                # 4,000 open changes: a bound, not an expectation
        text = (ask or ask_github)(cursor)
        if not text:
            return None
        try:
            rows, cursor = parse_listing(text)
        except ValueError:
            return None
        out += rows
        if not cursor:
            return out or None
    return None


def keep_body(body, limit=600):
    """Pure. The part of a description worth keeping in the cache, about 600 characters: its "In plain English"
    paragraph when it has one (most here do), else its start. HTML comments (templates' hints) are dropped first."""
    s = re.sub(r'<!--.*?(-->|$)', ' ', (body or '').replace('\r', ''), flags=re.S)
    m = PLAIN.search(s)
    return (s[m.start():] if m else s.strip())[:limit]


def pr_meta(now, every=600):
    """What GitHub says of the open changes, read at most every ten minutes and kept in <cache>/pr-changes.json between
    reads. -> {'at': when last asked, 'ok': when GitHub last answered (0 = never), 'p': {number as text: {'t' title, 'b'
    the kept part of the description, 'base', 'head' (its own branch), 'draft', 'created' (epoch), 'labels', 'user', 'own'
    (False = the branch is in someone's fork), 'm' (GitHub's word on whether it merges cleanly), 'files' (the paths the
    change touches, as far as GitHub listed them; None = never read) and 'nfiles' (how many it touches), 'seen' (the
    read that last listed it)}}}. A change no longer listed is kept for a week (its runs may still be on a slot). A
    failed read keeps what there is and asks again in two minutes. With no cache of this name yet, the page's earlier
    one (pr-meta.json, which has no file lists) is read once so titles are there while the first read is made."""
    path = os.path.join(CACHE, META_FILE)
    try:
        key = os.stat(path).st_mtime_ns
    except OSError:
        key = None
    cur = _META['cur'] if (_META['cur'] is not None and _META['key'] == key) else None
    if cur is None:
        try:
            cur = json.load(open(path))
            if not isinstance(cur.get('p'), dict):
                raise ValueError('not a cache')
        except (OSError, ValueError, AttributeError):
            cur = {'at': 0, 'ok': 0, 'p': {}}
            if key is None:                             # no cache of the new name: the old one's titles, and a read at once
                try:
                    was = json.load(open(os.path.join(CACHE, 'pr-meta.json')))
                    if isinstance(was.get('p'), dict):
                        cur = {'at': 0, 'ok': was.get('ok') or 0, 'p': was['p']}
                except (OSError, ValueError, AttributeError):
                    pass
        _META.update(key=key, cur=cur)
    if now - cur.get('at', 0) > every:
        if _ASK['beside']:                              # the page is not kept waiting: it is built from what there is until the answer is in
            if _ASK['thread'] is None:
                def ask():
                    try:
                        _ASK['got'] = fetch_meta() or False
                    except Exception:                   # noqa: BLE001  (a failed read is "GitHub did not answer")
                        _ASK['got'] = False
                import threading
                _ASK.update(got=None, thread=threading.Thread(target=ask, daemon=True))
                _ASK['thread'].start()
                return cur
            if _ASK['got'] is None:
                return cur
            got = _ASK['got']
            _ASK.update(thread=None, got=None)
        else:
            got = fetch_meta()
        if not got:
            cur['at'] = now - every + 120            # in memory only: the next round in this process waits two minutes
            return cur
        p = {n: v for n, v in cur['p'].items() if now - v.get('seen', 0) < 7 * 86400}
        for r in got:
            try:
                created = calendar.timegm(time.strptime(r.get('created') or '', '%Y-%m-%dT%H:%M:%SZ'))
            except ValueError:
                created = None
            p[str(r['n'])] = {'t': r.get('t') or '', 'b': keep_body(r.get('b')), 'base': r.get('base') or '', 'head': r.get('head') or '', 'draft': bool(r.get('draft')),
                              'created': created, 'labels': r.get('labels') or [], 'user': r.get('user') or '', 'own': r.get('own') is not False, 'seen': now,
                              'm': r.get('mergeable') or '', 'files': r['files'] if isinstance(r.get('files'), list) else None, 'nfiles': r.get('nfiles')}
        cur = {'at': now, 'ok': now, 'p': p}
        try:
            with open(path + '.tmp', 'w') as fh:
                json.dump(cur, fh)
            os.replace(path + '.tmp', path)
            _META.update(key=os.stat(path).st_mtime_ns, cur=cur)
        except OSError:
            _META.update(key=key, cur=cur)
        try:                                            # the old titles file, in its old form, for anything that still reads it
            old = os.path.join(CACHE, 'pr-titles.json')
            t = dict(old_titles(), **{n: v['t'] for n, v in p.items()})
            with open(old + '.tmp', 'w') as fh:
                json.dump({'at': now, 't': t}, fh)
            os.replace(old + '.tmp', old)
        except OSError:
            pass
    return cur


def old_titles():
    """The titles the page kept before its GitHub cache (<state>/pr-titles.json), read only: a fallback while GitHub has not
    answered the new read yet."""
    try:
        return json.load(open(os.path.join(STATE, 'pr-titles.json'))).get('t') or {}
    except (OSError, ValueError, AttributeError):
        return {}


def heads_index(known):
    """Pure. {branch name: the open change whose own branch it is}. A branch in a fork is left out (a fork's 'main' is
    not our main), and so are main and the agents branch themselves."""
    out = {}
    for n in sorted(known, key=lambda x: (len(x), x)):
        v = known[n]
        if v.get('open') and v.get('own', True) and v.get('head') and v['head'] not in (MAIN, AGENTS):
            out.setdefault(v['head'], n)
    return out


def stack_bottom(pr, known, heads=None):
    """Pure. Follow a stack of changes down to the branch its bottom change targets. A change whose base is another open
    change's branch inherits that change's target.
    known: {number as text: {'base': the branch it targets, 'head': its own branch, 'open': bool, 'own': bool}}.
    -> (branch, [the changes under it, nearest first], why). why: 'ok' (branch is main or the agents branch); 'missing'
    (the stack ends on a branch no open change owns: branch is that branch); 'loop' and 'unknown' (branch is None)."""
    pr = str(pr)
    heads = heads_index(known) if heads is None else heads
    base = (known.get(pr) or {}).get('base')
    if not base:
        return None, [], 'unknown'
    seen, via = {pr}, []
    while base not in (MAIN, AGENTS):
        par = heads.get(base)
        if par is None:
            return base, via, 'missing'
        if par in seen:
            return None, via, 'loop'
        seen.add(par)
        via.append(par)
        base = (known.get(par) or {}).get('base')
        if not base:
            return None, via, 'unknown'
    return base, via, 'ok'


TOOLING = 'Build and test tooling'
PREFIX_WORDS = {'feat': 'New feature', 'feature': 'New feature', 'fix': 'Bug fix', 'test': 'Tests', 'tests': 'Tests', 'docs': 'Documentation', 'doc': 'Documentation',
                'perf': 'Speed-up', 'build': TOOLING, 'chore': TOOLING, 'ci': TOOLING, 'check': TOOLING}
TOOL_NAMES = {'build-train', 'buildtrain', 'tests-lane', 'check-tests-lane', 'train', 'ci', 'gate', 'gates', 'autocover', 'signer'}
TOOL_ANYWHERE = re.compile(r'(?<![\w-])(build-train|buildtrain|check-tests-lane|tests-lane|autocover)(?![\w-])', re.I)
TITLE = re.compile(r'^\s*([A-Za-z][\w-]*)\s*(?:\(([^)]*)\))?!?:\s+(.*)$', re.S)
STEP = re.compile(r'\bS\d{1,2}\.\d{1,2}[a-z]?\d?(?:\s?\([a-z]\))?(?:\s+slice\s+[A-Za-z0-9-]+)?|\[\s*[A-Z]\d{1,3}(?:\s*,\s*[A-Z]\d{1,3})*\s*\]')
PLAIN = re.compile(r'in plain english[\s:*_,.-]{1,6}', re.I)


def split_title(title):
    """Pure. 'feat(chat): words' -> ('feat', 'chat', 'words'); a title with no such prefix -> ('', '', title)."""
    m = TITLE.match(title or '')
    if not m:
        return '', '', (title or '').strip()
    return m.group(1).lower(), (m.group(2) or '').strip(), m.group(3).strip()


def is_tooling(title):
    """Pure. Does the title say the change is to the build train or the test tooling? Its prefix is build, ci or check
    (not a dependency update); or its prefix, its scope or its lead before the first colon names the tooling; or one of
    the tooling's unmistakable names (build-train, tests-lane, autocover ...) is anywhere in it. The short words (train,
    ci, gate, signer) count only in the lead: "train of thought" in a product title is not the build train."""
    prefix, scope, _ = split_title(title)
    if is_deps(title):
        return False
    if prefix in ('build', 'ci', 'check'):
        return True
    lead = (prefix + ' ' + scope) if prefix else (title or '').split(':', 1)[0] if ':' in (title or '') else ''
    if set(re.split(r'[^a-z0-9-]+', lead.lower())) & TOOL_NAMES:
        return True
    return bool(TOOL_ANYWHERE.search(title or ''))


def is_deps(title):
    """Pure. A dependency update: scope deps or deps-dev, or a robot's 'Bump x from 1 to 2'."""
    prefix, scope, rest = split_title(title)
    return scope.lower() in ('deps', 'deps-dev', 'dependencies') or bool(re.match(r'^bump\s+\S+\s+from\s', rest, re.I))


def plan_step(title):
    """Pure. The master-plan step a title carries ('S14.15 slice 3', 'A20, B17'), or ''. A step id is S, a number, a dot
    and a number (so 'S3 bucket' is not one), or a bracketed list of letter-number ids."""
    m = STEP.search(title or '')
    return re.sub(r'\s+', ' ', m.group(0).strip('[] ')) if m else ''


def plain_title(title):
    """Pure. A title with its conventional prefix turned into words: 'feat(chat): x' -> 'New feature in chat: x'."""
    prefix, scope, rest = split_title(title)
    if not prefix:
        return rest
    words = PREFIX_WORDS.get(prefix)
    if words is None:
        if prefix not in TOOL_NAMES:
            return (title or '').strip()                # not a prefix we know: leave the title as written
        words, scope = TOOLING, (scope or prefix)
    return '%s%s: %s' % (words, (' in %s' % scope) if scope else '', rest)


KIND_CHIP = {'plan': 'plan', 'fix': 'fix', 'tool': 'tooling', 'other': 'other', 'unknown': 'not known'}
KIND_NAME = {'plan': 'master plan', 'fix': 'bug fix for the next release', 'tool': 'build train or test tooling', 'other': 'other', 'unknown': 'not known'}


@functools.lru_cache(maxsize=8192)       # asked for every open change on every build; titles change at most every ten minutes
def kind_of(title, bottom, relno=None):
    """Pure. THE rule for what kind of work a change is, from its title and from the branch its stack ends on.
    -> (key, words). In order of precedence:
      tool   the title says build train or test tooling (is_tooling)
      plan   the title carries a master-plan step id, or the stack ends on the agents branch
      fix    the prefix is fix and the stack ends on main
      other  everything else (said in words: documentation, a dependency update, a feature with no plan step ...)
    'unknown' only when there is no title to read and the branch does not settle it."""
    prefix, scope, _ = split_title(title)
    if title and is_tooling(title):
        return 'tool', 'Build train or test tooling: neither the plan nor a product fix'
    step = plan_step(title)
    if step or bottom == AGENTS:
        why = ('step%s %s' % ('s' if ',' in step else '', step)) if step else 'it targets the agents and chat branch'
        return 'plan', 'Part of the master plan (%s)%s' % (why, ': a fix inside master-plan work' if prefix == 'fix' else '')
    if not title:
        return 'unknown', 'Not known: no title has been read for this change'
    if prefix == 'fix' and bottom == MAIN:
        return 'fix', 'Bug fix for the next release%s' % ((' (%s)' % relno) if relno else '')
    if is_deps(title):
        return 'other', 'Other: a dependency update'
    what = {'docs': 'documentation', 'doc': 'documentation', 'test': 'tests', 'tests': 'tests', 'perf': 'a speed-up', 'chore': 'housekeeping',
            'feat': 'a new feature with no plan step in its title', 'feature': 'a new feature with no plan step in its title',
            'fix': 'a bug fix, but the branch it targets is not main' if bottom else 'a bug fix; the branch its stack ends on is not known'}.get(prefix)
    return 'other', 'Other: %s' % (what or 'not a plan step, a bug fix for the next release or tooling')


def release_words(bottom, why, via, in_release, relno):
    """Pure. Which release a change is headed for, in words, from the branch its stack ends on."""
    if in_release:
        return ('release %s: it is in the release being cut and goes to the front of the queue' % relno) if relno else 'the release being cut: it goes to the front of the queue'
    under = (' (stacked on #%s)' % via[0]) if via else ''
    if why == 'ok' and bottom == MAIN:
        return ('the next release, %s (cut from main)' % relno if relno else 'the next release (cut from main; its number is not known)') + under
    if why == 'ok' and bottom == AGENTS:
        return 'the agents and chat work (Program B); it reaches a release when that branch is merged to main' + under
    if why == 'missing':
        return 'not known: it targets the branch %s, which is not main or the agents branch and is no open change\'s own branch' % bottom
    if why == 'loop':
        return 'not known: its stack of changes leads back to itself'
    return 'not known'


@functools.lru_cache(maxsize=2048)
def describe(body, limit=240):
    """Pure. The first one or two plain sentences of a description with the markdown taken off, at most about `limit`
    characters; '' when there is none. Its "In plain English" paragraph is used when it has one. The result is still
    someone else's text: page() escapes it."""
    s = (body or '').replace('\r', '')
    s = re.sub(r'<!--.*?(-->|$)', ' ', s, flags=re.S)                     # HTML comments (templates' hints)
    s = re.sub(r'```.*?(```|$)', ' ', s, flags=re.S)                      # code fences
    m = PLAIN.search(s)
    if m:
        s = re.split(r'\n\s*\n', s[m.end():], maxsplit=1)[0]
    keep = []
    for ln in s.split('\n'):
        t = ln.strip()
        if not t or re.match(r'^#{1,6}(\s|$)', t) or re.match(r'^[-*+]\s*\[[ xX]\]', t) or t.startswith('|') or re.match(r'^[-=*_ ]{3,}$', t):
            continue                                                       # blank, heading, checkbox line, table row, rule
        t = re.sub(r'^(?:[-*+]|\d+[.)])\s+', '', t)                        # a bullet's mark
        keep.append(re.sub(r'^>\s*', '', t))
    s = ' '.join(keep)
    s = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', s)                            # images
    s = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', s)                         # links keep their words
    s = re.sub(r'\*\*|__|~~|[*`]', '', s)                                   # emphasis and code marks
    s = re.sub(r'\s+', ' ', s).strip()
    if not s:
        return ''
    parts = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"\'(#])', s)
    out = parts[0]
    if len(parts) > 1 and len(out) + 1 + len(parts[1]) <= limit:
        out += ' ' + parts[1]
    if len(out) > limit:
        out = out[:limit].rsplit(' ', 1)[0].rstrip(',;:') + ' ...'
    return out


# What a change touches, from the paths GitHub lists for it. Two questions, both answered True, False or None (not
# known): is it documentation only, and does it touch the backend. A change whose files are not fully known (GitHub lists
# at most 100, or never listed any) is not known for both, unless the part that IS listed settles it: one listed path
# in the backend proves it touches the backend, and one listed path that is not documentation proves it is not
# documentation only. A part of a list never proves "documentation only" or "does not touch the backend".
#   Documentation: every path matches THE one shared pattern, read from rr/docs-at-once.ere (one line, an extended
#   regular expression; the signer and the merge loop use the same file). It is never copied into this program: with no
#   pattern to read, nothing on the page claims "documentation".
#   Backend: this is the page's own reading, for a time estimate only. The tests-lane script decides for real what a run
#   has to test.
BACKEND = re.compile(r'^backend/(?:crates/[^/]+/.|migrations/.|Cargo\.(?:toml|lock)$)|\.sql$')
DOCS_NOTE = 'Tests: documentation checks only. This change needs no run on a build machine; it is checked in seconds and merged when signed (the owner\'s rule of 9 Dec).'
DOCS_RUN = 'started before the documentation rule, or by hand'


def files_known(files, total):
    """Pure. Are these ALL the paths the change touches? A list of at least one path, and GitHub's own count of the
    change's files is no more than the list (it lists at most 100; a count that is missing proves nothing)."""
    return isinstance(files, list) and bool(files) and isinstance(total, int) and not isinstance(total, bool) and total <= len(files)


def docs_pattern(text):
    """Pure. The shared file's text -> the compiled pattern, or None when there is none to use: an empty file, a
    pattern that does not compile, or one written with a POSIX class ('[[:alpha:]]'), which this language would read
    as something else. The first line that is not blank is the pattern."""
    line = next((ln.strip() for ln in (text or '').split('\n') if ln.strip()), '')
    if not line or '[:' in line:
        return None
    try:
        return re.compile(line)
    except re.error:
        return None


def docs_only(files, total, pattern):
    """Pure. Is the change documentation only: is every path it touches matched by the shared pattern? -> True, False,
    or None when the pattern is not known or the files are not fully known (a list cut short says False when a path in
    it is not documentation, and otherwise proves nothing)."""
    if pattern is None or not isinstance(files, list) or not files:
        return None
    if not all(pattern.search(str(x)) is not None for x in files):
        return False
    return True if files_known(files, total) else None


def touches_backend(files, total):
    """Pure. Does the change touch the backend: any path under backend/crates/<name>/ or backend/migrations/, any path
    ending .sql, backend/Cargo.toml or backend/Cargo.lock? -> True, False, or None when its files are not fully known
    (a list cut short says True when a path in it is in the backend, and otherwise proves nothing)."""
    if not isinstance(files, list) or not files:
        return None
    if any(BACKEND.search(str(x)) is not None for x in files):
        return True
    return False if files_known(files, total) else None


_ERE = {'key': None, 'v': None}          # the shared pattern as last compiled: read again only when the file changes
_TOUCH = {'key': None, 'v': {}}          # each change's two answers, worked out again only when GitHub's listing or the pattern changes


def read_docs_pattern(path=None):
    """The shared documentation pattern (docs_pattern()) from rr/docs-at-once.ere, or the file $TRAIN_DOCS_ERE names
    -> (the compiled pattern or None, a key that changes when the file does). At most 4 KB is read."""
    path = path or DOCS_ERE
    try:
        st = os.stat(path)
        key = (path, st.st_mtime_ns, st.st_size)
        if _ERE['key'] != key:
            with open(path, 'rb') as fh:
                _ERE.update(key=key, v=docs_pattern(fh.read(4096).decode('utf-8', 'replace')))
        return _ERE['v'], key
    except OSError:
        return None, None


def touches(meta, pattern, key=None):
    """What every change in the GitHub cache touches -> {number as text: (documentation only, touches the backend)}.
    Kept between page builds: worked out again only when the cache holds a new listing or the pattern changed (`key`)."""
    k = (id(meta.get('p')), meta.get('ok'), len(meta.get('p') or ()), key)
    if _TOUCH['key'] != k:
        _TOUCH.update(key=k, v={n: (docs_only(v.get('files'), v.get('nfiles'), pattern), touches_backend(v.get('files'), v.get('nfiles'))) for n, v in (meta.get('p') or {}).items()})
    return _TOUCH['v']


# The usual time of a whole-suite run ("Whole-crate tests for this change", one check: check-tests-lane). Such runs come
# in two sorts: one that finds little or nothing to test ends in about ten minutes, one that tests the backend takes
# well over an hour. One "usual time" for both misleads (on 9 Dec a tile said "of ~1 h 43 min" for a change to one
# documentation file; its run ended in 11 minutes). So two figures are kept, split at SUITE_SPLIT, and a tile uses the
# one for runs LIKE IT, by what its change touches.
WHOLE = NAMES['check-tests-lane']
SUITE_SPLIT = 1800
NO_BACKEND = 'nothing in the backend changed, so this run finds little or nothing to test'


def two_typicals(secs, split=SUITE_SPLIT, least=3):
    """Pure. The run times (seconds) of ended whole-suite runs -> {'short': (median, nine in ten finish by) of those that
    ended in under `split`, or None with fewer than `least` of them; 'long': the same for the rest}."""
    out = {}
    for name, part in (('short', sorted(x for x in secs if x < split)), ('long', sorted(x for x in secs if x >= split))):
        out[name] = (part[len(part) // 2], part[int(len(part) * 0.9)]) if len(part) >= least else None
    return out


def suite_time(backend, two):
    """Pure. The honest "usual time" of one whole-suite run -> {'typ': minutes or None, 'p90': minutes or None, 'both':
    (short minutes, long minutes) when both are offered, 'est': the tile's extra line, 'note': the hover note's sentence}.
    backend: does its change touch the backend (True, False, None = not known); two: two_typicals()'s answer."""
    m = lambda t: (t[0] / 60.0, t[1] / 60.0) if t else (None, None)
    (s50, s90), (l50, l90) = m((two or {}).get('short')), m((two or {}).get('long'))
    if backend is False:
        return {'typ': s50, 'p90': s90, 'both': None, 'est': NO_BACKEND,
                'note': 'Usual time for a run like it: %s. Nothing in the backend changed, so this run finds little or nothing to test.' % (('about ' + dur(s50)) if s50 else 'not known')}
    if backend is True:
        return {'typ': l50, 'p90': l90, 'both': None, 'est': '',
                'note': 'Usual time for a run like it: %s (this change touches the backend).' % (('about ' + dur(l50)) if l50 else 'not known')}
    if s50 and l50:
        return {'typ': None, 'p90': l90, 'both': (s50, l50), 'est': 'of ~%s or ~%s: what this change touches is not known' % (dur(s50), dur(l50)),
                'note': 'Usual time for a run like it: about %s or about %s. What this change touches is not known.' % (dur(s50), dur(l50))}
    return {'typ': None, 'p90': l90, 'both': None, 'est': 'what this change touches is not known', 'note': 'Usual time for a run like it: not known. What this change touches is not known.'}


def honest_time(r, like):
    """Pure. Fit one slot's run with the honest words about its time, in place -> r. r: a slot as enrich() builds it
    ('what', 'mins', 'typ', 'p90', 'long', 'info'); like: two_typicals() for whole-suite runs like this one.
    A whole-suite run gets the usual time of runs LIKE IT, by what its change touches (suite_time()); "long" stays
    measured against a full run, whatever the change touches. Any run of a documentation-only change says why it is
    there at all. Other runs are left as they are."""
    r['est'], r['both'], r['note'] = '', None, ''
    info = r.get('info') or {}
    if r.get('what') == WHOLE:
        e = suite_time(info.get('backend'), like)
        r['typ'], r['p90'], r['both'], r['est'], r['note'] = e['typ'], e['p90'], e['both'], e['est'], e['note']
        full = (like or {}).get('long')
        r['long'] = bool(full and r.get('mins') is not None and r['mins'] > 1.5 * full[1] / 60.0)
    if info.get('docs') is True:
        r['est'] = (r['est'] + ' \u00b7 ' if r['est'] else '') + DOCS_RUN
    return r


def change_info(pr, known, heads, relno, in_release, title='', author=''):
    """Pure. What the page says of one change -> {'pr', 'title', 'plain', 'for', 'release', 'kind', 'chip', 'kindwords',
    'author' (its author's login, '' when not known), 'who' (author_kind of that login), 'docs' (documentation only:
    True, False, None = not known) and 'backend' (touches the backend, likewise)}.
    known: see stack_bottom, plus 't' (title), 'b' (description), 'docs' and 'backend' (touches()) where GitHub has been
    read. pr None = a run with no change number on record."""
    if not pr:
        return {'pr': None, 'title': '', 'plain': '', 'for': '', 'kind': '', 'chip': '', 'kindwords': 'not known: this run carries no change number', 'author': '', 'who': NOT_KNOWN,
                'docs': None, 'backend': None,
                'release': ('%s: this run is in the release being cut and goes to the front of the queue' % rel_name(relno)) if in_release else 'not known'}
    v = known.get(str(pr)) or {}
    title = v.get('t') or title or ''
    bottom, via, why = stack_bottom(pr, known, heads)
    kind, words = kind_of(title, bottom if why == 'ok' else None, relno)
    named = re.search(r'\brelease[ -]?(\d{2,3})\b', title, re.I)        # a title may name a release of its own: say so, do not guess which is right
    return {'pr': str(pr), 'title': title, 'plain': plain_title(title), 'for': describe(v.get('b')) if v.get('b') is not None else None,
            'release': release_words(bottom, why, via, in_release, relno) + (('. Its title names release %s' % named.group(1)) if named and named.group(1) != relno else ''),
            'kind': kind, 'kindwords': words, 'author': author or '', 'who': author_kind(author), 'docs': v.get('docs'), 'backend': v.get('backend'),
            'chip': KIND_CHIP[kind], 'bottom': bottom if why == 'ok' else None}


# Where an open change stands. Each open change is in exactly ONE group: the first of these, top to bottom, that fits.
GROUPS = [
    ('held', 'held on purpose', 'it carries a hold label, or the signer has marked it held'),
    ('signed', 'signed, waiting to merge', 'every check passed and it is in a merge queue'),
    ('testing', 'being tested now', 'a test run for it is on a build slot'),
    ('slot', 'waiting for a build slot', 'a test run for it has been asked for and none is running yet'),
    ('draft', 'draft', 'its author has not marked it ready, and nothing is running for it'),
    ('red', 'tests failed: waiting for its author', 'the newest run of at least one check on its current commit ended red'),
    ('conflict', 'signed, but it clashes with its target', 'every check passed, but GitHub says it no longer merges cleanly: its author must rebase it'),
    ('behind', 'waiting on another change', 'it is stacked on another change\'s branch, or the merge order names a change that must go first'),
    ('idle', 'nothing running and nothing asked for', 'ready, not held, not failed, and no test run going or waiting'),
]


def status_of(f):
    """Pure. The ONE group an open change is in, from what is true of it. f: {'held', 'queued', 'running', 'waiting',
    'draft', 'red', 'conflict', 'behind'} (missing = False). The order here is the order of precedence."""
    for key, flag in (('held', 'held'), ('signed', 'queued'), ('testing', 'running'), ('slot', 'waiting'), ('draft', 'draft'), ('red', 'red'),
                      ('conflict', 'conflict'), ('behind', 'behind')):
        if f.get(flag):
            return key
    return 'idle'


def stands(o, known, facts):
    """Pure. Where ONE open change stands -> (group key, is it held on purpose). The "Changes" card counts with this and
    the "Guest changes" table words each row with it, so the two can never disagree.
    o: {'pr': int, 'base', 'draft': bool, 'labels': [..]}; known and facts: see change_summary."""
    n = o['pr']
    base = o.get('base') or (known.get(str(n)) or {}).get('base') or ''
    held = n in facts.get('held', ()) or any(HOLD_LABEL.search(str(x)) for x in (o.get('labels') or []))
    return status_of({'held': held, 'queued': n in facts.get('queued', ()), 'running': n in facts.get('running', ()), 'waiting': n in facts.get('waiting', ()),
                      'draft': bool(o.get('draft')), 'red': n in facts.get('red', ()), 'conflict': n in facts.get('conflict', ()),
                      'behind': (bool(base) and base not in (MAIN, AGENTS)) or n in facts.get('ordered', ())}), held


@functools.lru_cache(maxsize=32768)
def ended_red(steps, rc):
    """Pure. Did a run end red? A step of it failed, or it ended with an error and recorded no step."""
    try:
        st = json.loads(steps or '[]')
    except ValueError:
        st = []
    return any(x[0] != 0 for x in st if isinstance(x, list) and x) or (rc not in (0, None) and not st)


def red_at_head(rows):
    """Pure. rows: [(change, stem, steps JSON, rc, notrun, ended_at)] for runs on changes' current commits that have
    ended -> the changes whose NEWEST run of some check ended red (a later green run of the same check clears it; a run
    stopped as superseded counts for nothing)."""
    last = {}
    for pr, stem, steps, rc, notrun, ended in rows:
        if notrun:
            continue
        k = (pr, stem)
        if k in last and (ended or 0) < last[k][0]:
            continue
        last[k] = (ended or 0, ended_red(steps, rc))
    return {pr for (pr, _), (_, red) in last.items() if red}


def hour_name(t):
    """The local hour a moment falls in, as two digits ('13')."""
    try:
        from zoneinfo import ZoneInfo
        import datetime
        return datetime.datetime.fromtimestamp(t, ZoneInfo('Australia/Sydney')).strftime('%H')
    except Exception:   # noqa: BLE001
        return time.strftime('%H', time.gmtime(t))


def change_summary(now, opens, ended, known, heads, facts, relno, hour=hour_name):
    """Pure. The figures of the "Changes" card.
    opens: [{'pr': int, 'base', 'draft': bool, 'labels': [..], 'first_seen': epoch}], the store's open changes.
    ended: [(state, first_seen, closed_seen)] for changes the store saw merge ('MERGED') or close.
    known: GitHub's facts overlaid with the store's (see stack_bottom; 'created' = GitHub's created_at as an epoch).
    facts: sets of change numbers (ints): 'queued', 'running', 'waiting', 'red', 'held', 'conflict', 'ordered'.
    A change's "opened" time is GitHub's created_at when known, else when the store first saw it (the store's own start
    is not an opening, so a change first seen at the store's earliest moment is not counted)."""
    start = min([o.get('first_seen') or now for o in opens] + [f or now for _, f, _ in ended] + [now])
    merged = [c for s, _, c in ended if s == 'MERGED' and c]
    closed = [c for s, _, c in ended if s != 'MERGED' and c]
    born = [f for _, f, _ in ended if f and f > start]
    for o in opens:
        t = (known.get(str(o['pr'])) or {}).get('created') or (o.get('first_seen') if (o.get('first_seen') or 0) > start else None)
        if t:
            born.append(t)
    within = lambda ts, secs: sum(1 for t in ts if now - secs < t <= now)
    edge = (int(now) // 3600 + 1) * 3600                                  # the end of the clock hour we are in
    hours = []
    for i in range(11, -1, -1):
        lo, hi = edge - (i + 1) * 3600, edge - i * 3600
        hours.append({'h': hour(lo), 'merged': sum(1 for t in merged if lo <= t < hi), 'opened': sum(1 for t in born if lo <= t < hi), 'now': i == 0})
    groups, kinds, targets, touch = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    oldest = None
    for o in opens:
        n = o['pr']
        v = known.get(str(n)) or {}
        touch['docs'] += v.get('docs') is True
        touch['docs_draft'] += v.get('docs') is True and bool(o.get('draft'))
        touch['backend'] += v.get('backend') is True
        touch['unknown'] += v.get('backend') is None
        groups[stands(o, known, facts)[0]] += 1
        bottom, _, why = stack_bottom(n, known, heads)
        bottom = bottom if why == 'ok' else None
        kinds[kind_of(v.get('t') or '', bottom, relno)[0]] += 1
        targets['main' if bottom == MAIN else 'agents' if bottom == AGENTS else 'unknown'] += 1
        if bottom == MAIN and not o.get('draft') and v.get('created') and (oldest is None or v['created'] < oldest[1]):
            oldest = (n, v['created'])
    return {'open': len(opens), 'merged_1h': within(merged, 3600), 'merged_24h': within(merged, 86400), 'merged_12h': within(merged, 12 * 3600),
            'opened_1h': within(born, 3600), 'opened_24h': within(born, 86400), 'closed_24h': within(closed, 86400),
            'net_24h': within(born, 86400) - within(merged, 86400) - within(closed, 86400), 'covers_24h': now - start >= 86400,
            'hours': hours, 'groups': groups, 'kinds': kinds, 'targets': targets, 'touch': dict(touch),
            'signed_behind': len(set(facts.get('queued', ())) & set(facts.get('ordered', ()))),
            'oldest': {'pr': oldest[0], 'days': (now - oldest[1]) / 86400.0} if oldest else None}


def read_changes(c, now):
    """The store's side of the "Changes" card, in six small reads -> (opens, ended, facts, {commit: change}). A table the
    store does not have yet (each collector makes its own on its first pass) reads as empty."""
    def read(sql, args=()):
        try:
            return c.execute(sql, args).fetchall()
        except sqlite3.OperationalError:
            return []
    opens, by_head = [], {}
    for pr, head, base, draft, labels, first, author, since in c.execute("select pr, head, base, draft, labels, first_seen, author, head_since from changes where state='OPEN'"):
        try:
            lab = json.loads(labels or '[]')
        except ValueError:
            lab = []
        opens.append({'pr': pr, 'head': head or '', 'base': base or '', 'draft': str(draft) == '1', 'labels': lab, 'first_seen': first, 'author': author or '', 'head_since': since})
        if head:
            by_head.setdefault(head, pr)
    ended = read("select state, first_seen, closed_seen from changes where state != 'OPEN' and (closed_seen > ? or first_seen > ?)", (int(now) - 90000, int(now) - 90000))
    facts = {'queued': {r[0] for r in read('select pr from queue')}, 'held': set(), 'conflict': set(),
             'ordered': {r[0] for r in read("select pr from refusals where open = 1 and reason in ('chain-order', 'not-its-turn')")}}
    head8 = {o['pr']: o['head'][:8] for o in opens}
    for pr, head, verdict, flags, note in read("select pr, head, verdict, flags, note from signer_last where pr in (select pr from changes where state = 'OPEN')"):
        if head8.get(pr) != head:                       # the signer's word on an older commit says nothing of this one
            continue
        if '"HOLD"' in (flags or ''):
            facts['held'].add(pr)
        if verdict == 'SIGN' and 'NOT-QUEUED' in (flags or '') and 'CONFLICT' in (note or '').upper():
            facts['conflict'].add(pr)
    rows = [(by_head[sha], stem, steps, rc, notrun, ended_at) for sha, stem, steps, rc, notrun, ended_at in read(
        "select sha, stem, steps, rc, notrun, ended_at from rows where state in ('ended', 'notrun') and sha in (select head from changes where state = 'OPEN')") if sha in by_head]
    facts['red'] = red_at_head(rows)
    return opens, ended, facts, by_head


# ---------------------------------------------------------------------------------------------------------------------
# Guests. A guest is an outside author: anyone other than the fleet's own account(s) or a robot. author_kind() is the
# one rule (train/lib/guests.py). A change's author is the login GitHub lists for it while it is open (the GitHub cache's 'user'), else the login the
# store keeps (changes.author). The "Guest changes" card counts guests' changes and the test runs the train gave them;
# a guest's change also carries a 'guest' chip wherever the page already shows it. Logins and labels are other people's
# text, like titles: page() escapes every piece.
GUEST_GAP = 2 * 3600         # a ready guest change open longer than this gets a mark: "not yet tested" or "own tests not yet run"
GUEST_ROWS = 12              # the table shows this many open guest changes, oldest first
LOG_TAIL = 400000            # how much of the end of the automatic launcher's log is read, in bytes


def author_key(login):
    """Pure. A login in the form the two sources can be compared in -> (name in lower case, is it a robot). The store
    writes a robot as 'app/dependabot' and GitHub as 'dependabot[bot]': both are ('dependabot', True)."""
    s = str(login or '').strip().lower()
    bot = s.startswith('app/') or s.endswith('[bot]')
    s = s[4:] if s.startswith('app/') else s
    return (s[:-5] if s.endswith('[bot]') else s), bot


def author_of(github, store):
    """Pure. One change's author from its two sources -> (login, do the sources agree). GitHub's word is used when it
    has one (it lists the open changes), else the store's; they disagree only when both name someone and the names differ."""
    a, b = str(github or '').strip(), str(store or '').strip()
    return (a or b), (not a or not b or author_key(a) == author_key(b))


def stamp(t, fmt):
    """A moment in local time, in the given strftime form."""
    try:
        from zoneinfo import ZoneInfo
        import datetime
        return datetime.datetime.fromtimestamp(t, ZoneInfo('Australia/Sydney')).strftime(fmt)
    except Exception:   # noqa: BLE001
        return time.strftime(fmt, time.gmtime(t))


def day_name(t):
    """The local date a moment falls on, as '6 Dec'; '' when there is no moment."""
    return stamp(t, '%d %b').lstrip('0') if t else ''


def span(secs):
    """Pure. A length of time in plain words: '40 min', '1 h 59 min', '14 h', '3 days'."""
    m = max(0.0, float(secs or 0)) / 60.0
    if m < 60:
        return '%d min' % m
    if m < 600:
        return '%d h %02d min' % (m // 60, m % 60)
    if m < 48 * 60:
        return '%d h' % round(m / 60.0)
    return '%d days' % round(m / 1440.0)


def count_of(n, one, many=None):
    """Pure. A count with its noun: '1 change', '3 changes', '0 changes', '1,204 changes'."""
    return '%s %s' % ('{:,}'.format(n), one if n == 1 else (many or one + 's'))


LOG_LINE = re.compile(r'^(\d\d):(\d\d):(\d\d)Z (\S+)(?: #(\d+)\b)?', re.M)


def launcher_looks(text, prs, now, end=None):
    """Pure. What the end of the automatic launcher's log says of the changes in `prs`.
    text: the log's tail; each line starts 'HH:MM:SSZ VERB #change ...' with a UTC clock time and no date, and
    'NONE #86075 e7cad22d ()' means the launcher looked at that change in that round and found nothing to launch.
    end: when the log was last written (its file time); `now` when not given.
    -> {'hours': how far back the tail reaches, 'looks': {change: (times it found nothing, when it last did)}}.
    Dates are worked out from the clock times, oldest line first. The log's own clock moves forward; a line may be
    written late with an earlier time (a launch that waited hours for a slot), so a time that falls back by under
    twelve hours is a late line and one that falls back by more is midnight passing. The last line's date comes from
    `end`. A silence of over twelve hours inside the tail would be misread; the tail is a few hours long."""
    want = {int(p) for p in prs}
    day, clock, first, seen = 0, None, None, []
    for hh, mm, ss, verb, pr in LOG_LINE.findall(text or ''):
        x = int(hh) * 3600 + int(mm) * 60 + int(ss)
        if clock is None or 0 <= x - clock <= 43200:
            clock = x                                    # the log's clock moves on
            rel = day * 86400 + x
        elif x - clock < -43200:
            day, clock = day + 1, x                      # midnight
            rel = day * 86400 + x
        else:                                            # written late: an earlier time today, or one from before midnight
            rel = (day - (1 if x > clock else 0)) * 86400 + x
        first = rel if first is None else first
        if verb == 'NONE' and pr and int(pr) in want:
            seen.append((int(pr), rel))
    if clock is None:
        return {'hours': 0.0, 'looks': {}}
    end = now if end is None else end
    last = int(end) // 86400 * 86400 + clock             # the newest time on the log's clock, as a moment: at or just before `end`
    while last > end + 300:
        last -= 86400
    shift = last - (day * 86400 + clock)
    looks = {}
    for pr, rel in seen:
        n, t = looks.get(pr, (0, 0))
        looks[pr] = (n + 1, max(t, rel + shift))
    return {'hours': max(0.0, now - (first + shift)) / 3600.0, 'looks': looks}


_LOOKS = {'key': None, 'v': None}        # the log's tail as last read, so an unchanged log is not parsed again


def read_looks(prs, now, path=None, back=LOG_TAIL):
    """The launcher's looks at these changes, from the last `back` bytes of its log (never the whole file) -> see
    launcher_looks, or None when the log cannot be read. Parsed again only when the log, the changes or the hour changed."""
    path = path or os.path.join(RR, 'autocover.log')
    try:
        st = os.stat(path)
        key = (path, st.st_size, st.st_mtime_ns, tuple(sorted(prs)), int(now) // 3600)
        if _LOOKS['key'] == key:
            return _LOOKS['v']
        with open(path, 'rb') as fh:
            fh.seek(max(0, st.st_size - back))
            text = fh.read(back).decode('utf-8', 'replace')
    except OSError:
        return None
    if st.st_size > back:
        text = text.split('\n', 1)[-1]                  # the read began part way through a line
    _LOOKS.update(key=key, v=launcher_looks(text, prs, now, st.st_mtime))
    return _LOOKS['v']


# The standard checks. Before any of a guest change's own tests, the train's guest arm runs a set of quick checks on it
# (script gates, mostly). The arm does NOT write rows into the store: its record is one JSON file for each change and
# host in the arm_worker folder, l6-<change>-res-<host>-par.json, a list with one item for each check: {'key': the check,
# 'rc': 0 or its exit code, or a word such as 'NOT-RUN' for a check the arm left alone, 'secs', 'tail', ...}. The file's
# time is when the arm finished. Only key, rc and cargo_blocked are read; 'tail' (the checks' own output) is searched for
# ONE literal marker and never reaches the page. The arm runs on a box where cargo is blocked on purpose: a check that
# needs cargo is stubbed there, ends non-zero, counts its blocked calls in 'cargo_blocked' and leaves the marker
# L6-CARGO-BLOCKED in its tail. That is not a failure: the check "needs a build host", and one of the change's own rows
# on a build host settles it. The reading and the classes are train/lib/guests.py's (read_arm, classify, arm_at_head).
NOTE_MAX = 80                                        # a note is cut at this many characters on the page


def checks_words(a):
    """Pure. One change's standard checks as a line of words (not escaped: a check's key is other people's text)."""
    if a['state'] == 'none':
        return 'standard checks: none on record'
    if a['state'] == 'unknown':
        return 'standard checks: not known (their record could not be read)'
    if a['state'] == 'earlier':
        return 'standard checks ran on an earlier commit'
    if a['state'] == 'undated':
        return 'standard checks ran; for which commit is not known'
    left = ('; %d not run' % a['skipped']) if a['skipped'] else ''
    names = lambda xs, sep=', ': sep.join(xs[:3]) + ((' and %d more' % (len(xs) - 3)) if len(xs) > 3 else '')
    host = ('%s (%s)' % (build_host_words(len(a['blocked'])), names(a['blocked']))) if a['blocked'] else ''
    main = ('%s (%s)' % (on_main_words(len(a['main_red'])), names(['%s: %s' % (k, (note or MAIN_NOTE)[:NOTE_MAX]) for k, note in a['main_red']], '; '))) if a['main_red'] else ''
    if not a['run']:
        return 'standard checks: none run' + left
    if not a['failed'] and not a['blocked'] and not a['main_red']:
        return 'standard checks: %d run, all passed%s' % (a['run'], left)
    if not a['failed'] and not a['passed'] and not a['main_red']:      # every check that was tried needs cargo: nothing was checked here
        return 'standard checks: none could run here, %s%s' % (host, left)
    return 'standard checks: %d run, %d passed%s%s%s%s' % (a['run'], a['passed'], (', %d failed (%s)' % (len(a['failed']), names(a['failed']))) if a['failed'] else '',
                                                          (', ' + main) if main else '', (', ' + host) if host else '', left)


def on_main_words(n):
    """Pure. '1 fails on main too', '2 fail on main too'."""
    return '%d %s on main too' % (n, 'fails' if n == 1 else 'fail')


def build_host_words(n):
    """Pure. '1 needs a build host', '2 need a build host', '0 need a build host'."""
    return '%d %s a build host' % (n, 'needs' if n == 1 else 'need')


def guest_summary(now, changes, runs, running=None, waiting=None, total=None, start=None, runs_start=None, looks=None, fleet=None, cap=GUEST_ROWS, mismatch=(), arms=None):
    """Pure. The figures of the "Guest changes" card. Only changes whose author is a guest (author_kind) are counted.
    changes: [{'pr': int, 'author': login, 'state': 'OPEN' | 'MERGED' | 'CLOSED', 'title', 'draft': bool, 'labels': [..],
               'created': GitHub's created_at as an epoch or None, 'first_seen', 'closed_seen': the store's epochs,
               'group': where an open one stands (stands()), 'held': bool, 'head': its present commit,
               'head_since': when the store first saw that commit}], any authors.
    runs: [(change, state, started_at, ended_at, steps JSON, rc, notrun[, the first 8 of its commit])], the store's test
          runs for those changes: the change's OWN tests.
    arms: {change: read_arm()'s answer}, the guest arm's standard checks; a change not in it has none on record.
    running: {change: [start epochs of its runs on a slot now]}; waiting: {change: launches waiting for a slot now}.
    total: (seconds every run of the train has spent on a slot, how many runs) or None when not read.
    start: when the store's record of changes began; runs_start: when its record of runs began.
    looks: launcher_looks()'s answer, or None when the launcher's log could not be read.
    The two marks, for a change that is ready (not a draft, not held) and has been open over GUEST_GAP:
      'untested'     neither the standard checks nor a test run of its own at its present commit ("not yet tested");
      'own_pending'  the standard checks ran on its present commit, and no test run of its own has started on it.
    A run of its own counts for the present commit when it is on a slot now, carries that commit, or started after the
    commit appeared (head_since, else GitHub's created_at); when nothing says when the commit appeared, any run counts.
    An open change's opening time is GitHub's created_at; without it, the store's first sight when that is later than
    the store's own beginning (a change that was there when the store began has no opening date on record)."""
    running, waiting = running or {}, waiting or {}
    mine = [c for c in changes if author_kind(c.get('author'), fleet) == 'guest']
    prs = {c['pr'] for c in mine}
    per = collections.defaultdict(lambda: {'finished': 0, 'red': 0, 'stopped': 0, 'first': None, 'here': False})
    tot = {'finished': 0, 'finished_24h': 0, 'red': 0, 'red_24h': 0, 'stopped': 0, 'secs': 0.0}
    commit = {c['pr']: ((c.get('head') or '').lower(), c.get('head_since') or c.get('created')) for c in mine}
    for run in runs:
        pr, state, started, ended, steps, rc, notrun = run[:7]
        if pr not in prs or not started:                 # a launch cancelled before it reached a slot is not a test run
            continue
        p = per[pr]
        p['first'] = min(p['first'] or started, started)
        head, since = commit[pr]
        sha8 = (run[7] or '').lower() if len(run) > 7 else ''
        p['here'] = p['here'] or not since or started >= since or bool(sha8 and head.startswith(sha8))
        if state == 'running':
            tot['secs'] += max(0, now - started)
        if state != 'ended' or not ended:
            continue
        tot['secs'] += max(0, ended - started)
        if notrun:                                       # stopped on purpose (a newer commit replaced it): neither green nor red
            p['stopped'] += 1
            tot['stopped'] += 1
            continue
        red, day = ended_red(steps, rc), now - 86400 < ended <= now
        p['finished'] += 1
        p['red'] += red
        tot['finished'] += 1
        tot['red'] += red
        tot['finished_24h'] += day
        tot['red_24h'] += day and red

    def opened(c):
        first = c.get('first_seen')
        return c.get('created') or (first if (first and start is not None and first > start) else None)

    born = [opened(c) for c in mine]
    undated = sum(1 for t in born if not t)
    within = lambda ts, secs: sum(1 for t in ts if t and now - secs < t <= now)
    merged = [c.get('closed_seen') for c in mine if c.get('state') == 'MERGED']
    closed = [c.get('closed_seen') for c in mine if c.get('state') not in ('OPEN', 'MERGED')]
    rows = []
    for c in mine:
        if c.get('state') != 'OPEN':
            continue
        n = c['pr']
        p = per.get(n) or {'finished': 0, 'red': 0, 'stopped': 0, 'first': None, 'here': False}
        starts = ([p['first']] if p['first'] else []) + [t for t in running.get(n, ()) if t]
        first_run = min(starts) if starts else None
        since, floor = opened(c), c.get('created') or c.get('first_seen')       # floor: it has been open at least since then
        held = bool(c.get('held')) or c.get('group') == 'held' or any(HOLD_LABEL.search(str(x)) for x in (c.get('labels') or []))
        late = bool(since and runs_start and since < runs_start)             # opened before the record of runs began
        own = p['here'] or bool(running.get(n))                               # a test run of its own on its present commit
        a = arm_at_head((arms or {}).get(n), c.get('head_since') or c.get('created'), c.get('head'))
        checked = a['state'] == 'here' and a['run'] - len(a['blocked']) > 0   # standard checks ran to a verdict on its present commit (one that needs a build host did not)
        ready = not c.get('draft') and not held and bool(floor) and now - floor > GUEST_GAP
        look = ((looks or {}).get('looks') or {}).get(n) if (not own and not waiting.get(n)) else None
        rows.append({'pr': n, 'author': c.get('author') or '', 'title': c.get('title') or '', 'labels': list(c.get('labels') or []), 'draft': bool(c.get('draft')), 'held': held,
                     'group': c.get('group') or 'idle', 'opened': since, 'floor': floor, 'exact': bool(c.get('created')),
                     'finished': p['finished'], 'red': p['red'], 'stopped': p['stopped'], 'running': len(running.get(n, ())), 'waiting': int(waiting.get(n, 0)),
                     'first_run': first_run, 'to_first': max(0, first_run - since) if (first_run and since and not late) else None, 'late': late,
                     'own': own, 'checks': a, 'checked': checked, 'looks': look,
                     'untested': ready and not own and not checked and a['state'] in ('none', 'earlier', 'here'),      # checks that cannot be read prove nothing either way
                     'own_pending': ready and not own and checked})
    rows.sort(key=lambda r: (r['floor'] is None, r['floor'] or 0, r['pr']))
    by = collections.Counter(r['author'] for r in rows)
    all_secs = (total or (None, None))[0]
    return {'now': now, 'total': len(mine), 'open': len(rows), 'by': sorted(by.items(), key=lambda kv: (-kv[1], kv[0].lower())),
            'opened_24h': within(born, 86400), 'opened_7d': within(born, 7 * 86400), 'undated': undated,
            'part_24h': bool(undated and start is not None and now - 86400 < start), 'part_7d': bool(undated and start is not None and now - 7 * 86400 < start),
            'merged': len(merged), 'merged_24h': within(merged, 86400), 'closed': len(closed), 'closed_24h': within(closed, 86400),
            'runs': tot, 'on_slot': sum(r['running'] for r in rows), 'waiting': sum(r['waiting'] for r in rows),
            'share': (tot['secs'] / all_secs) if all_secs else None, 'all_secs': all_secs, 'all_runs': (total or (None, None))[1],
            'untested': sum(1 for r in rows if r['untested']), 'own_pending': sum(1 for r in rows if r['own_pending']),
            'checks': {'changes': sum(1 for r in rows if r['checked']), 'run': sum(r['checks']['run'] for r in rows if r['checked']),
                       'failed': sum(len(r['checks']['failed']) for r in rows if r['checked']), 'main_red': sum(len(r['checks']['main_red']) for r in rows if r['checked']), 'blocked': sum(len(r['checks']['blocked']) for r in rows if r['checked']),
                       'skipped': sum(r['checks']['skipped'] for r in rows if r['checked']),
                       'earlier': sum(1 for r in rows if r['checks']['state'] == 'earlier'), 'unknown': sum(1 for r in rows if r['checks']['state'] in ('unknown', 'undated'))},
            'rows': rows[:max(0, cap)], 'more': max(0, len(rows) - max(0, cap)),
            'start': start, 'runs_start': runs_start, 'launcher': looks is not None, 'log_hours': (looks or {}).get('hours'), 'mismatch': sorted(mismatch)}


GROUP_NAME = {k: name for k, name, _ in GROUPS}
GROUP_WHY = {k: why for k, _, why in GROUPS}


def hours_words(secs):
    """Pure. Seconds on a build slot as hours, for a figure that may be tiny: '0', 'under 0.1', '0.8', '1,204'."""
    h = max(0.0, float(secs or 0)) / 3600.0
    return '0' if h == 0 else 'under 0.1' if h < 0.05 else ('%.1f' % h) if h < 100 else '{:,.0f}'.format(h)


def share_words(x):
    """Pure. A share as a percentage that still reads when it is tiny: '0%', 'under 0.01%', '0.03%', '4.2%'."""
    if x is None:
        return NOT_KNOWN
    p = 100.0 * x
    return '0%' if p == 0 else 'under 0.01%' if p < 0.005 else ('%.2f%%' % p) if p < 1 else ('%.1f%%' % p)


def guest_row_words(r, g):
    """Pure. One open guest change's row as words (not escaped) -> {'open', 'stands', 'checks' (the standard checks),
    'runs' (its own tests), 'first', 'launcher'}."""
    now = g['now']
    began = (' on ' + day_name(g['runs_start'])) if g.get('runs_start') else ''
    if not r['floor']:
        age = NOT_KNOWN
    elif r['exact']:
        age = span(now - r['floor'])
    else:                                                # no date from GitHub: the store's first sight is the latest it can have opened
        age = ('about ' if r['opened'] else 'over ') + span(now - r['floor'])
    a = r['checks']
    if r['checked']:                                     # the standard checks ran on its present commit: say so before anything about its own tests
        aside = ([on_main_words(len(a['main_red']))] if a['main_red'] else []) + ([build_host_words(len(a['blocked']))] if a['blocked'] else [])
        said = (('standard checks passed' if a['passed'] else 'no standard check passed') if not a['failed'] else       # a check that fails on main too is not charged to this change
                ('standard checks passed except %d, being read' % len(a['failed'])) if (a['passed'] or aside) else
                'standard checks failed (all %d), being read' % len(a['failed'])) + ((' (%s)' % ', '.join(aside)) if aside else '') + '; '
        yet, none = 'its own tests not yet run', 'its own tests not run'
    else:
        said = {'earlier': 'standard checks ran on an earlier commit; ', 'unknown': 'standard checks not known; ', 'undated': 'standard checks ran, for which commit is not known; '}.get(a['state'], '')
        yet, none = 'no test run yet', 'no test run'
    if r['first_run'] and not r['own']:                  # it has had runs, but none on the commit it is at now
        first = said + yet + ' on its present commit'
    elif r['first_run'] and r['to_first'] is not None:
        first = 'started %s%s after it was opened' % ('' if r['exact'] else 'about ', span(r['to_first']))
    elif r['first_run']:
        first = ('not known: it was opened before the train\'s record of test runs began%s' % began) if r['late'] else 'not known: its opening date is not on record'
    elif r['late'] or (r['floor'] and not r['opened']):      # the record cannot say what ran before it began
        first = said + none + ' since the train\'s record of test runs began%s' % began
    elif r['floor']:
        first = said + yet + ', %s%s after it was opened' % ('' if r['exact'] else 'about ', span(now - r['floor']))
    else:
        first = said + yet
    launcher = ''
    if r.get('looks'):
        n, last = r['looks']
        launcher = 'The automatic launcher looked at it %s in the last %s and started nothing (last at %s).' % (
            'once' if n == 1 else '%d times' % n, span((g.get('log_hours') or 0) * 3600), stamp(last, '%H:%M') + ((' on ' + day_name(last)) if now - last > 20 * 3600 else ''))
    return {'open': age, 'stands': GROUP_NAME.get(r['group'], NOT_KNOWN), 'first': first, 'launcher': launcher, 'checks': checks_words(a),
            'runs': '%d finished, %d red, %d running, %d waiting' % (r['finished'], r['red'], r['running'], r['waiting'])}


def guests_words(g):
    """Pure. The "Guest changes" figures as words, shared by the page and the text view. Nothing here is escaped: logins
    are other people's text, and the page escapes each string as it writes it."""
    began = day_name(g.get('start'))
    since = ('since the train\'s record began on %s' % began) if began else 'on the train\'s record'
    names = ', '.join('%s %d' % kv for kv in g['by'][:3]) + ((' and %s' % count_of(len(g['by']) - 3, 'more author')) if len(g['by']) > 3 else '')
    if not g['open']:
        lead = 'No guest change is open now.'
    else:
        who = (', all by %s' % g['by'][0][0]) if (len(g['by']) == 1 and g['open'] > 1) else (', by %s' % g['by'][0][0]) if len(g['by']) == 1 else (': ' + names)
        lead = '%s %s open%s.' % (count_of(g['open'], 'guest change'), 'is' if g['open'] == 1 else 'are', who)
        one = g['open'] == 1
        if g['untested']:
            lead += ' %s been open for more than %d hours and %s not yet tested: no standard checks and no test run on %s present commit.' % (
                'It has' if one else '%s of them %s' % ('{:,}'.format(g['untested']), 'has' if g['untested'] == 1 else 'have'), GUEST_GAP // 3600,
                'is' if g['untested'] == 1 else 'are', 'its' if g['untested'] == 1 else 'their')
        if g['own_pending']:
            lead += ' %s had %s standard checks, with %s own tests not yet run.' % (
                'It has' if one else '%s of them %s' % ('{:,}'.format(g['own_pending']), 'has' if g['own_pending'] == 1 else 'have'),
                'its' if g['own_pending'] == 1 else 'their', 'its' if g['own_pending'] == 1 else 'their')
        if not g['untested'] and not g['own_pending']:
            lead += (' It is not waiting untested: it has had a test run started, or is a draft, held, or under %d hours old.' if one else
                     ' None is waiting untested: each has had a test run started, or is a draft, held, or under %d hours old.') % (GUEST_GAP // 3600)
    old = (' (%s already open when the train\'s record began%s %s not counted: %s opening date is not on record)' % (
        '{:,}'.format(g['undated']), (' on ' + began) if began else '', 'is' if g['undated'] == 1 else 'are', 'its' if g['undated'] == 1 else 'their')) if g['part_7d'] else ''
    t, k = g['runs'], g['checks']
    runs_since = day_name(g.get('runs_start'))
    marks = ([('%d not yet tested' % g['untested'])] if g['untested'] else []) + (
        [('1 with its own tests not yet run' if g['own_pending'] == 1 else '%d with their own tests not yet run' % g['own_pending'])] if g['own_pending'] else [])
    return {'lead': lead, 'names': names or 'none', 'since': since, 'began': began, 'marks': marks,
            'checked': '%d of %d' % (k['changes'], g['open']),
            'checks': '%s at %s present commit; %s run in all, %d failed, %s%s%s%s' % (
                'open change has had them' if g['open'] == 1 else 'open changes have had them', 'its' if g['open'] == 1 else 'their', count_of(k['run'], 'check'), k['failed'],
((on_main_words(k['main_red']) + ', ') if k['main_red'] else '') + build_host_words(k['blocked']), ('; %d not run' % k['skipped']) if k['skipped'] else '', ('; %d only on an earlier commit' % k['earlier']) if k['earlier'] else '', ('; %d not known' % k['unknown']) if k['unknown'] else ''),
            'opened': '%d in the last 7 days%s' % (g['opened_7d'], old),
            'runs': '%d in the last 24 hours; %d ended red%s' % (t['finished_24h'], t['red'], ('; %d more stopped early when a newer commit replaced them' % t['stopped']) if t['stopped'] else ''),
            'now': '%d on a slot now, %d waiting for a slot' % (g['on_slot'], g['waiting']),
            'hours': hours_words(t['secs']),
            'share': ('share of the train\'s slot-hours not known' if g['share'] is None else '%s of the train\'s %s slot-hours%s' % (
                share_words(g['share']), hours_words(g['all_secs']), (' since ' + runs_since) if runs_since else '')),
            'mismatch': ('GitHub and the train\'s record name different authors for %s (%s): GitHub\'s is used.' % (
                count_of(len(g['mismatch']), 'open change'), ', '.join('#%d' % n for n in g['mismatch'][:5]) + (' ...' if len(g['mismatch']) > 5 else ''))) if g.get('mismatch') else '',
            'log': '' if (g['launcher'] or not any(not r['own'] and not r['waiting'] for r in g['rows'])) else                 # said only where a row would have used it
                   'The automatic launcher\'s log could not be read: what it did for the changes with no test run is not known.'}


def guests_text(d):
    """Pure. The "Guest changes" card as a few lines of text."""
    g = d.get('guests')
    if g is None:
        return ['GUEST CHANGES: not known (the train\'s record of changes could not be read this round)']
    if not g['total']:
        return ['GUEST CHANGES: none. No change by a guest (outside) author is open, and the train\'s record holds none.']
    w = guests_words(g)
    out = ['GUEST CHANGES: %s Opened: %d in the last 24 hours, %s. Seen %s: %d merged (%d in the last 24 hours), %d closed without merging (%d in the last 24 hours).' % (
               w['lead'], g['opened_24h'], w['opened'], w['since'], g['merged'], g['merged_24h'], g['closed'], g['closed_24h']),
           '  standard checks: %s %s.' % (w['checked'], w['checks']),
           '  test runs for guest changes: %d finished, %s; %s; %s slot-hours used, %s.' % (g['runs']['finished'], w['runs'], w['now'], w['hours'], w['share'])]
    for r in g['rows']:
        x = guest_row_words(r, g)
        out.append('  #%-6s %s; open %s; %s; %s; its own tests: %s; %s%s%s; labels: %s; %s' % (
            r['pr'], r['author'], x['open'], x['stands'], x['checks'], x['runs'], 'NOT YET TESTED: ' if r['untested'] else 'OWN TESTS NOT YET RUN: ' if r['own_pending'] else '', x['first'],
            ('. ' + x['launcher'].rstrip('.')) if x['launcher'] else '',
            ', '.join(str(l) for l in r['labels']) or 'none', plain_title(r['title'])[:70] or 'no title on record'))
    if g['more']:
        out.append('  and %d more' % g['more'])
    for k in ('mismatch', 'log'):
        if w[k]:
            out.append('  ' + w[k])
    return out


_TOTAL = {'key': None, 'v': None}        # every run's time on a slot, added up at most once a minute (it is one pass over the runs)


def read_guests(c, now, opens, metap, fleet=None):
    """The store's side of the "Guest changes" card, in four small reads: the changes that are no longer open by authors
    outside the fleet (asked for by author), the test runs of the guests' changes (asked for by change number, which
    the store indexes), the first day of the store, and (at most once a minute) the time every run has spent on a slot.
    -> {'authors': {number as text: login}, 'changes': [..], 'runs': [..], 'total', 'start', 'runs_start', 'mismatch'}:
    see guest_summary. opens: read_changes()'s open changes; metap: the GitHub cache's changes."""
    fleet = FLEET if fleet is None else fleet
    authors, changes, mismatch = {}, [], []
    for o in opens:
        v = metap.get(str(o['pr'])) or {}
        login, agree = author_of(v.get('user'), o.get('author'))
        authors[str(o['pr'])] = login
        if not agree:
            mismatch.append(o['pr'])
        if author_kind(login, fleet) == 'guest':
            changes.append({'pr': o['pr'], 'author': login, 'state': 'OPEN', 'title': v.get('t') or '', 'base': o.get('base') or '', 'draft': o.get('draft'), 'labels': o.get('labels') or [],
                            'created': v.get('created'), 'first_seen': o.get('first_seen'), 'closed_seen': None, 'head': o.get('head') or '', 'head_since': o.get('head_since')})
    for pr, state, author, first, closed in c.execute(
            "select pr, state, author, first_seen, closed_seen from changes where state != 'OPEN' and author is not null and author != '' and lower(author) not in (%s)" % ', '.join('?' * len(fleet)), tuple(fleet)):
        if author_kind(author, fleet) == 'guest':
            authors[str(pr)] = author
            v = metap.get(str(pr)) or {}
            changes.append({'pr': pr, 'author': author, 'state': state, 'title': v.get('t') or '', 'created': v.get('created'), 'first_seen': first, 'closed_seen': closed})
    prs, runs = [x['pr'] for x in changes], []
    for i in range(0, len(prs), 400):
        part = prs[i:i + 400]
        runs += c.execute('select pr, state, started_at, ended_at, steps, rc, notrun, sha8 from rows where pr in (%s)' % ', '.join('?' * len(part)), part).fetchall()
    start = c.execute('select min(first_seen) from changes').fetchone()[0]
    key = int(now) // 60
    if _TOTAL['key'] != key:
        secs, n, first = c.execute("select sum(case when started_at is null then 0 when state = 'running' then ? - started_at when ended_at is not null then ended_at - started_at else 0 end), "
                                   "count(started_at), min(started_at) from rows", (int(now),)).fetchone()
        _TOTAL.update(key=key, v=((secs or 0, n or 0), first))
    return {'authors': authors, 'changes': changes, 'runs': runs, 'total': _TOTAL['v'][0], 'start': start, 'runs_start': _TOTAL['v'][1], 'mismatch': mismatch}


def enrich(d, now):
    meta = pr_meta(now)
    tt = {n: v.get('t') or '' for n, v in meta['p'].items()} or old_titles()
    rel_n, rel_t = release_marks()
    rel_note = release_notes()
    relno = d['relno'] = release_number()
    d['meta_age'] = (now - meta['ok']) if meta.get('ok') else None
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True, timeout=5)
    opens, gone, facts, by_head = read_changes(c, now)
    try:
        gs = read_guests(c, now, opens, meta['p'])
    except (sqlite3.Error, ValueError, TypeError):      # the card says "not known"; the rest of the page is still built
        gs = None
    authors = (gs or {}).get('authors') or {}
    who = lambda pr: authors.get(str(pr)) or (meta['p'].get(str(pr)) or {}).get('user') or ''
    pattern, pkey = read_docs_pattern()
    d['docs_rule'] = pattern is not None                                  # with no shared pattern to read, nothing claims "documentation"
    tch = touches(meta, pattern, pkey)
    known = {n: dict(v, open=False, docs=tch[n][0], backend=tch[n][1]) for n, v in meta['p'].items()}       # GitHub's facts, then the store's on top (it is the fresher)
    for o in opens:
        n = str(o['pr'])
        known[n] = dict(known.get(n) or {}, base=o['base'] or (known.get(n) or {}).get('base') or '', draft=o['draft'], open=True)
    heads = heads_index(known)
    info = lambda pr, rel: change_info(pr if str(pr or '').isdigit() else None, known, heads, relno, rel, tt.get(str(pr), ''), who(pr))
    # typical run time per sort of row, from rows that ended green in the last 48 hours
    typ, suite = collections.defaultdict(list), collections.defaultdict(list)       # suite: whole-suite runs, by sort of row and ('') all together
    recent = {'green': 0, 'red': 0, 'stopped': 0, 'reds': []}
    for stem, secs, steps, rc, notrun, ended, pr, tag in c.execute(
            "select stem, secs, steps, rc, notrun, ended_at, pr, tag from rows where ended_at is not null and cast(ended_at as integer) > ?", (int(now) - 48 * 3600,)):
        try:
            st = json.loads(steps or '[]')
        except ValueError:
            st = []
        bad = [x[1] for x in st if x[0] != 0]
        if not bad and not notrun and secs:
            typ[type_key(stem)].append(int(secs))
            if len(st) == 1 and st[0][1] == 'T:check-tests-lane':      # a whole-suite run: its one check is the tests lane
                suite[type_key(stem)].append(int(secs))
                suite[''].append(int(secs))
        if int(ended) > now - 3600:
            if notrun:
                recent['stopped'] += 1
            elif bad or (rc not in (0, None) and not st):
                recent['red'] += 1
                recent['reds'].append({'pr': pr, 'tag': tag, 'what': nice(bad[0]) if bad else 'ended with an error', 'mins_ago': (now - int(ended)) / 60.0, 'title': tt.get(str(pr), '')})
            else:
                recent['green'] += 1
    recent['reds'].sort(key=lambda r: r['mins_ago'])
    d['recent'] = recent
    d['started_1h'] = c.execute("select count(*) from rows where started_at is not null and cast(started_at as integer) > ?", (int(now) - 3600,)).fetchone()[0]
    cpu = collections.defaultdict(list)
    for tag, t, cs, procs in c.execute('select tag, t, cpu_s, procs from row_cpu order by tag, t'):
        cpu[tag].append((int(t), float(cs or 0), int(procs or 0)))
    stems, steps, shas = {}, {}, {}
    for tag, stem, st, sha in c.execute("select tag, stem, steps, sha from rows where state='running'"):
        stems[tag], steps[tag], shas[tag] = stem, st, sha
    c.close()
    typical = {k: (sorted(v)[len(v) // 2], sorted(v)[int(len(v) * 0.9)]) for k, v in typ.items() if len(v) >= 3}
    two = {k: two_typicals(v) for k, v in suite.items()}
    d['suite'] = two.get('') or {'short': None, 'long': None}
    for h, v in d['hosts'].items():
        for s, r in v['slots'].items():
            args = ''
            try:
                args = json.load(open(os.path.join(RR, 'launch', r['tag'] + '.json'))).get('args', '')
            except (OSError, ValueError):
                pass
            stem = stems.get(r['tag']) or ''
            r['what'], r['given'], r['done'] = what_of(args, steps.get(r['tag']), r['kind'], stem)
            if stem.startswith(('crall', 'crcon')):
                r['what'] = code_words(stem)
            if not r['pr']:                                  # the store has no change number for a few rows: the tag ends with it,
                m = re.search(r'(\d{5})$', stem)             # or the commit it runs on is an open change's newest commit
                r['pr'] = m.group(1) if m else by_head.get(shas.get(r['tag']))
            r['title'] = tt.get(str(r['pr']), '')
            r['cores'], r['procs'], r['cpu_age'] = cores_of(cpu.get(r['tag']), now)
            r['lane'] = lane_of(r['tag'])
            t = typical.get(type_key(stems.get(r['tag']) or '')) if steady_sort(type_key(stems.get(r['tag']) or '')) else None
            r['typ'], r['p90'] = (t[0] / 60.0, t[1] / 60.0) if t else (None, None)
            r['release'] = (str(r['pr']) in rel_n) or any(r['tag'].startswith(x) for x in rel_t)
            r['draft'] = bool((meta['p'].get(str(r['pr'])) or {}).get('draft'))   # 23 Dec 2026 (the Captain): a draft's run is marked (FILL-DRAFTS fills free slots with them)
            r['long'] = bool(r['p90'] and r['mins'] is not None and r['mins'] > 1.5 * r['p90'])
            r['info'] = info(r['pr'], r['release'])
            own = two.get(type_key(stem)) or {}
            honest_time(r, {g: own.get(g) or d['suite'].get(g) for g in ('short', 'long')})      # its own sort of row; all whole-suite runs when that sort has too few
    # the queue, by change
    q = collections.defaultdict(lambda: {'n': 0, 'wait': 0.0, 'cls': 9, 'what': collections.Counter()})
    try:
        for ln in open(os.path.join(RR, 'slotpick-waiters.tsv'), errors='replace'):
            hint, rest = ln.split('|', 1)
            f = rest.rstrip('\n').split('\t')
            if now - int(f[3]) > 180:
                continue
            m = re.search(r'#(\d+)', hint) or re.search(r'cover(\d{4,6})', hint)
            k = m.group(1) if m else '?'
            x = q[k]
            x['n'] += 1
            x['wait'] = max(x['wait'], (now - int(f[2])) / 60.0)
            x['cls'] = min(x['cls'], int(f[1]))
            sc = re.search(r'(scripts/\S+)', hint)
            x['what'][nice(sc.group(1)) if sc else code_words(hint.split()[0] if hint.split() else '')] += 1
    except (OSError, ValueError, IndexError):
        pass
    d['queue'] = sorted(({'pr': k, 'title': tt.get(k, ''), 'n': v['n'], 'wait': v['wait'], 'cls': v['cls'], 'release': k in rel_n, 'note': rel_note.get(k, ''), 'info': info(k, k in rel_n),
                          'what': ', '.join('%s%s' % (a, (' x%d' % b) if b > 1 else '') for a, b in v['what'].most_common(2))} for k, v in q.items()),
                        key=lambda x: (x['cls'], -x['wait']))
    mq = {}
    for name, fn in (('main', 'automerge-queue.txt'), ('integration', 'automerge-queue-int.txt')):
        try:
            ls = [ln.split() for ln in open(os.path.join(RR, fn), errors='replace') if ln.strip() and not ln.startswith('#')]
        except OSError:
            ls = []
        mq[name] = [{'pr': x[0], 'title': tt.get(x[0], '')} for x in ls if x and x[0].isdigit()]
    d['merge'] = mq
    num = lambda xs: {int(x) for x in xs if str(x or '').isdigit()}
    facts['queued'] |= num(x['pr'] for v in mq.values() for x in v)
    facts['running'] = num(r['pr'] for v in d['hosts'].values() for r in v['slots'].values())
    facts['waiting'] = num(x['pr'] for x in d['queue'])
    d['changes'] = change_summary(now, opens, gone, known, heads, facts, relno)
    d['guests'] = None
    if gs is not None:
        on_slot = collections.defaultdict(list)
        for v in d['hosts'].values():
            for r in v['slots'].values():
                if str(r['pr'] or '').isdigit():
                    on_slot[int(r['pr'])].append((now - r['mins'] * 60.0) if r['mins'] is not None else now)
        for ch in gs['changes']:
            if ch['state'] == 'OPEN':
                ch['group'], ch['held'] = stands(ch, known, facts)
        red = read_known()
        ask = [ch['pr'] for ch in gs['changes'] if ch['state'] == 'OPEN']        # the launcher's log is read only while a guest change is open
        g = d['guests'] = guest_summary(now, gs['changes'], gs['runs'], on_slot, {int(x['pr']): x['n'] for x in d['queue'] if x['pr'].isdigit()}, gs['total'], gs['start'], gs['runs_start'],
                                        read_looks(ask, now) if ask else {'hours': 0.0, 'looks': {}}, mismatch=gs['mismatch'], arms={n: read_arm(n, ARM_WORKER, known=red) for n in ask})
        for r in g['rows']:
            r['info'] = info(r['pr'], str(r['pr']) in rel_n)
    busy = sum(len(v['slots']) for v in d['hosts'].values())
    waiting = sum(x['n'] for x in d['queue'])
    for h, v in d['hosts'].items():
        v['holding'] = holding(h, v, LAST_PACE[0], d['hold'], waiting, now, d['last_start'].get(h))
    worst = max((state_of(v['load1'], v['load5'], d['hold']) for v in d['hosts'].values()), key=lambda t: ('ok', 'warn', 'crit').index(t[1]), default=('ok', 'ok'))
    longs = sum(1 for v in d['hosts'].values() for r in v['slots'].values() if r.get('long'))
    d['headline'] = '%s %d test runs going on %d slots; %d launches waiting for a slot (longest %s); %d finished in the last hour, %d of them red.%s' % (
        ('The build server is healthy.' if len(d['hosts']) == 1 else 'Both servers are healthy.') if worst[1] == 'ok' else ('The build server is %s.' if len(d['hosts']) == 1 else 'A server is %s.') % worst[0], busy, sum(len(SLOTS[h]) for h in SLOTS), waiting,
        dur(max((x['wait'] for x in d['queue']), default=0)), recent['green'] + recent['red'], recent['red'], (' %d run(s) are taking much longer than usual.' % longs) if longs else '')


MEMKV = re.compile(r'(\w+)=(\S+)')


def parse_mem(text, host='worker_b'):
    """Pure. The tail of ~/train-v3/mem-samples.log -> {'t', 'total_g', 'free_g', 'oom'} from the host's newest HOST line
    (free_g = avail_eff_g: memory available less the test database's shared memory), and {tag: GB} for that host's ROW
    lines written within 90 s of it; (None, {}) when the text holds no HOST line for the host."""
    hostl, rows = None, []
    for ln in text.splitlines():
        if not ln.startswith('20') or (' %s ' % host) not in ln[:40]:
            continue
        if ' HOST ' in ln[:40]:
            hostl = ln
            rows = []
        elif ' ROW ' in ln[:40]:
            rows.append(ln)
    if not hostl:
        return None, {}
    def ep(ln):
        try:
            return calendar.timegm(time.strptime(ln[:20], '%Y-%m-%dT%H:%M:%SZ'))
        except ValueError:
            return None
    kv = dict(MEMKV.findall(hostl))
    t = ep(hostl)
    try:
        h = {'t': t, 'total_g': int(kv['mem_total_kb']) / 1048576.0, 'free_g': float(kv['avail_eff_g']), 'oom': int(kv.get('oom_kill', 0))}
    except (KeyError, ValueError):
        return None, {}
    per = {}
    for ln in rows:
        rt = ep(ln)
        r = dict(MEMKV.findall(ln))
        if t is not None and rt is not None and abs(rt - t) <= 90 and 'tag' in r and r.get('cg_cur_kb', '').isdigit():
            per[r['tag']] = int(r['cg_cur_kb']) / 1048576.0
    return h, per


def read_mem(path=None, back=3000000):
    """The newest memory reading from the end of the memory sampler's log; (None, {}) when it cannot be read."""
    path = path or os.path.join(STATE, 'mem-samples.log')
    try:
        with open(path, 'rb') as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - back))
            return parse_mem(fh.read().decode('utf-8', 'replace'))
    except OSError:
        return None, {}


def mem_heat(free_g, total_g):
    """Pure. The colour step for a server's memory by the share in use: under 50%, 70%, 85%, 95%, more."""
    if free_g is None or not total_g:
        return 1
    used = 100.0 * (1 - max(free_g, 0) / total_g)
    return 1 if used < 50 else 2 if used < 70 else 3 if used < 85 else 4 if used < 95 else 5


def cores_of(samples, now):
    """Pure. samples: [(t, cumulative CPU seconds, processes)] oldest first -> (cores in use between the last two samples,
    processes, age of the newest sample in s); (None, None, None) with under two samples."""
    if not samples or len(samples) < 2:
        return None, (samples[-1][2] if samples else None), ((now - samples[-1][0]) if samples else None)
    (t0, c0, _), (t1, c1, p1) = samples[-2], samples[-1]
    return max(0.0, (c1 - c0) / max(1, t1 - t0)), p1, now - t1


def heat(cores):
    """Pure. The colour step for a slot: 0 free, 1 under one core, 2 one to four, 3 four to eight, 4 eight to sixteen, 5 more."""
    if cores is None:
        return 1
    return 1 if cores < 1 else 2 if cores < 4 else 3 if cores < 8 else 4 if cores < 16 else 5


def heat_host(load1):
    """Pure. The colour step for a server by its load as a share of its cores: under 25%, 50%, 75%, 100%, over."""
    x = 100.0 * load1 / CORES
    return 1 if x < 25 else 2 if x < 50 else 3 if x < 75 else 4 if x <= 100 else 5


def dur(m):
    """Pure. Minutes as words."""
    return ('%d h %02d min' % (m // 60, m % 60)) if m >= 60 else ('%.0f min' % m)



def state_of(load1, load5, hold):
    """Pure. -> (words, css class) for a host's load."""
    if load1 > CORES:
        return 'over its cores', 'crit'
    if load5 >= hold:
        return 'at the load hold', 'warn'
    return 'healthy', 'ok'


def short(tag):
    """Pure. A row tag without its commit and slot suffix: 'l3tl15958-db7ec55c-y' -> 'l3tl15958'; the slot part may be missing."""
    return re.sub(r'-[0-9a-f]{8}(-[0-9a-z]{1,2})?$', '', tag or '')


def local(now):
    try:
        from zoneinfo import ZoneInfo
        import datetime
        return datetime.datetime.fromtimestamp(now, ZoneInfo('Australia/Sydney')).strftime('%H:%M:%S %Z')
    except Exception:   # noqa: BLE001
        return time.strftime('%H:%M:%S UTC', time.gmtime(now))


def changes_words(d):
    """Pure. The "Changes" figures as words, shared by the page and the text view."""
    s = d['changes']
    net = s['net_24h']
    return {'net': 'not known (the train\'s record is under a day old)' if not s['covers_24h'] else 'the same as 24 hours ago' if net == 0 else '%d %s than 24 hours ago' % (abs(net), 'more' if net > 0 else 'fewer'),
            'avg': '%.1f' % (s['merged_12h'] / 12.0),
            'oldest': ('%.0f days (#%d)' % (s['oldest']['days'], s['oldest']['pr'])) if s['oldest'] else 'not known',
            'github': 'not known: GitHub has not answered yet' if d.get('meta_age') is None else 'read from GitHub %s ago' % dur(d['meta_age'] / 60.0),
            'kinds': [(k, ('fix for %s' % d['relno']) if (k == 'fix' and d.get('relno')) else {'fix': 'fix for the next release', 'tool': 'tooling'}.get(k, KIND_CHIP[k]), s['kinds'].get(k, 0))
                      for k in ('plan', 'fix', 'tool', 'other', 'unknown') if k != 'unknown' or s['kinds'].get(k)],
            'targets': [(n, s['targets'].get(k, 0)) for k, n in (('main', 'main'), ('agents', 'the agents branch'), ('unknown', 'not known')) if k != 'unknown' or s['targets'].get(k)],
            'docs': docs_words(s.get('touch') or {}, d.get('docs_rule'))}


def docs_words(t, rule):
    """Pure. The "Documentation only" figure of the Changes card -> (the figure, a caveat or ''). t: change_summary()'s
    'touch' counts; rule: was the shared pattern there to read."""
    if not rule:
        return 'not known', 'the shared pattern for a documentation file could not be read'
    n, m, k = t.get('docs', 0), t.get('docs_draft', 0), t.get('unknown', 0)
    return ('%d open (%s)' % (n, '1 draft' if m == 1 else '%d drafts' % m),
            ('the files of %s are not fully known, so %s not counted' % (count_of(k, 'more change'), 'it is' if k == 1 else 'they are')) if k else '')


def changes_text(d):
    """Pure. The "Changes" card as a few lines of text."""
    s, w = d['changes'], changes_words(d)
    return ['CHANGES: %d open (%s). Merged: %d in the last hour, %d in 24 h, %s an hour over 12 h. Opened: %d in the last hour, %d in 24 h.' % (
                s['open'], w['net'], s['merged_1h'], s['merged_24h'], w['avg'], s['opened_1h'], s['opened_24h']),
            '  hour    ' + ' '.join('%3s' % x['h'] for x in s['hours']) + '  (local; the last is the hour so far)',
            '  merged  ' + ' '.join('%3d' % x['merged'] for x in s['hours']),
            '  opened  ' + ' '.join('%3d' % x['opened'] for x in s['hours']),
            '  open, by where each stands: ' + '; '.join('%s %d' % (name, s['groups'].get(k, 0)) for k, name, _ in GROUPS),
            '  by kind: ' + ', '.join('%s %d' % (n, c) for _, n, c in w['kinds']) + '. By target: ' + ', '.join('%s %d' % x for x in w['targets'])
            + '. Oldest ready change for main: %s. Titles and branches %s.' % (w['oldest'], w['github']),
            '  documentation only: %s%s. Touching the backend: %d; not known: %d.' % (w['docs'][0], (' (%s)' % w['docs'][1]) if w['docs'][1] else '', (s.get('touch') or {}).get('backend', 0),
                                                                                        (s.get('touch') or {}).get('unknown', 0))]


def text(d):
    f = lambda v, s='%.1f': (s % v) if v is not None else '-'
    out = ['BUILD SERVERS  %s (%s UTC)' % (local(d['now']), time.strftime('%H:%M:%S', time.gmtime(d['now']))), d['headline'], '']
    out += changes_text(d) + guests_text(d) + ['']
    rel = rel_name(d.get('relno'), 'RELEASE')
    for h in sorted(d['hosts']):
        v = d['hosts'][h]
        word, _ = state_of(v['load1'], v['load5'], d['hold'])
        out.append('%s: %s. Load %.0f of %d cores now (%d%%), %.0f over 5 min (starts pause at %.0f). CPU pressure %s%%, I/O %s%%. %d of %d slots busy. Figures %.0f s old%s' % (
            h.upper(), word, v['load1'], CORES, round(100 * v['load1'] / CORES), v['load5'], d['hold'], f(v['cpu60']), f(v['io10']), len(v['slots']), len(SLOTS.get(h, [])), v['age'], ' (STALE)' if v['age'] > 60 else ''))
        if v.get('mem'):
            out.append('  memory: %.0f GB free of %.0f GB; %d out-of-memory kills since start' % (v['mem']['free_g'], v['mem']['total_g'], v['mem']['oom']))
        out.append('  next start: ' + (v.get('holding') or '-'))
        for s, r in sorted(v['slots'].items(), key=lambda kv: -(kv[1]['mins'] or 0)):
            out.append('  %-3s #%-6s %-34s %-10s %5s cores %5s GB %4s min%s%s%s  %s%s' % (s, r['pr'] or '-', r['what'][:34], r['lane'], f(r.get('cores')), f(r.get('mem_g')), f(r['mins'], '%.0f'),
                       (' of ~%.0f' % r['typ']) if r['typ'] else (' of ~%.0f or ~%.0f' % r['both']) if r.get('both') else '',
                       ('  LONG' if r['long'] else '') + ('  DRAFT' if r.get('draft') else ''), ('  ' + rel) if r['release'] else '', (r['title'] or '')[:60], ('  [%s]' % r['est']) if r.get('est') else ''))
        idle = [s for s in SLOTS.get(h, []) if s not in v['slots']]
        out.append('  idle slots (%d): %s' % (len(idle), ' '.join(idle) or 'none'))
        out.append('')
    out.append('WAITING FOR A SLOT: %d launches for %d changes' % (sum(x['n'] for x in d['queue']), len(d['queue'])))
    for x in d['queue'][:10]:
        out.append('  class %d  #%-6s %-9s waited %-11s %d launch(es): %-30s %s' % (x['cls'], x['pr'], x['info']['chip'], dur(x['wait']), x['n'], x['what'][:30], (x['title'] or '')[:60]))
    r = d['recent']
    out.append('')
    out.append('LAST HOUR: %d started, %d finished green, %d red, %d stopped as superseded' % (d['started_1h'], r['green'], r['red'], r['stopped']))
    for x in r['reds'][:6]:
        out.append('  RED %2.0f min ago  #%-6s %-30s %s' % (x['mins_ago'], x['pr'] or '-', x['what'][:30], (x['title'] or '')[:60]))
    out.append('MERGE QUEUES: ' + '; '.join('%s %d%s' % (k, len(v), (' (first #%s)' % v[0]['pr']) if v else '') for k, v in d['merge'].items()))
    return '\n'.join(out)


CSS = """
:root{color-scheme:light dark;--bg:#f5f6f8;--card:#fff;--ink:#84171a;--mute:#5a636e;--line:#d0d5db;--track:#e4e7eb;--fill:#3b6ea5;--ok:#1f7a4a;--warn:#946200;--crit:#b3261e;
 --h1:#eef3f9;--h2:#cfe0f3;--h3:#a3c3e8;--h4:#6b9bd3;--h5:#2c5a93;--h5ink:#fff;--kp:#6b3baa;--kf:#a35e16;--kt:#9f1d57;--ko:#1479b0;--kink:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#101316;--card:#191d22;--ink:#e9ecef;--mute:#9aa4af;--line:#333b44;--track:#262c33;--fill:#7aa7d9;--ok:#5fc28b;--warn:#e0b252;--crit:#f28b82;
 --h1:#1d242c;--h2:#92364b;--h3:#2a4a6e;--h4:#35639a;--h5:#8ab6ea;--h5ink:#0e1114;--kp:#7575e9;--kf:#c29238;--kt:#d35182;--ko:#1facce;--kink:#0e1114}}
*{box-sizing:border-box}body{margin:0;padding:20px 24px;background:var(--bg);color:var(--ink);font:15px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}
h1{font-size:22px;margin:0}.when{color:var(--mute);margin:2px 0 8px}.head{font-size:17px;margin:0 0 14px;max-width:1200px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px;align-items:start;margin-bottom:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;min-width:0}
.card h2{font-size:20px;margin:0 0 10px;display:flex;justify-content:space-between;align-items:center}
.badge{font-size:13px;font-weight:600;padding:3px 10px;border-radius:999px;border:1.5px solid currentColor;white-space:nowrap}.ok{color:var(--ok)}.warn{color:var(--warn)}.crit{color:var(--crit)}
.tiles{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin-bottom:6px}.tile{border-radius:8px;padding:6px 10px}.tile .k{font-size:13px;opacity:.8}.tile .v{font-size:30px;font-weight:650;line-height:1.15;font-variant-numeric:tabular-nums}.tile .u{font-size:12.5px;opacity:.8}
.hh1{background:var(--h1)}.hh2{background:var(--h2)}.hh3{background:var(--h3)}.hh4{background:var(--h4)}.hh5{background:var(--h5);color:var(--h5ink)}
.meter{position:relative;height:12px;background:var(--track);border-radius:6px;margin:10px 0 28px}.meter i{position:absolute;left:0;top:0;bottom:0;background:var(--fill);border-radius:6px}
.meter b{position:absolute;top:-4px;bottom:-4px;width:2px;background:var(--ink)}.meter span{position:absolute;top:17px;font-size:12px;color:var(--mute);white-space:nowrap}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:center;font-size:12.5px;color:var(--mute);margin:0 0 10px}.legend i{display:inline-block;width:16px;height:12px;border-radius:3px;border:1px solid var(--line);vertical-align:-1px;margin-right:5px}
.legend i.free{background:transparent;border-style:dashed}
h3{font-size:14px;color:var(--mute);font-weight:600;margin:12px 0 8px}
.slots{display:grid;grid-template-columns:repeat(auto-fill,minmax(205px,1fr));gap:7px}
.slot{border:1px solid var(--line);border-radius:8px;padding:7px 9px;min-width:0;min-height:86px}
.slot.free{border-style:dashed;color:var(--mute);background:transparent;display:flex;align-items:center;gap:8px;min-height:86px}
.slot.rel{border-left:5px solid var(--ink)}.slot.draft{border:2px dashed #7b3fa0;background-image:repeating-linear-gradient(135deg,transparent 0 7px,rgba(123,63,160,.16) 7px 14px)}.tag.dr{color:#7b3fa0;background:#f1e6f8}
.slot .top{display:flex;justify-content:space-between;gap:6px;align-items:baseline}.slot .sl{font-size:12px;font-weight:650;border:1px solid currentColor;border-radius:4px;padding:0 5px;opacity:.75;margin-right:6px}
.slot .top>span:first-child{display:flex;flex-wrap:wrap;align-items:baseline;row-gap:2px;min-width:0}
.slot .pr{font-weight:700;font-size:15.5px}.slot .cores{font-weight:650;white-space:nowrap;font-variant-numeric:tabular-nums}
.slot .what{font-weight:600;font-size:13.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.slot .ttl{font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.slot .ttl .tx{opacity:.85}
.slot .meta{font-size:12px;opacity:.85;display:flex;justify-content:space-between;gap:6px;white-space:nowrap}.slot .meta span:first-child{overflow:hidden;text-overflow:ellipsis}
.bar{height:4px;background:rgba(127,127,127,.3);border-radius:2px;margin-top:4px;overflow:hidden}.bar i{display:block;height:100%;background:currentColor;opacity:.75}
.tag{font-size:11px;font-weight:700;border:1px solid currentColor;border-radius:4px;padding:0 4px;margin-left:5px;white-space:nowrap}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:6px 12px 6px 0;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums;vertical-align:top}th{color:var(--mute);font-weight:500;font-size:13px}
td.t{max-width:0;width:46%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.num{white-space:nowrap}
.next{border-left:4px solid var(--fill);padding:6px 10px;margin:0 0 12px;background:var(--h1);border-radius:0 6px 6px 0;font-size:14px}.next b{font-weight:650}
.key{margin-bottom:16px}details.key{display:block}details.key>summary{cursor:pointer;list-style:none;border-radius:6px}details.key>summary::-webkit-details-marker{display:none}details.key>summary:focus-visible{outline:2px solid var(--line);outline-offset:4px}details.key:not([open])>summary h2{margin-bottom:0}.fold{font-size:13px;font-weight:500;opacity:.75}.fold::after{content:'hide \\25B4'}details.key:not([open]) .fold::after{content:'show \\25BE'}.key h2{margin-bottom:8px}.key dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:6px 28px;margin:0}
.key dt{font-weight:650;display:inline}.key dd{display:inline;margin:0;color:var(--ink)}.key div{font-size:13.5px;line-height:1.45}
.sw{display:inline-block;width:18px;height:13px;border-radius:3px;border:1px solid var(--line);vertical-align:-2px;margin:0 4px 0 8px}.sw.free{background:transparent;border-style:dashed}
.foot{color:var(--mute);font-size:13px;margin:10px 0 0}.stale{color:var(--crit);font-weight:600}
.chip{display:inline-block;font-size:11px;font-weight:700;line-height:1.45;border-radius:4px;padding:0 5px;margin-right:5px;color:var(--kink);white-space:nowrap;vertical-align:1px;box-shadow:0 0 0 1px var(--card)}
.key dt .chip:last-child{margin-right:0}
.kc-plan{background:var(--kp)}.kc-fix{background:var(--kf)}.kc-tool{background:var(--kt)}.kc-other{background:var(--ko)}.kc-unknown{background:var(--card);color:var(--mute);box-shadow:inset 0 0 0 1px var(--mute)}
.slot.k-plan{border-top:4px solid var(--kp)}.slot.k-fix{border-top:4px solid var(--kf)}.slot.k-tool{border-top:4px solid var(--kt)}.slot.k-other{border-top:4px solid var(--ko)}
.slot[tabindex],tr.chg{position:relative;cursor:default}.slot[tabindex]:focus-visible,tr.chg:focus-visible{outline:2px solid var(--fill);outline-offset:1px}
tr.chg>td:first-child{position:relative;border-left:4px solid transparent;padding-left:8px}
tr.k-plan>td:first-child{border-left-color:var(--kp)}tr.k-fix>td:first-child{border-left-color:var(--kf)}tr.k-tool>td:first-child{border-left-color:var(--kt)}tr.k-other>td:first-child{border-left-color:var(--ko)}
.tip{display:none;position:absolute;left:0;top:calc(100% + 6px);z-index:30;width:460px;max-width:92vw;background:var(--card);color:var(--ink);border:1px solid var(--mute);border-radius:8px;
 box-shadow:0 8px 26px rgba(0,0,0,.32);padding:10px 12px;font-size:13px;font-weight:400;line-height:1.42;white-space:normal;text-align:left;pointer-events:none;overflow-wrap:anywhere}
.slot:hover>.tip,.slot:focus-visible>.tip,tr.chg:hover .tip,tr.chg:focus-visible .tip{display:block}
.tip p{margin:0 0 5px}.tip p:last-child{margin:0}.tip b{font-weight:650}.tip .run{color:var(--mute);border-top:1px solid var(--line);padding-top:5px}
#paused{position:fixed;right:12px;bottom:10px;z-index:40;background:var(--card);color:var(--mute);border:1px solid var(--line);border-radius:999px;padding:3px 12px;font-size:12.5px}
.chgs{margin-bottom:16px}.chgs h2{margin-bottom:8px}.cg{display:grid;grid-template-columns:minmax(250px,.9fr) minmax(330px,1.15fr) minmax(400px,1.7fr);gap:8px 24px;align-items:start}
@media (max-width:1150px){.cg{grid-template-columns:1fr}}
.chgs .tiles{grid-template-columns:1fr 1fr;gap:6px 10px;margin:0}.chgs .tile{padding:2px 0}.chgs .tile .v{font-size:25px}
.chgs h3{margin:0 0 6px}.strip{display:grid;grid-template-columns:auto repeat(12,minmax(0,1fr));gap:3px 4px;align-items:end;font-variant-numeric:tabular-nums}
.strip .rl{font-size:12.5px;color:var(--mute);padding-right:6px;align-self:center}.strip .hb{display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:46px;font-size:12px}
.strip .hb i{display:block;width:100%;max-width:20px;min-height:1px;background:var(--fill);border-radius:3px 3px 0 0}.strip .hb b{font-weight:600}.strip .hb.z b{color:var(--mute);font-weight:400}
.strip .hr{font-size:11.5px;color:var(--mute);text-align:center;border-top:1px solid var(--line);padding-top:1px}.strip .hr.cur{color:var(--ink);font-weight:650}
.grp{list-style:none;margin:0 0 6px;padding:0;columns:2;column-gap:22px;font-size:13.5px}.grp li{break-inside:avoid;padding:1px 0;display:flex}.grp li b{flex:0 0 30px;text-align:right;margin-right:7px;font-variant-numeric:tabular-nums}
.gst{margin-bottom:16px}.gst h2{margin-bottom:6px}.gst .lead{margin:0 0 8px;font-size:14.5px;max-width:1200px}
.gst .tiles{grid-template-columns:repeat(7,minmax(0,1fr));gap:6px 16px;margin:0 0 8px}.gst .tile{padding:2px 0}.gst .tile .v{font-size:25px}.gst .tile .u{overflow-wrap:anywhere}
@media (max-width:1150px){.gst .tiles{grid-template-columns:repeat(2,minmax(0,1fr))}}
.gst table{font-size:13.5px}.gst td{padding:5px 12px 5px 0}.gst td.t{width:19%}.gst td.st{min-width:150px}.gst td.rn{min-width:270px;overflow-wrap:anywhere}.gst td .tag{margin:0 4px 0 0}.gst .why{color:var(--mute)}
.kc-guest{background:var(--card);color:var(--ink);box-shadow:inset 0 0 0 1.5px var(--ink)}.kc-docs{background:var(--card);color:var(--mute);box-shadow:inset 0 0 0 1.5px var(--mute)}.slot .est{font-size:12px;line-height:1.3;margin-top:3px;white-space:normal;overflow-wrap:anywhere}
.kc-warn{background:var(--warn)}.kc-note{background:var(--card);color:var(--warn);box-shadow:inset 0 0 0 1.5px var(--warn)}
.grp li.z{color:var(--mute)}.by{font-size:13px;margin:3px 0 0}.by .chip{margin:0 3px 0 8px}.by .n{font-variant-numeric:tabular-nums;font-weight:650}
.panels{display:flex;flex-direction:column;gap:12px}.panels>.panel{margin:0;width:100%;box-sizing:border-box}
details.panel>summary{cursor:pointer;list-style:none;border-radius:6px}details.panel>summary::-webkit-details-marker{display:none}details.panel>summary:focus-visible{outline:2px solid var(--fill);outline-offset:4px}
details.panel>summary h2{margin:0 0 4px;flex-wrap:wrap;gap:4px 10px}.panel[open]>summary{margin-bottom:12px}
.panel .sum{display:flex;justify-content:space-between;align-items:baseline;gap:10px;font-size:13.5px;line-height:1.4;color:var(--mute)}.panel .sum .st{min-width:0;overflow-wrap:anywhere}.panel .sum .fold{flex:none;opacity:1}
details.panel:not([open])>summary .fold::after{content:'show \\25BE'}
.panel:not([open]){padding:12px 14px}.panel:not([open])>summary h2{font-size:16.5px}.panel:not([open])>summary .badge{white-space:normal;font-size:12px;padding:2px 8px}
.panel[data-alert=warn]{border-left:4px solid var(--warn)}.panel[data-alert=crit]{border-left:4px solid var(--crit)}
.ctl{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 12px;font-size:13px;color:var(--mute)}
.ctl button{font:inherit;font-size:13px;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:999px;padding:3px 12px;cursor:pointer}.ctl button:focus-visible{outline:2px solid var(--fill);outline-offset:2px}
html.lp-wait #main{visibility:hidden;animation:lpshow 0s 1.5s forwards}@keyframes lpshow{to{visibility:visible}}
"""


# The page keeps itself fresh with this script, not a whole-page reload: every EVERY seconds it fetches its own address
# and swaps the main block's content, and it does NOT while the pointer is on a slot or a waiting change (or one has
# keyboard focus), so the note under the pointer stays until the reader moves off. Opened as a file (no fetch), it
# reloads instead, under the same rule. It also keeps each note inside the window.
SCRIPT = """
(function(){
var every=EVERY*1000, HOT='.slot[tabindex]:hover,tr.chg:hover', KEY='.slot[tabindex]:focus-visible,tr.chg:focus-visible,details.panel>summary:focus-visible', skipped=false, busy=false, LP='live-panel:';
function reading(){
  if(document.querySelector(HOT)) return true;
  var a=document.activeElement;
  try{ return !!(a && a.matches && a.matches(KEY)); }catch(x){ return false; }
}
function place(el){
  var t=el && el.querySelector('.tip'); if(!t) return;
  t.style.position='fixed'; t.style.left='0px'; t.style.top='0px';
  var r=el.getBoundingClientRect(), w=t.offsetWidth, h=t.offsetHeight, W=document.documentElement.clientWidth, H=window.innerHeight;
  var x=Math.max(8,Math.min(r.left,W-w-8)), y=r.bottom+6;
  if(y+h>H-8){ y=r.top-h-6; if(y<8) y=Math.max(8,H-h-8); }
  t.style.left=x+'px'; t.style.top=y+'px';
}
function near(ev){ var t=ev.target; return t && t.closest ? t.closest('.slot[tabindex],tr.chg') : null; }
function note(on){ var n=document.getElementById('paused'); if(n) n.hidden=!on; }
function tick(){
  if(reading()){ skipped=true; note(true); return; }
  skipped=false; note(false);
  if(location.protocol==='file:' || !window.fetch || !window.DOMParser){ location.reload(); return; }
  if(busy) return;
  busy=true;
  fetch(location.href,{cache:'no-store'}).then(function(r){ if(!r.ok) throw new Error('not read'); return r.text(); }).then(function(t){
    var doc=new DOMParser().parseFromString(t,'text/html'), m=doc.getElementById('main'), here=document.getElementById('main');
    if(!m || !here || reading()) return;
    if(m.getAttribute('data-v')!==here.getAttribute('data-v')){ location.reload(); return; }
    panels(m); here.innerHTML=m.innerHTML;
  }).catch(function(){}).then(function(){ busy=false; });
}
function left(){ if(skipped) setTimeout(function(){ if(skipped && !reading()) tick(); },700); }
document.addEventListener('mouseover',function(ev){ place(near(ev)); });
document.addEventListener('focusin',function(ev){ place(near(ev)); });
document.addEventListener('mouseout',left);
document.addEventListener('focusout',left);
document.addEventListener('keydown',function(ev){ if(ev.key==='Escape' && document.activeElement && document.activeElement.blur) document.activeElement.blur(); });
window.addEventListener('scroll',function(){ place(document.querySelector(HOT)); },true);
window.addEventListener('resize',function(){ place(document.querySelector(HOT)); });
// Panels: the reader's open or closed choice for each panel is kept in this browser under the panel's id and put back
// on load and on every update in place, before the new content is shown. With no choice kept, the page's own default
// stands (open only while the panel carries a warning). Only a click on a panel's title (or Enter or Space on it, which
// the browser turns into a click) or Open all / Close all records a choice: a default never does.
function choice(id){ try{ return localStorage.getItem(LP+id); }catch(e){ return null; } }
function keep(d,open){ try{ localStorage.setItem(LP+d.id, open ? 'open' : 'closed'); }catch(e){} }
function panels(root){
  var ps=root.querySelectorAll('details.panel[id],details.key[id]');
  for(var i=0;i<ps.length;i++){ var c=choice(ps[i].id); if(c==='open') ps[i].open=true; else if(c==='closed') ps[i].open=false; }
}
document.addEventListener('click',function(ev){
  var t=ev.target; if(!t || !t.closest) return;
  var s=t.closest('summary'), d=s && s.parentNode;
  if(d && d.matches && d.matches('details.panel[id],details.key[id]')){ keep(d,!d.open); return; }
  var b=t.closest('button[data-all]'); if(!b) return;
  var open=b.getAttribute('data-all')==='open', ps=document.querySelectorAll('details.panel[id]');
  for(var i=0;i<ps.length;i++){ ps[i].open=open; keep(ps[i],open); }
});
try{ panels(document); }finally{ document.documentElement.classList.remove('lp-wait'); }
setInterval(tick,every);
})();
"""


def tip_html(i, run=''):
    """Pure. The note shown while the pointer is on a slot or a waiting change: short lines in plain words. Titles and
    descriptions are other people's text, so every piece is escaped here."""
    e = html.escape
    out = []
    if i.get('pr'):
        out.append('<p><b>#%s:</b> %s</p>' % (e(str(i['pr'])), e(i.get('plain') or 'no title on record')))
        what = i.get('for')
        out.append('<p><b>What it is for:</b> %s</p>' % e(what or ('not known: GitHub has not been read for this change yet' if what is None else 'No description was written for this change.')))
    else:
        out.append('<p><b>No change number is on record for this run.</b></p>')
    out.append('<p><b>Release:</b> %s</p><p><b>Kind:</b> %s</p>' % (e(i.get('release') or 'not known'), e(i.get('kindwords') or 'not known')))
    if i.get('who') == 'guest':
        out.append('<p><b>Author:</b> %s, a guest (outside) author</p>' % e(str(i.get('author') or '')))
    if i.get('docs') is True:
        out.append('<p><b>Tests:</b> %s</p>' % e(DOCS_NOTE[len('Tests: '):]))
    if run:
        out.append('<p class="run">%s</p>' % e(run))
    return '<div class="tip" role="tooltip">%s</div>' % ''.join(out)


def chip_html(i):
    """Pure. The kind of a change as a short word on its colour ('' for a run with no change number)."""
    return ('<span class="chip kc-%s">%s</span>' % (i['kind'], html.escape(i['chip']))) if i.get('kind') else ''


def guest_chip(i):
    """Pure. The word 'guest' beside the kind chip of a change written by an outside author; '' for everyone else."""
    return '<span class="chip kc-guest">guest</span>' if i.get('who') == 'guest' else ''


def docs_chip(i):
    """Pure. The words 'docs only' beside the kind chip of a change that touches documentation only; '' otherwise."""
    return '<span class="chip kc-docs">docs only</span>' if i.get('docs') is True else ''


# ---------------------------------------------------------------------------------------------------------------------
# Panels (the Captain, 10 Dec): every section is a <details> panel. Folded, it is a small dashboard tile: its title, its
# badge and ONE line that sums up what the panel shows, worked out from the same figures the panel draws (never a new
# figure; a figure the page has not got is "not read"). Open, it spans the page and shows the whole section under that
# line. A panel whose badge is an alert (warn or crit) is open by default; the reader's own choice, kept in the browser,
# wins over that (SCRIPT).
NOT_READ = 'not read'
DOT = ' · '


def panel(pid, title, badge, summary, body, alert=None, cls=''):
    """Pure. One section as a panel. badge: its HTML ('' for none); summary: plain words, escaped here; body: the
    section's HTML; alert: 'warn' or 'crit' makes it open by default and marks the tile; pid: a stable id (the browser
    keeps the reader's choice under it)."""
    al = alert if alert in ('warn', 'crit') else None
    return ('<details class="card panel%s" id="%s"%s%s><summary><h2><span>%s</span>%s</h2><span class="sum"><span class="st">%s</span><span class="fold"></span></span></summary>%s</details>' % (
        (' ' + cls) if cls else '', html.escape(pid), (' data-alert="%s"' % al) if al else '', ' open' if al else '', html.escape(title), badge,
        html.escape(summary or NOT_READ), body))


def panel_id(name):
    """Pure. A stable panel id from a name: 'worker_a' -> 'p-host-worker_a'."""
    return 'p-host-' + (re.sub(r'[^A-Za-z0-9_-]+', '-', str(name)).strip('-') or 'x')


def host_summary(v, n_slots):
    """Pure. A server's tile line: slots in use, the 5-minute load against its cores, disk free, what is placed on it
    and waiting, and whether its figures are stale. The same figures as the server's panel."""
    v = v or {}
    l5, disk, age, placed = v.get('load5'), v.get('disk_free_gb'), v.get('age'), v.get('placed_waiting')
    nd = sum(1 for r in (v.get('slots') or {}).values() if r.get('draft'))
    out = ['%d of %d slots running%s' % (len(v.get('slots') or {}), n_slots, (' (%d of them a draft\'s tests)' % nd) if nd else ''),
           ('load %.0f over 5 min, of %d cores' % (l5, CORES)) if l5 is not None else 'load ' + NOT_READ,
           ('%.0f GB disk free' % disk) if disk is not None else 'disk free ' + NOT_READ]
    if v.get('mem'):
        out.insert(2, '%.0f of %.0f GB memory free' % (v['mem']['free_g'], v['mem']['total_g']))
    if placed:
        out.append('%d placed here and waiting' % placed)
    if age is None:
        out.append('age of the figures ' + NOT_READ)
    elif age > 60:
        out.append('figures STALE, %.0f s old' % age)
    return DOT.join(out)


def waiting_summary(queue):
    """Pure. The "Waiting for a slot" tile line: launches, changes and the longest wait (with its change)."""
    if queue is None:
        return NOT_READ + ': the waiting list could not be read this round'
    if not queue:
        return 'Nothing is waiting for a slot.'
    top = max(queue, key=lambda x: x.get('wait') or 0)
    nq = sum(x['n'] for x in queue)
    return '%d %s for %d %s waiting%slongest %s (#%s)' % (nq, 'launch' if nq == 1 else 'launches', len(queue), 'change' if len(queue) == 1 else 'changes', DOT,
                                                          dur(top.get('wait') or 0), top.get('pr') or '?')


def lasthour_summary(d):
    """Pure. The "Last hour" tile line: runs started, green, red and stopped, changes merged in the hour (the Changes
    panel's figure) and the changes signed and waiting to merge."""
    r, started = d.get('recent'), d.get('started_1h')
    if r is None or started is None:
        return NOT_READ + ': the train\'s record of runs could not be read this round'
    merged = (d.get('changes') or {}).get('merged_1h')
    queued = sum(len(v) for v in (d.get('merge') or {}).values()) if d.get('merge') is not None else None
    return DOT.join(['%d started' % started, '%d green' % r['green'], '%d red' % r['red'], '%d stopped' % r['stopped'],
                     ('%d merged' % merged) if merged is not None else 'merged ' + NOT_READ,
                     ('%d signed, waiting to merge' % queued) if queued is not None else 'merge queues ' + NOT_READ])


def changes_summary(d):
    """Pure. The "Changes" tile line: the open count, the two largest groups of where they stand, and merged in the last hour."""
    s = d.get('changes')
    if not s:
        return NOT_READ + ': the train\'s record of changes could not be read this round'
    big = sorted(((n, k) for k, n in s['groups'].items() if n), key=lambda x: (-x[0], [g for g, _, _ in GROUPS].index(x[1]) if x[1] in GROUP_NAME else 99))[:2]
    return DOT.join(['%d open' % s['open'], ('most: ' + ', '.join('%s %d' % (GROUP_NAME.get(k, k), n) for n, k in big)) if big else 'no open change in any group',
                     '%d merged in the last hour' % s['merged_1h']])


def guests_summary(g):
    """Pure. The "Guest changes" tile line: how many are open and by whom, and how many have waited past the mark."""
    if g is None:
        return NOT_READ + ': the train\'s record of changes could not be read this round'
    if not g['total'] or not g['open']:
        return 'No guest change is open.'
    out = ['%d open (%s)' % (g['open'], ', '.join('%s %d' % kv for kv in g['by'][:2]) + (', and more' if len(g['by']) > 2 else ''))]
    if g['untested']:
        out.append('%d not yet tested after %d h' % (g['untested'], GUEST_GAP // 3600))
    if g['own_pending']:
        out.append('%d with own tests not yet run' % g['own_pending'])
    if not g['untested'] and not g['own_pending']:
        out.append('none waiting untested past %d h' % (GUEST_GAP // 3600))
    return DOT.join(out)


def prtrack_summary(t):
    """Pure. The "Every open PR" tile line: open, the LOST, STUCK and FORGOTTEN counts (drafts left out, as on the
    badge) and the owner with the most flagged."""
    t = t or {'unread': 'not gathered'}
    if 'unread' in t:
        return '%s: the tracker\'s file could not be read (%s)' % (NOT_READ, t['unread'])
    recs = t['recs']
    flagged = [r for r in recs if r.get('flag') and r.get('stage') != 'DRAFT']
    fc = collections.Counter(r['flag'] for r in flagged)
    by = collections.Counter(r.get('owner') or '?' for r in flagged)
    top = sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))[:1]
    return DOT.join(['%d open' % len(recs), '%d LOST, %d STUCK, %d FORGOTTEN' % (fc['LOST'], fc['STUCK'], fc['FORGOTTEN'])]
                    + (['most flagged: %s (%d)' % top[0]] if top else ['none flagged']))


def guests_card(d):
    """Pure. The "Guest changes" card: how many changes outside authors have open, what became of the others, the test
    runs the train gave them, and one row for each open one. Logins, titles and labels are escaped here."""
    e = html.escape
    g = d.get('guests')
    badge = '<span class="badge%s"%s>%s</span>'
    wrap = lambda b, body, alert=None: panel('p-guests', 'Guest changes', b, guests_summary(g), body, alert, 'gst')
    if g is None:
        return wrap(badge % ('', ' style="color:var(--mute)"', 'not known'), '<p class="foot">Not known this round: the train\'s record of changes could not be read.</p>')
    if not g['total']:
        return wrap(badge % ('', ' style="color:var(--mute)"', 'none'), '<p class="foot">No change by a guest (outside) author is open, and the train\'s record holds none.</p>')
    w = guests_words(g)
    mark = ''.join(' &middot; %s%s' % ('&#9650; ' if (g['untested'] and n == 0) else '', e(m)) for n, m in enumerate(w['marks']))       # the mark is for "not yet tested" only
    b = badge % ((' warn', '', '%d open%s' % (g['open'], mark)) if g['untested'] else ('', ' style="color:var(--mute)"', '%d open%s' % (g['open'], mark)))
    out = []
    out.append('<p class="lead">%s</p>' % e(w['lead']))
    out.append('<div class="tiles">' + ''.join('<div class="tile"><div class="k">%s</div><div class="v">%s</div><div class="u">%s</div></div>' % tuple(e(x) for x in t) for t in (
        ('Open now', '%d' % g['open'], w['names']),
        ('Opened, last 24 hours', '%d' % g['opened_24h'], w['opened']),
        ('Merged', '%d' % g['merged'], '%s; %d in the last 24 hours' % (w['since'], g['merged_24h'])),
        ('Closed without merging', '%d' % g['closed'], '%s; %d in the last 24 hours' % (w['since'], g['closed_24h'])),
        ('Standard checks run', w['checked'], w['checks']),
        ('Own test runs finished', '%d' % g['runs']['finished'], '%s; %s' % (w['runs'], w['now'])),
        ('Build-slot hours used', w['hours'], w['share'] + ' (own test runs only)'))) + '</div>')
    if g['rows']:
        out.append('<table><tr><th>Change</th><th>What it is</th><th>Author</th><th>Open for</th><th>Where it stands</th><th>Checks and test runs so far</th><th>From opening to its first test run</th><th>Labels</th></tr>')
        for r in g['rows']:
            x = guest_row_words(r, g)
            i = r.get('info') or {'pr': str(r['pr']), 'plain': plain_title(r['title']), 'for': None, 'kind': '', 'chip': '', 'author': r['author'], 'who': 'guest'}
            run = 'Open for %s. Where it stands: %s. %s. Its own tests on the train\'s record: %s. First test run: %s.%s' % (
                x['open'], x['stands'], x['checks'][:1].upper() + x['checks'][1:], x['runs'], x['first'], (' ' + x['launcher']) if x['launcher'] else '')
            chip = ('<span class="chip kc-warn">&#9650; not yet tested</span> ' if r['untested'] else '<span class="chip kc-note">own tests not yet run</span> ' if r['own_pending'] else '')
            out.append('<tr class="chg%s" tabindex="0"><td class="num"><b>#%d</b>%s</td><td class="t">%s%s</td><td class="num">%s</td><td class="num">%s</td><td class="st" title="%s">%s</td><td class="rn"><div>%s</div><div>its own tests: %s</div></td><td>%s%s%s</td><td>%s</td></tr>' % (
                (' k-%s' % i['kind']) if i.get('kind') else '', r['pr'], tip_html(i, run), chip_html(i) + docs_chip(i), e(plain_title(r['title']) or 'no title on record'), e(r['author']), e(x['open']),
                e(GROUP_WHY.get(r['group'], '')), e(x['stands']), e(x['checks']), e(x['runs']), chip, e(x['first']),
                ('. <span class="why">%s</span>' % e(x['launcher'])) if x['launcher'] else '',
                ''.join('<span class="tag">%s</span>' % e(str(l)) for l in r['labels']) or 'none'))
        out.append('</table>')
    out.append('<p class="foot">%s%s%sOldest first. The standard checks are a set of quick checks the train runs for an outside author\'s change before any of the change\'s own tests. '
               'Both marks are for a change that is ready (not a draft, not held) and has been open for more than %d hours: "not yet tested" means neither the standard checks nor a test run '
               'of its own on its present commit; "own tests not yet run" means the standard checks ran and no test run of its own has started. '
               'Own test runs, merges and closes are counted from the train\'s own record%s; the standard checks from the guest arm\'s.</p>' % (
                   ('and %d more open guest %s. ' % (g['more'], 'change' if g['more'] == 1 else 'changes')) if g['more'] else '',
                   (e(w['mismatch']) + ' ') if w['mismatch'] else '', (e(w['log']) + ' ') if w['log'] else '', GUEST_GAP // 3600,
                   (', which began on %s' % e(w['began'])) if w['began'] else ''))
    return wrap(b, ''.join(out), 'warn' if g['untested'] else None)


def changes_card(d):
    """Pure. The "Changes" card: merged and opened by the hour, and the open changes by where they stand."""
    e = html.escape
    if not d.get('changes'):
        return panel('p-changes', 'Changes', '<span class="badge" style="color:var(--mute)">%s</span>' % NOT_READ, changes_summary(d),
                     '<p class="foot">Not read this round: the train\'s record of changes could not be read.</p>', cls='chgs')
    s, w = d['changes'], changes_words(d)
    top = max([1] + [max(x['merged'], x['opened']) for x in s['hours']])
    badge = '<span class="badge" style="color:var(--mute)">%d open &middot; %s</span>' % (s['open'], e(w['net']))
    out = ['<div class="cg">']
    out.append('<div class="tiles">' + ''.join('<div class="tile"><div class="k">%s</div><div class="v">%s</div><div class="u">%s</div></div>' % t for t in (
        ('Merged, last hour', '%d' % s['merged_1h'], '%d in the last 24 hours' % s['merged_24h']),
        ('Opened, last hour', '%d' % s['opened_1h'], '%d in the last 24 hours' % s['opened_24h']),
        ('Merged an hour', w['avg'], 'average over the last 12 hours'),
        ('Oldest ready for main', ('%.0f days' % s['oldest']['days']) if s['oldest'] else 'not known', ('change #%d, not a draft' % s['oldest']['pr']) if s['oldest'] else 'no creation date on record'))) + '</div>')
    cells = lambda key, word: ''.join('<span class="hb%s" title="%s:00 to %s:59%s: %d %s"><b>%d</b><i style="height:%.0fpx"></i></span>' % (
        '' if x[key] else ' z', e(x['h']), e(x['h']), ' so far' if x['now'] else '', x[key], word, x[key], 26.0 * x[key] / top) for x in s['hours'])
    out.append('<div><h3>Hour by hour, last 12 hours (local time)</h3><div class="strip"><span class="rl">Merged</span>%s<span class="rl">Opened</span>%s<span class="rl">Hour</span>%s</div>'
               '<p class="foot">Both rows use one scale. The last column is the hour so far.</p></div>' % (
                   cells('merged', 'merged'), cells('opened', 'opened'), ''.join('<span class="hr%s">%s</span>' % (' cur' if x['now'] else '', e(x['h'])) for x in s['hours'])))
    extra = {'signed': (' (%d must wait for another change to merge first)' % s['signed_behind']) if s.get('signed_behind') else ''}
    out.append('<div><h3>The %d open changes, by where each stands</h3><ul class="grp">%s</ul>' % (s['open'], ''.join(
        '<li%s title="%s"><b>%d</b>%s%s</li>' % ('' if s['groups'].get(k) else ' class="z"', e(why), s['groups'].get(k, 0), e(name), e(extra.get(k, ''))) for k, name, why in GROUPS)))
    out.append('<p class="by"><b>By kind:</b>%s</p>' % ''.join('<span class="chip kc-%s">%s</span><span class="n">%d</span>' % (k, e(n), c) for k, n, c in w['kinds']))
    out.append('<p class="by"><b>By target:</b> %s <span style="color:var(--mute)">&middot; titles and branches %s</span></p>' % (
        ' &middot; '.join('%s <span class="n">%d</span>' % (e(n), c) for n, c in w['targets']), e(w['github'])))
    out.append('<p class="by"><b>Documentation only:</b> <span class="n">%s</span>%s</p></div>' % (e(w['docs'][0]), (' <span style="color:var(--mute)">&middot; %s</span>' % e(w['docs'][1])) if w['docs'][1] else ''))
    out.append('</div>')
    return panel('p-changes', 'Changes', badge, changes_summary(d), ''.join(out), cls='chgs')


PRT_STAGES = [('REFUSED-IDLE', 'Refused, and nothing running or waiting for it'), ('SIGNED', 'Signed, not yet in the merge queue'),
              ('NO-VERDICT', 'Not yet judged by the signer at its latest commit'), ('RED', 'A test of its own failed: the lane fixes it'),
              ('IN-QUEUE', 'In the merge queue (waiting its turn or the merged-result check)'), ('TESTING', 'Tests running or waiting for a slot'),
              ('CONFLICT', 'Conflicts with its target: the lane rebases'), ('HELD', 'Held on purpose (hold label or file)'),
              ('STACKED', 'Built on another open change: waits for it'),
              ('WAIT-PARENT', 'Ruled to wait for another change to merge first'), ('DRAFT', 'Draft: not offered to the train')]
PRT_FLAGS = {'LOST': 'nothing in the train will act on it', 'STUCK': 'no progress at this step past its limit', 'FORGOTTEN': 'signed but not moving'}


def read_prtrack(now, path=None):
    """Every open PR's stage from the tracker's file (train/bin/measure/prtrack.py writes <state>/pr-track/latest.jsonl
    every 10 minutes). -> {'t', 'age', 'recs'} or {'unread': why}. Read only."""
    path = path or os.path.join(STATE, 'pr-track', 'latest.jsonl')
    try:
        with open(path) as fh:
            lines = fh.read(8 << 20).splitlines()
        t = json.loads(lines[0]).get('t')
        recs = [json.loads(x) for x in lines[1:] if x.strip()]
        return {'t': t, 'age': now - t if t else None, 'recs': recs}
    except (OSError, ValueError, IndexError, AttributeError) as e:
        return {'unread': type(e).__name__}


def prtrack_card(d):
    """Pure. The "Every open PR" card: how many are at each step, the ones flagged lost, stuck or forgotten by owner with
    the reason, and (folded) every open PR with its step, time there and owner."""
    e = html.escape
    t = d.get('prtrack') or {'unread': 'not gathered'}
    title = 'Every open PR: where it is and why'
    if 'unread' in t:
        return panel('p-prs', title, '<span class="badge" style="color:var(--crit)">%s</span>' % NOT_READ, prtrack_summary(t),
                     '<p class="foot">The tracker\'s file could not be read (%s). It is written by train/bin/measure/prtrack.py every 10 minutes.</p>' % e(t['unread']), 'crit')
    recs = t['recs']
    cnt = collections.Counter(r.get('stage') for r in recs)
    flagged = [r for r in recs if r.get('flag') and r.get('stage') != 'DRAFT']
    fc = collections.Counter(r['flag'] for r in flagged)
    hm = lambda m: ('%dd %dh' % (m // 1440, (m % 1440) // 60)) if m >= 1440 else (('%dh %dm' % (m // 60, m % 60)) if m >= 60 else '%dm' % m)
    link = lambda n: '<a href="https://git.example.invalid/ExampleOrg/sample_project/pull/%d" target="_blank" rel="noopener">#%d</a>' % (n, n)
    age = t.get('age')
    old = age is not None and age > 1800
    badge = ('<span class="badge" style="color:var(--%s)">%d open &middot; %d flagged '
             '(%d lost, %d stuck, %d forgotten) &middot; %s</span>' % ('crit' if flagged else 'mute', len(recs), len(flagged), fc['LOST'], fc['STUCK'], fc['FORGOTTEN'],
                                                                      ('<span class="stale">read %s ago</span>' % hm(int(age // 60))) if old else ('read %s ago' % hm(int((age or 0) // 60)))))
    out = []
    out.append('<ul class="grp">%s</ul>' % ''.join('<li%s title="%s"><b>%d</b>%s</li>' % ('' if cnt.get(k) else ' class="z"', e(k), cnt.get(k, 0), e(w)) for k, w in PRT_STAGES))
    if flagged:
        by = collections.defaultdict(list)
        for r in flagged:
            by[r.get('owner') or '?'].append(r)
        out.append('<h3>Needs someone: %d, by owner</h3><table><tr><th>Owner</th><th>Change</th><th>Flag</th><th>Step</th><th class="num">There for</th><th>Why (the signer\'s first reason) or title</th></tr>' % len(flagged))
        for o in sorted(by, key=lambda o: (-len(by[o]), o)):
            for r in sorted(by[o], key=lambda r: -r.get('mins', 0)):
                out.append('<tr><td>%s</td><td>%s</td><td title="%s">%s</td><td>%s</td><td class="num">%s</td><td class="t" title="%s">%s</td></tr>' % (
                    e(o), link(r['pr']), e(PRT_FLAGS.get(r['flag'], '')), e(r['flag']), e(r.get('stage', '')), hm(int(r.get('mins', 0))),
                    e(r.get('why') or r.get('title') or ''), e(r.get('why') or r.get('title') or '')))
        out.append('</table>')
    out.append('<details class="key" id="f-prs-all"><summary><h3>All %d open PRs <span class="fold"></span></h3></summary><table><tr><th>Change</th><th>Owner</th><th>Step</th><th class="num">There for</th>'
               '<th>Flag</th><th class="num">Rows at head</th><th>Title</th></tr>' % len(recs))
    rank = {k: i for i, (k, _) in enumerate(PRT_STAGES)}
    for r in sorted(recs, key=lambda r: (rank.get(r.get('stage'), 99), -r.get('mins', 0))):
        out.append('<tr><td>%s</td><td>%s</td><td>%s</td><td class="num">%s</td><td>%s</td><td class="num">%d</td><td class="t" title="%s">%s</td></tr>' % (
            link(r['pr']), e(r.get('owner') or ''), e(r.get('stage') or ''), hm(int(r.get('mins', 0))), e(r.get('flag') or ''), r.get('rows_at_head', 0),
            e(r.get('title') or ''), e(r.get('title') or '')))
    out.append('</table></details><p class="foot">Flags: LOST, %s; STUCK, %s; FORGOTTEN, %s. Time at a step counts from the change\'s last progress. '
               'Written every 10 minutes by train/bin/measure/prtrack.py.</p>' % (e(PRT_FLAGS['LOST']), e(PRT_FLAGS['STUCK']), e(PRT_FLAGS['FORGOTTEN'])))
    return panel('p-prs', title, badge, prtrack_summary(t), ''.join(out), 'crit' if flagged else None)


def page(d, every):
    e = html.escape
    f = lambda v, s='%.1f': (s % v) if v is not None else '-'
    scale = 130.0
    pct = lambda x: max(0.0, min(100.0, 100.0 * x / scale))
    relno = d.get('relno')
    rel = rel_name(relno)
    script = SCRIPT.replace('EVERY', '%d' % every)
    # lp-wait hides the panels until the script has put back the reader's open and closed choices, so a reload never
    # flashes every panel open; with no script the noscript style shows them at once, and a CSS timer shows them anyway.
    out = ['<!DOCTYPE html><html lang="en" class="lp-wait"><head><meta charset="utf-8"><noscript><meta http-equiv="refresh" content="%d"><style>html.lp-wait #main{visibility:visible!important}</style></noscript>'
           '<title>Build servers, live</title><style>%s</style></head><body>' % (every, CSS)]
    out.append('<div id="main" data-v="%s">' % hashlib.sha1((CSS + SCRIPT).encode()).hexdigest()[:10])
    out.append('<h1>Build servers, live</h1><p class="when">%s (%s UTC) &middot; updates every %d s &middot; scheduler: %s</p><p class="head">%s</p>' % (
        e(local(d['now'])), time.strftime('%H:%M:%S', time.gmtime(d['now'])), every, ('new v3 engine' if d.get('engine') else 'old picker (engine off)'), e(d.get('headline') or '')))
    out.append('<p class="ctl"><button type="button" data-all="open">Open all</button><button type="button" data-all="closed">Close all</button>'
               '<span>Each panel opens and closes on its title; this browser keeps your choice. A panel with a warning opens by itself until you choose.</span></p>')
    out.append('<div class="panels">')
    out.append(changes_card(d))
    out.append(guests_card(d))
    out.append(prtrack_card(d))
    sw = lambda c: '<i class="sw %s"></i>' % c
    ch = lambda k, t: '<span class="chip kc-%s">%s</span>' % (k, t)
    key = [
        ('Slot colour', 'how many CPU cores that test run used over the last minute. Darker means working harder:' + sw('free') + 'free' + sw('hh1') + 'under 1' + sw('hh2') + '1 to 4' + sw('hh3') + '4 to 8' + sw('hh4') + '8 to 16' + sw('hh5') + '16 or more cores. A run can be busy for an hour and then idle while it waits on something.'),
        ('Server colour', 'the two load boxes use the same blues for load as a share of the 96 cores:' + sw('hh1') + 'under 25%' + sw('hh2') + '25 to 50%' + sw('hh3') + '50 to 75%' + sw('hh4') + '75 to 100%' + sw('hh5') + 'over 100%.'),
        ('Load', 'how many test processes are running or queued for a CPU on that server. 96 means every core is busy; above 96, tests are waiting for a CPU and timed tests can fail.'),
        ('Starts pause at %.0f' % d['hold'], 'the scheduler starts no new run on a server while its 5-minute load, plus an allowance for runs that have just started, is over %.0f. It also leaves a gap between starts. That is why slots stay free while launches wait.' % d['hold']),
        ('<span class="tag dr">DRAFT</span> and the dashed purple box', 'this run tests a DRAFT change (its author has not marked it ready). The train fills slots that would otherwise sit empty with drafts\' tests (FILL-DRAFTS, 23 Dec 2026), always behind ready and urgent runs and keeping 2 slots free for them.'),
        ('Badge', '<b class="ok">&#80003; healthy</b>, <b class="warn">&#9650; at the load hold</b> (no new starts for now), or <b class="crit">&#9632; over its cores</b> (overloaded).'),
        ('<span class="tag">%s</span> and the dark left edge' % e(rel), 'this change belongs to the release now being cut%s, so its runs go to the front of the queue. It is one change\'s own test, not the test of the release.' % (
            '' if relno else ' (its number is not known: nothing on this machine says it)')),
        ('RELEASE FULL RUN', 'the one test of the whole release, run once on the final combined code just before the cut. It appears in a slot under that name.'),
        ('Whole-crate tests for this change', 'one change\'s own big test run, done once when the change is otherwise ready to merge.'),
        ('automatic / lane 4', 'who started the run: the train itself, for a change that is close to merging, or the team (lane) working on that change.'),
        ('42 min of ~58 min, and the thin bar', 'time so far against the usual time for that kind of run. The bar fills towards the time nine in ten such runs finish by.'),
        ('Whole-crate tests: the usual time', 'such a run takes about ten minutes when it finds little or nothing to test, and well over an hour when it tests the backend. The tile shows the usual time of runs like it: '
                                              'the short one when nothing in the backend changed, the long one when the change touches the backend, and both when what the change touches is not known. '
                                              '"Touches the backend" is this page\'s own reading of the change\'s file list (a crate, a migration, an .sql file, or the backend\'s Cargo files), for the time estimate only: the tests-lane script decides for real what a run tests.'),
        ('<span class="chip kc-docs">docs only</span>', 'every file the change touches is documentation, by the one pattern the train\'s signer and merge loop share. Such a change needs no run on a build machine: it is checked in seconds and merged when signed (the owner\'s rule of 9 Dec). '
                                                         'One on a slot was started before that rule, or by hand. The file lists come from GitHub with the titles, every ten minutes; a change of more than 100 files is "not known".'),
        ('<span class="tag">&#9650; long</span>', 'the run has taken more than one and a half times as long as nine in ten of its kind: worth a look.'),
        ('1/4 checks', 'the run was given four checks and has finished one.'),
        ('Tests waiting for a CPU', 'the share of the last minute in which at least one test had to wait for a free core. Near 0% means there is spare CPU.'),
        ('Priority', 'top (1) first, with what its class line says (next release, a pre-cut, a main-red fix), then high (2), raised (3), normal (5). Within a priority the longest wait goes first.'),
        (ch('plan', 'plan') + 'and the coloured top edge', 'master-plan work: the title carries a plan step such as S14.15, or the change targets the agents and chat branch.'),
        (ch('fix', 'fix'), 'a bug fix: the title starts with "fix" and the change targets main. Which release it ships in is the merge order\'s, not this chip\'s.'),
        (ch('tool', 'tooling'), 'work on the build train or the test tooling: neither the plan nor a product fix.'),
        (ch('other', 'other'), 'anything else, such as documentation, a dependency update or a new feature with no plan step in its title.'),
        ('<span class="chip kc-guest">guest</span>', 'the change was written by a guest: an outside author, not the fleet\'s own account. Its note names the author. Changes by the fleet carry no such mark.'),
        ('Guest changes', 'a guest is any author other than the fleet\'s own (%s) or a robot such as dependabot. Authors come from GitHub\'s list of open changes and from the train\'s record; test runs, merges and closes are counted from the train\'s record. '
                          'A change counts as merged or closed when the record first saw it so. Slot-hours are the time its own test runs spent on a build slot. Dates and times are local.' % e(', '.join(FLEET))),
        ('Standard checks', 'a set of quick checks the train runs for an outside author\'s change before any of the change\'s own tests. The guest arm records them itself, not in the train\'s store of test runs, so they are shown apart from the change\'s own tests. '
                            'They count for a change only when they ran on its present commit. A standard check that needs cargo cannot run where the guest arm runs: '
                            'it is shown as "needs a build host", not as failed, and is settled by one of the change\'s own rows on a build host. '
                            'A failed check that someone has shown to fail the same way on main itself is shown as "fails on main too" and is not charged to the change: those checks are on a short list kept by hand '
                            '(ARM-RED-ON-MAIN.tsv), each line naming who showed it and how, and a line comes off when main is fixed.'),
        ('<span class="chip kc-warn">&#9650; not yet tested</span>and<span class="chip kc-note" style="margin-left:5px">own tests not yet run</span>',
         'both are for a guest change that is ready (not a draft, not held) and has been open for more than %d hours. The first: neither the standard checks nor a test run of its own on its present commit. '
         'The second: the standard checks ran, and no test run of its own has started.' % (GUEST_GAP // 3600)),
        ('Kind and release', 'both are worked out from the change\'s title and from the branch it targets (following a stack of changes down to its bottom), so a wrongly titled change can be wrongly coloured.'),
        ('Point at a slot or a waiting change', 'a note says what the change is for, its release and its kind. It stays until you move off, and the page stops updating while you read. The Tab key reaches each one too.'),
        ('Documentation only (Changes card)', 'the open changes whose every file is documentation, by the same shared pattern, counted from the file lists GitHub gives; a change whose files are not fully known is not counted.'),
        ('Changes, hour by hour', 'changes merged and opened in each of the last 12 clock hours. A change counts as opened at the time GitHub says it was created; one that has since merged or closed, at the time the train first saw it.'),
        ('Open changes, by where each stands', 'each open change is counted once, in the first group that fits, in the order shown. The groups are explained at the foot of the page.'),
    ]
    # the legend is a panel like the rest: folded by default, the reader's choice kept in the browser
    out.append(panel('p-howto', 'How to read this page', '', 'What every colour, chip, mark and figure on this page means.',
                     '<dl>' + ''.join('<div><dt>%s:</dt> <dd>%s</dd></div>' % kv for kv in key) + '</dl>', cls='key'))
    for h in sorted(d['hosts']):
        v = d['hosts'][h]
        word, cls = state_of(v['load1'], v['load5'], d['hold'])
        mark = {'ok': '&#80003; ', 'warn': '&#9650; ', 'crit': '&#9632; '}[cls]
        order = SLOTS.get(h, []) + sorted(set(v['slots']) - set(SLOTS.get(h, [])))
        used = sum((r.get('cores') or 0.0) for r in v['slots'].values())
        body = []
        body.append('<div class="tiles">' + ''.join('<div class="tile %s"><div class="k">%s</div><div class="v">%s</div><div class="u">%s</div></div>' % t for t in (
            ('hh%d' % heat_host(v['load1']), 'Load right now', '%.0f' % v['load1'], '%d%% of its %d cores' % (round(100 * v['load1'] / CORES), CORES)),
            ('hh%d' % heat_host(v['load5']), 'Load, last 5 minutes', '%.0f' % v['load5'], 'new starts pause at %.0f' % d['hold']),
            ('', 'Cores used by test runs', '%.0f' % used, 'of %d, over the last minute' % CORES),
            ('', 'Slots in use', '%d of %d' % (len(v['slots']), len(order)), '%d running a draft&#39;s tests &middot; tests waiting for a CPU: %s%%' % (sum(1 for r in v['slots'].values() if r.get('draft')), f(v['cpu60']))),
            (('hh%d' % mem_heat(v['mem']['free_g'], v['mem']['total_g']), 'Memory free', '%.0f GB' % v['mem']['free_g'],
              'of %.0f GB; %d out-of-memory kill%s since start; read %.0f s ago' % (v['mem']['total_g'], v['mem']['oom'], '' if v['mem']['oom'] == 1 else 's', d['now'] - v['mem']['t']))
             if v.get('mem') else ('', 'Memory free', '-', 'no memory reading in the last 5 minutes')))) + '</div>')
        body.append('<div class="meter" title="load right now, on a scale of 0 to %d"><i style="width:%.1f%%"></i><b style="left:%.1f%%"></b><span style="left:%.1f%%;transform:translateX(-100%%)">starts pause (%.0f)&nbsp;</span><b style="left:%.1f%%"></b><span style="left:%.1f%%">&nbsp;all %d cores busy</span></div>' % (
            scale, pct(v['load1']), pct(d['hold']), pct(d['hold']), d['hold'], pct(CORES), pct(CORES), CORES))
        body.append('<p class="next"><b>What is holding the next start here:</b> %s</p><div class="slots">' % e(v.get('holding') or '-'))
        for s in order:
            r = v['slots'].get(s)
            if not r:
                body.append('<div class="slot free"><span class="sl">%s</span><span>free</span></div>' % e(s))
                continue
            mins = r['mins'] or 0
            base = r['p90'] or 0
            w = min(100.0, 100.0 * mins / base) if base else 0
            cores = ('%.1f cores' % r['cores']) if r.get('cores') is not None else 'just started'
            if r.get('mem_g') is not None:
                cores += ' &middot; %.1f GB' % r['mem_g']
            steps = (' &middot; %d/%d checks' % (r['done'], r['given'])) if r['given'] and r['given'] > 1 else ''
            i = r['info']
            run = 'This run: %s. %s%s, on slot %s for %s. %s processes; CPU figure %s s old.%s%s' % (
                r['tag'], r['what'], (' (%s)' % (r['lane'] or r['kind'])) if (r['lane'] or r['kind']) else '', s, dur(mins),
                r.get('procs') if r.get('procs') is not None else '-', ('%.0f' % r['cpu_age']) if r.get('cpu_age') is not None else '-',
                (' ' + r['note']) if r.get('note') else '', (' It %s.' % DOCS_RUN) if i.get('docs') is True else '')
            body.append('<div class="slot hh%d%s%s%s" tabindex="0"><div class="top"><span><span class="sl">%s</span><span class="pr">#%s</span>%s%s</span><span class="cores">%s</span></div><div class="what">%s</div><div class="ttl">%s<span class="tx">%s</span></div><div class="meta"><span>%s%s</span><span>%s%s</span></div>%s%s%s</div>' % (
                heat(r.get('cores')), ' rel' if r['release'] else '', ' draft' if r.get('draft') else '', (' k-%s' % i['kind']) if i['kind'] else '',
                e(s), e(str(r['pr'] or '-')), (('<span class="tag">%s</span>' % e(rel)) if r['release'] else '') + ('<span class="tag dr">DRAFT</span>' if r.get('draft') else ''), '<span class="tag">&#9650; long</span>' if r['long'] else '', cores,
                e(r['what']), chip_html(i) + guest_chip(i) + docs_chip(i), e(r['title'] or '(no title on record)'), e(r['lane'] or r['kind']), steps, dur(mins), (' of ~%s' % dur(r['typ'])) if r['typ'] else '',
                ('<div class="bar"><i style="width:%.0f%%"></i></div>' % w) if base else '', ('<div class="est">%s</div>' % e(r['est'])) if r.get('est') else '', tip_html(i, run)))
        body.append('</div><p class="foot">I/O pressure %s%% &middot; 15-minute load %.0f &middot; disk free %.0f GB &middot; placed on this server and waiting: %d &middot; server figures read <span class="%s">%.0f s ago%s</span>; each run\'s cores are measured once a minute</p>' % (
            f(v['io10']), v['load15'], v['disk_free_gb'], v['placed_waiting'], 'stale' if v['age'] > 60 else '', v['age'], ' (STALE)' if v['age'] > 60 else ''))
        out.append(panel(panel_id(h), h, '<span class="badge %s">%s%s</span>' % (cls, mark, e(word)), host_summary(v, len(order)), ''.join(body), cls))
    out.append(waiting_card(d, rel))
    out.append(lasthour_card(d))
    out.append(panel('p-groups', 'Open changes: what each group means', '', 'The %d groups the open changes are counted in, in order, and what each means.' % len(GROUPS),
                     '<dl>' + ''.join('<div><dt>%d. %s:</dt> <dd>%s.</dd></div>' % (n + 1, e(name[:1].upper() + name[1:]), e(why)) for n, (_, name, why) in enumerate(GROUPS))
                     + '</dl><p class="foot">Each open change is counted once, in the first group that fits, in this order, so the groups add up to the number open. '
                     '"Tests failed" is read from the test runs on the change\'s current commit, not from the signer.</p>', cls='key'))
    out.append('</div></div><div id="paused" hidden>updates paused while you read</div><script>%s</script></body></html>' % script)
    return '\n'.join(out)


def waiting_card(d, rel):
    """Pure. The "Waiting for a slot" panel: each change waiting for a build slot, highest priority first."""
    e = html.escape
    queue = d.get('queue')
    if queue is None:
        return panel('p-waiting', 'Waiting for a slot', '<span class="badge" style="color:var(--mute)">%s</span>' % NOT_READ, waiting_summary(None),
                     '<p class="foot">Not read this round: the waiting list could not be read.</p>')
    nq = sum(x['n'] for x in queue)
    out = []
    out.append('<table><tr><th>Priority</th><th>Change</th><th>What is waiting</th><th>Waited</th></tr>')
    names = {0: 'merge check', 1: 'top', 2: 'high', 3: 'raised', 4: 'normal', 5: 'normal'}
    for x in queue[:12]:
        i = x['info']
        run = 'Waiting for a build slot: %d launch%s (%s), the longest for %s. Priority: %s (%d).' % (x['n'], '' if x['n'] == 1 else 'es', x['what'], dur(x['wait']), names.get(x['cls'], 'normal'), x['cls'])
        out.append('<tr class="chg%s" tabindex="0"><td class="num">%s (%d)%s</td><td class="t">%s<b>#%s</b> %s</td><td>%s%s</td><td class="num">%s</td></tr>' % (
            (' k-%s' % i['kind']) if i['kind'] else '', e(names.get(x['cls'], 'normal') + ((' \u00b7 ' + x['note']) if x['cls'] == 1 and x.get('note') else '')), x['cls'], tip_html(i, run), chip_html(i) + guest_chip(i) + docs_chip(i), e(x['pr']),
            e(x['title'] or ''), e(x['what']), (' &middot; %d launches' % x['n']) if x['n'] > 1 else '', dur(x['wait'])))
    if not queue:
        out.append('<tr><td colspan="4">nothing is waiting</td></tr>')
    by = collections.Counter()
    for x in queue:
        by[x['cls']] += x['n']
    out.append('</table><p class="foot">%s%s. Highest priority first; within a priority, longest wait first.</p>' % (
        ('Showing 12 of %d changes. ' % len(queue)) if len(queue) > 12 else '', 'By priority: ' + ', '.join('%s (%d): %d' % (e(names.get(k, 'normal')), k, n) for k, n in sorted(by.items())) if by else 'Queue empty'))
    return panel('p-waiting', 'Waiting for a slot', '<span class="badge" style="color:var(--mute)">%d launches, %d changes</span>' % (nq, len(queue)), waiting_summary(queue), ''.join(out))


def lasthour_card(d):
    """Pure. The "Last hour" panel: runs started and how they ended, the latest red ones, and the merge queues."""
    e = html.escape
    r = d.get('recent')
    if r is None or d.get('started_1h') is None:
        return panel('p-lasthour', 'Last hour', '', lasthour_summary(d), '<p class="foot">Not read this round: the train\'s record of runs could not be read.</p>')
    out = []
    out.append('<div class="tiles">' + ''.join('<div class="tile"><div class="k">%s</div><div class="v">%s</div><div class="u">%s</div></div>' % t for t in (
        ('Test runs started', '%d' % d['started_1h'], 'about %.1f a minute' % (d['started_1h'] / 60.0)), ('Finished green', '%d' % r['green'], 'passed'),
        ('Finished red', '%d' % r['red'], 'a check failed'), ('Stopped', '%d' % r['stopped'], 'replaced by a newer commit'))) + '</div>')
    out.append('<h3>Most recent red runs</h3><table><tr><th>When</th><th>Change</th><th>What failed</th></tr>')
    for x in r['reds'][:6]:
        out.append('<tr><td class="num">%.0f min ago</td><td class="t"><b>#%s</b> %s</td><td>%s</td></tr>' % (x['mins_ago'], e(str(x['pr'] or '-')), e(x['title'] or ''), e(x['what'])))
    if not r['reds']:
        out.append('<tr><td colspan="3">none in the last hour</td></tr>')
    out.append('</table><h3>Signed and waiting to merge</h3><table><tr><th>Queue</th><th>Changes</th><th>First in line</th></tr>')
    for k, v in (d.get('merge') or {}).items():
        out.append('<tr><td>%s</td><td class="num">%d</td><td class="t">%s</td></tr>' % (e(k), len(v), ('<b>#%s</b> %s' % (e(v[0]['pr']), e(v[0]['title']))) if v else 'empty'))
    out.append('</table><p class="foot">This page reads only what the train already records on this machine; it adds no load to the build servers.</p>')
    return panel('p-lasthour', 'Last hour', '', lasthour_summary(d), ''.join(out))


def main():
    a = sys.argv[1:]
    if '--once' in a or not a:
        print(text(gather()))
        return 0
    path = os.path.expanduser(a[a.index('--html') + 1])
    every = int(a[a.index('--every') + 1]) if '--every' in a else 5
    end = time.time() + float(a[a.index('--hours') + 1] if '--hours' in a else 12) * 3600
    rounds = int(a[a.index('--rounds') + 1]) if '--rounds' in a else None
    _ASK['beside'] = rounds is None                      # the running page never waits for GitHub; a preview of a few rounds does, so it has its answer
    while time.time() < end:
        try:
            doc = page(gather(), every)
            with open(path + '.tmp', 'w') as fh:
                fh.write(doc)
            os.replace(path + '.tmp', path)
        except Exception as ex:                          # noqa: BLE001  (a view must not stop: say why and try again next round)
            print('%s not written this round: %s: %s' % (time.strftime('%H:%M:%SZ', time.gmtime()), type(ex).__name__, ex), flush=True)
        if rounds is not None:
            rounds -= 1
            if rounds <= 0:
                break
        time.sleep(every)
    return 0


if __name__ == '__main__':
    sys.exit(main())
