#!/usr/bin/env python3
"""dupcheck.py v2 (optimiser 13 Dec 2026; v1 Captain "get the duplicate test fix installed now"; v2 narrowing on the observer's
direction 21:41 AEDT after L9's review). Called by rr/slotdefault.sh when a queue-X-l1-rows-run.sh or queue-X-gated*.sh launch
has its slot. A test step is dropped only when THE SAME TEST already ran or is running at the SAME 40-hex head:
  same test = same label AND same whitespace-normalised command (the T:<label>|<cmd> token in the row's rr/launch/<tag>.json);
              a gated-rows.tsv label (one fixed command per label; the signer credits G: by label) matches by label alone.
  ENDED cover: a row at the head whose record holds that test and whose steps hold that label only at rc 0.
  RUNNING cover: a running row at the head whose record holds that test and whose steps have NO entry yet for that label.
A step dropped for a RUNNING cover gets a FOLLOW line: rr/dupcheck-follow.sh waits for the covering rows to end and relaunches
the step unless the same test then has a step (any rc) at the head. Cut/scheduled stems untouched. Any error = keep everything.
In plain English: don't start a test whose exact command has already passed, or is running now, at this exact commit; and if the
running one dies before it gets to that test, start it then.
CLI  check:   dupcheck.py <script-basename> <gated-tag> <gated-only-regex> <args...>
       out:   DROP <label> <by> lines, FOLLOW <idx> <tag,...> lines, then KEEPIDX <i>... or SKIPALL
     settled: dupcheck.py --settled <tag,...> <script-basename> <gated-tag> <gated-only-regex> <args...>
       out:   PENDING (a covering row still runs) | KEEPIDX <i>... (steps that never ran) | SKIPALL (every step ran)"""
import json, os, re, shlex, sqlite3, sys

DB = os.environ.get('DUPCHECK_DB', os.path.expanduser('~/train-v3/state.db'))
RR = os.environ.get('DUPCHECK_RR', '/var/tmp/example-lane/rr')
LAUNCH = os.environ.get('DUPCHECK_LAUNCH', RR + '/launch')
GATED_TSV = os.environ.get('DUPCHECK_GATED_TSV', RR + '/gated-rows.tsv')
SKIP_STEMS = re.compile(r'^(cr|gatedcr|l6dnsched)')
META = set('.^$*+?{}[]()|\\')


def literal_from_regex(rx):
    if not rx or not rx.startswith('^'): return None
    s = rx[1:]; s = s[:-1] if s.endswith('$') and not s.endswith('\\$') else s
    out, i = [], 0
    while i < len(s):
        ch = s[i]
        if ch == '\\':
            if i + 1 >= len(s): return None
            out.append(s[i + 1]); i += 2; continue
        if ch in META: return None
        out.append(ch); i += 1
    lab = ''.join(out)
    return lab if lab.startswith('T:') else None


def norm(cmd):
    c = ' '.join((cmd or '').split())
    while c.startswith('(') and c.endswith(')'): c = c[1:-1].strip()
    return c


def gated_labels():
    labs = set()
    try:
        for ln in open(GATED_TSV):
            if ln.startswith('#'): continue
            cols = ln.rstrip('\n').split('\t')
            if len(cols) >= 2 and cols[1].strip(): labs.add('T:' + cols[1].strip())
    except OSError:
        pass
    return labs


def key_of(token, gl):
    """test identity of a T:<label>|<cmd> token"""
    lab, _, cmd = token.partition('|')
    return (lab, '') if lab in gl else (lab, norm(cmd))


def record_keys(tag, gl):
    """Test identities a row runs, from its launch record. Unreadable = empty (covers nothing)."""
    try:
        d = json.load(open(os.path.join(LAUNCH, tag + '.json')))
    except (OSError, ValueError):
        return set()
    keys = set()
    try:
        for tok in shlex.split(d.get('args') or ''):
            if tok.startswith('T:'): keys.add(key_of(tok, gl))
    except ValueError:
        pass
    try:
        for kv in shlex.split(d.get('env') or ''):
            if kv.startswith('L6_GATED_ONLY='):
                lab = literal_from_regex(kv[len('L6_GATED_ONLY='):])
                if lab and lab in gl: keys.add((lab, ''))
    except ValueError:
        pass
    return keys


def parse(a):
    """(script, stem, head, want {idx: key}) or None when this launch is out of scope."""
    script, gtag, gonly, args = a[0], a[1], a[2], a[3:]
    gl = gated_labels()
    if script == 'queue-X-l1-rows-run.sh':
        if len(args) < 3: return None
        stem, head = args[0], args[1]
        want = {i: key_of(args[i], gl) for i in range(2, len(args)) if args[i].startswith('T:')}
    elif script.startswith('queue-X-gated'):
        stem = gtag; head = next((x for x in args if re.fullmatch(r'[0-9a-f]{40}', x)), '')
        lab = literal_from_regex(gonly)
        if not lab or lab not in gl: return None
        want = {-1: (lab, '')}
    else:
        return None
    if not re.fullmatch(r'[0-9a-f]{40}', head or '') or not stem or SKIP_STEMS.match(stem) or not want: return None
    return script, stem, head, args, want, gl


def rows_at(head, gl):
    c = sqlite3.connect(f'file:{DB}?mode=ro', uri=True, timeout=10)
    out = []
    for tag, state, steps in c.execute("select tag, state, steps from rows where sha = ? and state in ('ended', 'running')", (head,)):
        rcs = {}
        try:
            for st in json.loads(steps or '[]'):
                if isinstance(st, list) and len(st) >= 2: rcs.setdefault(st[1], []).append(str(st[0]))
        except ValueError:
            pass
        out.append((tag, state, rcs, record_keys(tag, gl)))
    return out


def emit(script, args, drop):
    if script.startswith('queue-X-gated'):
        print('SKIPALL' if drop else 'KEEPIDX ' + ' '.join(str(i) for i in range(len(args)))); return
    kept = [i for i in range(len(args)) if i not in drop]
    print('KEEPIDX ' + ' '.join(str(i) for i in kept) if any(args[i].startswith('T:') for i in kept if i >= 2) else 'SKIPALL')


def check(a):
    p = parse(a)
    if not p: return print('KEEPIDX ' + ' '.join(str(i) for i in range(len(a) - 3)))
    script, stem, head, args, want, gl = p
    rows = rows_at(head, gl)
    follow_ok = os.environ.get('L6_DUPCHECK_FOLLOWUP') != '1'   # a follow-up relaunch is never held back by a running row again
    drop = {}
    for i, k in want.items():
        lab = k[0]
        for tag, state, rcs, keys in rows:
            if k not in keys: continue
            if state == 'ended' and rcs.get(lab) and all(r == '0' for r in rcs[lab]):
                drop[i] = ('ended-green', [tag]); break
        if i in drop: continue
        if not follow_ok: continue
        run = [tag for tag, state, rcs, keys in rows if state == 'running' and k in keys and lab not in rcs]
        if run: drop[i] = ('running', run)
    for i, (why, tags) in drop.items():
        print('DROP', want[i][0], f'{why}:{",".join(tags)}')
        if why == 'running': print('FOLLOW', i, ','.join(tags))
    emit(script, args, drop)


def settled(a):
    tags, rest = a[0].split(','), a[1:]
    p = parse(rest)
    if not p: return print('KEEPIDX ' + ' '.join(str(i) for i in range(len(rest) - 3)))
    script, stem, head, args, want, gl = p
    rows = rows_at(head, gl)
    if any(t == tag and state == 'running' for tag, state, _, _ in rows for t in tags): return print('PENDING')
    ran = {i for i, k in want.items() for tag, state, rcs, keys in rows if k in keys and rcs.get(k[0])}
    emit(script, args, ran)


if __name__ == '__main__':
    try:
        settled(sys.argv[2:]) if sys.argv[1:2] == ['--settled'] else check(sys.argv[1:])
    except Exception as e:   # fail toward running: no KEEPIDX/SKIPALL line = the caller launches unchanged
        print('ERROR', type(e).__name__, str(e)[:120]); sys.exit(2)
