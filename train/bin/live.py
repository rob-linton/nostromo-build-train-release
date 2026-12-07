#!/usr/bin/env python3
"""live.py: a live view of the two build servers: load, what every slot is running (in words, with the change's title
and how long it usually takes), what is waiting, the last hour's results and the merge queues.

  python3 live.py --once                     one text snapshot to the terminal
  python3 live.py --html ~/train-v3/live.html [--every 5] [--hours 12]
                                              keep rewriting a self-refreshing page (open it with file://)

It adds NO read of the build hosts: everything comes from what the train already records on this box. Loads, rows
running and disk from the event store's `hosts` and `rows` tables (the event recorder refreshes them every few seconds);
CPU and I/O pressure and the newest 5-minute load from the scheduler engine's last decision line; the launches waiting
for a slot from the picker's waiter file; what a row is from its launch file under rr/launch; change titles from GitHub
at most every ten minutes (kept in ~/train-v3/pr-titles.json). Each figure's age is shown, and a figure over 60 s old is marked stale.
Read-only, except for the one page it writes."""
import collections
import html
import json
import os
import re
import sqlite3
import sys
import time

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
CORES = 96
SLOTS = {'worker_a': 'h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e'.split(),
         'worker_b': 'l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g'.split()}   # train/sched/pick.py I1, I2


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
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True, timeout=5)
    for host, reach, l1, l5, l15, running, queued, disk, upd in c.execute('select host, reachable, load1, load5, load15, running, queued, disk_free_gb, updated_at from hosts'):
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


def titles(now, every=600):
    """Open pull-request titles, from GitHub at most every ten minutes, kept in ~/train-v3/pr-titles.json between reads."""
    path = os.path.join(STATE, 'pr-titles.json')
    try:
        cur = json.load(open(path))
    except (OSError, ValueError):
        cur = {'at': 0, 't': {}}
    if now - cur.get('at', 0) > every:
        import subprocess
        try:
            p = subprocess.run(['gh', 'api', 'repos/ExampleOrg/sample_project/pulls?state=open&per_page=100', '--paginate', '--jq', '.[] | [.number, .title] | @tsv'],
                               capture_output=True, text=True, timeout=60)
            t = dict(cur.get('t') or {})
            for ln in p.stdout.split('\n'):
                if '\t' in ln:
                    n, title = ln.split('\t', 1)
                    t[n] = title
            if p.returncode == 0 and t:
                cur = {'at': now, 't': t}
                with open(path + '.tmp', 'w') as fh:
                    json.dump(cur, fh)
                os.replace(path + '.tmp', path)
            else:
                cur['at'] = now - every + 120            # GitHub did not answer: try again in two minutes, keep what we have
        except Exception:                               # noqa: BLE001  (a view must not stop on a failed title read)
            cur['at'] = now - every + 120
    return cur.get('t') or {}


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


def enrich(d, now):
    tt = titles(now)
    rel_n, rel_t = release_marks()
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True, timeout=5)
    # typical run time per sort of row, from rows that ended green in the last 48 hours
    typ = collections.defaultdict(list)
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
    stems = dict(c.execute("select tag, stem from rows where state='running'").fetchall())
    steps = dict(c.execute("select tag, steps from rows where state='running'").fetchall())
    c.close()
    typical = {k: (sorted(v)[len(v) // 2], sorted(v)[int(len(v) * 0.9)]) for k, v in typ.items() if len(v) >= 3}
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
            if not r['pr']:                                  # the store has no change number for a few rows: the tag ends with it
                m = re.search(r'(\d{5})$', stem)
                r['pr'] = m.group(1) if m else None
            r['title'] = tt.get(str(r['pr']), '')
            r['cores'], r['procs'], r['cpu_age'] = cores_of(cpu.get(r['tag']), now)
            r['lane'] = lane_of(r['tag'])
            t = typical.get(type_key(stems.get(r['tag']) or '')) if steady_sort(type_key(stems.get(r['tag']) or '')) else None
            r['typ'], r['p90'] = (t[0] / 60.0, t[1] / 60.0) if t else (None, None)
            r['release'] = (str(r['pr']) in rel_n) or any(r['tag'].startswith(x) for x in rel_t)
            r['long'] = bool(r['p90'] and r['mins'] is not None and r['mins'] > 1.5 * r['p90'])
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
    d['queue'] = sorted(({'pr': k, 'title': tt.get(k, ''), 'n': v['n'], 'wait': v['wait'], 'cls': v['cls'], 'release': k in rel_n,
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
    busy = sum(len(v['slots']) for v in d['hosts'].values())
    waiting = sum(x['n'] for x in d['queue'])
    for h, v in d['hosts'].items():
        v['holding'] = holding(h, v, LAST_PACE[0], d['hold'], waiting, now, d['last_start'].get(h))
    worst = max((state_of(v['load1'], v['load5'], d['hold']) for v in d['hosts'].values()), key=lambda t: ('ok', 'warn', 'crit').index(t[1]), default=('ok', 'ok'))
    longs = sum(1 for v in d['hosts'].values() for r in v['slots'].values() if r.get('long'))
    d['headline'] = '%s %d test runs going on %d slots; %d launches waiting for a slot (longest %s); %d finished in the last hour, %d of them red.%s' % (
        'Both servers are healthy.' if worst[1] == 'ok' else 'A server is %s.' % worst[0], busy, sum(len(SLOTS[h]) for h in SLOTS), waiting,
        dur(max((x['wait'] for x in d['queue']), default=0)), recent['green'] + recent['red'], recent['red'], (' %d run(s) are taking much longer than usual.' % longs) if longs else '')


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


def text(d):
    f = lambda v, s='%.1f': (s % v) if v is not None else '-'
    out = ['BUILD SERVERS  %s (%s UTC)' % (local(d['now']), time.strftime('%H:%M:%S', time.gmtime(d['now']))), d['headline'], '']
    for h in sorted(d['hosts']):
        v = d['hosts'][h]
        word, _ = state_of(v['load1'], v['load5'], d['hold'])
        out.append('%s: %s. Load %.0f of %d cores now (%d%%), %.0f over 5 min (starts pause at %.0f). CPU pressure %s%%, I/O %s%%. %d of %d slots busy. Figures %.0f s old%s' % (
            h.upper(), word, v['load1'], CORES, round(100 * v['load1'] / CORES), v['load5'], d['hold'], f(v['cpu60']), f(v['io10']), len(v['slots']), len(SLOTS.get(h, [])), v['age'], ' (STALE)' if v['age'] > 60 else ''))
        out.append('  next start: ' + (v.get('holding') or '-'))
        for s, r in sorted(v['slots'].items(), key=lambda kv: -(kv[1]['mins'] or 0)):
            out.append('  %-3s #%-6s %-34s %-10s %5s cores %4s min%s%s%s  %s' % (s, r['pr'] or '-', r['what'][:34], r['lane'], f(r.get('cores')), f(r['mins'], '%.0f'), (' of ~%.0f' % r['typ']) if r['typ'] else '',
                       '  LONG' if r['long'] else '', '  RELEASE' if r['release'] else '', (r['title'] or '')[:60]))
        idle = [s for s in SLOTS.get(h, []) if s not in v['slots']]
        out.append('  idle slots (%d): %s' % (len(idle), ' '.join(idle) or 'none'))
        out.append('')
    out.append('WAITING FOR A SLOT: %d launches for %d changes' % (sum(x['n'] for x in d['queue']), len(d['queue'])))
    for x in d['queue'][:10]:
        out.append('  class %d  #%-6s waited %-11s %d launch(es): %-30s %s' % (x['cls'], x['pr'], dur(x['wait']), x['n'], x['what'][:30], (x['title'] or '')[:60]))
    r = d['recent']
    out.append('')
    out.append('LAST HOUR: %d started, %d finished green, %d red, %d stopped as superseded' % (d['started_1h'], r['green'], r['red'], r['stopped']))
    for x in r['reds'][:6]:
        out.append('  RED %2.0f min ago  #%-6s %-30s %s' % (x['mins_ago'], x['pr'] or '-', x['what'][:30], (x['title'] or '')[:60]))
    out.append('MERGE QUEUES: ' + '; '.join('%s %d%s' % (k, len(v), (' (first #%s)' % v[0]['pr']) if v else '') for k, v in d['merge'].items()))
    return '\n'.join(out)


CSS = """
:root{color-scheme:light dark;--bg:#f5f6f8;--card:#fff;--ink:#84171a;--mute:#5a636e;--line:#d0d5db;--track:#e4e7eb;--fill:#3b6ea5;--ok:#1f7a4a;--warn:#946200;--crit:#b3261e;
 --h1:#eef3f9;--h2:#cfe0f3;--h3:#a3c3e8;--h4:#6b9bd3;--h5:#2c5a93;--h5ink:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#101316;--card:#191d22;--ink:#e9ecef;--mute:#9aa4af;--line:#333b44;--track:#262c33;--fill:#7aa7d9;--ok:#5fc28b;--warn:#e0b252;--crit:#f28b82;
 --h1:#1d242c;--h2:#92364b;--h3:#2a4a6e;--h4:#35639a;--h5:#8ab6ea;--h5ink:#0e1114}}
*{box-sizing:border-box}body{margin:0;padding:20px 24px;background:var(--bg);color:var(--ink);font:15px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}
h1{font-size:22px;margin:0}.when{color:var(--mute);margin:2px 0 8px}.head{font-size:17px;margin:0 0 14px;max-width:1200px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px;align-items:start;margin-bottom:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;min-width:0}
.card h2{font-size:20px;margin:0 0 10px;display:flex;justify-content:space-between;align-items:center}
.badge{font-size:13px;font-weight:600;padding:3px 10px;border-radius:999px;border:1.5px solid currentColor;white-space:nowrap}.ok{color:var(--ok)}.warn{color:var(--warn)}.crit{color:var(--crit)}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:6px}.tile{border-radius:8px;padding:6px 10px}.tile .k{font-size:13px;opacity:.8}.tile .v{font-size:30px;font-weight:650;line-height:1.15;font-variant-numeric:tabular-nums}.tile .u{font-size:12.5px;opacity:.8}
.hh1{background:var(--h1)}.hh2{background:var(--h2)}.hh3{background:var(--h3)}.hh4{background:var(--h4)}.hh5{background:var(--h5);color:var(--h5ink)}
.meter{position:relative;height:12px;background:var(--track);border-radius:6px;margin:10px 0 28px}.meter i{position:absolute;left:0;top:0;bottom:0;background:var(--fill);border-radius:6px}
.meter b{position:absolute;top:-4px;bottom:-4px;width:2px;background:var(--ink)}.meter span{position:absolute;top:17px;font-size:12px;color:var(--mute);white-space:nowrap}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:center;font-size:12.5px;color:var(--mute);margin:0 0 10px}.legend i{display:inline-block;width:16px;height:12px;border-radius:3px;border:1px solid var(--line);vertical-align:-1px;margin-right:5px}
.legend i.free{background:transparent;border-style:dashed}
h3{font-size:14px;color:var(--mute);font-weight:600;margin:12px 0 8px}
.slots{display:grid;grid-template-columns:repeat(auto-fill,minmax(205px,1fr));gap:7px}
.slot{border:1px solid var(--line);border-radius:8px;padding:7px 9px;min-width:0;min-height:86px}
.slot.free{border-style:dashed;color:var(--mute);background:transparent;display:flex;align-items:center;gap:8px;min-height:86px}
.slot.rel{border-left:5px solid var(--ink)}
.slot .top{display:flex;justify-content:space-between;gap:6px;align-items:baseline}.slot .sl{font-size:12px;font-weight:650;border:1px solid currentColor;border-radius:4px;padding:0 5px;opacity:.75;margin-right:6px}
.slot .pr{font-weight:700;font-size:15.5px}.slot .cores{font-weight:650;white-space:nowrap;font-variant-numeric:tabular-nums}
.slot .what{font-weight:600;font-size:13.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.slot .ttl{font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;opacity:.85}
.slot .meta{font-size:12px;opacity:.85;display:flex;justify-content:space-between;gap:6px;white-space:nowrap}.slot .meta span:first-child{overflow:hidden;text-overflow:ellipsis}
.bar{height:4px;background:rgba(127,127,127,.3);border-radius:2px;margin-top:4px;overflow:hidden}.bar i{display:block;height:100%;background:currentColor;opacity:.75}
.tag{font-size:11px;font-weight:700;border:1px solid currentColor;border-radius:4px;padding:0 4px;margin-left:5px;white-space:nowrap}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:6px 12px 6px 0;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums;vertical-align:top}th{color:var(--mute);font-weight:500;font-size:13px}
td.t{max-width:0;width:46%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.num{white-space:nowrap}
.next{border-left:4px solid var(--fill);padding:6px 10px;margin:0 0 12px;background:var(--h1);border-radius:0 6px 6px 0;font-size:14px}.next b{font-weight:650}
.key{margin-bottom:16px}.key h2{margin-bottom:8px}.key dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:6px 28px;margin:0}
.key dt{font-weight:650;display:inline}.key dd{display:inline;margin:0;color:var(--ink)}.key div{font-size:13.5px;line-height:1.45}
.sw{display:inline-block;width:18px;height:13px;border-radius:3px;border:1px solid var(--line);vertical-align:-2px;margin:0 4px 0 8px}.sw.free{background:transparent;border-style:dashed}
.foot{color:var(--mute);font-size:13px;margin:10px 0 0}.stale{color:var(--crit);font-weight:600}
"""


def page(d, every):
    e = html.escape
    f = lambda v, s='%.1f': (s % v) if v is not None else '-'
    scale = 130.0
    pct = lambda x: max(0.0, min(100.0, 100.0 * x / scale))
    out = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="refresh" content="%d"><title>Build servers, live</title><style>%s</style></head><body>' % (every, CSS)]
    out.append('<h1>Build servers, live</h1><p class="when">%s (%s UTC) &middot; refreshes every %d s &middot; scheduler: %s</p><p class="head">%s</p>' % (
        e(local(d['now'])), time.strftime('%H:%M:%S', time.gmtime(d['now'])), every, ('new v3 engine' if d['engine'] else 'old picker (engine off)'), e(d['headline'])))
    sw = lambda c: '<i class="sw %s"></i>' % c
    key = [
        ('Slot colour', 'how many CPU cores that test run used over the last minute. Darker means working harder:' + sw('free') + 'free' + sw('hh1') + 'under 1' + sw('hh2') + '1 to 4' + sw('hh3') + '4 to 8' + sw('hh4') + '8 to 16' + sw('hh5') + '16 or more cores. A run can be busy for an hour and then idle while it waits on something.'),
        ('Server colour', 'the two load boxes use the same blues for load as a share of the 96 cores:' + sw('hh1') + 'under 25%' + sw('hh2') + '25 to 50%' + sw('hh3') + '50 to 75%' + sw('hh4') + '75 to 100%' + sw('hh5') + 'over 100%.'),
        ('Load', 'how many test processes are running or queued for a CPU on that server. 96 means every core is busy; above 96, tests are waiting for a CPU and timed tests can fail.'),
        ('Starts pause at %.0f' % d['hold'], 'the scheduler starts no new run on a server while its 5-minute load, plus an allowance for runs that have just started, is over %.0f. It also leaves a gap between starts. That is why slots stay free while launches wait.' % d['hold']),
        ('Badge', '<b class="ok">&#80003; healthy</b>, <b class="warn">&#9650; at the load hold</b> (no new starts for now), or <b class="crit">&#9632; over its cores</b> (overloaded).'),
        ('<span class="tag">release</span> and the dark left edge', 'this change belongs to the release now being cut, so its runs go to the front of the queue. It is one change\'s own test, not the test of the release.'),
        ('RELEASE FULL RUN', 'the one test of the whole release, run once on the final combined code just before the cut. It appears in a slot under that name.'),
        ('Whole-crate tests for this change', 'one change\'s own big test run, done once when the change is otherwise ready to merge.'),
        ('automatic / lane 4', 'who started the run: the train itself, for a change that is close to merging, or the team (lane) working on that change.'),
        ('42 min of ~58 min, and the thin bar', 'time so far against the usual time for that kind of run. The bar fills towards the time nine in ten such runs finish by.'),
        ('<span class="tag">&#9650; long</span>', 'the run has taken more than one and a half times as long as nine in ten of its kind: worth a look.'),
        ('1/4 checks', 'the run was given four checks and has finished one.'),
        ('Tests waiting for a CPU', 'the share of the last minute in which at least one test had to wait for a free core. Near 0% means there is spare CPU.'),
        ('Priority', 'release (1) first, then high (2), raised (3), normal (5). Within a priority the longest wait goes first.'),
    ]
    out.append('<div class="card key"><h2><span>How to read this page</span></h2><dl>' + ''.join('<div><dt>%s:</dt> <dd>%s</dd></div>' % kv for kv in key) + '</dl></div>')
    out.append('<div class="two">')
    for h in sorted(d['hosts']):
        v = d['hosts'][h]
        word, cls = state_of(v['load1'], v['load5'], d['hold'])
        mark = {'ok': '&#80003; ', 'warn': '&#9650; ', 'crit': '&#9632; '}[cls]
        order = SLOTS.get(h, []) + sorted(set(v['slots']) - set(SLOTS.get(h, [])))
        used = sum((r.get('cores') or 0.0) for r in v['slots'].values())
        out.append('<div class="card"><h2><span>%s</span><span class="badge %s">%s%s</span></h2>' % (e(h), cls, mark, e(word)))
        out.append('<div class="tiles">' + ''.join('<div class="tile %s"><div class="k">%s</div><div class="v">%s</div><div class="u">%s</div></div>' % t for t in (
            ('hh%d' % heat_host(v['load1']), 'Load right now', '%.0f' % v['load1'], '%d%% of its %d cores' % (round(100 * v['load1'] / CORES), CORES)),
            ('hh%d' % heat_host(v['load5']), 'Load, last 5 minutes', '%.0f' % v['load5'], 'new starts pause at %.0f' % d['hold']),
            ('', 'Cores used by test runs', '%.0f' % used, 'of %d, over the last minute' % CORES),
            ('', 'Slots in use', '%d of %d' % (len(v['slots']), len(order)), 'tests waiting for a CPU: %s%%' % f(v['cpu60'])))) + '</div>')
        out.append('<div class="meter" title="load right now, on a scale of 0 to %d"><i style="width:%.1f%%"></i><b style="left:%.1f%%"></b><span style="left:%.1f%%;transform:translateX(-100%%)">starts pause (%.0f)&nbsp;</span><b style="left:%.1f%%"></b><span style="left:%.1f%%">&nbsp;all %d cores busy</span></div>' % (
            scale, pct(v['load1']), pct(d['hold']), pct(d['hold']), d['hold'], pct(CORES), pct(CORES), CORES))
        out.append('<p class="next"><b>What is holding the next start here:</b> %s</p><div class="slots">' % e(v.get('holding') or '-'))
        for s in order:
            r = v['slots'].get(s)
            if not r:
                out.append('<div class="slot free"><span class="sl">%s</span><span>free</span></div>' % e(s))
                continue
            mins = r['mins'] or 0
            base = r['p90'] or 0
            w = min(100.0, 100.0 * mins / base) if base else 0
            cores = ('%.1f cores' % r['cores']) if r.get('cores') is not None else 'just started'
            steps = (' &middot; %d/%d checks' % (r['done'], r['given'])) if r['given'] and r['given'] > 1 else ''
            out.append('<div class="slot hh%d%s" title="%s &#10;%s&#10;%s processes; CPU figure %s s old"><div class="top"><span><span class="sl">%s</span><span class="pr">#%s</span>%s%s</span><span class="cores">%s</span></div><div class="what">%s</div><div class="ttl">%s</div><div class="meta"><span>%s%s</span><span>%s%s</span></div>%s</div>' % (
                heat(r.get('cores')), ' rel' if r['release'] else '', e(r['tag']), e(r['title'] or ''), r.get('procs') if r.get('procs') is not None else '-', ('%.0f' % r['cpu_age']) if r.get('cpu_age') is not None else '-',
                e(s), e(str(r['pr'] or '-')), '<span class="tag">release</span>' if r['release'] else '', '<span class="tag">&#9650; long</span>' if r['long'] else '', cores,
                e(r['what']), e(r['title'] or '(no title on record)'), e(r['lane'] or r['kind']), steps, dur(mins), (' of ~%s' % dur(r['typ'])) if r['typ'] else '',
                ('<div class="bar"><i style="width:%.0f%%"></i></div>' % w) if base else ''))
        out.append('</div><p class="foot">I/O pressure %s%% &middot; 15-minute load %.0f &middot; disk free %.0f GB &middot; placed on this server and waiting: %d &middot; server figures read <span class="%s">%.0f s ago%s</span>; each run\'s cores are measured once a minute</p></div>' % (
            f(v['io10']), v['load15'], v['disk_free_gb'], v['placed_waiting'], 'stale' if v['age'] > 60 else '', v['age'], ' (STALE)' if v['age'] > 60 else ''))
    out.append('</div><div class="two">')
    nq = sum(x['n'] for x in d['queue'])
    out.append('<div class="card"><h2><span>Waiting for a slot</span><span class="badge" style="color:var(--mute)">%d launches, %d changes</span></h2>' % (nq, len(d['queue'])))
    out.append('<table><tr><th>Priority</th><th>Change</th><th>What is waiting</th><th>Waited</th></tr>')
    names = {0: 'merge check', 1: 'release', 2: 'high', 3: 'raised', 4: 'normal', 5: 'normal'}
    for x in d['queue'][:12]:
        out.append('<tr><td class="num">%s (%d)</td><td class="t"><b>#%s</b> %s</td><td>%s%s</td><td class="num">%s</td></tr>' % (
            names.get(x['cls'], 'normal'), x['cls'], e(x['pr']), e(x['title'] or ''), e(x['what']), (' &middot; %d launches' % x['n']) if x['n'] > 1 else '', dur(x['wait'])))
    if not d['queue']:
        out.append('<tr><td colspan="4">nothing is waiting</td></tr>')
    by = collections.Counter()
    for x in d['queue']:
        by[x['cls']] += x['n']
    out.append('</table><p class="foot">%s%s. Highest priority first; within a priority, longest wait first.</p></div>' % (
        ('Showing 12 of %d changes. ' % len(d['queue'])) if len(d['queue']) > 12 else '', 'By priority: ' + ', '.join('%s (%d): %d' % (names.get(k, 'normal'), k, n) for k, n in sorted(by.items())) if by else 'Queue empty'))
    r = d['recent']
    out.append('<div class="card"><h2><span>Last hour</span></h2><div class="tiles">' + ''.join('<div class="tile"><div class="k">%s</div><div class="v">%s</div><div class="u">%s</div></div>' % t for t in (
        ('Test runs started', '%d' % d['started_1h'], 'about %.1f a minute' % (d['started_1h'] / 60.0)), ('Finished green', '%d' % r['green'], 'passed'),
        ('Finished red', '%d' % r['red'], 'a check failed'), ('Stopped', '%d' % r['stopped'], 'replaced by a newer commit'))) + '</div>')
    out.append('<h3>Most recent red runs</h3><table><tr><th>When</th><th>Change</th><th>What failed</th></tr>')
    for x in r['reds'][:6]:
        out.append('<tr><td class="num">%.0f min ago</td><td class="t"><b>#%s</b> %s</td><td>%s</td></tr>' % (x['mins_ago'], e(str(x['pr'] or '-')), e(x['title'] or ''), e(x['what'])))
    if not r['reds']:
        out.append('<tr><td colspan="3">none in the last hour</td></tr>')
    out.append('</table><h3>Signed and waiting to merge</h3><table><tr><th>Queue</th><th>Changes</th><th>First in line</th></tr>')
    for k, v in d['merge'].items():
        out.append('<tr><td>%s</td><td class="num">%d</td><td class="t">%s</td></tr>' % (e(k), len(v), ('<b>#%s</b> %s' % (e(v[0]['pr']), e(v[0]['title']))) if v else 'empty'))
    out.append('</table><p class="foot">This page reads only what the train already records on this machine; it adds no load to the build servers.</p></div>')
    out.append('</div></body></html>')
    return '\n'.join(out)


def main():
    a = sys.argv[1:]
    if '--once' in a or not a:
        print(text(gather()))
        return 0
    path = os.path.expanduser(a[a.index('--html') + 1])
    every = int(a[a.index('--every') + 1]) if '--every' in a else 5
    end = time.time() + float(a[a.index('--hours') + 1] if '--hours' in a else 12) * 3600
    while time.time() < end:
        try:
            doc = page(gather(), every)
            with open(path + '.tmp', 'w') as fh:
                fh.write(doc)
            os.replace(path + '.tmp', path)
        except (sqlite3.Error, OSError, ValueError, KeyError) as ex:
            print('%s not written this round: %s: %s' % (time.strftime('%H:%M:%SZ', time.gmtime()), type(ex).__name__, ex), flush=True)
        time.sleep(every)
    return 0


if __name__ == '__main__':
    sys.exit(main())
