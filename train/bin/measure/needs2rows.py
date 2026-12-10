#!/usr/bin/env python3
"""needs2rows.py: DRY RUN ONLY. For each open PR that sits REFUSED-IDLE (or LOST) with nothing running or waiting for it at
its head, read the signer's latest FULL verdict at that head and turn each "what is missing" reason line into the exact
call of one of lane 6's EXISTING launcher functions (gate, gated, rowsr, ltl; the header postcut-hdr-live.sh + lp.sh) that
would answer it, at the PR's head, so the right rows can be placed within one signer round instead of after the 1-hour
LOST cycle (10 Dec 2026: 11 PRs LOST at 07:15Z and 9 at 08:15Z with rows green at their heads in a form the signer does
not credit, or with no row placed at all).

It never places, launches or writes anything live: it prints proposed calls. The only side effect is prtrack.mt_check's
blobless fetch into a SCRATCH git dir (--mt-dir; never ~/train-v3).

Mapping (each reason line -> at most one call; several reasons may share one call; the signer code that credits it):
  G  "G: gated row <label> has no rc-0 step at this head (missing)"   (autosign-l9.py: `for lab in need` after t_clippy)
     -> gated <pr> $H <base40> '^T:(<label re>)$' <pr>g<md5(label)[:4]>   a diff-selected gated row; its step is T:<label>.
     The sfx is launch-missing.sh's own (<PR>g<4 hex of the label>), so neither path launches the label twice at one head.
     (launch-missing.sh asks queue-X-gated.sh with L6_GATED_MODE=--all, which NOFULL has refused since 6 Dec 11:24Z, so its
     "LAUNCH ... no output" lines launched nothing.)
  T  "T: scripts-only PR: <f> needs a green gate row T:<l> at this head gate=<g>[+--self-test] ..."   (scripts_only_t)
     -> gate token <g> (plain: arm_notrun_covered, T:<label> + its GATEEV), or <g>+--self-test (selftest_row_covered).
  T  "T: scripts-only PR: <f> needs a green self-test row T:<x>+self-test ... gate=<f>+--self-test"   (scripts_only_t)
     -> gate token <f>+--self-test under L6_GATEROW_CMDLINE=1 (one "GATE-CMD T:<x>+self-test <f> --self-test" line).
  T  "T: unit <script>: no green gate row T:<l> at this head (its own test)"   (t_own, kind script) -> gate token <its test>.
  N  "N: NOT-ARM gate <g> needs a green row (rr/queue-X-gaterow.sh) and a GATEROW-GREEN <g> <tag> line ..."
     -> its own gate row (tag kind na); then, once green, a "GATEROW-GREEN <g> <tag>-<h8>-<slot>" line in
     rr/receipt-notes/<head40>. No script writes that line: L6 (or L9) writes it by hand after the row ends green, one
     rr/CHANGES.md line each (gaterow-need.py's docstring; automerge.sh refuses without it).
  T  "T: unit <crate>: a .rs file changed and no green clippy step at this head lints it ..."   (t_clippy, clippy_covers)
     -> rowsr 'T:clippy-<pkg>|cargo clippy --locked -p <pkg> --all-targets -- -D warnings' (tools/<x>: --manifest-path
     ../tools/<x>/Cargo.toml); when the reason carries the signer's own FEATURE-GATE hint ("a row that clears it: cargo
     clippy -p <pkg> --all-targets --features <f> -- -D warnings"), exactly those features.
  T  "T: unit <crate>: no green step at this head ran a test of it with the features its gated test files need
     (FEATURE-GATE ...)"   (t_unit_tested + fg_missing) -> rowsr "T:<pkg>-fg|($(tl "@TL@ cargo test --locked -p <pkg>
     --features <f> --test <t>... -- --test-threads=1"))" from the block's own FEATURE-GATE-MISSING line.
  T  "T: unit backend/crates/<c>: no green step at this head ran a test of it"   (t_unit_tested) -> rowsr of the crate's
     changed top-level tests/<x>.rs (--test x), else --lib when only src/ changed (fg_missing's own selection).
  A  "A: arm bad scripts/check-tests-lane.sh rc=NOT-RUN (...)"   (arm_notrun_covered: T:check-tests-lane + GATEEV)
     -> ltl <pr> $H <tag> <base40> (tlg-step-v2.sh: the scoped tests-lane step with the gate-row GATEEV wrapper).
  A  "A: arm bad <g> rc=NOT-RUN" / "A: arm CB <g> rc=<n>: cargo blocked ... T:<l>"   (arm_notrun_covered) -> gate token <g>.
  R  "R: no job log at this head" -> answered by the calls above (any row at the head), UNMAPPED when there are none.
  Anything else (a red rc, R/C/S/P lines, chat, frontend, migrations, Cargo.lock, keyservice, a whole-crate need) is
  "UNMAPPED: <reason line>": never a guessed call.

Usage: needs2rows.py [--mt-dir DIR] [--track latest.jsonl] [--signer-log FILE] [--now EPOCH]
       needs2rows.py --compare [--hours 24] [--mt-dir DIR]    (the last N hours: what it would have proposed, what was placed)
"""
import calendar, glob, hashlib, json, os, re, sqlite3, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prtrack as P  # noqa: E402

RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
STATE = P.STATE
SIGNER_LOG = P.SIGNER_LOG
URL = 'https://github.com/%s.git' % P.REPO
GATE_MAX = 9                    # header: "at most 9 gates per row" (13 gates = 152448 bytes refused by the remote arg limit)
TL_SCRIPT = 'scripts/check-tests-lane.sh'
GATE_ENV = 'L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1'   # L6's own form for gate rows (239 of the last 250 gate calls)

# ---------------------------------------------------------------- the signer log: FULL blocks only

_RND = re.compile(r'^== (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) round \d+ ')
_BLK = re.compile(r'^#(\d+) ([0-9a-f]{8}) base=(\S+) (SIGN|REFUSE)\b(.*)$')
_CONT = re.compile(r'^\(cont\. reason (\d+)\) (.*)$')
_FGM = re.compile(r'^FEATURE-GATE-MISSING (\d+) ([0-9a-f]{40}) (\S+?)\[([^\]]*)\] (\S+)$')
SHOWN_MAX = 8                   # autosign-l9.py emit(): r['why'][:8]; more reasons than that are never in the log


def ts(s):
    return calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ'))


def parse_blocks(text):
    """Pure. The signer log -> [block] in log order. A block: {t, pr, h8, base, verdict, skipped, reasons, fgm, more}.
    reasons = the "<LETTER>: ..." lines with their "(cont. reason i)" tails joined back on (emit() cuts a reason at 220
    characters and prints the rest as "(cont. reason i)"); fgm = its FEATURE-GATE-MISSING lines as (head40, pkg,
    [features], tests); more = the log may hide reasons (emit() prints at most 8). A SKIPPED-UNCHANGED block's own
    "S: unchanged since ..." note is not a reason."""
    out, t, cur = [], None, None
    for ln in text.split('\n'):
        m = _RND.match(ln)
        if m:
            t, cur = ts(m.group(1)), None
            continue
        m = _BLK.match(ln)
        if m:
            cur = None
            if t is not None:
                cur = {'t': t, 'pr': int(m.group(1)), 'h8': m.group(2), 'base': m.group(3), 'verdict': m.group(4),
                       'skipped': 'SKIPPED-UNCHANGED' in m.group(5), 'fgm': [], '_raw': []}
                out.append(cur)
            continue
        if cur is None:
            continue
        if not ln.startswith('   '):
            if ln.strip():
                cur = None
            continue
        x = ln.strip()
        c = _CONT.match(x)
        if c:
            i = int(c.group(1)) - 1
            if 0 <= i < len(cur['_raw']):
                cur['_raw'][i] += c.group(2)
            continue
        f = _FGM.match(x)
        if f:
            cur['fgm'].append((f.group(2), f.group(3), [y for y in f.group(4).split(',') if y], f.group(5)))
            continue
        cur['_raw'].append(x)
    for b in out:
        raw = b.pop('_raw')
        if b['skipped'] and raw and raw[0].startswith('S: unchanged since'):
            raw = raw[1:]
        lett = [r for r in raw if re.match(r'^[A-Z]: ', r)]
        b['reasons'], b['more'] = lett, len(lett) >= SHOWN_MAX
    return out


def last_full(blocks):
    """Pure. {(pr, h8): block}: the LAST full (not SKIPPED-UNCHANGED) block for each PR at each head."""
    d = {}
    for b in blocks:
        if not b['skipped']:
            d[(b['pr'], b['h8'])] = b
    return d


def first_full_refuse(blocks, idle_only=False):
    """Pure. {(pr, h8): block}: the FIRST full REFUSE block for each PR at each head; idle_only: the first one with no
    "R: still running/queued" reason (the head's first refusal with nothing of it running)."""
    d = {}
    for b in blocks:
        if b['skipped'] or b['verdict'] != 'REFUSE' or (b['pr'], b['h8']) in d:
            continue
        if idle_only and any(r.startswith('R: still running') for r in b['reasons']):
            continue
        d[(b['pr'], b['h8'])] = b
    return d


def read_log(path, since=None, tail=64 << 20):
    """Read only. The log's tail (whole lines), or the part from the first round at or after <since> (epoch)."""
    try:
        with open(path, 'rb') as fh:
            fh.seek(0, 2); size = fh.tell(); fh.seek(max(0, size - tail))
            data = fh.read().decode('utf-8', 'replace')
    except OSError:
        return ''
    if size > tail and '\n' in data:
        data = data.split('\n', 1)[1]
    if since is not None:
        for m in re.finditer(r'(?m)^== (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) round ', data):
            if ts(m.group(1)) >= since:
                return data[m.start():]
        return ''
    return data

# ---------------------------------------------------------------- the PR's tree (read only, scratch git dir)


class Tree:
    """Reads one PR's head tree in prtrack's blobless scratch repo (refs/mt/pr<N>, refs/mt/base-<b>); blobs are fetched
    on demand from <url>. Every answer is None when it cannot be read (the caller maps nothing on None)."""

    def __init__(self, git_dir, url, pr, base, run=subprocess.run):
        self.g, self.url, self.run = git_dir, url, run
        self.pref = 'refs/mt/pr%d' % pr
        self.bref = 'refs/mt/base-' + re.sub(r'[^A-Za-z0-9._-]', '_', base)

    def _git(self, *a):
        try:
            r = self.run(['git', '--git-dir', self.g, '-c', 'remote.origin.url=' + self.url] + list(a), capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            return None
        return r.stdout if r.returncode == 0 else None

    def rev(self, ref):
        o = self._git('rev-parse', '--verify', '-q', ref + '^{commit}')
        return o.strip() if o and re.fullmatch(r'[0-9a-f]{40}', o.strip()) else None

    def head40(self):
        return self.rev(self.pref)

    def base40(self):
        return self.rev(self.bref)

    def changed(self):
        o = self._git('diff', '--name-only', '--no-renames', '%s...%s' % (self.bref, self.pref))
        return None if o is None else [x for x in o.splitlines() if x.strip()]

    def has(self, path):
        o = self._git('ls-tree', '--name-only', self.pref, '--', path)
        return None if o is None else bool(o.strip())

    def pkg(self, unit):
        """The [package] name in <unit>/Cargo.toml at the head, or None."""
        o = self._git('show', '%s:%s/Cargo.toml' % (self.pref, unit))
        if o is None:
            return None
        try:
            import tomllib
            return (tomllib.loads(o).get('package') or {}).get('name')
        except Exception:
            m = re.search(r'(?ms)^\[package\].*?^name\s*=\s*"([^"]+)"', o)
            return m.group(1) if m else None

# ---------------------------------------------------------------- reason -> need


def gate_row_label(key):
    """autosign-l9.py gate_row_label: T:$(basename <script> .sh) (a .py keeps its extension)."""
    b = os.path.basename(key.split()[0])
    return b[:-3] if b.endswith('.sh') else b


def re_label(lab):
    return re.sub(r'([][.()|*+?^$\\])', r'\\\1', lab)


def lane_prefix(owner):
    m = re.fullmatch(r'L(\d)', owner or '')
    return 'l' + m.group(1) if m else 'nx'   # a guest or unowned PR: a neutral prefix (no lane's tag space)


def need(kind, key, reason, **k):
    d = {'kind': kind, 'key': key, 'reason': reason}
    d.update(k)
    return d


def unmapped(reason, why=''):
    return {'kind': 'UNMAPPED', 'key': None, 'reason': reason, 'why': why}


_R_G = re.compile(r'^G: gated row (\S+) has no rc-0 step at this head \((missing|red rc=-?\d+)\)$')
_R_SO_GATE = re.compile(r'^T: scripts-only PR: (\S+) needs a green gate row T:(\S+) at this head gate=(\S+?)(\+--self-test)? \(its self-test or the gate it serves\)$')
_R_SO_ST = re.compile(r'^T: scripts-only PR: (\S+) needs a green self-test row T:(\S+) at this head gate=(\S+?)\+--self-test ')
_R_OWN = re.compile(r'^T: unit (\S+): no green gate row T:(\S+) at this head \(its own test\)$')
_R_NA = re.compile(r'^N: NOT-ARM gate (\S+) needs a green row \(rr/queue-X-gaterow\.sh\)')
_R_CLIPPY = re.compile(r'^T: unit (\S+): a \.rs file changed and no green clippy step at this head lints it')
_R_FG = re.compile(r'^T: unit (\S+): no green step at this head ran a test of it with the features its gated test files need \(FEATURE-GATE')
_R_UNIT = re.compile(r'^T: unit (\S+): no green step at this head ran a test of it$')
_R_ARM = re.compile(r'^A: arm (bad|CB) (.+?) rc=(\S+?):? ')
_R_ARM_END = re.compile(r'^A: arm (bad|CB) (.+?) rc=(\S+)$')
_FG_HINT = re.compile(r'a row that clears it: cargo clippy -p (\S+) --all-targets(?: --features (\S+))? -- -D warnings')


def gate_token(key):
    """An arm key ("<script>" or "<script> <args>") -> queue-X-gaterow's token form "<script>[+arg...]", or None when
    the allowlist (queue-X-gaterow.sh:7) would refuse it."""
    parts = key.split()
    tok = parts[0] + ''.join('+' + a for a in parts[1:])
    ok = re.fullmatch(r'(scripts|Documentation|deploy|docs|\.claude|keyservice)/[A-Za-z0-9._/-]+\.(sh|py)(\+[A-Za-z0-9._=:,/-]+)*', tok) and '..' not in tok
    return tok if ok else None


def unit_tests(unit, files):
    """fg_missing's selection for a crate: its changed top-level tests/<x>.rs stems, else '--lib' when only src/ changed,
    else '-' (the whole crate)."""
    stems = sorted({f.rsplit('/', 1)[1][:-3] for f in files if f.startswith(unit + '/tests/') and f.endswith('.rs')
                    and f.count('/') == unit.count('/') + 2})
    if stems:
        return ','.join(stems)
    if any(f.startswith(unit + '/src/') for f in files):
        return '--lib'
    return '-'


def map_reason(r, ctx):
    """Pure given ctx: {'fgm': [(head40, pkg, feats, tests)], 'pkg': fn(unit)->name|None, 'files': [changed]|None,
    'has': fn(path)->bool|None, 'serves': {script: gate}}. -> one need dict, or an UNMAPPED dict."""
    m = _R_G.match(r)
    if m:
        if m.group(2) != 'missing':
            return unmapped(r, 'a red gated row needs a fix, not another row')
        return need('gated', m.group(1), r)
    m = _R_SO_GATE.match(r)
    if m:
        f, g, st = m.group(1), m.group(3), m.group(4)
        tok = gate_token(g) and (g + '+--self-test' if st else g)
        if not tok:
            return unmapped(r, 'gate path refused by queue-X-gaterow.sh\'s allowlist')
        if tok == TL_SCRIPT:
            return need('tl', TL_SCRIPT, r)       # the tests-lane gate is placed by ltl (T:check-tests-lane + its GATEEV)
        return need('selftest' if st else 'gate', tok, r, label=None if st else 'T:' + m.group(2))
    m = _R_SO_ST.match(r)
    if m:
        if not gate_token(m.group(3)):
            return unmapped(r, 'gate path refused by queue-X-gaterow.sh\'s allowlist')
        return need('selftest', m.group(3) + '+--self-test', r, label='T:' + m.group(2))
    m = _R_OWN.match(r)
    if m:
        unit, lab = m.group(1), m.group(2)
        b = os.path.basename(unit); stem = b.rsplit('.', 1)[0]; d = os.path.dirname(unit)
        cands = [unit] if (b.startswith(('test-', 'check-')) or stem.endswith('-test')) else [f'{d}/test-{stem}.sh', f'{d}/{stem}-test.sh', f'scripts/test-{stem}.sh']
        has = ctx.get('has') or (lambda p: None)
        tgt = next((c for c in cands if gate_row_label(c) == lab and has(c)), None)
        if not tgt and gate_row_label((ctx.get('serves') or {}).get(unit, '-')) == lab:
            tgt = ctx['serves'][unit]
        if not tgt or not gate_token(tgt):
            return unmapped(r, 'its test script could not be read at the head')
        return need('tl', TL_SCRIPT, r) if tgt == TL_SCRIPT else need('gate', tgt, r, label='T:' + lab)
    m = _R_NA.match(r)
    if m:
        if not gate_token(m.group(1)):
            return unmapped(r, 'gate path refused by queue-X-gaterow.sh\'s allowlist')
        return need('notarm', m.group(1), r)
    m = _R_CLIPPY.match(r)
    if m:
        unit = m.group(1)
        h = _FG_HINT.search(r)
        if unit.startswith('backend/crates/'):
            pkg = (h.group(1) if h else None) or ctx['pkg'](unit)
            if not pkg:
                return unmapped(r, 'its package name could not be read at the head')
            feats = h.group(2) if h else ''
            return need('clippy', pkg + ('[%s]' % feats if feats else ''), r, pkg=pkg, feats=feats)
        if re.fullmatch(r'tools/[A-Za-z0-9._-]+', unit) and unit != 'tools/sampleci-ner-sidecar' and not h:
            return need('clippy', unit, r, pkg=None, manifest='../%s/Cargo.toml' % unit, feats='')
        return unmapped(r, 'no plain clippy form for this unit')
    m = _R_FG.match(r)
    if m:
        unit = m.group(1)
        pkg = ctx['pkg'](unit) if unit.startswith('backend/crates/') else None
        hits = [x for x in ctx.get('fgm') or [] if x[1] == (pkg or os.path.basename(unit))]   # unread package: its dir name, exact
        if not hits:
            return unmapped(r, 'no FEATURE-GATE-MISSING line for its package in this block')
        _, pkg, feats, tests = hits[0]
        if tests == '-':
            return unmapped(r, 'the signer asks for the whole crate (only the pre-cut runs whole crates: Captain 6 Dec)')
        return need('fg', '%s[%s]:%s' % (pkg, ','.join(feats), tests), r, pkg=pkg, feats=feats, tests=tests)
    m = _R_UNIT.match(r)
    if m:
        unit = m.group(1)
        if not re.fullmatch(r'backend/crates/[A-Za-z0-9._-]+', unit):
            return unmapped(r, 'not a backend crate: no row form is known for it')
        files = ctx.get('files')
        pkg = ctx['pkg'](unit)
        if files is None or not pkg:
            return unmapped(r, 'the change or its package could not be read at the head')
        tests = unit_tests(unit, files)
        if tests == '-':
            return unmapped(r, 'no changed test or src file of it: only a whole-crate run would answer (pre-cut only)')
        return need('unit', '%s:%s' % (pkg, tests), r, pkg=pkg, feats=[], tests=tests)
    m = _R_ARM.match(r) or _R_ARM_END.match(r)
    if m:
        k, rc = m.group(2), m.group(3)
        if rc != 'NOT-RUN' and m.group(1) != 'CB':
            return unmapped(r, 'the arm check ran and failed: a fix, not a row')
        if k.split()[0] == TL_SCRIPT and len(k.split()) == 1:
            return need('tl', TL_SCRIPT, r)
        tok = gate_token(k)
        if not tok:
            return unmapped(r, 'arm key refused by queue-X-gaterow.sh\'s allowlist')
        return need('selftest' if tok.endswith('+--self-test') else 'gate', tok, r)
    if r == 'R: no job log at this head':
        return need('anyrow', None, r)
    return unmapped(r)


# ---------------------------------------------------------------- needs -> calls


def tl_cmd(pkg, feats, tests):
    sel = ' --lib' if tests == '--lib' else ''.join(' --test ' + t for t in tests.split(','))
    fe = ' --all-features' if feats == ['ALL'] else (' --features ' + ','.join(feats) if feats else '')
    return '@TL@ cargo test --locked -p %s%s%s -- --test-threads=1' % (pkg, fe, sel)


def build_calls(pr, owner, needs, base40):
    """Pure. needs -> [(call text, [reasons], note)] in L6's function syntax at $H. One call per kind (gate tokens split at
    GATE_MAX), gated one call per label (launch-missing's sfx), each NOT-ARM gate its own row (its receipt line names it)."""
    lp, calls = lane_prefix(owner), []
    by = {}
    for n in needs:
        by.setdefault(n['kind'], []).append(n)
    b40 = base40 or '<base40>'
    for n in _uniq(by.get('gated', []), 'key'):
        sfx = '%dg%s' % (pr, hashlib.md5(n['key'].encode()).hexdigest()[:4])
        calls.append(("gated %d $H %s '^T:(%s)$' %s" % (pr, b40, re_label(n['key']), sfx), _rs(by['gated'], n['key']), ''))
    toks = _uniq(by.get('gate', []) + by.get('selftest', []), 'key')
    for i in range(0, len(toks), GATE_MAX):
        part = toks[i:i + GATE_MAX]
        tag = '%sgr%dn%s' % (lp, pr, '' if i == 0 else str(i // GATE_MAX + 1))
        calls.append(("%s gate %d $H %s 1 '%s'" % (GATE_ENV, pr, tag, ' '.join(x['key'] for x in part)),
                      [r for x in part for r in _rs(by.get('gate', []) + by.get('selftest', []), x['key'])], ''))
    for j, n in enumerate(_uniq(by.get('notarm', []), 'key')):
        tag = '%sna%dn%s' % (lp, pr, '' if j == 0 else str(j + 1))
        calls.append(("%s gate %d $H %s 1 '%s'" % (GATE_ENV, pr, tag, n['key']), _rs(by['notarm'], n['key']),
                      'then, once green: L6 writes "GATEROW-GREEN %s %s-<h8>-<slot>" in rr/receipt-notes/<head40> by hand '
                      '(no script writes it; automerge.sh and the signer refuse without it)' % (n['key'], tag)))
    if by.get('tl'):
        calls.append(('ltl %d $H %stl%dn %s' % (pr, lp, pr, b40), [x['reason'] for x in by['tl']], ''))
    ck = _uniq(by.get('clippy', []), 'key')
    if ck:
        steps = []
        for n in ck:
            if n.get('manifest'):
                lab = 'T:clippy-' + os.path.basename(n['key'])
                cmd = 'cargo clippy --locked --manifest-path %s --all-targets -- -D warnings' % n['manifest']
            else:
                lab = 'T:clippy-' + n['pkg'] + ('-' + n['feats'].replace(',', '-') if n['feats'] else '')
                cmd = 'cargo clippy --locked -p %s --all-targets%s -- -D warnings' % (n['pkg'], ' --features ' + n['feats'] if n['feats'] else '')
            steps.append("'%s|%s'" % (lab, cmd))
        calls.append(('rowsr %d $H %sck%dn 0 %s' % (pr, lp, pr, ' '.join(steps)), [r for n in ck for r in _rs(by['clippy'], n['key'])], ''))
    for kind, tk in (('fg', 'fg'), ('unit', 'ut')):
        ns = _uniq(by.get(kind, []), 'key')
        if ns:
            steps = ['"T:%s-%s|($(tl "%s"))"' % (n['pkg'], tk, tl_cmd(n['pkg'], n['feats'], n['tests'])) for n in ns]
            calls.append(('rowsr %d $H %s%s%dn 1 %s' % (pr, lp, tk, pr, ' '.join(steps)), [r for n in ns for r in _rs(by[kind], n['key'])], ''))
    if by.get('anyrow') and calls:
        calls[0] = (calls[0][0], calls[0][1] + [x['reason'] for x in by['anyrow']], calls[0][2])
    return calls


def _uniq(ns, k):
    seen, out = set(), []
    for n in ns:
        if n[k] not in seen:
            seen.add(n[k]); out.append(n)
    return out


def _rs(ns, key):
    return [n['reason'] for n in ns if n['key'] == key]


def plan(pr, owner, reasons, ctx, base40):
    """Pure given ctx. -> (calls, unmapped needs, mapped needs)."""
    ns = [map_reason(r, ctx) for r in reasons]
    mapped = [n for n in ns if n['kind'] != 'UNMAPPED']
    calls = build_calls(pr, owner, mapped, base40)
    um = [n for n in ns if n['kind'] == 'UNMAPPED']
    if any(n['kind'] == 'anyrow' for n in mapped) and not calls:
        um += [unmapped(n['reason'], 'no other reason maps to a row') for n in mapped if n['kind'] == 'anyrow']
        mapped = [n for n in mapped if n['kind'] != 'anyrow']
    return calls, um, mapped

# ---------------------------------------------------------------- what was placed (read only)


def placements(path, pr, h8):
    """placements.log lines for this PR or head: [(epoch, event, tag, why)]."""
    out = []
    try:
        for ln in open(path, errors='replace'):
            w = ln.split()
            if len(w) < 3 or w[1] not in ('LAUNCHED', 'NOT-LAUNCHED'):
                continue
            if not (('pr=%d' % pr) in w or ('head=%s' % h8) in w or w[2].endswith('-' + h8)):
                continue
            why = next((x[4:] for x in w if x.startswith('why=')), '')
            try:
                out.append((ts(w[0]), w[1], w[2], why))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def launch_blobs(rr, h8):
    """{tag: (epoch, script, unescaped args+env)} from rr/launch/*-<h8>-*.json (read only)."""
    out = {}
    for f in glob.glob(os.path.join(rr, 'launch', '*-%s-*.json' % h8)):
        try:
            d = json.load(open(f))
        except (OSError, ValueError):
            continue
        out[d.get('tag') or os.path.basename(f)[:-5]] = (int(d.get('t') or 0), d.get('script') or '',
                                                           (str(d.get('args', '')) + ' ' + str(d.get('env', ''))).replace('\\', ''))
    return out


def expired_calls(rr, h8):
    """{tag: (pending, call text unescaped)} from rr/wait-expired/<tag>-<h8>.call (pending re-place) and its
    .call.replaced-* copies (the re-placer has taken it)."""
    out = {}
    for f in glob.glob(os.path.join(rr, 'wait-expired', '*-%s.call*' % h8)):
        b = os.path.basename(f)
        tag = b.split('-%s.call' % h8)[0]
        try:
            txt = open(f, errors='replace').read().replace('\\', '')
        except OSError:
            continue
        pend = b.endswith('.call')
        if tag not in out or pend:
            out[tag] = (pend, txt)
    return out


def store_rows(db, h8):
    """{tag stem-h8-slot: (state, rc, started, ended, [labels], script)} for rows at this head, read only."""
    out = {}
    try:
        c = sqlite3.connect('file:%s?mode=ro' % db, uri=True, timeout=30)
        for tag, st, rc, s0, e0, steps, sc in c.execute('select tag, state, rc, started_at, ended_at, steps, script from rows where sha8=?', (h8,)):
            try:
                labs = [(x[1], x[0]) for x in json.loads(steps or '[]')]
            except (ValueError, TypeError, IndexError):
                labs = []
            out[tag] = (st, P.step_rc(steps, rc), s0, e0, labs, sc or '')
    except sqlite3.Error:
        pass
    return out


def need_label(n):
    """The step label the signer will credit for need n: the one its reason names (T:<label> in the line), else the label
    queue-X-gaterow / the gated row gives it (gate_row_label, "+self-test" for a self-test run)."""
    k = n['kind']
    if k == 'gated':
        return 'T:' + n['key']
    if k == 'tl':
        return 'T:check-tests-lane'
    if k in ('gate', 'notarm'):
        return n.get('label') or 'T:' + gate_row_label(n['key'])
    if k == 'selftest':
        return n.get('label') or 'T:' + gate_row_label(n['key']) + '+self-test'
    return None


def answers(n, script, blob, labels=()):
    """Does a row (its launcher script, its unescaped args/env/call text, its step labels) answer need n in the form the
    signer credits? For a gated, gate, self-test, NOT-ARM or tests-lane need, a row with recorded steps answers ONLY when
    one step carries EXACTLY the label the signer names (need_label): a green T:chat-tests-full row that ran the same
    script never covers "needs a green gate row T:check-chat-tests.py" (#86192, 10 Dec). A row with no steps on record yet
    (launched, or a wait-expired call) answers only through the launcher whose label follows from the call itself: a gated
    row selecting the label, a gaterow row with the exact token, an ltl call. clippy / fg / unit: a cargo clippy / cargo
    test call on the package (the signer reads the call, not the label)."""
    k = n['kind']
    labs = {l for l, _ in labels}
    lab = need_label(n)
    if lab is not None and labs:
        if lab not in labs:
            return False
        if k == 'tl':                     # the tests-lane credit also needs the GATEEV block (gaterow, or the tlg step)
            return 'gaterow' in script or 'GATEEV' in blob or blob.startswith('ltl ')
        return True
    if k == 'gated':
        return ('queue-X-gated' in script or blob.startswith('gated ')) and (
            n['key'] in blob or 'L6_GATED_ONLY' not in blob and not blob.startswith('gated '))
    if k in ('gate', 'notarm', 'selftest'):
        tok = n['key']
        return ('gaterow' in script or blob.startswith('gate ')) and re.search(r'(^|[\s\'"])%s($|[\s\'"])' % re.escape(tok), blob) is not None
    if k == 'tl':
        if blob.startswith('ltl '):
            return True
        return ('T:check-tests-lane' in blob or TL_SCRIPT in blob) and ('gaterow' in script or 'GATEEV' in blob)
    if k == 'clippy':
        tgt = n.get('manifest') or '-p ' + n['pkg']
        return 'cargo clippy' in blob and tgt in blob
    if k in ('fg', 'unit'):
        return ('cargo test' in blob or 'nextest' in blob) and ('-p ' + n['pkg']) in blob
    return False


def need_state(n, rows, blobs, exp, verdict_t):
    """What already exists at the head for need n: (state, detail). States: NEVER-PLACED, EXPIRED-PENDING (the re-placer
    holds a call for it: do not duplicate), EXPIRED (it expired and nothing re-placed it), RAN-GREEN-AFTER (green after the
    verdict: the next round credits it), RAN-GREEN-NOT-CREDITED (green before the verdict, still refused), RAN-RED, LIVE."""
    hits = []
    for tag, (st, rc, s0, e0, labs, sc) in rows.items():
        b = blobs.get(tag, (0, sc, ''))
        if answers(n, sc or b[1], b[2], labs):
            hits.append((tag, st, rc, e0))
    for tag, (t, sc, bl) in blobs.items():
        if tag not in rows and answers(n, sc, bl):
            hits.append((tag, 'launched', None, None))
    live = [h for h in hits if h[1] in ('running', 'queued', 'launched')]
    if live:
        return 'LIVE', ', '.join(h[0] for h in live)
    green = [h for h in hits if h[1] == 'ended' and h[2] == 0]
    after = [h for h in green if (h[3] or 0) > verdict_t]
    if after:
        return 'RAN-GREEN-AFTER', ', '.join(h[0] for h in after)
    if green:
        return 'RAN-GREEN-NOT-CREDITED', ', '.join(h[0] for h in green)
    if any(h[1] == 'ended' for h in hits):
        return 'RAN-RED', ', '.join(h[0] for h in hits if h[1] == 'ended')
    ex = [(tag, pend) for tag, (pend, txt) in exp.items() if answers(n, '', txt.strip())]
    if any(p for _, p in ex):
        return 'EXPIRED-PENDING', ', '.join(t for t, p in ex if p)
    if ex:
        return 'EXPIRED', ', '.join(t for t, _ in ex)
    return 'NEVER-PLACED', ''

# ---------------------------------------------------------------- selection and the live dry run


def select(recs, waits):
    """Pure. pr-track records -> (candidates, skipped [(pr, why)]). A candidate is REFUSED-IDLE (LOST or not) with nothing
    running or waiting at its head (running == live == 0) and no ruled hold or parent wait."""
    cand, skip = [], []
    for r in recs:
        if r.get('stage') != 'REFUSED-IDLE':
            if r.get('flag') == 'LOST':
                skip.append((r['pr'], 'LOST but %s (not a rows problem)' % r.get('stage')))
            continue
        if r.get('running') or r.get('live'):
            skip.append((r['pr'], 'running %s / live %s at its head' % (r.get('running'), r.get('live')))); continue
        if r['pr'] in waits:
            skip.append((r['pr'], 'ruled in waits-on.tsv: %s' % (waits[r['pr']][1] or '')[:80])); continue
        cand.append(r)
    return cand, skip


def live_now(pr, h8, rr, ps_args=None):
    """Read only: launcher processes and picker waiters that name #<pr> or the head right now."""
    tag = re.compile(r'#%d\b' % pr)
    try:
        ws = [ln.split('\t', 1)[0].rsplit('|', 1)[0] for ln in open(os.path.join(rr, 'slotpick-waiters.tsv'), errors='replace')]
    except OSError:
        ws = []
    if ps_args is None:
        ps_args = [a for a in subprocess.run(['ps', '-eo', 'args='], capture_output=True, text=True).stdout.splitlines()
                   if ('queue-X' in a or 'postcut-rows' in a or 'slotpick' in a) and 'autosign' not in a and 'needs2rows' not in a]
    return [x for x in ws + ps_args if tag.search(x) or h8 in x]


def run_pr(rec, blk, mt_dir, url, rr, db, mt=P.mt_check, now=None):
    """One PR's dry-run block (text lines) and its tallies."""
    pr, h8, base, owner = rec['pr'], rec['head'], rec.get('base') or 'main', rec.get('owner') or '?'
    out = ['#%d %s owner=%s head=%s base=%s stage=%s%s' % (pr, rec.get('title', '')[:60], owner, h8, base, rec['stage'],
                                                         ' ' + rec['flag'] if rec.get('flag') else '')]
    tally = {'rebase': 0, 'calls': {}, 'unmapped': 0, 'states': {}}
    if blk is None:
        out.append('  no FULL signer block at this head in the log tail: nothing to map'); tally['unmapped'] = 1
        return out, tally
    out.append('  signer: full REFUSE block of %s (%d reason lines%s)' % (time.strftime('%H:%M:%SZ', time.gmtime(blk['t'])), len(blk['reasons']),
                                                                       '; the signer prints at most 8: more may be hidden' if blk['more'] else ''))
    m = mt(pr, base, mt_dir, url)
    st = (m or {}).get('state', 'failed')
    if st == 'conflict':
        out.append('  merge-tree onto %s %s: CONFLICT in %s' % (base, m.get('tip', ''), ', '.join(m.get('files') or ['?'])))
        out.append('  REBASE FIRST onto %s: conflict in %s   (no rows proposed)' % (base, ', '.join(m.get('files') or ['?'])))
        tally['rebase'] = 1
        return out, tally
    out.append('  merge-tree onto %s: %s' % (base, 'clean (%s)' % m.get('tip', '') if st == 'clean' else 'CHECK FAILED (%s); rows proposed anyway' % (m or {}).get('why', '?')))
    tr = Tree(mt_dir, url, pr, base)
    h40 = tr.head40() if st == 'clean' else None
    h40 = h40 or next((x[0] for x in blk['fgm'] if x[0].startswith(h8)), None)
    if h40 and not h40.startswith(h8):
        out.append('  HEAD MOVED: GitHub head is %s, pr-track read %s: skipped (the next pr-track run re-reads it)' % (h40[:8], h8))
        return out, tally
    ctx = {'fgm': blk['fgm'], 'pkg': tr.pkg, 'files': tr.changed() if st == 'clean' else None, 'has': tr.has,
           'serves': read_serves(rr)}
    calls, um, mapped = plan(pr, owner, blk['reasons'], ctx, tr.base40() if st == 'clean' else None)
    rows, blobs, exp = store_rows(db, h8), launch_blobs(rr, h8), expired_calls(rr, h8)
    out.append('  H=%s' % (h40 or '<head40: unread>'))
    keep = []
    for n in mapped:
        if n['kind'] == 'anyrow':
            continue
        s, d = need_state(n, rows, blobs, exp, blk['t'])
        tally['states'][s] = tally['states'].get(s, 0) + 1
        n['state'], n['detail'] = s, d
        if s in ('LIVE', 'RAN-GREEN-AFTER', 'EXPIRED-PENDING'):
            out.append('  NO CALL (%s %s) for: %s' % (s, d, n['reason'][:200]))
        else:
            keep.append(n)
    calls = build_calls(pr, owner, keep + [n for n in mapped if n['kind'] == 'anyrow'], tr.base40() if st == 'clean' else None)
    for c, rs, note in calls:
        kind = c.split()[2] if c.startswith('L6_') else c.split()[0]
        tally['calls'][kind] = tally['calls'].get(kind, 0) + 1
        out.append('  CALL ( %s </dev/null ) &' % c)
        for r in rs:
            n = next((x for x in keep if x['reason'] == r), None)
            out.append('      answers: %s%s' % (r[:240], ' [before: %s %s]' % (n['state'], n['detail']) if n and n.get('state') not in (None, 'NEVER-PLACED') else ''))
        if note:
            out.append('      note: ' + note)
    for n in um:
        out.append('  UNMAPPED: %s%s' % (n['reason'][:240], ' (%s)' % n['why'] if n.get('why') else ''))
    tally['unmapped'] += len(um)
    return out, tally


def read_serves(rr):
    try:
        return dict(l.split()[:2] for l in open(os.path.join(rr, 'script-serves.txt')) if len(l.split()) >= 2 and not l.startswith('#'))
    except OSError:
        return {}


def dry_run(track, log, mt_dir, url, rr, db, waits, now, mt=P.mt_check, live=live_now):
    t, recs = P.read(track)
    blocks = parse_blocks(read_log(log))
    lf = last_full(blocks)
    cand, skip = select(recs, waits)
    out = ['needs2rows DRY RUN %s: pr-track %s (%d open PRs); signer log %s; nothing placed, launched or written'
           % (time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now)), time.strftime('%H:%M:%SZ', time.gmtime(t)) if t else '?', len(recs), log), '']
    tot = {'considered': 0, 'rebase': 0, 'calls': {}, 'unmapped': 0, 'states': {}}
    for r in cand:
        lv = live(r['pr'], r['head'], rr)
        if lv:
            skip.append((r['pr'], 'waiting/running now (pr-track was older): ' + lv[0][:80])); continue
        tot['considered'] += 1
        lines, ta = run_pr(r, lf.get((r['pr'], r['head'])), mt_dir, url, rr, db, mt=mt, now=now)
        out += lines + ['']
        tot['rebase'] += ta['rebase']; tot['unmapped'] += ta['unmapped']
        for k, v in ta['calls'].items():
            tot['calls'][k] = tot['calls'].get(k, 0) + v
        for k, v in ta['states'].items():
            tot['states'][k] = tot['states'].get(k, 0) + v
    for pr, why in skip:
        out.append('skipped #%d: %s' % (pr, why))
    out.append('')
    out.append('SUMMARY: PRs considered %d; rebase-first %d; calls %s; needs already there %s; unmapped reasons %d; skipped %d'
               % (tot['considered'], tot['rebase'], ', '.join('%s %d' % kv for kv in sorted(tot['calls'].items())) or 'none',
                  ', '.join('%s %d' % kv for kv in sorted(tot['states'].items())) or 'none', tot['unmapped'], len(skip)))
    return out, tot

# ---------------------------------------------------------------- the 24-hour comparison


def idle_heads(state_dir, since):
    """{(pr, h8): (first epoch seen REFUSED-IDLE, owner, base, last flag)} from pr-track's hour snapshots and hist runs."""
    d = {}
    files = sorted(glob.glob(os.path.join(state_dir, 'pr-track', '2026*Z.jsonl')) + glob.glob(os.path.join(state_dir, 'pr-track', 'hist', '*.jsonl')))
    for f in files:
        t, recs = P.read(f)
        if not t or t < since:
            continue
        for r in recs:
            if r.get('stage') == 'REFUSED-IDLE':
                k = (r['pr'], r['head'])
                if k not in d or t < d[k][0]:
                    d[k] = (t, r.get('owner'), r.get('base'), r.get('flag'))
                elif r.get('flag'):
                    d[k] = (d[k][0], d[k][1], d[k][2], r.get('flag'))
    return d


def first_asks(rr, h8):
    """{tag stem: first epoch} from rr/row-first-ask.log ("<epoch> <tag> <head8> #<PR>", one line per row's first slot
    ask): when the lane PLACED the row, before any slot wait."""
    d = {}
    try:
        for ln in open(os.path.join(rr, 'row-first-ask.log'), errors='replace'):
            w = ln.split()
            if len(w) >= 3 and w[2] == h8 and w[0].isdigit():
                d[w[1]] = min(d.get(w[1], int(w[0])), int(w[0]))
    except OSError:
        pass
    return d


def compare(state_dir, log, rr, db, now, hours, mt_dir=None, url=URL, mt=P.mt_check):
    since = now - hours * 3600
    blocks = parse_blocks(read_log(log, since=since - 72 * 3600, tail=256 << 20))   # 3 days back: a head's true first refusal
    ff = first_full_refuse(blocks, idle_only=True)
    t_read = blocks[0]['t'] if blocks else now
    seen0 = {}
    for b in blocks:
        seen0.setdefault((b['pr'], b['h8']), b['t'])
    signed = {}
    moved = {}
    for b in blocks:
        if b['verdict'] == 'SIGN' and (b['pr'], b['h8']) not in signed:
            signed[(b['pr'], b['h8'])] = b['t']
    last_at = {}
    for b in blocks:
        last_at.setdefault(b['pr'], []).append((b['t'], b['h8']))
    for pr, seq in last_at.items():
        for i in range(1, len(seq)):
            if seq[i][1] != seq[i - 1][1]:
                moved.setdefault((pr, seq[i - 1][1]), seq[i][0])
    idle = idle_heads(state_dir, since)
    out = ['needs2rows COMPARISON over %d h to %s: each PR+head pr-track saw REFUSED-IDLE; T0 = the signer\'s first FULL refusal at that head'
           % (hours, time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now))), 'pr-track coverage: hour snapshots and 10-min hist runs from %s'
           % time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime(min([v[0] for v in idle.values()] or [now]))), '']
    agg = {'prs': 0, 'all_mapped': 0, 'saved_s': 0, 'cycles': 0, 'over1h': 0, 'partial': 0, 'states': {}}
    for (pr, h8), (t_idle, owner, base, flag) in sorted(idle.items(), key=lambda kv: kv[1][0]):
        b0 = ff.get((pr, h8))
        if not b0:
            out.append('#%d %s: no full idle REFUSE block at this head in the log read' % (pr, h8)); continue
        agg['prs'] += 1
        if seen0.get((pr, h8)) == t_read:
            agg['partial'] += 1
            out.append('#%d %s owner=%s: the head is older than the log read (%s): its first refusal is unknown; not counted' % (pr, h8, owner, _hm(t_read)))
            out.append('')
            continue
        if mt_dir:
            mt(pr, base or 'main', mt_dir, url)       # fetches the PR's CURRENT head into the scratch dir: package names
        tr = Tree(mt_dir, url, pr, base or 'main') if mt_dir else None
        ctx = {'fgm': b0['fgm'], 'pkg': (tr.pkg if tr else (lambda u: None)), 'files': None, 'has': (tr.has if tr else (lambda p: None)), 'serves': read_serves(rr)}
        if tr and tr.head40() and tr.head40().startswith(h8):
            ctx['files'] = tr.changed()
        calls, um, mapped = plan(pr, owner or '?', b0['reasons'], ctx, None)
        rows, blobs, exp = store_rows(db, h8), launch_blobs(rr, h8), expired_calls(rr, h8)
        pl = placements(os.path.join(rr, 'placements.log'), pr, h8)
        end_t, end_w = (signed[(pr, h8)], 'SIGNED') if (pr, h8) in signed else ((moved[(pr, h8)], 'HEAD MOVED') if (pr, h8) in moved else (now, 'still open at this head'))
        out.append('#%d %s owner=%s base=%s  T0 %s  idle seen %s  end %s %s  (T0->end %.1f h)%s' % (
            pr, h8, owner, base, _hm(b0['t']), _hm(t_idle), end_w, _hm(end_t), (end_t - b0['t']) / 3600.0, '  flag ' + flag if flag else ''))
        worst = 0
        asks = first_asks(rr, h8)
        for n in _uniq([dict(x, kk=(x['kind'], x['key'])) for x in mapped], 'kk'):
            if n['kind'] == 'anyrow':
                continue
            hits = []                    # (placed: its first slot ask, else its launch; launched; tag; state; rc)
            for tag, (st, rc, s0, e0, labs, sc) in rows.items():
                bl = blobs.get(tag, (0, sc, ''))
                if answers(n, sc or bl[1], bl[2], labs):
                    lt = bl[0] or s0 or 0
                    hits.append((min(asks.get(tag.rsplit('-', 2)[0], lt) or lt, lt), lt, tag, st, rc))
            for tag, (t_, sc, bl) in blobs.items():
                if tag not in rows and answers(n, sc, bl):
                    hits.append((min(asks.get(tag.rsplit('-', 2)[0], t_) or t_, t_), t_, tag, 'launched', None))
            pre = sorted(h for h in hits if h[1] < b0['t'])
            post = sorted(h for h in hits if h[1] >= b0['t'])
            exl = [t for t, (p, txt) in exp.items() if answers(n, '', txt.strip())]
            nl = [x for x in pl if x[1] == 'NOT-LAUNCHED' and any(x[2].startswith(e + '-') for e in exl)]
            if post and post[0][0] <= end_t:
                f = post[0]
                lag = max(0, f[0] - b0['t'])
                s = 'PLACED %s: asked %s, launched %s (%.1f h after T0)%s' % (f[2], _hm(f[0]), _hm(f[1]), lag / 3600.0,
                                                                           ', ended rc %s' % f[4] if f[3] == 'ended' else ', ' + str(f[3]))
            else:
                lag = end_t - b0['t']
                s = ('PLACED BUT EXPIRED: %s%s' % (', '.join(exl), ' (' + '; '.join('%s %s' % (_hm(x[0]), x[3]) for x in nl[:2]) + ')' if nl else '')
                     if exl else 'NEVER PLACED after T0')
            if pre:
                s += '; before T0 (not credited): ' + ', '.join('%s %s rc %s' % (h[2], h[3], h[4]) for h in pre[:3])
            key = ' '.join(s.split(' ')[:2]) if s.startswith(('NEVER', 'PLACED BUT')) else 'PLACED'
            agg['states'][key] = agg['states'].get(key, 0) + 1
            worst = max(worst, lag)
            out.append('    %-8s %s :: %s' % (n['kind'], s, n['reason'][:150]))
        for c, rs, note in calls:
            out.append('    would propose: %s' % c[:260])
        for n in um:
            out.append('    UNMAPPED: %s' % n['reason'][:200])
        if um or not [n for n in mapped if n['kind'] != 'anyrow']:
            agg['partial'] += 1
            out.append('    -> not counted: %s' % ('unmapped reasons remain' if um else 'no mapped need'))
        else:
            agg['all_mapped'] += 1
            # the reader's calls land within one signer round (10 min) of T0; only the part inside the window is counted
            saved = max(0, (b0['t'] + worst) - max(b0['t'] + 600, since))
            agg['saved_s'] += saved; agg['cycles'] += int(saved // 3600); agg['over1h'] += 1 if saved >= 3600 else 0
            e = agg.setdefault('by_end', {}).setdefault(end_w, [0, 0, 0])
            e[0] += 1; e[1] += saved; e[2] += int(saved // 3600)
            out.append('    -> placement lag on its critical need %.1f h; with the reader <= 0.2 h: %.1f h earlier inside the %d-h window'
                       % (worst / 3600.0, saved / 3600.0, hours))
        out.append('')
    out.append('COMPARISON SUMMARY: PR heads %d (all reasons mapped %d, partial %d); needs: %s' % (
        agg['prs'], agg['all_mapped'], agg['partial'], ', '.join('%s %d' % kv for kv in sorted(agg['states'].items()))))
    out.append('  placement time the reader would have cut on fully-mapped PRs: %.1f h in all; %d PR heads by an hour or more; %d whole hour-long cycles'
               % (agg['saved_s'] / 3600.0, agg['over1h'], agg['cycles']))
    for k, (c_, s_, y_) in sorted(agg.get('by_end', {}).items()):
        out.append('    of which %s: %d PR heads, %.1f h, %d whole cycles' % (k, c_, s_ / 3600.0, y_))
    out.append('  (an upper bound on placement latency only: row run time and slot waits are the same either way; a head still open may'
               ' also wait on reasons the log shows later, so the SIGNED line is the firm one)')
    return out, agg


def _hm(t):
    return time.strftime('%m-%dT%H:%MZ', time.gmtime(t))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    a = {k: v for k, v in zip(argv, argv[1:] + ['']) if k.startswith('--')}
    now = float(a.get('--now') or time.time())
    mt_dir = a.get('--mt-dir') or os.path.join(os.environ.get('TMPDIR', '/tmp'), 'needs2rows-mt.git')
    if os.path.realpath(mt_dir).startswith(os.path.realpath(STATE)):
        print('needs2rows: --mt-dir must be a scratch dir, never under %s' % STATE, file=sys.stderr)
        return 2
    db = os.path.join(STATE, 'state.db')
    log = a.get('--signer-log') or SIGNER_LOG
    if '--compare' in argv:
        lines, _ = compare(STATE, log, RR, db, now, float(a.get('--hours') or 24), mt_dir)
    else:
        lines, _ = dry_run(a.get('--track') or os.path.join(STATE, 'pr-track', 'latest.jsonl'), log, mt_dir, URL, RR, db, P.read_waits(), now)
    print('\n'.join(lines))
    return 0


if __name__ == '__main__':
    sys.exit(main())
