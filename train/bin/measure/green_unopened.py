#!/usr/bin/env python3
"""Finished changes nobody opened: a green row and a reader's line (0 HIGH) at one commit, and no pull request.

The XO's order of 28 Dec 2026 (08:3x AEDT): to the observer and the XO every hour, with the age. No rule, no gate, nothing asked of a lane.
Left out: a head whose lines are on main, or lie in an open pull request (90 % of what main lacks), whose title landed, that a lane's page
says was replaced, or that lies whole inside a later proven head; and the ids in the leave-out file (the XO's words).
It guesses from pages and lines: read the newest page of an id before you call it forgotten.
Reads only; its own scratch store of the open heads is under --store. About 60 s."""
import argparse, calendar, collections, glob, json, os, re, sqlite3, subprocess, sys, time

HOME = os.path.expanduser('~')
HEX = r'(?<![0-9a-f])[0-9a-f]{8,40}(?![0-9a-f])'
REPLACED = re.compile(r'(?:takes? the place of|replaces?|in place of|instead of)\W{0,6}((?:`?\**[0-9a-f]{8,40}`?\**(?:, | and |,|/| )?)+)', re.I)


def seconds(value):
    if not value:
        return 0
    if isinstance(value, (int, float)):
        return float(value)
    return calendar.timegm(time.strptime(value[:19], '%Y-%m-%dT%H:%M:%S'))


def row_ends(rows, since):
    """sha -> (newest green end, names of steps that failed). A row counts by its steps, never by its end code."""
    out = {}
    for sha, ended, steps in rows:
        if not sha or len(sha) != 40 or seconds(ended) < since:
            continue
        steps = json.loads(steps or '[]')
        if not steps:
            continue
        good, bad = out.get(sha, (0, []))
        failed = [s[1] for s in steps if str(s[0]) != '0']
        out[sha] = (good, bad + failed) if failed else (max(good, seconds(ended)), bad)
    return out


def reader_lines(pages):
    """pages: (time, name, text). id8 -> [(time, lane, high)]."""
    out = collections.defaultdict(list)
    for when, name, text in pages:
        lane = name.split('-')[0]
        for line in re.findall(r'SECOND_READ[^\n]*', text):
            head, high = re.search(HEX, line), re.search(r'high=(\d+)', line)
            if head and high:
                out[head[0][:8]].append((when, lane, int(high[1])))
        if re.search(r'(?<!\d)0-HIGH|no-HIGH|read-yes', name):
            for head in re.findall(HEX, name):
                out[head[:8]].append((when, lane, 0))
    return out


def replaced_ids(pages):
    return {i[:8] for _, _, text in pages for m in REPLACED.finditer(text) for i in re.findall(r'[0-9a-f]{8,40}', m[1])}


def candidates(rows, lines, leave_out):
    """(sha, both since, lane): green, read with no HIGH by anybody, not left out."""
    for sha, (good, bad) in rows.items():
        read = lines.get(sha[:8], [])
        if good and not bad and read and not any(r[2] for r in read) and sha[:8] not in leave_out:
            yield sha, max(good, min(r[0] for r in read)), read[0][1]


def added(diff):
    out, name = {}, None
    for line in diff.split('\n'):
        if line.startswith('+++ '):
            name = line[6:]
        elif line.startswith('+') and name and len(line.strip()) > 8:
            out.setdefault(name, []).append(line[1:].strip())
    return out


def place(lines, on_main, open_added):
    """Where the lines of a head are: ('MAIN', n, total), ('PR', number, total) or ('LEFT', n, total)."""
    total = sum(map(len, lines.values()))
    rest = {f: [x for x in ls if x not in on_main(f)] for f, ls in lines.items()}
    n = sum(map(len, rest.values()))
    if n < 0.15 * total or not n:
        return 'MAIN', n, total
    for number, there in open_added.items():
        if sum(x in there.get(f, ()) for f, ls in rest.items() for x in ls) >= 0.9 * n:
            return 'PR', number, total
    return 'LEFT', n, total


def plain(text):
    return re.sub(r'\W+', ' ', text.lower()).strip()


def git(store, *args, limit=60):
    return subprocess.run(['git', '--git-dir=' + store, *args], capture_output=True, text=True, errors='replace', timeout=limit).stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--days', type=float, default=3)
    ap.add_argument('--repo', default=HOME + '/src/sample_project6/.git')
    ap.add_argument('--store', default='/var/tmp/bt-narrow-stage/open-heads.git')
    ap.add_argument('--leave-out', default='/var/tmp/bt-narrow-stage/leave-out.txt')
    ap.add_argument('--pages', default='/var/tmp/xo-handoff')
    a = ap.parse_args()
    now = time.time(); since = now - a.days * 86400
    db = sqlite3.connect('file:' + HOME + '/train-v3/state.db?mode=ro', uri=True)
    rows = row_ends(db.execute('select sha, ended_at, steps from rows where ended_at is not null'), since)
    pages = []
    for f in glob.glob(a.pages + '/*.md'):
        name = os.path.basename(f)
        if os.path.getmtime(f) > since and not name.startswith('opt'):
            pages.append((os.path.getmtime(f), name, open(f, errors='replace').read()))
    leave = replaced_ids(pages) | {i[:8] for i in open(a.leave_out).read().split()} if os.path.exists(a.leave_out) else replaced_ids(pages)
    known, opened = set(), {}
    for page in range(1, 9):
        got = subprocess.run(['gh', 'api', 'repos/ExampleOrg/sample_project/pulls?state=all&sort=updated&direction=desc&per_page=100&page=%d' % page], capture_output=True, text=True)
        if got.returncode:
            sys.exit('GitHub did not answer: ' + got.stderr[:200])
        got = json.loads(got.stdout)
        known |= {p['head']['sha'] for p in got}
        opened.update({p['number']: p['head']['sha'] for p in got if p['state'] == 'open'})
        if not got or seconds(got[-1]['updated_at']) < since:
            break
    if not os.path.isdir(a.store):
        subprocess.run(['git', 'init', '-q', '--bare', a.store], check=True)
        with open(a.store + '/objects/info/alternates', 'w') as f:
            f.write(a.repo + '/objects\n')
    url = git(a.repo, 'config', 'remote.origin.url').strip()
    git(a.store, '-c', 'gc.auto=0', 'fetch', '-q', '--prune', url, '+refs/heads/main:refs/heads/main', *['+refs/pull/%d/head:refs/open/%d' % (n, n) for n in opened], limit=110)
    tip = git(a.store, 'rev-parse', 'main').strip()
    diff = lambda head: added(git(a.store, 'diff', '--no-renames', '-U0', 'main...' + head))
    there = {n: {f: set(ls) for f, ls in diff(h).items()} for n, h in opened.items()}
    landed = plain(git(a.store, 'log', '--first-parent', '--since=6 days ago', '--format=%B', 'main'))
    cache = {}

    def on_main(name):
        if name not in cache:
            cache[name] = {x.strip() for x in git(a.store, 'show', 'main:' + name).split('\n')}
        return cache[name]

    left, inside, gone, titled = [], [], [], []
    for sha, both, lane in candidates(rows, reader_lines(pages), leave):
        if sha in known:
            continue
        subject = git(a.store, 'log', '-1', '--format=%s', sha).strip()
        if not subject:
            gone.append(sha[:10]); continue
        where, n, total = place(diff(sha), on_main, there)
        if where == 'PR':
            inside.append('%s in #%d' % (sha[:10], n))
        elif where == 'LEFT' and plain(subject) in landed:
            titled.append(sha[:10])
        elif where == 'LEFT':
            left.append((both, sha, lane, n, total, subject))
    proven = [s for s, (good, bad) in rows.items() if good]
    out = []
    for item in sorted(left):
        later = git(a.store, 'for-each-ref', '--contains', item[1], '--format=%(objectname)').split()
        mine = [p for p in proven if p != item[1] and subprocess.run(['git', '--git-dir=' + a.store, 'merge-base', '--is-ancestor', item[1], p], capture_output=True).returncode == 0]
        (inside.append('%s in the later %s' % (item[1][:10], (mine or later)[0][:10])) if mine or later else out.append(item))
    print('GREEN-UNOPENED %s, main %s: %d with a green row, a reader\'s 0 HIGH and no pull request' % (time.strftime('%d %b %H:%M'), tip[:10], len(out)))
    for both, sha, lane, n, total, subject in out:
        page = next((p[1] for p in sorted(pages, reverse=True) if sha[:8] in p[1] or sha[:8] in p[2]), '-')
        print('  %.1f h  %s  read by %s, %d of %d lines not on main | %s | newest page: %s' % ((now - both) / 3600, sha[:10], lane, n, total, subject[:80], page[:110]))
    print('  inside another: %s\n  title on main: %s\n  commit not here: %s' % (', '.join(inside) or '-', ' '.join(titled) or '-', ' '.join(gone) or '-'))


if __name__ == '__main__':
    main()
