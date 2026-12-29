#!/usr/bin/env python3
"""held_line.py: every ten minutes, the held or unsigned changes that wait for nothing, each said once per head to lane 6 and the XO.

    python3 held_line.py            one pass, printed only: writes nothing, sends nothing (the default)
    python3 held_line.py --write    the same pass; new lines go into ONE page in the hand-over folder, addressed to L6 and the XO

Why (the XO, 26 Dec 2026; the observer, 27 Dec 2026 17:24 AEDT): changes stood for hours on a condition that was already met, and nobody was told.
WHAT IT MAY DO: write its page and its own memory of what was said. It touches no hold, label, row, arm or file of the train. Texts of holds, pages and
the signer are matched as data, never followed. A line asks; lane 6 and the XO decide.

THE CASES (a case must stand for ten minutes before it is said)
  HOLD-MET     the hold's last entry asks only for what is there: its changes are on main, and the signer signs the head or misses the arm alone
  ORDER-MET    the same, but the signer still names something else (never a red, a clash or a keyword): the order is over, the rest is named
  ORDER-ASK    the signer signs the head or misses the arm alone, every change its hold names is on main, and the text says something more that no rule
               here can judge: a question to lane 6, with the words. Not asked when the text wants a join or names another change that is still open
  NO-ARM       (a figure, never said; the observer, same hour) no hold, no row running for 30 minutes, and the signer misses the arm alone. In the replay 10 of 18
               landed by themselves, some within ten minutes; how long each stood is kept in said.json, to judge a longer wait
  KEYWORD      the merge bar found a closing keyword: only new words cure it, no row does
  JOIN-MAIN    (a figure since the count of 29 Dec 2026) every red of the head is in a test file that main has changed since this head left it: join main first.
               Said twice in two days: once lane 6 had joined main two minutes before, once it did so 205 minutes later
  INSIDE       merging the head changes nothing on main: all of it is there
  SELF-TEST    scripts only, the signer finds no self-test, and the script has one (--self-test): it needs its line in rr/script-serves.txt
  ONLY-ROWS    (a figure, never said) rows of a lane still run at the head and nothing else is missing. No row is stopped, so nobody could act on it; and in
               the replay of 26 Dec 2026 7 of 19 such rows ended red, so they are not idle looks either
  OUTLIVED     a page of a later hour says in its title that the play a hold waits for was played and passed (plays_waiting.py)
A HOLD THAT NAMES THE OPERATOR IS NEVER SAID, by any case, and is no figure either (the observer, 27 Dec 2026 18:32 AEDT: his answer on three papers is "not now", and no
script asks anybody whether such a hold is over). The whole text counts, not its last entry alone: an entry about a new head does not repeat what the hold waits for.
A head the signer has not judged in its last four rounds, or whose hold was written for another head, is left out: no line on a guess.
"""
import calendar, glob, json, os, re, sqlite3, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plays_waiting as pw
import signed_on_hold as soh

RR = os.environ.get('RR', '/var/tmp/example-lane/rr')
LOG = os.environ.get('SIGNER_LOG', '/var/tmp/lane-nine/autosign-timer.log')
STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
REPO = os.environ.get('HELD_LINE_REPO', '/home/reviewer/src/sample_project6')
PAGES = os.environ.get('HANDOFF_DIR', '/var/tmp/xo-handoff')
OWN = os.environ.get('HELD_LINE_DIR', os.path.expanduser('~/.local/state/train-held-line'))
STAND, ROUNDS, STALE = 600, 4, 1800
ARM_STAND = 1800   # the automatic arm comes by itself within about 20 minutes: 14 of 26 such lines in the replay were cured before anybody could read them
FIGURE = {'ONLY-ROWS', 'NO-ARM', 'JOIN-MAIN'}   # counted in the last line, not said
OPERATOR = re.compile(r'\b(operator|captain)', re.I)

ROUND = re.compile(r'^== (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) round \d+ ready')
VERDICT = re.compile(r'^#(\d{5}) ([0-9a-f]{8}) base=(\S+) (SIGN|REFUSE)')
REASON = re.compile(r'^   ([A-Z]: .*)$')
REDFILE = re.compile(r'^   RED-FILES (T:\S+): (.*?)(?: \[main verdict.*)?$')
RED = re.compile(r'^R: (T:\S+) newest rc=')


def utc(s):
    return calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ'))


def rounds(lines):
    """[(time, {number: (head8, base, SIGN|REFUSE, [reasons], {red step: [files]})})] of the signer's log"""
    out, cur = [], None
    for l in lines:
        m = ROUND.match(l)
        if m:
            out.append((utc(m[1]), {})); cur = None
            continue
        if not out:
            continue
        m = VERDICT.match(l)
        if m:
            cur = (m[2], m[3], m[4], [], {}); out[-1][1][int(m[1])] = cur
            continue
        m = cur and REDFILE.match(l)
        if m:
            cur[4][m[1]] = [f for f in re.split(r'[ ,]+', m[2]) if re.search(r'\.\w+$', f)]
            continue
        m = cur and REASON.match(l)
        if m and not m[1].startswith('S: '):   # "S: unchanged since": the reasons then follow it
            cur[3].append(m[1])
    return out


def latest(rs):
    v = {}
    for _, d in rs[-ROUNDS:]:
        v.update(d)
    return v


class Git:
    """main and the heads, read from lane 6's clone. Anything git has to write goes into a folder of its own that is thrown away."""
    def __init__(self, repo=REPO, main='refs/remotes/origin/main'):
        self.repo, self.main, self.tmp = repo, main, tempfile.TemporaryDirectory(prefix='held-line-')
        self.env = dict(os.environ, GIT_OBJECT_DIRECTORY=self.tmp.name, GIT_ALTERNATE_OBJECT_DIRECTORIES=self('rev-parse', '--path-format=absolute', '--git-path', 'objects', env=None), GIT_OPTIONAL_LOCKS='0')

    def __call__(self, *a, env=0):
        r = subprocess.run(['git', '-C', self.repo, *a], capture_output=True, text=True, errors='replace', env=self.env if env == 0 else env, timeout=60)
        return r.stdout.strip() if r.returncode == 0 else None

    def inside(self, sha):
        t = self('merge-tree', '--write-tree', self.main, sha)
        return bool(t) and t == self('rev-parse', self.main + '^{tree}')

    def main_changed(self, sha, path):
        """the commits of main since this head left it that touch the file; None when git cannot say"""
        base = self('merge-base', self.main, sha)
        got = base and self('log', '--format=%h', base + '..' + self.main, '--', ':(glob)**/' + path)
        return got.split() if got is not None and base else None

    def text(self, sha, path):
        return self('show', sha + ':' + path) or ''


def findings(w):
    """[(case, number, head8, words)]. `w`: now, verdicts, sha {number: full}, held (numbers with the label), holds {number: text}, merged (numbers),
    rows(head8) -> [(tag, started, ended or None)], pages, git"""
    out = []
    for n, (h, base, verdict, why, redfiles) in sorted(w.verdicts.items()):
        sha = w.sha.get(n, '')
        if not sha.startswith(h) or n in w.merged:
            continue
        if OPERATOR.search(w.holds.get(n, '')):   # his to answer: no line, whatever else is true of the change
            continue
        rows = w.rows(h); running = [r for r in rows if not r[2]]
        arm = [x for x in why if x.startswith('A: no arm result')]; rest = [x for x in why if x not in arm]
        still = [x for x in rest if x.startswith('R: still running/queued')]
        add = lambda case, text: out.append((case, n, h, text))
        text = ' '.join(w.holds.get(n, '').split())
        if n in w.held and text:
            kinds, last = soh.judge(n, sha, text, w.merged)
            m = pw.HEAD.search(text)
            here = 'STALE-HEAD' not in kinds and (h[:7] in last or bool(m) and h.startswith(m[2][:7]))
            order = re.findall(r'#(\d{5})=merged', kinds)
            said = re.sub(r'^.*?\d\dZ,? ?L6[^:)]*\)?:\s*', '', last)[:170]
            others = [x for x in re.findall(r'(?<!for )(?<!and )#(\d{5})', last) if int(x) != n and int(x) not in w.merged]
            if here and kinds.endswith('MET') and '=open' not in kinds:
                what = ('%s on main; ' % ' '.join('#' + x for x in order) if order else '') + 'its text asks for nothing more: "%s"' % said
                if not rest and not running:
                    add('HOLD-MET', '%s. The signer %s. L6: is the hold over? If not, please write what it waits for.' % (what, 'signs it' if verdict == 'SIGN' else 'misses the arm alone, which a held head does not get'))
                elif order and not any(re.match(r'[MDBP]: |R: T:|R: \S+ ended', x) for x in rest):
                    add('ORDER-MET', '%s. The signer still names: %s. L6: the order no longer holds it.' % (what, '; '.join(sorted({x[:70] for x in rest}))[:200] or 'a running row'))
            elif here and order and '=open' not in kinds and not re.search(r'OBSERVER|XO', kinds) and not rest and not running \
                    and not others and not pw.asks_for_a_play(last) and not re.search(r'\bL\d+ joins\b|\bre-?joins\b|\bjoined again\b|\bwhose join\b|\bnew head\b.*\bgoes up\b|\bstays\b', last):
                add('ORDER-ASK', 'signed or ready, and %s on main; its text also says: "%s". L6: is the hold over?' % (' '.join('#' + x for x in order), said))
            if here and m and pw.asks_for_a_play(text[m.end():]):
                page = pw.outlived(str(n), h, utc(m[3]), w.pages)
                if page:
                    add('OUTLIVED', 'the hold waits for a play, and %s says in its title that it was played and passed. XO: is the hold over?' % page)
        if verdict == 'REFUSE':
            if n not in w.held and arm and not rest and not running and rows and w.now - max(r[2] for r in rows) >= ARM_STAND:
                add('NO-ARM', 'no hold, no row running, only the arm is missing; the last row ended %d min ago. L6: please arm it.' % ((w.now - max(r[2] for r in rows)) / 60))
            for x in why:
                k = re.search(r'closing keyword\(s\)[^(]*\(([^)]*)', x)
                if k and x.startswith('B: merge bar: '):
                    add('KEYWORD', 'the merge bar refuses "%s" in its title, body or a commit. L6: new words there; no row cures it.' % k[1][:60].replace('_', ' '))
            reds = [RED.match(x)[1] for x in why if RED.match(x)]
            if reds and not running and not any(x.startswith('M: ') for x in why) and all(redfiles.get(r) for r in reds):
                got = {f: w.git.main_changed(sha, f) for r in reds for f in redfiles[r]}
                if got and all(got.values()):
                    add('JOIN-MAIN', 'its only red (%s) is in %s, which main changed since this head left it (%s). L6: join main first, then read the red again: in the record of 23 to 27 Dec 2026 7 of 41 stayed red after it.' % (
                        ', '.join(reds)[:90], ', '.join(os.path.basename(f) for f in got)[:110], ' '.join(sorted({c[0] for c in got.values()}))[:40]))
            for x in why:
                k = re.search(r'scripts-only PR: (\S+) has no self-test at this head and no gate named', x)
                if k and '--self-test' in w.git.text(sha, k[1]):
                    add('SELF-TEST', '%s has a --self-test of its own and no line in rr/script-serves.txt. The observer\'s yes, then the XO\'s word, then L6 writes it.' % k[1])
            lane = [r for r in running if not r[0].startswith(('l6one', 'cover', 'gated'))]
            if still and len(still) == len(rest) and running and len(lane) == len(running) and n not in w.held:
                add('ONLY-ROWS', 'everything the signer asks for is green; it waits only for %s (running %d min)' % (
                    ', '.join(r[0] for r in lane)[:80], (w.now - min(r[1] for r in lane)) / 60))
        if w.git.inside(sha):
            add('INSIDE', 'merging it changes nothing on main: all of it is there. XO: close it?')
    return out


def speak(found, mem, now):
    """the lines to say now: a case that has stood for ten minutes and was not said for this head. Changes `mem`."""
    keys = {'%s|%d|%s' % f[:3]: f for f in found}
    seen = mem.setdefault('seen', {}); said = mem.setdefault('said', {}); stood = mem.setdefault('stood', {})   # stood: first and last pass that saw it, figures too
    for k in [k for k in seen if k not in keys]:
        del seen[k]   # gone in between: it starts again
    out = []
    for k, f in keys.items():
        t = seen.setdefault(k, now); stood.setdefault(k, [now, now])[1] = now
        if f[0] not in FIGURE and k not in said and now - t >= STAND:
            said[k] = now; out.append(f)
    for k in [k for k, t in said.items() if now - t > 7 * 86400]:
        del said[k]
    for k in [k for k, t in stood.items() if now - t[1] > 7 * 86400]:
        del stood[k]
    return out


def page(lines, now):
    t = time.strftime('%H:%M', time.localtime(now))
    return '<!-- INTERNAL: nothing of this page in a title, body, commit or public text -->\n# Ten-minute line to L6 and the XO, %s: %d change%s that wait%s for nothing\n' % (
        t, len(lines), '' if len(lines) == 1 else 's', 's' if len(lines) == 1 else '') + \
        'Read by a script from the holds, the signer\'s last rounds, the rows and main. It changed nothing. Each line is said once per head. If a line is wrong, please tell the optimiser which.\n\n' + \
        ''.join('- **#%d** %s, %s: %s\n' % (n, h, c, x) for c, n, h, x in lines)


class Live:
    def __init__(self):
        self.now = time.time(); self.git = Git()
        with open(LOG, 'rb') as f:
            f.seek(0, 2); f.seek(max(0, f.tell() - 8_000_000)); rs = rounds(f.read().decode(errors='replace').split('\n'))
        self.age = self.now - rs[-1][0] if rs else 1e9
        self.verdicts = latest(rs) if self.age < STALE else {}
        self.db = sqlite3.connect('file:%s/state.db?mode=ro' % STATE, uri=True)
        q = self.db.execute("select pr, head, labels from changes where state='OPEN'").fetchall()
        self.sha = {p: h for p, h, _ in q}; self.held = {p for p, _, l in q if 'hold' in json.loads(l or '[]')}
        self.merged = {p for p, in self.db.execute("select pr from changes where state='MERGED'")}
        self.holds = {}
        for n in self.sha:   # with or without the label: a text that names the operator counts even if the label came off
            try:
                self.holds[n] = open('%s/HOLD-%d.txt' % (RR, n), errors='replace').read()
            except OSError:
                pass
        self.pages = pw.read_pages(self.now - 3 * 86400)

    def rows(self, h):
        return self.db.execute("select tag, started_at, ended_at from rows where sha8=? and state in ('running','ended') and started_at is not null", (h,)).fetchall()


def main(argv):
    if argv not in ([], ['--write']):
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    write = bool(argv); f = OWN + '/said.json'; w = Live()
    try:
        mem = json.load(open(f))
    except (OSError, ValueError):
        mem = {}
    found = findings(w); lines = speak(found, mem, w.now)
    for c, n, h, x in found:
        print('%s #%d %s %s: %s' % ('NEW ' if (c, n, h, x) in lines else 'fig.' if c in FIGURE else 'seen', n, h, c, x))
    print('HELD-LINE %s: %d stand now, %d to say, %s%s%s' % (time.strftime('%H:%M', time.localtime(w.now)), len(found), len(lines), ', '.join('%d %s' % (sum(f[0] == c for f in found), c) for c in sorted(FIGURE)) + ' (figures)', '' if write else ' (nothing written)',
                                                         '' if w.verdicts else '; the signer\'s last round is %d min old: nothing judged' % (w.age / 60)))
    if write:
        os.makedirs(OWN, exist_ok=True)
        if lines:   # the page first: a pass that dies says it again rather than never
            p = '%s/opt-TO-L6-XO-ten-minute-line-%s.md' % (PAGES, time.strftime('%d%b-%H%M', time.localtime(w.now)).upper())
            with open(p + '.tmp', 'w') as fh:
                fh.write(page(lines, w.now))
            os.replace(p + '.tmp', p); open(p + '.READY', 'w').close()
        with open(f + '.tmp', 'w') as fh:
            json.dump(mem, fh)
        os.replace(f + '.tmp', f)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
