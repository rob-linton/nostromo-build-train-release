#!/usr/bin/env python3
"""prtrack.py: every open PR's place on the way to merge, so its status, the reason and the owner can be answered at
once (the Captain, 9 Dec 2026: "you should be able to answer straight away what the status of EVERY PR is, why it is
where it is and the current status ... That's why we lose and forget PR's and why they get stuck").

Read only, apart from its own output. Sources: GitHub (one `gh pr list` of the open PRs), the event store (rows at the
current head, the signer's last verdict, the merge queue, head moves), the live launcher processes and the picker's
waiter list. Writes:
  <state>/pr-track/latest.jsonl            one line per open PR, replaced whole each run (the page reads this)
  <state>/pr-track/<YYYYmmddTHH>Z.jsonl    the last run in each hour, kept 7 days (the hourly check compares these)
Stages, in the order they are tested (the first that applies is the stage):
  DRAFT, HELD (a hold label or rr/HOLD-<n>.txt), STACKED (its base is another PR), CONFLICT, IN-QUEUE (merge queue),
  SIGNED (signed at this head, not yet queued), TESTING (rows of it running, or launchers or waiters for it alive),
  NO-VERDICT (the signer has not judged this head), RED (a row of its own ended red at this head and the signer says R),
  REFUSED-IDLE (refused, and nothing is running or waiting for it).
Flags: LOST (REFUSED-IDLE past its limit: nothing will act on it; or STACKED on a base that is no longer open),
FORGOTTEN (SIGNED past its limit), STUCK (any other stage past its limit with no progress). Time in a stage counts from
the change's last progress (its head, a row starting or ending at the head, its signature, its queue entry).
Usage: prtrack.py [--dry]   (--dry prints and writes nothing)"""
import calendar, collections, glob, json, os, re, sqlite3, subprocess, sys, time

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
# The signer's own log (lane 9: "the timer log is the source"). The store keeps a signer.verdict only when the verdict, its
# flags or its reason CLASSES change (train/lib/collect_signer.py), so a new reason of the same class never reaches it (9 Dec:
# #85816 read "R: still running" for a day while the signer said "R: T:check-tests-lane newest rc=1"). The tail is read.
SIGNER_LOG = os.environ.get('TRAIN_SIGNER_LOG', '/var/tmp/lane-nine/autosign-timer.log')
SIGNER_TAIL_BYTES = 8 << 20       # ~6 rounds an hour at ~0.15 MB each: about a day
REPO = 'ExampleOrg/sample_project'
LIMIT_MIN = {'NO-VERDICT': 60, 'REFUSED-IDLE': 30, 'SIGNED': 20, 'IN-QUEUE': 180, 'TESTING': 360, 'RED': 240,
             'CONFLICT': 480, 'DRAFT': 4320, 'HELD': 1440, 'STACKED': 10080, 'WAIT-PARENT': 10080}
# STACKED waits on its base by design: flagged LOST at once when the base is no longer open, STUCK only after a week
ORDER = ('REFUSED-IDLE', 'SIGNED', 'NO-VERDICT', 'RED', 'IN-QUEUE', 'TESTING', 'CONFLICT', 'HELD', 'STACKED', 'WAIT-PARENT', 'DRAFT')
# WAIT-PARENT (XO ruling (a), 10 Dec, for L4's #84948 on #84943): a change ruled to wait for another change to merge first,
# though GitHub does not show it as stacked (it carries an old copy of its parent and is restacked once the parent merges).
# The ruling lives in WAITS (one line "<PR>\t<parent PR>\t<who ruled and when>", all three required; parent '-' = a ruled
# hold with no parent PR, read as HELD with its words as the reason); a parent ruling applies only
# while the parent is open: once the parent merges or closes, the change is judged as any other again.
WAITS = os.path.join(STATE, 'pr-track', 'waits-on.tsv')
# 11 Dec 2026: the owner comes from the branch name, so a PR the XO hands to another lane (#85450, L2 -> L7) kept
# showing its old lane, and a fleet branch with no lane in its name read 'unowned'. OWNERS overrides it: one line
# "<PR>\t<owner>\t<who ruled and when>", all three required; the owner is L<N>, 'guest:<login>' or 'unowned'.
OWNERS = os.path.join(STATE, 'pr-track', 'owners.tsv')
LANE_MAX = 12                  # lanes L1-L12 (14 Dec 2026); a higher number in a branch name is not a lane
KEEP_S = 7 * 86400
HIST_S = 86400                 # every 10-min run kept this long in pr-track/hist/ (the observer, 10 Dec: name a STUCK change by PR)
SIGNED_CONFLICT_MIN = 60        # XO 10 Dec 06:1xZ: a signed PR that conflicts with its base is STUCK after this, 'signed; needs a rebase onto <base>'
MT_DIR = os.path.join(STATE, 'pr-track', 'mt.git')   # private blobless bare repo for the merge-tree cross-check (refs/mt/*)
MT_MAX = 8                      # merge-tree cross-checks per run at most (~20 s each; the unit allows 10 min)
FIELDS = 'number,createdAt,updatedAt,isDraft,labels,baseRefName,headRefName,headRefOid,mergeable,author,title'


def gts(s):
    return calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ'))


def owner_of(head_ref, author):
    """Pure. The lane from the branch name (l<N>/..., PR/agents-l<N>-..., ...-l<N>-...), else 'guest:<login>' for an
    outside author, else 'unowned' (a fleet branch with no lane in its name). N is 1 to LANE_MAX, one or two digits
    (14 Dec, XO: a single-digit match read PR/l10-*, l11-* and l12-* as 'unowned'). A branch with no lane in its name
    (PR/s165-*) is owned through owners.tsv."""
    m = re.search(r'(?:^|[/-])l(\d{1,2})(?:[/-]|$)', head_ref or '') or re.search(r'agents-l(\d{1,2})(?!\d)', head_ref or '')
    if m and 1 <= int(m.group(1)) <= LANE_MAX:
        return 'L' + str(int(m.group(1)))
    return 'unowned' if (author or '') in ('', 'demo-maintainer') else 'guest:' + author


def classify(p, f, now):
    """Pure. p: the PR as GitHub lists it; f: its facts (head_at, rows [(state, rc, started, ended)], live (count of
    launcher processes and waiters for it), signer (verdict, head8, changed_at) or None, reasons [str], held (bool),
    queue (entered_at) or None, base_open (bool)). -> (stage, since, flag)."""
    h8 = (p.get('headRefOid') or '')[:8]
    base = p.get('baseRefName') or ''
    stacked = not (base == 'main' or base.startswith('integration/'))
    rows = f.get('rows') or []
    sig = f.get('signer')
    here = bool(sig and (sig[1] or '')[:8] == h8)
    prog = [f.get('head_at') or 0] + [x for r in rows for x in (r[2], r[3]) if x]
    if here and sig[0] == 'SIGN' and sig[2]:
        prog.append(sig[2])
    if f.get('queue'):
        prog.append(f['queue'])
    last = max(prog)
    running = [r for r in rows if r[0] in ('running', 'queued')]
    reds = [r for r in rows if r[0] == 'ended' and r[1] not in (0, None)]
    if p.get('isDraft'):
        st, since = 'DRAFT', gts(p['updatedAt']) if p.get('updatedAt') else last
    elif f.get('held'):
        st, since = 'HELD', last
    elif stacked:
        st, since = 'STACKED', last
    elif f.get('waits_on'):
        st, since = 'WAIT-PARENT', last
    elif p.get('mergeable') == 'CONFLICTING':
        st, since = 'CONFLICT', last
    elif f.get('queue'):
        st, since = 'IN-QUEUE', f['queue']
    elif here and sig[0] == 'SIGN':
        st, since = 'SIGNED', sig[2] or last
    elif running or f.get('live'):
        st, since = 'TESTING', last
    elif not here:
        st, since = 'NO-VERDICT', last
    elif reds and any(x.startswith('R:') for x in f.get('reasons') or []):
        st, since = 'RED', last
    else:
        st, since = 'REFUSED-IDLE', last
    mins = (now - since) / 60.0
    flag = ''
    if st == 'STACKED' and not f.get('base_open', True):
        flag = 'LOST'
    elif mins > LIMIT_MIN[st]:
        flag = {'REFUSED-IDLE': 'LOST', 'SIGNED': 'FORGOTTEN'}.get(st, 'STUCK')
    elif st == 'CONFLICT' and here and sig[0] == 'SIGN' and mins > SIGNED_CONFLICT_MIN and (f.get('mt') or {}).get('state') != 'clean':
        flag = 'STUCK'      # signed and only a rebase away from merging: name it in the hour, not after CONFLICT's 8 h
    return st, since, flag


def step_rc(steps, rc):
    """Pure. A row's result: the store's rc column is the LAUNCHER's exit code, not the tests' (9 Dec: two l4tls rows with
    "[[1, \"T:check-tests-lane\"]]" read as green). -> 1 when any recorded step has a non-zero rc, 0 when steps are recorded
    and all are 0, else the rc column (no steps on record)."""
    try:
        st = json.loads(steps) if steps else None
    except (ValueError, TypeError):
        st = None
    if isinstance(st, list) and st:
        try:
            return 1 if any(int(x[0]) != 0 for x in st if isinstance(x, (list, tuple)) and x) else 0
        except (ValueError, TypeError):
            return rc
    return rc


_RND = re.compile(r'^== (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) round \d+ ')
_BLK = re.compile(r'^#(\d+) ([0-9a-f]{8}) base=\S+ (SIGN|REFUSE)\b(.*)$')


def parse_signer_log(text):
    """Pure. The tail of autosign-timer.log -> {pr: (round start epoch, verdict, head8, [reason lines])}, the LATEST block
    per PR. A block is "#<pr> <head8> base=<b> SIGN|REFUSE [flags]" and its indented lines; the reasons are the indented
    lines of the form "<LETTER>: ..." (a SKIPPED-UNCHANGED block's own "S: unchanged since ..." note is left out; the
    reasons it repeats are kept). A block before the first round header in the text has no time and is not used."""
    out, t, cur = {}, None, None
    for ln in text.split('\n'):
        m = _RND.match(ln)
        if m:
            t, cur = calendar.timegm(time.strptime(m.group(1), '%Y-%m-%dT%H:%M:%SZ')), None
            continue
        m = _BLK.match(ln)
        if m:
            cur = None
            if t is not None:
                cur = [t, m.group(3), m.group(2), [], 'SKIPPED-UNCHANGED' in m.group(4), m.group(4).strip()]
                out[int(m.group(1))] = cur
            continue
        if cur is not None and ln.startswith('   '):
            x = ln.strip()
            if re.match(r'^[A-Z]: ', x) and not (cur[4] and not cur[3] and x.startswith('S: unchanged')):
                cur[3].append(x)
        elif ln.strip():
            cur = None
    return {k: (v[0], v[1], v[2], v[3], v[5]) for k, v in out.items()}


def read_signer_log(path=None, tail=None):
    """The tail of the signer's log, parsed. {} when it cannot be read (the store is used alone)."""
    path, tail = path or SIGNER_LOG, tail or SIGNER_TAIL_BYTES
    try:
        with open(path, 'rb') as fh:
            fh.seek(0, 2); size = fh.tell(); fh.seek(max(0, size - tail))
            data = fh.read().decode('utf-8', 'replace')
    except OSError:
        return {}
    if size > tail:
        data = data.split('\n', 1)[1] if '\n' in data else ''
    return parse_signer_log(data)


def read_waits(path=None):
    """Read only. WAITS -> {pr: (parent, note)}; parent None for a ruled hold ('-' in the file: held on purpose, no parent
    PR, e.g. a lane parked or a restack awaited). A line without all three fields, or with a parent that is neither a
    number nor '-', is not read."""
    out = {}
    try:
        for ln in open(path or WAITS, errors='replace'):
            w = ln.rstrip('\n').split('\t')
            if ln.startswith('#') or len(w) < 3 or not w[0].strip().isdigit() or not w[2].strip():
                continue
            if w[1].strip() == '-':         # a ruled hold with no parent PR: "<PR>\t-\t<why, and the lane that releases it>"
                out[int(w[0])] = (None, w[2].strip())
            elif w[1].strip().isdigit():
                out[int(w[0])] = (int(w[1]), w[2].strip())
    except OSError:
        pass
    return out


def read_owners(path=None):
    """Read only. OWNERS -> {pr: owner}. A line without all three fields, a PR that is not a number, or an owner that is
    not L<number>, guest:<login> or 'unowned' is not read; a later line for the same PR wins."""
    out = {}
    try:
        for ln in open(path or OWNERS, errors='replace'):
            w = ln.rstrip('\n').split('\t')
            if ln.startswith('#') or len(w) < 3 or not w[0].strip().isdigit() or not w[2].strip():
                continue
            o = w[1].strip()
            if re.fullmatch(r'L\d+|guest:[A-Za-z0-9-]+|unowned', o):
                out[int(w[0])] = o
    except OSError:
        pass
    return out


def mt_words(base, m):
    """Pure. The reason for a signed PR that GitHub reads CONFLICTING, given mt_check's answer (or None)."""
    if m and m.get('state') == 'clean':
        return "signed; GitHub's conflict is stale (merge-tree clean onto %s %s)" % (base, m.get('tip', ''))
    if m and m.get('state') == 'conflict':
        return 'signed; needs a rebase onto %s: conflict in %s' % (base, ', '.join(m.get('files') or ['?'])[:100])
    return 'signed; needs a rebase onto %s' % base


def mt_check(n, base, git_dir=None, url=None, run=subprocess.run):
    """Does PR <n>'s head really conflict with its base's tip? GitHub's mergeable can be stale (10 Dec: #86181 read
    CONFLICTING against a base 9 commits old; merge-tree onto the tip was clean). Fetches refs/pull/<n>/head and the base
    into a private blobless bare repo (refs/mt/...), checks BOTH commits are present, then `git merge-tree --write-tree`.
    -> {'state': 'clean'|'conflict'|'failed', 'tip': <base tip, 8>, 'files': [conflicting paths], 'why': <on failure>}.
    Only rc 1 is a conflict; any other failure is 'failed' (and the caller keeps GitHub's word)."""
    g = git_dir or MT_DIR
    url = url or 'https://github.com/%s.git' % REPO
    bref = 'refs/mt/base-' + re.sub(r'[^A-Za-z0-9._-]', '_', base)
    pref = 'refs/mt/pr%d' % n
    G = lambda *a, **k: run(['git', '--git-dir', g] + list(a), capture_output=True, text=True, timeout=k.get('timeout', 60))
    try:
        if not os.path.isdir(g):
            r = run(['git', 'init', '-q', '--bare', g], capture_output=True, text=True, timeout=30)
            if r.returncode != 0:
                return {'state': 'failed', 'why': 'init'}
        r = G('fetch', '-q', '--filter=blob:none', url, '+refs/pull/%d/head:%s' % (n, pref), '+refs/heads/%s:%s' % (base, bref), timeout=180)
        if r.returncode != 0:
            return {'state': 'failed', 'why': 'fetch: ' + (r.stderr or '').strip()[:80]}
        for ref in (pref, bref):
            if G('cat-file', '-e', ref + '^{commit}').returncode != 0:
                return {'state': 'failed', 'why': 'missing ' + ref}
        tip = (G('rev-parse', bref).stdout or '').strip()[:8]
        r = G('-c', 'remote.origin.url=' + url, 'merge-tree', '--write-tree', '--name-only', bref, pref, timeout=180)
        if r.returncode == 0:
            return {'state': 'clean', 'tip': tip, 'files': []}
        if r.returncode == 1:
            lines = (r.stdout or '').splitlines()[1:]
            files = []
            for x in lines:
                if not x.strip():
                    break
                files.append(x.strip())
            return {'state': 'conflict', 'tip': tip, 'files': files}
        return {'state': 'failed', 'why': 'merge-tree rc %d' % r.returncode}
    except (OSError, subprocess.SubprocessError) as e:
        return {'state': 'failed', 'why': str(e)[:80]}


def budgeted(fn, n):
    """A wrapper that lets <fn> run at most <n> times; past that it answers None (the caller keeps GitHub's word).
    Each mt_check is ~10-20 s of fetch and merge; MT_MAX per run keeps a run inside its unit timeout."""
    left = [n]
    def w(*a, **k):
        if left[0] <= 0:
            return None
        left[0] -= 1
        return fn(*a, **k)
    return w


def gather(now, c, prs, procs, waiters, slog=None, waits=None, mt=None, owners=None):
    """The facts for each PR from the store, the processes and the waiter list. -> [record]."""
    heads_open = {p['headRefName'] for p in prs}
    open_nums = {p['number'] for p in prs}
    queue = {(pr, (h or '')[:8]): t for pr, h, t in c.execute('select pr, head, entered_at from queue')}
    out = []
    owners = owners or {}
    for p in prs:
        n, head = p['number'], p.get('headRefOid') or ''
        own = owners.get(n) or owner_of(p.get('headRefName'), (p.get('author') or {}).get('login'))
        h8 = head[:8]
        row = c.execute('select head_since, first_seen from changes where pr=?', (n,)).fetchone()
        head_at = (row[0] or row[1]) if row else gts(p['createdAt'])
        hm = c.execute('select max(seen_at) from head_moves where pr=? and substr(new_head,1,8)=?', (n, h8)).fetchone()[0]
        if hm:
            head_at = hm
        rows = [(st, step_rc(steps, rc), s0, e0) for st, rc, s0, e0, steps in
                c.execute('select state, rc, started_at, ended_at, steps from rows where sha8=? and (pr=? or tag like ?)', (h8, n, '%%%d%%' % n))]
        ev = c.execute("select t, data from events where kind='signer.verdict' and subject=? order by t desc limit 1", (str(n),)).fetchone()
        j = json.loads(ev[1]) if ev else {}
        # the latest signer.verdict event is the signer's own record; signer_last can lag it (9 Dec: #85948 read as NO-VERDICT
        # while its latest verdict, at its current head, refused it). signer_last is used only when there is no event.
        if ev and j.get('verdict') and j.get('head'):
            sl = (j['verdict'], j['head'], int(ev[0]))
        else:
            sl = c.execute('select verdict, head, changed_at from signer_last where pr=?', (n,)).fetchone()
        reasons = [x for x in (j.get('reasons') or []) if re.match(r'^[A-Z]: ', x)] if (j.get('head') or '')[:8] == h8 else []
        note = ''           # the signer's flags after its verdict at this head, e.g. 'SIGNED NOT-QUEUED: M: ...'
        lg = (slog or {}).get(n)
        if lg and lg[2] == h8:      # the signer's own latest word at this head wins over the store's (class-change-only) record
            if not (sl and sl[0] == lg[1] and (sl[1] or '')[:8] == h8):
                sl = (lg[1], lg[2], lg[0])
            reasons = lg[3]
            note = lg[4] if len(lg) > 4 else ''
        tag = re.compile(r'#%d\b' % n)
        live = sum(1 for a in procs if (head and head in a) or tag.search(a)) + sum(1 for w in waiters if tag.search(w) or (h8 and h8 in w))
        labels = {x.get('name', '') for x in p.get('labels') or []}
        held = any('hold' in x.lower() for x in labels) or os.path.exists(os.path.join(RR, 'HOLD-%d.txt' % n))
        wp = (waits or {}).get(n)
        ruled_hold = bool(wp) and wp[0] is None
        held = held or ruled_hold
        signed_here = bool(sl and sl[0] == 'SIGN' and (sl[1] or '')[:8] == h8)
        mtr = mt(n, p.get('baseRefName') or 'main') if (mt and signed_here and p.get('mergeable') == 'CONFLICTING') else None
        f = {'head_at': head_at, 'rows': rows, 'live': live, 'signer': sl, 'reasons': reasons, 'held': held, 'mt': mtr,
             'waits_on': wp[0] if wp and wp[0] in open_nums else None,
             'queue': queue.get((n, h8)), 'base_open': p.get('baseRefName') in heads_open}
        st, since, flag = classify(p, f, now)
        out.append({'pr': n, 'stage': st, 'mins': round((now - since) / 60), 'flag': flag,
                    'owner': own,
                    'base': p.get('baseRefName'), 'head': h8, 'mergeable': p.get('mergeable') or '', 'title': (p.get('title') or '')[:90], 'rows_at_head': len(rows),
                    'running': sum(1 for r in rows if r[0] in ('running', 'queued')), 'live': live,
                    'signer': sl[0] if sl and (sl[1] or '')[:8] == h8 else None, 'why': ('waits on #%d to merge first: %s' % (f['waits_on'], wp[1]))[:160] if st == 'WAIT-PARENT' else
                    ('held on purpose: %s' % wp[1])[:160] if (st == 'HELD' and ruled_hold) else
                    mt_words(p.get('baseRefName'), mtr)[:160] if (st == 'CONFLICT' and signed_here) else
                    (reasons[0][:160] if reasons else
                     # 11 Dec: #85778 and #85898 read FORGOTTEN with an empty reason (GitHub's mergeable UNKNOWN, so not CONFLICT);
                     # the signer had said why: "SIGN SIGNED NOT-QUEUED: M: GitHub says CONFLICTING ... (restack)".
                     ('signed; not queued: %s' % note.split('NOT-QUEUED:', 1)[1].strip())[:160] if (signed_here and 'NOT-QUEUED:' in note) else
                     # 11 Dec: 23 DRAFT/STUCK rows had an empty reason; a draft waits on its author marking it ready
                     ('draft: waits on its author (%s) to mark it ready; untouched %d h' % (own, (now - since) // 3600)) if st == 'DRAFT' else
                     '')})
    return out


def write(recs, now, out_dir=None):
    """latest.jsonl replaced whole (the one it replaces kept as previous.jsonl); the hour's snapshot replaced by each run in
    that hour; every run also kept in hist/<YYYYMMDDTHHMMZ>.jsonl for HIST_S (24 h); hour snapshots older than KEEP_S
    removed. -> the hour snapshot path."""
    d = out_dir or os.path.join(STATE, 'pr-track')
    os.makedirs(d, exist_ok=True)
    body = ''.join(json.dumps(r, sort_keys=True) + '\n' for r in recs)
    head = json.dumps({'t': int(now)}) + '\n'
    if os.path.exists(os.path.join(d, 'latest.jsonl')):      # the run before this one, so a change between runs can be named by PR
        try:
            os.replace(os.path.join(d, 'latest.jsonl'), os.path.join(d, 'previous.jsonl'))
        except OSError:
            pass
    hd = os.path.join(d, 'hist')                                 # every run for HIST_S (24 h), named by the minute
    os.makedirs(hd, exist_ok=True)
    for dd, name in ((d, 'latest.jsonl'), (d, time.strftime('%Y%m%dT%HZ.jsonl', time.gmtime(now))),
                     (hd, time.strftime('%Y%m%dT%H%MZ.jsonl', time.gmtime(now)))):
        tmp = os.path.join(dd, '.%s.tmp' % name)
        with open(tmp, 'w') as fh:
            fh.write(head + body)
        os.replace(tmp, os.path.join(dd, name))
    for old in glob.glob(os.path.join(hd, '20*Z.jsonl')):
        try:
            if os.path.getmtime(old) < now - HIST_S:
                os.remove(old)
        except OSError:
            pass
    for old in glob.glob(os.path.join(d, '20*Z.jsonl')):
        try:
            if os.path.getmtime(old) < now - KEEP_S:
                os.remove(old)
        except OSError:
            pass
    return os.path.join(d, time.strftime('%Y%m%dT%HZ.jsonl', time.gmtime(now)))


def read(path):
    """-> (t, [record]) from a written file, or (None, []) when it cannot be read."""
    try:
        with open(path) as fh:
            lines = fh.read().splitlines()
        return json.loads(lines[0]).get('t'), [json.loads(x) for x in lines[1:] if x.strip()]
    except (OSError, ValueError, IndexError):
        return None, []


def summary(recs):
    """Pure. -> (counts by stage, flagged records by owner)."""
    cnt = collections.Counter(r['stage'] for r in recs)
    by = collections.defaultdict(list)
    for r in recs:
        if r['flag'] and r['stage'] not in ('DRAFT',):
            by[r['owner']].append(r)
    for o in by:
        by[o].sort(key=lambda r: -r['mins'])
    return cnt, by


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    now = time.time()
    r = subprocess.run(['gh', 'pr', 'list', '-R', REPO, '--state', 'open', '--limit', '1000', '--json', FIELDS], capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        print('prtrack: GitHub did not answer (%s); nothing written' % (r.stderr or '').strip()[:200], file=sys.stderr)
        return 1
    prs = json.loads(r.stdout)
    procs = [a for a in subprocess.run(['ps', '-eo', 'args='], capture_output=True, text=True).stdout.splitlines()
             if ('queue-X' in a or 'postcut-rows' in a or 's54-rows' in a or 'slotpick' in a) and 'autosign' not in a]
    try:
        waiters = [ln.split('\t', 1)[0].rsplit('|', 1)[0] for ln in open(os.path.join(RR, 'slotpick-waiters.tsv'), errors='replace')]
    except OSError:
        waiters = []
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True, timeout=30)
    recs = gather(now, c, prs, procs, waiters, read_signer_log(), read_waits(), budgeted(mt_check, MT_MAX), read_owners())
    cnt, by = summary(recs)
    if '--dry' not in argv:
        print('wrote', write(recs, now))
    print('%s: %d open PRs: %s' % (time.strftime('%H:%M:%SZ', time.gmtime(now)), len(recs), ', '.join('%s %d' % (s, cnt[s]) for s in ORDER if cnt[s])))
    for o in sorted(by, key=lambda o: -len(by[o])):
        print('  %s: %s' % (o, '; '.join('#%d %s %s %dm' % (x['pr'], x['flag'], x['stage'], x['mins']) for x in by[o][:8])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
