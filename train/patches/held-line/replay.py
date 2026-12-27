"""Replay of held_line.py over the record: the same findings() and speak(), one pass every ten minutes. Reads only; prints what would have been said and what came of it.
    python3 -B replay.py <from UTC> <to UTC> [out.json]
Known limits: hold texts and labels are the recorder's copies (up to about 15 minutes late); a page is taken with its present text and time;
main's tip at an hour is its first-parent commit of that hour."""
import bisect, calendar, collections, json, os, re, sqlite3, subprocess, sys, time
import held_line as h
A, B = h.utc(sys.argv[1]), h.utc(sys.argv[2])
BT = '/home/reviewer/src/build-train'
def git(repo, *a, inp=None):
    return subprocess.run(['git', '-C', repo, *a], capture_output=True, input=inp).stdout
def blobs(shas):
    out, d, i = {}, git(BT, 'cat-file', '--batch', inp='\n'.join(shas).encode() + b'\n'), 0
    while i < len(d):
        e = d.index(b'\n', i); s, k, n = d[i:e].decode().split(); n = int(n); out[s] = d[e + 1:e + 1 + n].decode(errors='replace'); i = e + 2 + n
    return out
def timeline(path):
    ev, t = [], None
    for l in git(BT, 'log', '--since=%d' % (A - 86400 * 3), '--until=%d' % B, '--raw', '--no-abbrev', '--no-renames', '--format=@%ct', '--', path).decode(errors='replace').split('\n'):
        if l.startswith('@'): t = int(l[1:])
        elif l.startswith(':'): p = l.split('\t'); f = p[0].split(); ev.append((t, p[1], None if f[4] == 'D' else f[3]))
    b = blobs(sorted({x[2] for x in ev if x[2]})); return sorted((t, p, b.get(s)) for t, p, s in ev)
holds = timeline('live/rr/HOLD-*.txt'); labels = timeline('live/rr/merge-hold-snapshot.tsv')
first = git(BT, 'log', '-1', '--format=%H', '--until=%d' % (A - 86400 * 3), '--', 'live/rr').decode().strip()
print('hold texts', len(holds), 'label lists', len(labels), file=sys.stderr)
db = sqlite3.connect('file:%s/state.db?mode=ro' % h.STATE, uri=True)
merged = sorted((t, p) for p, t in db.execute("select pr, closed_seen from changes where state='MERGED' and closed_seen is not null")); mt = {p: t for t, p in merged}
always = {p for p, in db.execute("select pr from changes where state='MERGED'")}
full = {}
for q in ('select old_head from head_moves', 'select new_head from head_moves', 'select head from changes', 'select distinct sha from rows'):
    for s, in db.execute(q):
        if s: full[s[:8]] = s
moves = collections.defaultdict(list)
for p, o, n, t in db.execute('select pr, old_head, new_head, seen_at from head_moves'): moves[p].append((t, o[:8]))
rowsof = collections.defaultdict(list)
for t, s8, a, e in db.execute("select tag, sha8, started_at, ended_at from rows where state in ('running','ended') and started_at is not null and started_at>?", (A - 5 * 86400,)): rowsof[s8].append((t, a, e))
RS = []
with open(h.LOG, errors='replace') as fh:   # 240 MB: only the lines of the span
    on = False; buf = []
    lo = time.strftime('%Y-%m-%dT%H', time.gmtime(A - 3600))
    for l in fh:
        if l.startswith('== 2026'): on = l[3:16] >= lo
        if on: buf.append(l.rstrip('\n'))
RS = h.rounds(buf); buf = None; RT = [r[0] for r in RS]; print('rounds', len(RS), file=sys.stderr)
tips = [(int(x.split()[0]), x.split()[1]) for x in git(h.REPO, 'log', '--first-parent', '--format=%ct %H', '--since=%d' % (A - 86400 * 2), 'refs/remotes/origin/main').decode().split('\n') if x]; tips.reverse(); TT = [x[0] for x in tips]
pages = sorted(h.pw.read_pages(A - 2 * 86400), key=lambda p: p[2])
class G(h.Git):
    cache = {}
    def inside(self, sha):   # a head is asked at most once an hour: main moved about 24 times in it
        k = ('i', sha, self.hour)
        if k not in self.cache: self.cache[k] = super().inside(sha)
        return self.cache[k]
    def main_changed(self, sha, path):
        k = ('c', sha, path, self.main)
        if k not in self.cache: self.cache[k] = super().main_changed(sha, path)
        return self.cache[k]
    def text(self, sha, path):
        k = ('t', sha, path)
        if k not in self.cache: self.cache[k] = super().text(sha, path)
        return self.cache[k]
if os.environ.get('REPLAY_FAST'):   # the cases that need no git
    G.inside = lambda *a: False; G.main_changed = lambda *a: None; G.text = lambda *a: ''
if os.environ.get('REPLAY_FIGURES'): h.FIGURE = set()
g = G(); mem = {}; said = []; cur = {}; hi = li = 0; lab = set(); passes = silent = 0; stood = collections.Counter()
for T in range(A, B, 600):
    while hi < len(holds) and holds[hi][0] <= T:
        m = re.search(r'HOLD-(\d+)\.txt', holds[hi][1])
        if m: cur[int(m[1])] = holds[hi][2]
        hi += 1
    while li < len(labels) and labels[li][0] <= T:
        lab = {int(x.split('\t')[0]) for x in (labels[li][2] or '').split('\n') if 'labels=hold' in x}; li += 1
    i = bisect.bisect_right(RT, T)
    if not i or T - RT[i - 1] > h.STALE: silent += 1; continue
    w = type('W', (), {})(); w.now = T; w.verdicts = h.latest(RS[max(0, i - h.ROUNDS):i]); w.sha = {n: full.get(v[0], '') for n, v in w.verdicts.items()}
    for n in list(w.sha):   # the head at that hour
        if any(o == w.verdicts[n][0] and t <= T for t, o in moves[n]): w.sha[n] = 'moved'
    w.held = lab; w.holds = {n: t for n, t in cur.items() if t}; w.merged = {p for t, p in merged[:bisect.bisect_right(merged, (T, 1e9))]} | {p for p in always if p not in mt}
    w.rows = lambda s8, T=T: [(t, a, e if e and e <= T else None) for t, a, e in rowsof[s8] if a <= T]
    w.pages = [p for p in pages if p[2] <= T]; g.main = tips[max(0, bisect.bisect_right(TT, T) - 1)][1]; g.hour = T // 3600; w.git = g
    f = h.findings(w); passes += 1
    for x in f: stood[x[:3]] += 10
    for x in h.speak(f, mem, T): said.append((T,) + x)
Z = lambda t: time.strftime('%d %b %H:%M', time.localtime(t))
out = []
for T, c, n, h8, x in said:
    mv = [t for t, o in moves[n] if o == h8]; m = mt.get(n); after = [(t, v) for t, p, v in holds if t > T and 'HOLD-%d.txt' % n in p]
    end = 'landed %d min later' % ((m - T) / 60) if m and not mv else 'new head %d min later' % ((mv[0] - T) / 60) if mv else 'landed' if m else 'open or closed'
    nxt = ' '.join((after[0][1] or 'hold gone').split())[-150:] + ' (%d min later)' % ((after[0][0] - T) / 60) if after else ''
    out.append(dict(at=T, case=c, pr=n, head=h8, text=x, end=end, stood=stood[(c, n, h8)], next_hold=nxt))
if len(sys.argv) > 3: json.dump(out, open(sys.argv[3], 'w'))
print('REPLAY %s to %s: %d passes of ten minutes, %d without a fresh signer round; %d lines on %d pages' % (Z(A), Z(B), passes, silent, len(out), len({o['at'] for o in out})))
for c, k in collections.Counter(o['case'] for o in out).most_common():
    s = [o for o in out if o['case'] == c]; print('  %-10s %3d lines | stood %4d h after ten minutes | %s' % (c, k, sum(o['stood'] for o in s) / 60, dict(collections.Counter(re.sub(r' \d+ min later', '', o['end']) for o in s))))
