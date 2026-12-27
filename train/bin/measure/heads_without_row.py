#!/usr/bin/env python3
"""Finished heads (bundle with its .READY) of the last 45 minutes (or `heads_without_row.py <minutes>`) that have no row yet, oldest first. Read only.
Left out: marked SUPERSEDED, safe copies, drafts for after 44, red sides never to push, and every id for which a page or a later bundle
of the same name says a newer one takes its place. The last column names the ROW page; without one the steps are asked for at the lane.
It cannot see that a head was withdrawn in a message: read its page first."""
import os, re, sqlite3, sys, time
D = '/var/tmp/xo-handoff/'
OUT = re.compile('KEEP|NOT-FOR|NEVER|ARCHIVE|DRAFT|LOOK-ONLY|AFTER-44|ON-HOLD', re.I)


def waiting(names, mtime, have, now, win):
    """names: file names of the handover folder; mtime(name) in seconds; have: the 8-digit ids with a row. Gives (minutes, id, bundle, page)."""
    have, N, S = set(have), list(names), set(names)
    P, B = [n for n in N if n.endswith('.md')], []
    for g in N:
        m = re.fullmatch(r'(l\d+-.*?)-?([0-9a-f]{8,40})(?:-on-[0-9a-f]+)?\.bundle', g)
        if m and g + '.READY' in S and now - mtime(g) < 7200: B.append((mtime(g), m[1], m[2][:8], g))
    newest = {stem: h for t, stem, h, g in sorted(B)}
    text, out = ' '.join(P), []
    for t, stem, h, g in sorted(B):
        if now - t > win or h in have or newest[stem] != h or OUT.search(g): continue
        if g + '.SUPERSEDED' in S or g + '.READY.SUPERSEDED' in S or re.search('in-place-of-' + h, text): continue
        page = [p for p in P if h in p and 'body' not in p and re.search('ROW|TO-(L\\d+-)*L6', p)]
        out.append(((now - t) / 60, h, g, page[0] if page else 'no ROW page found'))
    return out


if __name__ == '__main__':
    win = int(sys.argv[1]) * 60 if len(sys.argv) > 1 else 2700
    db = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser('~/train-v3/state.db'), uri=True)
    have = [s for s, in db.execute('select distinct sha8 from rows')]
    for m, h, g, p in waiting(os.listdir(D), lambda n: os.path.getmtime(D + n), have, time.time(), win):
        print(f'{m:4.0f} min  {h}  {g[:88]}  | {p[:110]}')
