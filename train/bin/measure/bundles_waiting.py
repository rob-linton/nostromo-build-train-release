#!/usr/bin/env python3
"""bundles_waiting.py [HOURS=14] [--out FILE]: finished bundles that are in no pull request, on all three lane machines. Read-only (with --out it
writes that one file, by rename).

A lane hands work over as a git bundle in /var/tmp/xo-handoff on its own machine; lane 6 opens the pull request. 25 Dec 2026: of 78 such bundles on the two
remote machines, lane 6 had never been told of 65. A bundle is listed when its head is in no pull request, is not on main, is no older step of a head lane 6
holds, is the newest of its line (the file name without its head and number), its name does not mark it as a proof (red, pics, probe, ...),
and no lane put a .SUPERSEDED, .HELD, .WITHDRAWN or like mark beside it (25 Dec: the first list named l16's fb95a10c12, held for the Captain).
If a machine cannot be read, its marks are unknown too: the last line says NOT READ.
Columns: made (AEDT), minutes, machine, head, path, when lane 6 was first told (its file name or head in lane 6's transcript) or `never`,
and whether its lane says it is current (a `.CURRENT` file beside it, with the full head sha inside or newer than the bundle, since 26 Dec 2026): those lines come first, lane 6 can open them.
Lane 6 reading this list counts as told: from then on read the `told over 60 min ago` figure.
Limits: names and heads are compared, not content, so a bundle joined into another under a new name is still listed. A bundle held on purpose is listed too.
Costs about 6 GitHub GraphQL points."""
import argparse, calendar, collections, glob, json, os, re, subprocess, sys, time
REPO = '/home/reviewer/src/sample_project6'
KEY = os.path.expanduser('~/.review-disabled/identity-unavailable')
HOSTS = ('192.0.2.43', '192.0.2.138')
L6 = os.path.expanduser('~/.claude/projects/-home-developer-src-sample_project6/*.jsonl')
HEADS = '/var/tmp/example-lane/rr/pr-heads.tsv'
# A bundle names its heads in its first lines, so one grep reads them all. 26 Dec 2026: a `git bundle list-heads` for each of 6,000 files took over three minutes.
SCAN = ('L=$(find /var/tmp/xo-handoff /var/tmp/l6-share -maxdepth 2 -name "*.bundle" -mmin -%d -printf "TIME|%%T@|%%p\\n" 2>/dev/null); echo "$L"; '
        'echo "$L" | cut -d"|" -f3 | xargs -r -d "\\n" -n 500 grep -m1 -aHoE "^[0-9a-f]{40} " 2>/dev/null | sed "s/^/HEAD|/"; '
        'find /var/tmp/xo-handoff /var/tmp/l6-share -maxdepth 2 2>/dev/null | grep -iE "%s" | sed "s/^/MARK|/"; echo SCAN-END')
MARK = r'\.(SUPERSEDED|HELD|HOLD|WITHDRAWN|DEAD|REPLACED|DO-NOT-LAND)'   # a lane's word beside its bundle: x.SUPERSEDED, x.bundle.SUPERSEDED-by-y
PROOF = re.compile(r'(^|[-_.])(classred|red|pics?|diag|probe|nullprobe|focusprobe|focus|mark|combined|rows|superseded)([-_.]|\d|$)|probe|^view', re.I)
SETTLED = '/var/tmp/bt-narrow-stage/bundles-not-to-open.tsv'   # lane 6's answers, written by the optimiser
SHA = re.compile(r'[0-9a-f]{40}$')
aedt = lambda t: time.strftime('%H:%M', time.gmtime(t + 39600))


def family(name):
    """l17-whyrose2.bundle, l17-whyrose.bundle and l17-whyrose-<sha>.bundle are one line of work."""
    name = re.sub(r'\.NEWER-[\d.]+-\d{4}(?=\.bundle$)', '', name)   # handoff_copy.py's name for the newer of two
    return re.sub(r'[-.][0-9a-f]{8,40}(?=[-.]|$)|\.bundle$', '', re.sub(r'(\.bundle)$', '', name)).rstrip('0123456789').rstrip('-v') or name


def marked(paths):
    """Bundle names, without .bundle, that a lane marked as not to land. One mark on any machine counts for all."""
    return {re.split(MARK, os.path.basename(p), flags=re.I)[0].removesuffix('.bundle') for p in paths if re.search(MARK, os.path.basename(p), re.I)}


def waiting(bundles, closed, now, hours, dead=()):
    """bundles: (made, machine, head, path). closed: heads in a pull request, on main, or an older step of a held head. Newest of each line only."""
    first, newest = {}, {}
    for b in bundles:
        k = family(os.path.basename(b[3]))
        if b[2] not in first or b[0] < first[b[2]][0]: first[b[2]] = b
        if k not in newest or b[0] > newest[k][0]: newest[k] = b
    out = []
    for h, b in first.items():
        n = os.path.basename(b[3])
        if h in closed or b[0] < now - hours * 3600 or PROOF.search(n) or newest[family(n)][2] != h: continue
        if any(os.path.basename(x[3])[:-len('.bundle')] in dead for x in bundles if x[2] == h): continue   # marked under any name it has
        out.append(b)
    return sorted(out)


def settled(lines, heads):
    """The heads lane 6 answered "not to open": lines of `head<TAB>who, when, why`, 8 characters of the head or more. A newer head of the same work shows again."""
    pre = [l.split('\t')[0].strip() for l in lines if l.strip() and l[0] != '#']
    return {h for h in heads if any(len(p) >= 8 and h.startswith(p) for p in pre)}


def told(b, lines):
    """The first time lane 6's transcript holds the bundle's file name or its head."""
    stem = os.path.basename(b[3])[:-len('.bundle')]
    return min([t for t, l in lines if b[2][:8] in l or stem in l] or [0])


def current(b, folder='/var/tmp/xo-handoff'):
    """When its lane marked it current (x.CURRENT or x.bundle.CURRENT, brought here by handoff_copy.py), or 0 = no mark, or -1 = a mark that may mean another head.
    A mark speaks for this head when it holds the full sha, or when it holds no sha at all and is newer than the bundle, and no newer copy of the bundle lies beside
    it (lane 6's rule, 26 Dec 2026: an old mark must not pass for a newer bundle; that day l17-rise-reason's mark meant its .NEWER- copy)."""
    n = os.path.basename(b[3]); plain = re.sub(r'\.NEWER-[\d.]+-\d{4}(?=\.bundle$)', '', n); r = 0
    for x in dict.fromkeys((n, n.removesuffix('.bundle'), plain, plain.removesuffix('.bundle'))):
        m = os.path.join(folder, x + '.CURRENT')
        try:
            with open(m, errors='replace') as o: t = o.read(4096); st = os.fstat(o.fileno())
        except OSError: continue
        if b[2] in t: return st.st_ctime
        copies = glob.glob(glob.escape(os.path.join(folder, plain.removesuffix('.bundle'))) + '.NEWER-*.bundle')
        if n == plain and not copies and st.st_mtime >= b[0] and not re.search(r'\b[0-9a-f]{40}\b', t): return st.st_ctime
        r = -1
    return r


def heads_of(out):
    """[(made, head, path)] from SCAN's TIME and HEAD lines."""
    made = {l.split('|', 2)[2]: int(float(l.split('|', 2)[1])) for l in out.splitlines() if l.startswith('TIME|')}
    got = [l[5:].rstrip().rsplit(':', 1) for l in out.splitlines() if l.startswith('HEAD|')]
    return [(made[p], h, p) for p, h in got if p in made and SHA.match(h)]


def run(a, t=120):
    return subprocess.run(a, capture_output=True, text=True, timeout=t)


def pr_commits(hours):
    since = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - (hours + 12) * 3600)); out = set()
    q = ('query($s:String!,$c:String){search(query:$s,type:ISSUE,first:50,after:$c){pageInfo{hasNextPage endCursor} '
         'nodes{... on PullRequest{commits(last:60){nodes{commit{oid}}}}}}}')
    for s in ('repo:ExampleOrg/sample_project is:pr is:open', 'repo:ExampleOrg/sample_project is:pr created:>=' + since):
        c = None
        while True:
            r = run(['gh', 'api', 'graphql', '-f', 'query=' + q, '-f', 's=' + s] + (['-f', 'c=' + c] if c else []))
            if r.returncode: sys.exit('BUNDLES-WAITING: GitHub did not answer; no list made')   # an empty answer would list everything
            d = json.loads(r.stdout)['data']['search']
            out |= {x['commit']['oid'] for n in d['nodes'] for x in n['commits']['nodes']}
            if not d['pageInfo']['hasNextPage']: break
            c = d['pageInfo']['endCursor']
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('hours', nargs='?', type=float, default=14); ap.add_argument('--out'); a = ap.parse_args()
    now = time.time(); B = []; bad = []; marks = []
    for host in ('local',) + HOSTS:
        s = SCAN % (int(a.hours * 60 + 720), MARK.replace('\\', '[').replace('[.', '[.]', 1))
        cmd = ['bash', '-c', s] if host == 'local' else ['ssh', '-n', '-i', KEY, '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', 'developer@' + host, s]
        try: o = run(cmd).stdout
        except subprocess.TimeoutExpired: o = ''
        if 'SCAN-END' not in o: bad.append(host)
        marks += [l[5:] for l in o.splitlines() if l.startswith('MARK|')]
        B += [(t, host, h, p) for t, h, p in heads_of(o)]
    closed = pr_commits(a.hours) | {l.split()[1] for l in open(HEADS) if l[0] != '#'}
    heads = sorted({b[2] for b in B})
    have = [l.split()[0] for l in subprocess.run(['git', '-C', REPO, 'cat-file', '--batch-check'], input='\n'.join(heads), capture_output=True, text=True).stdout.splitlines() if l.endswith(tuple('0123456789')) and ' commit ' in l]
    tip = run(['git', '-C', REPO, 'ls-remote', 'origin', 'refs/heads/main']).stdout[:40]
    held = [t for t in [tip, *closed] if t] ; ok = subprocess.run(['git', '-C', REPO, 'cat-file', '--batch-check'], input='\n'.join(held), capture_output=True, text=True).stdout
    held = [l.split()[0] for l in ok.splitlines() if ' commit ' in l]
    g = subprocess.run(['git', '-C', REPO, 'rev-list', '--parents', '--since=5 days ago', '--stdin'], input='\n'.join(set(have) | set(held)), capture_output=True, text=True).stdout
    for l in g.splitlines(): closed.update(l.split()[1:])   # a parent of any held commit is an older step of it
    if os.path.exists(SETTLED): closed |= settled(open(SETTLED), heads)
    dead = marked(marks); W = waiting(B, closed, now, a.hours, dead)
    f = max(glob.glob(L6), key=os.path.getmtime); L = []
    for l in open(f, errors='replace'):
        m = re.search(r'"timestamp":"([^"]{19})', l)
        if m:
            t = calendar.timegm(time.strptime(m[1], '%Y-%m-%dT%H:%M:%S'))
            if t > now - (a.hours + 12) * 3600: L.append((t, l))
    rows = [(b, told(b, L)) for b in W]; never = [r for r in rows if not r[1]]
    rows.sort(key=lambda r: (current(r[0]) <= 0, bool(r[1]), r[0][0])); C = {r[0][2]: current(r[0]) for r in rows}; cur = [t for t in C.values() if t > 0]; wrong = [os.path.basename(r[0][3]).split('-')[0] for r in rows if C[r[0][2]] < 0]
    txt = '# made(AEDT) minutes machine head path lane-6-told lane-says | %s AEDT\n' % aedt(now) + ''.join('%s\t%d\t%s\t%s\t%s\t%s\t%s\n' % (aedt(b[0]), (now - b[0]) / 60, b[1], b[2], b[3], aedt(t) if t else 'never', 'CURRENT ' + aedt(C[b[2]]) if C[b[2]] > 0 else 'MARK-FOR-ANOTHER-HEAD?' if C[b[2]] else '-') for b, t in rows)
    if a.out:
        with open(a.out + '.new', 'w') as o: o.write(txt)
        os.replace(a.out + '.new', a.out)
    else: print(txt, end='')
    by = collections.Counter((re.match(r'[a-zA-Z]+\d*', os.path.basename(b[3])) or ['?'])[0] for b, t in never)
    late = [r for r in rows if r[1] and now - r[1] > 3600]
    print('BUNDLES-WAITING %s: in no pull request %d, lane 6 never told %d (oldest %d min), told over 60 min ago %d, marked CURRENT by its lane and not opened %d (longest %d min)%s%s%s' % (aedt(now), len(rows), len(never), max([(now - b[0]) / 60 for b, t in never] or [0]), len(late), len(cur), (now - min(cur)) / 60 if cur else 0, ' | CURRENT marks that may mean another head: ' + ', '.join(sorted(wrong)) if wrong else '',
          ' | never told, by lane: ' + ', '.join('%s %d' % x for x in sorted(by.items())) if by else '', ' | NOT READ: ' + ', '.join(bad) if bad else ''))


if __name__ == '__main__': main()
