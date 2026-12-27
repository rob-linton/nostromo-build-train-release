#!/usr/bin/env python3
"""Finished heads (bundle with its .READY) of the last 45 minutes (or `heads_without_row.py <minutes>`) that have no row yet, oldest first. Read only.
Left out: marked SUPERSEDED, safe copies, drafts for after 44, red sides never to push, and every id for which a page or a later bundle
of the same name says a newer one takes its place. The last column names the ROW page; without one the steps are asked for at the lane.
The number is HOW FAR BACK it looks (120 for a usual pass, up to 720), not the least age: `3` shows only the last three minutes (28 Dec 2026: read that way, ten heads stood unseen).
`--content` (about 2 minutes, one fetch) also compares each head's added lines with main and every open change: ON-MAIN and IN #n are done, START is not.
It cannot see that a head was withdrawn in a message: read its page first."""
import json, os, re, sqlite3, subprocess, sys, time
D = '/var/tmp/xo-handoff/'
# KEEP and NEVER only in capitals, as the lanes mark them: "keeps-its-bytes" and "never-ask" are names of changes (28 Dec 2026: they hid a finished cure for 50 minutes).
OUT = re.compile('KEEP|NEVER|(?i:NOT-FOR|ARCHIVE|DRAFT|LOOK-ONLY|AFTER-44|ON-HOLD)')


def waiting(names, mtime, have, now, win):
    """names: file names of the handover folder; mtime(name) in seconds; have: the 8-digit ids with a row. Gives (minutes, id, bundle, page)."""
    have, N, S = set(have), list(names), set(names)
    P, B = [n for n in N if n.endswith('.md')], []
    for g in N:
        m = re.fullmatch(r'(l\d+-.*?)-?([0-9a-f]{8,40})(?:-on-[0-9a-f]+)?\.bundle', g)
        if m and g + '.READY' in S and now - mtime(g) < max(win, 7200): B.append((mtime(g), m[1], m[2][:8], g))
    newest = {stem: h for t, stem, h, g in sorted(B)}
    text, out = ' '.join(P), []
    for t, stem, h, g in sorted(B):
        if now - t > win or h in have or newest[stem] != h or OUT.search(g): continue
        if g + '.SUPERSEDED' in S or g + '.READY.SUPERSEDED' in S or re.search('in-place-of-' + h, text): continue
        page = [p for p in P if h in p and 'body' not in p and re.search('ROW|TO-(L\\d+-)*L6', p)]
        out.append(((now - t) / 60, h, g, page[0] if page else 'no ROW page found'))
    return out


def verdict(lines, onmain, prs):
    """lines: what the head adds to main; onmain: those of them that stand on main now; prs: {number: added lines}. Whole = 95 %."""
    if not lines or len(lines & onmain) >= 0.95 * len(lines): return 'ON-MAIN'
    n = max(prs, key=lambda k: len(lines & prs[k]), default=None)
    k = len(lines & prs[n]) if n else 0
    if k >= 0.95 * len(lines): return f'IN #{n}'
    return f'START ({len(lines)} lines' + (f', {k} of them in #{n})' if k >= 0.3 * len(lines) else ')')


def contents(heads):
    """{id: verdict} by content. Its own store in ~/.cache borrows the objects of the product checkout and writes nothing there."""
    R, O = os.path.expanduser('~/.cache/heads-without-row.git'), '/home/reviewer/src/sample_project6/.git'
    def g(*a, t=170): return subprocess.run(['git', '--git-dir=' + R, *a], capture_output=True, text=True, errors='replace', timeout=t)
    if not os.path.isdir(R):
        subprocess.run(['git', 'init', '-q', '--bare', R], check=True)
        open(R + '/objects/info/alternates', 'w').write(O + '/objects\n'); g('config', 'gc.auto', '0')
    url = subprocess.run(['git', '--git-dir=' + O, 'remote', 'get-url', 'origin'], capture_output=True, text=True).stdout.strip()
    nums = [p['number'] for p in json.loads(subprocess.run(['gh', 'api', 'repos/ExampleOrg/sample_project/pulls?state=open&per_page=100'], capture_output=True, text=True, check=True).stdout)]
    r = g('fetch', '-q', '--no-tags', url, '+refs/heads/main:refs/m/main', *[f'+refs/pull/{n}/head:refs/p/{n}' for n in nums])
    if r.returncode: sys.exit('fetch failed: ' + r.stderr.strip()[:200])
    def added(b):
        return {l[1:].strip() for l in g('diff', '--no-color', '-U0', 'refs/m/main...' + b).stdout.splitlines()
                if l.startswith('+') and not l.startswith('+++') and len(l.strip()) > 12}
    prs, out = {n: added(f'refs/p/{n}') for n in nums}, {}
    for h, b in heads:
        ref = f'refs/b/{h}'
        if g('fetch', '-q', D + b, f'+HEAD:{ref}').returncode:
            name = (subprocess.run(['git', 'bundle', 'list-heads', D + b], capture_output=True, text=True).stdout.split() + ['', ''])[1]
            if not name or g('fetch', '-q', D + b, f'+{name}:{ref}').returncode: out[h] = 'UNREAD: the bundle needs a commit that is not here'; continue
        A, M = added(ref), set()
        for f in g('diff', '--name-only', 'refs/m/main...' + ref).stdout.split('\n'):
            if f: M |= A & {l.strip() for l in g('show', 'refs/m/main:' + f).stdout.splitlines()}
        out[h] = verdict(A, M, prs)
    return out


if __name__ == '__main__':
    nums = [a for a in sys.argv[1:] if a.isdigit()]
    win = min(int(nums[0]), 720) * 60 if nums else 2700
    db = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser('~/train-v3/state.db'), uri=True)
    have = [s for s, in db.execute('select distinct sha8 from rows')]
    W = waiting(os.listdir(D), lambda n: os.path.getmtime(D + n), have, time.time(), win)
    V = contents([(h, g) for m, h, g, p in W]) if '--content' in sys.argv else {}
    for m, h, g, p in W:
        print(f'{m:4.0f} min  {h}  {V.get(h, "")}  {g[:88]}  | {p[:110]}')
    print(f'HEADS-WITHOUT-ROW {len(W)} in the last {win // 60} min' + (f', {sum(v.startswith("START") for v in V.values())} to start' if V else ''))
