#!/usr/bin/env python3
"""docs_no_rows.py (L6 9 Dec; Captain order via XO: a documentation-only change gets no host rows; scope and review by the
observer, 14:44 AEDT 9 Dec). ONE shared definition, meant to be read by the launchers, the cover pass AND the signer.

NO_ROWS_RE is read from rr/docs-at-once.ere (one shared file; the signer's DOCS_RE docs/ and Documentation/ alternatives).
It is NOT the .claude/ alternative and NOT a top-level .md: such a change still gets rows (observer scope).

CLI: docs_no_rows.py <sha40> [--pr N] [--tags 'words']
  exit 0 + "DOCS-ONLY ..."  -> launch nothing for this row;
  exit 1 + "LAUNCH ..."     -> launch as before. Every doubt launches: unknown sha, no base, empty diff, a failed remote read,
                               a commit already on main or an integration branch, a cut row tag.
Base: the change's real base when the PR number is known (gh baseRefName), else the NEAREST of origin/main and every
origin/integration/* (fewest commits in merge-base..head), never "any" (observer fault 2).
"""
import re, subprocess, sys

import os
# ONE shared pattern (L9's proposal 9 Dec, observer fault 1): rr/docs-at-once.ere, one POSIX ERE line written by L9 (signer
# side), read by both sides; it is the signer DOCS_RE docs/ and Documentation/ alternatives exactly. Missing, empty or
# unparsable -> None, and every row launches (fail open towards testing). L6_DOCS_ERE overrides the path for tests only.
ERE_PATH = os.environ.get('L6_DOCS_ERE', '/var/tmp/example-lane/rr/docs-at-once.ere')


def load_re():
    try:
        pat = open(ERE_PATH).read().strip()
        return re.compile(pat) if pat else None
    except Exception:
        return None


NO_ROWS_RE = load_re()
CUT_TAGS = ('crall', 'crcon', 'cr3bin', 'crctl', 'crks', 'crimg', 'crscr', 'crlkh', 'crtools', 'crchat', 'crssf', 'crhooks',
            'crzstd', 'crs3', 'crfe')
CUT_RE = re.compile(r'(?:^|[\s#])(?:' + '|'.join(CUT_TAGS) + r')(?:[-\s]|$)')
C = '/home/reviewer/src/sample_project6'


def no_rows_files(files):
    """True when the file list is non-empty and every path is documentation in the shared sense."""
    return NO_ROWS_RE is not None and bool(files) and all(NO_ROWS_RE.match(f) for f in files)


HEADING_MD = re.compile(r'^#{1,6}\s')
HEADING_HTML = re.compile(r'<h[1-6][\s>]', re.I)
ANCHOR_IDS = re.compile(r'\{#([^}\s]+)\}'
                        r'|\bid\s*=\s*(?:["\']([^"\']+)["\']|([A-Za-z][\w:.-]*))'          # id="x" or id=x (L9 LOW)
                        r'|<a\s+[^>]*\bname\s*=\s*(?:["\']([^"\']+)["\']|([A-Za-z][\w:.-]*))', re.I)  # <a name="x"> or <a name=x>


def anchor_ids(t):
    return {next(x for x in m if x) for m in ANCHOR_IDS.findall(t)}


def link_safe(mb, h, repo=None, base_ref=None):
    """Observer ruling 14:54 AEDT 9 Dec (L9's link-safety conditions): a docs-only change needs no rows ONLY if it removes
    nothing a product link can point at. Shared by the launcher and the signer (repo = the caller's clone). Returns (ok, why);
    any read failure returns (False, ...) so the change keeps today's rows (fail closed).
      (a) no file is deleted or renamed (--no-renames lists a rename as D + A);
      (b) no heading line is removed or changed (markdown '#' headings; html <h1>-<h6>);
      (c) no explicit anchor is removed ({#id}, id="...", <a name=...>);
      (d) no line is removed from a SUMMARY.md;
      (e) no ADDED heading duplicates a heading already in that file (at the head);
      (f) no changed path is named, by full path or file name, by a file under backend/ or tools/ at the head or at the base
          (base_ref, default mb): the signer's own reader grep, autosign-l9.py:1564-1568, moved here (observer 14:59 AEDT 9 Dec).
          git grep rc 0 = named (not safe), rc 1 = none, any other rc = could not look (not safe)."""
    g = lambda *a: subprocess.run(['git', '-C', repo or C, *a], capture_output=True, text=True, timeout=120)
    r = g('diff', '--no-renames', '--name-status', mb, h)
    if r.returncode != 0:
        return False, 'link-safety: name-status unreadable'
    for line in r.stdout.splitlines():
        st = line.split('\t')[0]
        if st.startswith('D') or st.startswith('R'):
            return False, f'(a) file deleted or renamed: {line.split(chr(9))[-1]}'
    r = g('diff', '--no-renames', '-U0', mb, h)
    if r.returncode != 0:
        return False, 'link-safety: diff unreadable'
    cur, added, rm_ids, add_ids = None, {}, {}, {}
    for line in r.stdout.splitlines():
        if line.startswith('+++ '):
            cur = line[6:] if line.startswith('+++ b/') else None; continue
        if line.startswith('--- ') or cur is None:
            continue
        if line.startswith('-'):
            t = line[1:]
            if HEADING_MD.match(t) or HEADING_HTML.search(t):
                return False, f'(b) heading removed or changed in {cur}: {t.strip()[:80]}'
            rm_ids.setdefault(cur, set()).update(anchor_ids(t))
            if cur.endswith('SUMMARY.md'):
                return False, f'(d) line removed from {cur}: {t.strip()[:80]}'
        elif line.startswith('+'):
            add_ids.setdefault(cur, set()).update(anchor_ids(line[1:]))
            if cur.endswith('.md') and HEADING_MD.match(line[1:]):
                added.setdefault(cur, []).append(line[1:].strip())
    for f, ids in rm_ids.items():             # (c) an id that leaves the file's removed lines and does not come back
        gone = sorted(ids - add_ids.get(f, set()))
        if gone:
            return False, f'(c) explicit anchor removed in {f}: {gone[0][:60]}'
    for f, hs in added.items():
        r = g('show', f'{h}:{f}')
        if r.returncode != 0:
            return False, f'link-safety: {f} unreadable at head'
        norm = lambda x: re.sub(r'\s+', ' ', x.lstrip('#').strip().lower())
        counts = {}
        for t in r.stdout.splitlines():
            if HEADING_MD.match(t):
                counts[norm(t)] = counts.get(norm(t), 0) + 1
        for a in hs:
            if counts.get(norm(a), 0) > 1:
                return False, f'(e) added heading duplicates one already in {f}: {a[:80]}'
    r = g('diff', '--name-only', '--no-renames', mb, h)
    fs = [x for x in r.stdout.splitlines() if x.strip()]
    if r.returncode != 0 or not fs:
        return False, '(f) changed paths could not be read'
    pats = sorted({x for x in set(fs) | {os.path.basename(f) for f in fs} if x})
    for side, ref in (('head', h), ('base', base_ref or mb)):
        r3 = subprocess.run(['git', '-C', repo or C, 'grep', '-l', '-F', '-f', '/dev/stdin', ref, '--', 'backend/', 'tools/'],
                            input='\n'.join(pats) + '\n', capture_output=True, text=True, timeout=120)
        if r3.returncode == 0:
            hl = [x.split(':', 1)[-1] for x in r3.stdout.splitlines() if x.strip()]
            return False, f'(f) a changed doc is named by {len(hl)} backend/tools file(s) at the {side}, e.g. {hl[0] if hl else "?"}'
        if r3.returncode != 1:
            return False, f'(f) git grep could not look at the {side} (rc={r3.returncode})'
    return True, 'link-safe (a)-(f)'


# L6 10 Dec (XO; observer YES to staging): the signer's per-head grade, written atomically each round by its timer
# (L9: .new then os.replace). Keyed by str(PR): {"H": head40, "why": [refusal lines], "t": grade epoch, ...}.
# L6_SKIP_CACHE overrides the path for tests only.
SKIP_CACHE = os.environ.get('L6_SKIP_CACHE', '/var/tmp/lane-nine/skip-cache.json')
LANE_NOTRUN_RE = re.compile(r'A: arm bad scripts/check-tests-lane\.sh rc=NOT-RUN\b')


def signer_lane_kept(pr, h):
    """The KEPT arm (L9 13:31Z 10 Dec): when the signer's grade of THIS head (H == h) still refuses on the tests-lane
    NOT-RUN line, the signer declined to credit the docs head (a real test reads the changed doc: A-DOCS-TL-KEPT), so the
    head needs its normal rows. Returns that line, or None. No PR, no entry, another head, or an unreadable cache -> None,
    which keeps today's answer (no rows): only positive evidence from the signer adds rows."""
    if not pr:
        return None
    try:
        import json
        e = json.load(open(SKIP_CACHE)).get(str(pr))
    except Exception:
        return None
    if not isinstance(e, dict) or e.get('H') != h:
        return None
    try:
        age = f'{int(__import__("time").time() - float(e.get("t", 0)))} s old'
    except Exception:
        age = 'age unknown'
    why = e.get('why') or []
    for w in why:
        if isinstance(w, str) and LANE_NOTRUN_RE.match(w):
            return f'{w[:120]} ({age})'
    # The signer stores why[:12] (autosign-l9.py skip_cache_update; XO 13:44Z): the lane line has been seen at index 10 of 12,
    # so a cut list without it cannot say the lane is not needed. Rows launch (fail towards testing).
    if len(why) >= 12:
        return f'the signer stored only the first 12 of its reasons and the tests-lane line is not among them: cannot tell, rows launch ({age})'
    return None


def git(*a, timeout=60):
    r = subprocess.run(['git', '-C', C, *a], capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout.strip()


def remote_tips():
    """{branch: sha} for main and integration/* read from the remote now; None when the read fails."""
    try:
        r = subprocess.run(['git', '-C', C, 'ls-remote', 'origin', 'refs/heads/main', 'refs/heads/integration/*'],
                           capture_output=True, text=True, timeout=60)
    except Exception:
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return None
    return {l.split()[1][len('refs/heads/'):]: l.split()[0] for l in r.stdout.splitlines() if len(l.split()) == 2}


def have(sha):
    return git('cat-file', '-e', sha + '^{commit}')[0] == 0


def verdict(h, pr=None, tags=''):
    if NO_ROWS_RE is None:
        return False, f'pattern file {ERE_PATH} missing or empty'
    if not re.fullmatch(r'[0-9a-f]{40}', h or ''):
        return False, 'not a full sha'
    if CUT_RE.search(tags or ''):
        return False, 'a cut row tag'
    if not have(h):
        return False, 'unknown sha'
    tips = remote_tips()
    if tips is None or 'main' not in tips:
        return False, 'remote tips unreadable'
    for b, t in tips.items():                       # observer fault 3: never a commit already on main or integration
        if h == t:
            return False, f'equals the tip of {b}'
        if not have(t) and git('fetch', '-q', 'origin', t, timeout=120)[0] != 0:
            return False, f'tip of {b} not fetchable'
        if git('merge-base', '--is-ancestor', h, t)[0] == 0:
            return False, f'already on {b}'
    if pr:
        r = subprocess.run(['gh', 'pr', 'view', str(pr), '--json', 'baseRefName', '-q', '.baseRefName'], cwd=C,
                           capture_output=True, text=True, timeout=60)
        b = r.stdout.strip()
        if r.returncode != 0 or not b:
            return False, f'base of #{pr} unreadable'
        t = tips.get(b)
        if t is None:                                # a stacked PR: its base is another PR branch
            rr = subprocess.run(['git', '-C', C, 'ls-remote', 'origin', f'refs/heads/{b}'], capture_output=True, text=True,
                                timeout=60)
            t = rr.stdout.split()[0] if rr.returncode == 0 and rr.stdout.split() else None
            if t is None or (not have(t) and git('fetch', '-q', 'origin', t, timeout=120)[0] != 0):
                return False, f'base {b} of #{pr} unreadable'
        cands = [(b, t)]
    else:
        cands = list(tips.items())
    best = None
    for b, t in cands:                               # observer fault 2: the nearest base, never "any"
        rc, mb = git('merge-base', h, t)
        if rc != 0 or not mb:
            continue
        rc, n = git('rev-list', '--count', f'{mb}..{h}')
        if rc == 0 and (best is None or int(n) < best[0]):
            best = (int(n), b, mb, t)
    if best is None:
        return False, 'no base'
    n, b, mb, t = best
    rc, out = git('diff', '--no-renames', '--name-only', mb, h)
    files = out.split('\n') if rc == 0 and out else []
    if not files:
        return False, f'empty diff against {b}'
    if no_rows_files(files):
        ok, why = link_safe(mb, h, base_ref=t)
        if not ok:
            return False, f'base={b} docs-only but not link-safe: {why}'
        kept = signer_lane_kept(pr, h)
        if kept:
            return False, f'base={b} docs-only and link-safe, but the signer keeps the tests lane at this head: {kept}'
        return True, f'base={b} commits={n} files={len(files)} all docs/ or Documentation/ (md/png/svg/jpg; html/css), {why}'
    other = next(f for f in files if not NO_ROWS_RE.match(f))
    return False, f'base={b} commits={n} files={len(files)} first non-doc {other}'


def main(argv):
    pr, tags, args = None, '', []
    i = 1
    while i < len(argv):
        if argv[i] == '--pr' and i + 1 < len(argv):
            pr = argv[i + 1]; i += 2
        elif argv[i] == '--tags' and i + 1 < len(argv):
            tags = argv[i + 1]; i += 2
        else:
            args.append(argv[i]); i += 1
    if len(args) != 1:
        print('usage: docs_no_rows.py <sha40> [--pr N] [--tags words]', file=sys.stderr); return 2
    try:
        ok, why = verdict(args[0], pr, tags)
    except Exception as e:                           # any fault launches
        ok, why = False, f'error {type(e).__name__}'
    print(f'{"DOCS-ONLY" if ok else "LAUNCH"} {args[0][:8]} {why}')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
