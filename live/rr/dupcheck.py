#!/usr/bin/env python3
"""dupcheck.py (optimiser 13 Dec 2026, Captain: "get the duplicate test fix installed now"). Called by rr/slotdefault.sh at the
moment a waiting launch has its slot, for queue-X-l1-rows-run.sh and queue-X-gated*.sh only. A test label is dropped from this
launch when, at the SAME 40-hex head, (1) an ENDED row in the store has that exact step at rc 0, or (2) a RUNNING row's launch
record (rr/launch/<tag>.json) names that exact label. Exact label only, never a prefix. Cut and scheduled stems (cr*, gatedcr*,
l6dnsched*) are never touched. Any read error = keep everything (fail toward running).
In plain English: don't start a test that has already passed, or is already running, at this exact commit.
CLI: dupcheck.py <script-basename> <gated-tag> <gated-only-regex> <args...>
Out:  "KEEPIDX <i>..."  (indices into args to keep; the caller rebuilds "$@")  or  "SKIPALL"  plus "DROP <label> <by>" lines."""
import json, os, re, shlex, sqlite3, sys, time

DB = os.environ.get('DUPCHECK_DB', os.path.expanduser('~/train-v3/state.db'))
LAUNCH = os.environ.get('DUPCHECK_LAUNCH', '/var/tmp/example-lane/rr/launch')
SKIP_STEMS = re.compile(r'^(cr|gatedcr|l6dnsched)')
META = set('.^$*+?{}[]()|\\')


def literal_from_regex(rx):
    """'^T:sampleci-gss\\[test-support\\]' -> 'T:sampleci-gss[test-support]'; None unless it is one escaped literal."""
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


def record_labels(tag):
    """Exact labels a running row will run, from its launch record. Unreadable = empty set (covers nothing)."""
    try:
        d = json.load(open(os.path.join(LAUNCH, tag + '.json')))
    except (OSError, ValueError):
        return set()
    labs = set()
    try:
        for tok in shlex.split(d.get('args') or ''):
            if tok.startswith('T:'): labs.add(tok.split('|', 1)[0])
    except ValueError:
        pass
    try:
        for kv in shlex.split(d.get('env') or ''):
            if kv.startswith('L6_GATED_ONLY='):
                lab = literal_from_regex(kv[len('L6_GATED_ONLY='):])
                if lab: labs.add(lab)
    except ValueError:
        pass
    return labs


def main(a):
    script, gtag, gonly, args = a[0], a[1], a[2], a[3:]
    keep_all = 'KEEPIDX ' + ' '.join(str(i) for i in range(len(args)))
    if script == 'queue-X-l1-rows-run.sh':
        if len(args) < 3: return print(keep_all)
        stem, head = args[0], args[1]
        want = {i: args[i].split('|', 1)[0] for i in range(2, len(args)) if args[i].startswith('T:')}
    elif script.startswith('queue-X-gated'):
        stem = gtag; head = next((x for x in args if re.fullmatch(r'[0-9a-f]{40}', x)), '')
        lab = literal_from_regex(gonly)
        if not lab: return print(keep_all)
        want = {-1: lab}
    else:
        return print(keep_all)
    if not re.fullmatch(r'[0-9a-f]{40}', head or '') or not stem or SKIP_STEMS.match(stem) or not want:
        return print(keep_all)
    c = sqlite3.connect(f'file:{DB}?mode=ro', uri=True, timeout=10)
    green, running = {}, {}
    for tag, state, steps in c.execute("select tag, state, steps from rows where sha = ? and state in ('ended', 'running')", (head,)):
        if state == 'ended':
            try:
                for st in json.loads(steps or '[]'):
                    if isinstance(st, list) and len(st) >= 2 and str(st[0]) == '0': green.setdefault(st[1], tag)
            except ValueError:
                pass
        else:
            for lab in record_labels(tag): running.setdefault(lab, tag)
    drop = {}
    for i, lab in want.items():
        if lab in green: drop[i] = f'ended-green:{green[lab]}'
        elif lab in running: drop[i] = f'running:{running[lab]}'
    for i, by in drop.items(): print('DROP', want[i], by)
    if script.startswith('queue-X-gated'):
        return print('SKIPALL' if drop else keep_all)
    kept = [i for i in range(len(args)) if i not in drop]
    if not any(args[i].startswith('T:') for i in kept if i >= 2): return print('SKIPALL')
    print('KEEPIDX ' + ' '.join(str(i) for i in kept))


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except Exception as e:   # fail toward running: the caller sees no KEEPIDX/SKIPALL line and launches unchanged
        print('ERROR', type(e).__name__, str(e)[:120]); sys.exit(2)
