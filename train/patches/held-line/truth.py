"""Was "join main" right? For each JOIN-MAIN line: the next head's own rows at the same red steps, and whether that head brought more than main.
    python3 -B truth.py <replay.json>    reads only
RIGHT    a later head holds the main commit that changed the test, and the step is green there, with no commit of its own in between that touches the test or product code
RIGHT+   the same, but the later head also brought commits of its own: main was needed, perhaps not enough
WRONG    a later head holds that commit of main and the step is still red
OPEN     no later head ran that step"""
import json, os, re, sqlite3, subprocess, sys, time, collections
R = '/home/reviewer/src/sample_project6'
g = lambda *a: subprocess.run(['git', '-C', R, *a], capture_output=True, text=True)
db = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser('~/train-v3/state.db'), uri=True)
C = collections.Counter(); H = collections.Counter()
full = {}
for o in json.load(open(sys.argv[1])):
    if o['case'] != 'JOIN-MAIN': continue
    labels = re.findall(r'T:[\w.-]+', o['text'].split(')')[0]); fix = re.search(r'left it \(([0-9a-f ]+)\)', o['text']); fix = fix[1].split() if fix else []
    heads = [o['head']]; res = 'OPEN'; note = ''
    mv = db.execute('select old_head, new_head, seen_at from head_moves where pr=? order by seen_at', (o['pr'],)).fetchall()
    later = [(n, t) for old, n, t in mv if t > o['at'] - 60]
    old = next((x[0] for x in mv if x[0][:8] == o['head']), None)
    for n, t in later:
        if not all(g('merge-base', '--is-ancestor', f, n).returncode == 0 for f in fix): continue
        st = {}
        for s, in db.execute('select steps from rows where sha=? and steps is not null order by ended_at', (n,)):
            for rc, l in json.loads(s):
                if l in labels: st[l] = rc
        if not st: continue
        own = [x for x in g('log', '--no-merges', '--format=%h', n, '^' + (old or o['head']), '^refs/remotes/origin/main').stdout.split()]
        res = 'WRONG' if any(st.values()) else ('RIGHT+' if own else 'RIGHT'); note = '%s %s own commits %d' % (n[:8], st, len(own)); break
    C[res] += 1; H[res] += o['stood'] / 60
    if res in ('WRONG', 'RIGHT+') or '-v' in sys.argv: print(res, time.strftime('%d %H:%M', time.localtime(o['at'])), '#%d' % o['pr'], o['head'], labels, '->', note)
print('JOIN-MAIN', dict(C), {k: round(v) for k, v in H.items()}, 'hours stood')
