#!/usr/bin/env python3
"""Rows re-run after a push that changed only documentation, or only the base. Read-only.

For changes merged in the window: for each head move, the kind of push (head_move_kinds.py), the rows run on the NEW
head, and of those the rows whose row type (the stem with the change number taken out) had already ended green on the
head before the move (carried along a chain of documentation-only pushes; a code edit clears it).
usage: docs_only_repeat.py <clone> [hours=24]
"""
import sys, os, sqlite3, time, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import head_move_kinds as H
repo = sys.argv[1]; hours = float(sys.argv[2]) if len(sys.argv) > 2 else 24
now = int(time.time()); a = now - int(hours * 3600)
c = sqlite3.connect('file:' + os.path.expanduser('~/train-v3/state.db') + '?mode=ro', uri=True, timeout=30)
merged = {str(pr): (head, base, mc) for pr, head, base, mc in c.execute("select pr, head, base, merge_commit from changes where state='MERGED' and closed_seen between ? and ?", (a, now))}
rows = collections.defaultdict(list)   # (pr, sha8) -> [(stemkey, kind, mins, green, started)]
import re
def stemkey(stem, pr):  # the row type with the change number taken out
    return re.sub(r'%s' % pr, '#', stem or '')
tot_min = 0.0
for pr, sha, stem, kind, st, en, steps, state in c.execute("select pr, sha, stem, kind, started_at, ended_at, steps, state from rows where pr is not null and started_at is not null and kind != 'union'"):
    pr = str(pr)
    if pr not in merged or not sha: continue
    try: stp = json.loads(steps or '[]')
    except ValueError: stp = []
    green = state == 'ended' and bool(stp) and all(s and s[0] in (0, '0') for s in stp)
    m = max(0, int(en or now) - int(st)) / 60.0; tot_min += m
    rows[(pr, sha[:8])].append((stemkey(stem, pr), kind, m, green, int(st)))
cache = {}; files = collections.Counter(); res = collections.defaultdict(lambda: [0, 0, 0.0, 0, 0.0]); bykind = collections.defaultdict(lambda: [0, 0.0])
moves = collections.defaultdict(list)
for pr, oh, nh, t in c.execute("select pr, old_head, new_head, seen_at from head_moves order by seen_at"):
    if str(pr) in merged and oh: moves[str(pr)].append((oh, nh, t))
for pr, mv in moves.items():
    mc = merged[pr][2]
    # green results carried along a chain of docs-only moves: creditable set = stems green on any head connected to this one by docs-only moves
    carried = {}   # stemkey -> True, for the current head's "same code" family
    prev = None
    for oh, nh, t in mv:
        for h in (oh, nh):
            if (pr, h) not in cache: cache[(pr, h)] = H.file_patches(repo, mc + '^', h)
        fa, fb = cache[(pr, oh)], cache[(pr, nh)]
        if fa is None or fb is None: carried = {}; continue
        ch = H.changed_files(fa, fb)
        kind = 'base only' if not ch else ('docs only' if all(H.area(p) == 'docs' for p in ch) else 'code edit')
        if prev != oh: carried = {}
        for sk, k, m, g, st in rows.get((pr, oh[:8]), []):
            if g: carried[sk] = True
        if kind == 'code edit': carried = {}
        if kind == 'docs only':
            for p in ch: files[p if len(p) < 60 else '...' + p[-56:]] += 1
        r = res[kind]; r[0] += 1
        for sk, k, m, g, st in rows.get((pr, nh[:8]), []):
            r[1] += 1; r[2] += m
            if kind != 'code edit' and sk in carried:
                r[3] += 1; r[4] += m; bykind[(kind, k)][0] += 1; bykind[(kind, k)][1] += m
        prev = nh
print('changes merged in %.0f h: %d; non-union row-minutes for them: %.0f' % (hours, len(merged), tot_min))
for k, (n, nr, m, cn, cm) in res.items():
    print('  %-10s %3d moves | rows run on the NEW head %4d, %6.0f min | of those, the same row type was already green on the head before the move: %4d rows, %6.0f min (%.1f%% of all non-union row-minutes)' % (k, n, nr, m, cn, cm, 100 * cm / tot_min))
print('repeated rows by kind:', {k: (v[0], round(v[1])) for k, v in sorted(bykind.items(), key=lambda x: -x[1][1])})
print('files changed by docs-only pushes (count of pushes):'); [print('   %3d %s' % (n, f)) for f, n in files.most_common(14)]
