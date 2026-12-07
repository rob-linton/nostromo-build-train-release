#!/usr/bin/env python3
"""skip_census.py [since YYYY-MM-DD]: rows a lane launcher gave up on (the observer's finding of 8 Dec 2026).
A launcher script (/tmp/lane_six/postcut-rows-*.sh and the like) places its rows one after another; for each it checks the
change is OPEN at the wanted head, then asks the slot picker, and after four hours without a slot prints
"SKIP #<PR> <tag>: no pick" to its .out file and goes on. It prints "SKIP ...: head now '...', want ..." when the head had
moved before it asked (a correct skip). Nothing else records either.
Read-only: the launchers' .out and .sh files, the event store, and the change list in the store. For every "no pick" since
the date (by the script's time; default 2026-12-06): the wanted head (from the script, where it can be read), whether a
row of that tag ever ran at that head, the change's state and head now, and so whether the work is still owed.
The .out lines carry no time, so "when" is bounded by the script's time and the output's last write."""
import collections
import glob
import json
import os
import re
import sqlite3
import sys
import time
import calendar

LANE_SIX = os.environ.get('TRAIN_LANE_SIX', '/tmp/lane_six')
STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
NOPICK = re.compile(r'^SKIP #(\d+) (\S+): no pick')
MOVED = re.compile(r"^SKIP #(\d+) (\S*): head now '([0-9a-f]{40})? ?(\S*)', want ([0-9a-f]{6,40})")
HEX40 = re.compile(r'\b[0-9a-f]{40}\b')


def wanted(script_text, pr, tag):
    """Pure. The head a launcher script wanted for (pr, tag): the 40-hex on the call line that names both, or the value of
    the shell variable on that line when it is assigned a 40-hex earlier in the script. -> head or None."""
    var = {}
    for ln in script_text.split('\n'):
        m = re.match(r'^\s*([A-Za-z_][A-Za-z0-9_]*)=["\']?([0-9a-f]{40})["\']?\s*(#.*)?$', ln)
        if m:
            var[m.group(1)] = m.group(2)
            continue
        if ln.lstrip().startswith('#'):
            continue
        toks = ln.split()
        if tag in toks and pr in toks:
            m = HEX40.search(ln)
            if m:
                return m.group(0)
            for t in toks:
                v = t.strip('"').lstrip('$').strip('{}')
                if v in var:
                    return var[v]
    return None


def classify(pr_state, pr_head, want, ran_at_want, ran_any):
    """Pure. What a dropped row means now."""
    if ran_at_want:
        return 'ran later at the wanted head (put back)'
    if pr_state == 'MERGED':
        return 'the change merged without this row at that head'
    if pr_state == 'CLOSED':
        return 'the change was closed'
    if want and pr_head and pr_head.startswith(want[:8]):
        return 'STILL OWED: the change is open at the same head and the row never ran'
    if want:
        return 'the head has moved since (a newer launch owns it)'
    return 'open; wanted head not readable from the script' + ('; a row of this tag ran at some head' if ran_any else '')


def main():
    since = calendar.timegm(time.strptime(sys.argv[1] if len(sys.argv) > 1 else '2026-12-06', '%Y-%m-%d'))
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True)
    ch = {str(pr): (state, head) for pr, state, head in c.execute('select pr, state, head from changes')}
    ran = collections.defaultdict(set)
    for stem, sha, s in c.execute('select stem, sha, started_at from rows where started_at is not null'):
        ran[stem].add((sha or '')[:8])
    out, launchers, moved = [], 0, 0
    alive = set()
    for d in os.listdir('/proc'):
        if d.isdigit():
            try:
                cl = open('/proc/%s/cmdline' % d, 'rb').read().replace(b'\0', b' ').decode('utf-8', 'replace')
            except OSError:
                continue
            m = re.search(r'(%s/\S+\.sh)' % re.escape(LANE_SIX), cl)
            if m:
                alive.add(m.group(1))
    for outp in sorted(glob.glob(os.path.join(LANE_SIX, '*.out'))):
        sh = outp[:-4] + '.sh'
        try:
            st = os.stat(sh).st_mtime
            txt = open(outp, errors='replace').read()
        except OSError:
            continue
        if st < since or 'SKIP' not in txt:
            continue
        script = open(sh, errors='replace').read()
        launchers += 1
        for ln in txt.split('\n'):
            if MOVED.match(ln):
                moved += 1
                continue
            m = NOPICK.match(ln)
            if not m:
                continue
            pr, tag = m.group(1), m.group(2)
            want = wanted(script, pr, tag)
            state, head = ch.get(pr, ('?', ''))
            heads = ran.get(tag, set())
            out.append({'launcher': os.path.basename(sh), 'script_t': int(st), 'out_t': int(os.stat(outp).st_mtime), 'alive': sh in alive, 'pr': pr, 'tag': tag,
                        'want': want, 'state': state, 'head': head,
                        'what': classify(state, head, want, bool(want and want[:8] in heads), bool(heads))})
    f = lambda t: time.strftime('%d %b %H:%MZ', time.gmtime(t))
    cat = collections.Counter(r['what'] for r in out)
    print('rows a launcher gave up on ("no pick" after four hours), launchers written since %s: %d rows in %d launchers (%d still alive); correct skips for a moved head in the same files: %d' % (
        f(since), len(out), len({r['launcher'] for r in out}), len({r['launcher'] for r in out if r['alive']}), moved))
    for k, n in cat.most_common():
        print('  %4d  %s' % (n, k))
    owed = [r for r in out if r['what'].startswith('STILL OWED')]
    by = collections.defaultdict(list)
    for r in owed:
        by[r['pr']].append(r)
    print('changes with work still owed: %d' % len(by))
    for pr, v in sorted(by.items(), key=lambda kv: -len(kv[1])):
        print('  #%s head %s: %d rows never ran: %s  (launchers %s, written %s)' % (pr, (v[0]['head'] or '')[:8], len(v), ' '.join(sorted({x['tag'] for x in v}))[:110], ', '.join(sorted({x['launcher'] for x in v}))[:60], f(min(x['script_t'] for x in v))))
    days = collections.Counter(time.strftime('%d %b', time.gmtime(r['script_t'])) for r in out)
    print('by the day the launcher was written: %s; wanted head readable for %d of %d' % (dict(days), sum(1 for r in out if r['want']), len(out)))
    json.dump(out, open(os.path.join(STATE, 'skip-census.json'), 'w'), indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main())
