#!/usr/bin/env python3
"""dupcheck.py v3.1 (optimiser 16 Dec 2026: v3.1 an unreadable void-rows.txt keeps everything; v3 ended-green = what the signer credits; v2 optimiser 13 Dec 2026; v1 Captain "get the duplicate test fix installed now"; v2 narrowing on the observer's
direction 21:41 AEDT after L9's review). Called by rr/slotdefault.sh when a queue-X-l1-rows-run.sh or queue-X-gated*.sh launch
has its slot. A test step is dropped only when THE SAME TEST already ran or is running at the SAME 40-hex head:
  same test = same label AND same whitespace-normalised command (the T:<label>|<cmd> token in the row's rr/launch/<tag>.json);
              a gated-rows.tsv label (one fixed command per label; the signer credits G: by label) matches by label alone.
  ENDED cover: a row at the head whose record holds that test and whose steps hold that label only at rc 0, that itself
              ended rc 0, and that rr/void-rows.txt does not name (v3, observer 16 Dec 00:22 AEDT: "ended-green" means what the
              signer credits; autosign-l9.py drops a VOID row as if it never ran (:1750-1754) and gives a step green inside a row
              that did not end DETACHED-END rc=0 no credit without a newer green re-run (:2213-2218). #86860 sat ~5 h because
              l5gg-9b8fd790-m, killed rc 143 by the 15 Dec resize stop and VOIDed, still "covered" its green rustfmt here.)
  RUNNING cover: a running row at the head whose record holds that test and whose steps have NO entry yet for that label.
A step dropped for a RUNNING cover gets a FOLLOW line: rr/dupcheck-follow.sh waits for the covering rows to end and relaunches
the step unless the same test then has a step at the head that the signer would take: a red step in a row that is not VOID,
or a green step in a row that ended rc 0 and is not VOID (v3). Cut/scheduled stems untouched. Any error = keep everything.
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


def void_tags():
    """Rows L6 has voided (rr/void-rows.txt, '<tag> <reason>'): the signer treats them as never run."""
    try:
        return {l.split()[0] for l in open(RR + '/void-rows.txt') if l.strip() and not l.startswith('#')}
    except FileNotFoundError:   # v3.1 (observer 00:25 AEDT 16 Dec): no file = nothing voided yet; any other read error
        return set()            # reaches main's "any error = keep everything" (no KEEPIDX/SKIPALL: the launch runs as given)


def rows_at(head, gl):
    c = sqlite3.connect(f'file:{DB}?mode=ro', uri=True, timeout=10)
    out, void = [], void_tags()
    for tag, state, steps, rc in c.execute("select tag, state, steps, rc from rows where sha = ? and state in ('ended', 'running')", (head,)):
        if tag in void: continue   # v3: a VOID row covers nothing, ended or running
        rcs = {}
        try:
            for st in json.loads(steps or '[]'):
                if isinstance(st, list) and len(st) >= 2: rcs.setdefault(st[1], []).append(str(st[0]))
        except ValueError:
            pass
        out.append((tag, state, rcs, record_keys(tag, gl), rc))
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
        for tag, state, rcs, keys, rrc in rows:
            if k not in keys: continue
            if state == 'ended' and rrc == 0 and rcs.get(lab) and all(r == '0' for r in rcs[lab]):   # v3: the row itself ended rc 0
                drop[i] = ('ended-green', [tag]); break
        if i in drop: continue
        if not follow_ok: continue
        run = [tag for tag, state, rcs, keys, rrc in rows if state == 'running' and k in keys and lab not in rcs]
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
    if any(t == tag and state == 'running' for tag, state, _, _, _ in rows for t in tags): return print('PENDING')
    # v3: the step ran for the signer if it is red (a red stands), or green in a row that ended rc 0; VOID rows are gone already
    ran = {i for i, k in want.items() for tag, state, rcs, keys, rrc in rows
           if k in keys and rcs.get(k[0]) and (any(r != '0' for r in rcs[k[0]]) or rrc == 0)}
    emit(script, args, ran)


if __name__ == '__main__':
    try:
        settled(sys.argv[2:]) if sys.argv[1:2] == ['--settled'] else check(sys.argv[1:])
    except Exception as e:   # fail toward running: no KEEPIDX/SKIPALL line = the caller launches unchanged
        print('ERROR', type(e).__name__, str(e)[:120]); sys.exit(2)
