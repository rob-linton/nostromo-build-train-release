# rule2.sh (L9 12 Dec; CAPTAIN ORDER 02:29 AEDT "don't wait, enforce rule 2 on hand runs now", relayed by the XO): sourced by every
# launch seam, like rr/overbudget.sh. Rule 2 (Captain order 01:13 AEDT): IN DRAFT, hand runs test ONLY what you just changed: the named
# --test programs and the one or two gates your change touches; no full suite, no broad gate sets.
# l6_rule2 "<PR-or-empty>" "<tag> <hint>" "<step crates/labels>": returns 3 and prints + logs "RULE2-REFUSE #<PR> <why>" when ALL hold:
#   (a) the tag is a lane HAND ROW: l<digit><letters><PR>... (l5n15942, l1nt15239, l6tl16069z);
#   (b) the PR is a DRAFT (gh isDraft, cached 60 s in $RULE2_DIR/cache/<PR>.json, so there is no gh load per row);
#   (c) a step is wider than the change: --all, whole-crate check-tests-lane, an every-gate marker (ALL, all-gates, --all-gates,
#       --every-gate, gates:all), a crate outside rr/gated-rows.py's per-PR affected set for that head (changed_crates + lock_crates;
#       no --all, no --transitive; global=True = every crate), or a gate/script whose stem names no file the change touches
#       (directly, as its own test-<stem>/<stem>-test, or through an rr/script-serves.txt line of a changed file).
# Returns 0 (allowed) otherwise. ALLOWED always: a ready PR; a tag that is not a hand row (automatic cover/gated/union rows);
# a tag starting "cr" (crall, release pre-cut rows); a PR or "tag:<stem>" line in rr/class-release.txt (same reading as
# overbudget.sh); no PR found. FAIL-OPEN, logged "RULE2-UNREADABLE": the draft state or the affected set cannot be read
# (as rule 4 does with no PR). Steps are whitespace-separated tokens: a label (T:<crate>[feats], T:clippy-<crate>,
# T:<crate>-named/-lib/-<x>, T:<gate-stem>), a bare crate name, or a script path; anything else is read as a gate stem.
# Head: L6_HEADCHECK "<PR> <head40>" when it names this PR, else the PR's current head from the cached gh read.
# Clone (observer 12 Dec): the helper's OWN bare clone, /var/tmp/lane-nine/rule2/git (never a lane's working clone). Every fetch goes into
# its own refs, under a flock ($RULE2_DIR/git.lock), with --no-write-fetch-head: a head into refs/rule2/<PR> (only when the head is
# missing), the base into refs/rule2-base/<base> (refreshed once per head, when that head's affected set is first read).
# Dir tokens (L6, Flutter steps): a token ending "/" (chat/, frontend/, packages/sampleci_core/) is inside when a changed file starts with it.
# Env (tests): RULE2_GH (gh command), RULE2_GIT (clone), RULE2_RR, RULE2_DIR, RULE2_LOG, RULE2_TTL.
l6_rule2() {
  local p=${1:-} t=${2:-} s=${3:-} rr=${RULE2_RR:-/var/tmp/example-lane/rr} out rc tag
  tag=${t%%[ ]*}
  # L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): the DRAFT ONE-ROW guard (l6_draftone in rr/headgate.sh) runs first, at every
  # rule-2 seam and for every tag (hand or automatic): a draft gets one narrow row per head, and no cover, gated, arm or gate row.
  # Its kill switch is rr/DRAFT-ONE-OFF. headgate.sh unreadable = this guard is skipped and logged (rule 2 below is unchanged).
  # L9 review: the token list is split only, never globbed, with a pinned IFS ($s holds * ? [ in some steps).
  declare -F l6_draftone >/dev/null || . "${L6_DRAFTONE_SRC:-/var/tmp/example-lane/rr/headgate.sh}" 2>/dev/null
  if declare -F l6_draftone >/dev/null; then
    # shellcheck disable=SC2086   # $s is a space-separated token list on purpose
    ( set -f; IFS=$' \t\n'; l6_draftone "$(l6_headgate_pr "$p" "$t" "")" "$t" "" pre $s ) || return 3
  else
    echo "$(date -u +%FT%TZ) DRAFTONE-SKIPPED headgate.sh unreadable ($tag)" >> "$rr/draft-one.log" 2>/dev/null
  fi
  case "$tag" in cr*) return 0;; esac
  [[ "$tag" =~ ^l[0-9][a-z]+([0-9]{4,6}) ]] || return 0          # not a lane hand row: automatic rows pass
  local tp=${BASH_REMATCH[1]}                                      # taken BEFORE the next =~ (it resets BASH_REMATCH; set -u callers)
  [[ "$p" =~ ^[0-9]{4,6}$ ]] || p=$tp
  if [ -r "$rr/class-release.txt" ]; then
    awk -v p="$p" -v t=" $tag" 'BEGIN{f=0} { k=$1; if (k==p) f=1; if (k ~ /^tag:./ && index(t, " " substr(k,5))==1) f=1 } END{exit !f}' "$rr/class-release.txt" && return 0
  fi
  out=$(RULE2_RR=$rr python3 -I - "$p" "$tag" "$s" "$t" <<'PY' 2>&1
import json, os, re, subprocess, sys, time, tomllib
p, tag, steps, hint = sys.argv[1], sys.argv[2], sys.argv[3].split(), sys.argv[4].split()[1:]
E = os.environ.get; rr = E('RULE2_RR'); D = E('RULE2_DIR', '/var/tmp/lane-nine/rule2'); G = E('RULE2_GIT', '/var/tmp/lane-nine/rule2/git')
GH = (E('RULE2_GH') or 'gh').split(); TTL = int(E('RULE2_TTL', '60'))
def git(*a, t=120): return subprocess.run(['git', '-C', G, *a], capture_output=True, text=True, timeout=t)
os.makedirs(f'{D}/cache', exist_ok=True)
# (b) draft state, cached TTL s per PR
cf = f'{D}/cache/{p}.json'; st = None
try:
    c = json.load(open(cf))
    if time.time() - c['ts'] < TTL: st = c
except Exception: pass
if st is None:
    try:
        r = subprocess.run([*GH, 'pr', 'view', p, '-R', 'ExampleOrg/sample_project', '--json', 'isDraft,headRefOid,baseRefName'], capture_output=True, text=True, timeout=60)
        d = json.loads(r.stdout) if r.returncode == 0 else None
        if not (isinstance(d, dict) and isinstance(d.get('isDraft'), bool) and re.fullmatch(r'[0-9a-f]{40}', d.get('headRefOid', ''))): raise ValueError(f'gh rc={r.returncode}')
        st = dict(ts=time.time(), draft=d['isDraft'], head=d['headRefOid'], base=d.get('baseRefName', ''))
        tmp = f'{cf}.{os.getpid()}'; json.dump(st, open(tmp, 'w')); os.replace(tmp, cf)
    except Exception as e:
        print(f'UNREADABLE draft state ({type(e).__name__}: {str(e)[:80]})'); sys.exit(0)
if not st['draft']: sys.exit(0)
hc = (E('L6_HEADCHECK') or '').split()
H = hc[1] if len(hc) >= 2 and hc[0] == p and re.fullmatch(r'[0-9a-f]{40}', hc[1]) else st['head']
# (c1) wide markers, in the steps or the hint: refused on a draft hand row whatever the change. --all-targets/--all-features
#      are ordinary cargo flags (one crate's targets/features), not wide.
WIDE = {'--all', '--workspace', 'all', 'all-gates', '--all-gates', '--every-gate', 'every-gate', 'gates:all',
        '--transitive', '--lock-all', '--mig-all'}   # the last three: gated-rows.py's wide flags (L6 (b): gated rows unchecked otherwise)
for x in steps + hint:
    xl = x.lower()
    if xl in WIDE: print(f'REFUSE step {x}: --all / workspace / every-gate set on a draft (rule 2: only what the change touches)'); sys.exit(3)
    if 'check-tests-lane' in xl or xl in ('t:tests-lane', 'tests-lane'): print(f'REFUSE step {x}: whole-crate check-tests-lane on a draft (rule 2; Captain 00:5x: never per change)'); sys.exit(3)
# (c2) the affected set for this head, cached per head (per-PR rule: no --all, no --transitive)
# Cache key (optimiser 12 Dec; L6 via the XO: 3b162527 kept serves=[] after a script-serves.txt edit): the head AND the content of
# what the set is built from: rr/script-serves.txt (sha) and READERS_TSV's blob at the head and at the local base ref (no fetch).
# An edit to either table re-reads the set; nothing else changes. A key read before the head or base is in the clone is re-made
# after the fetch, so the saved file always carries the full key.
import hashlib
def akey():
    try: ss = hashlib.sha256(open(f'{rr}/script-serves.txt', 'rb').read()).hexdigest()[:12]
    except OSError: ss = 'none'
    rb = [(git('rev-parse', '-q', '--verify', f'{ref}:scripts/check-tests-lane-readers.tsv').stdout.strip()[:12] or 'none')
          for ref in (H, f'refs/rule2-base/{st["base"]}')] if re.fullmatch(r'[A-Za-z0-9._/-]+', st['base']) and '..' not in st['base'] else ['none', 'none']
    return f'{D}/cache/aff3-{H}-{ss}-{rb[0]}-{rb[1]}.json'
af = akey()
try: A = json.load(open(af))
except Exception:
    try:
        import fcntl
        if not re.fullmatch(r'[A-Za-z0-9._/-]+', st['base']) or '..' in st['base']: raise ValueError(f'odd base name {st["base"][:40]}')
        with open(f'{D}/git.lock', 'w') as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)   # one fetch at a time into the helper's own clone
            if git('cat-file', '-e', f'{H}^{{commit}}').returncode != 0:
                git('fetch', '-q', '--no-write-fetch-head', 'origin', f'+refs/pull/{p}/head:refs/rule2/{p}', t=180)
            fb = git('fetch', '-q', '--no-write-fetch-head', 'origin', f'+refs/heads/{st["base"]}:refs/rule2-base/{st["base"]}', t=180)
        if git('cat-file', '-e', f'{H}^{{commit}}').returncode != 0: raise ValueError(f'head {H[:8]} not in {G}')
        bref = f'refs/rule2-base/{st["base"]}'
        if fb.returncode != 0 or git('rev-parse', '-q', '--verify', bref).returncode != 0: raise ValueError(f'base {st["base"]} not fetched (rc={fb.returncode})')
        mb = git('merge-base', bref, H).stdout.strip()
        if not re.fullmatch(r'[0-9a-f]{40}', mb): raise ValueError('no merge-base')
        r = subprocess.run(['python3', f'{rr}/gated-rows.py', G, mb, H, '--labels'], capture_output=True, text=True, timeout=180)
        m = re.search(r"^GATED files=\d+ changed_crates=(\[.*?\]) lock_crates=(\[.*?\]) migrations=\w+ global=(\w+)", r.stdout, re.M)
        if r.returncode != 0 or not m: raise ValueError(f'gated-rows.py rc={r.returncode}')
        lit = lambda x: re.findall(r"'([^']+)'", x)
        files = git('diff', '--name-only', f'{mb}...{H}').stdout.split()
        crates = []
        for f in git('ls-tree', '-r', '--name-only', H, 'backend/crates', 'tools').stdout.split():
            if f.endswith('/Cargo.toml') and f.count('/') == 3:
                try: n = tomllib.loads(git('show', f'{H}:{f}').stdout).get('package', {}).get('name')
                except Exception: n = None
                if n: crates.append(n)
        try: serves = [l.split()[:2] for l in open(f'{rr}/script-serves.txt') if len(l.split()) >= 2 and not l.startswith('#')]
        except OSError: serves = []
        # Optimiser 12 Dec (observer MINOR 04:42 AEDT, via the XO): the signer credits doc READERS (scripts/check-tests-lane-readers.tsv:
        # <glob>TAB<crate>TAB<binary|*>, autosign READERS_TSV + readers_glob_match): a test binary that reads a changed non-code file.
        # A row whose glob matches a changed file puts its crate and binary in the affected set, read at the head and at the base tip
        # (a reader the base added later counts, as in the signer). An unreadable table adds nothing (the crate/gate rules still apply).
        def _rm1(pt, f):
            import fnmatch
            if pt.endswith('/**'): b_ = pt[:-3]; return f == b_ or f.startswith(b_ + '/')
            return fnmatch.fnmatchcase(f, pt)
        def _rm(pt, f):
            ps = pt.split(',')
            if any(_rm1(x[1:], f) for x in ps if x.startswith('!')): return False
            return any(_rm1(x, f) for x in ps if not x.startswith('!'))
        readers = set()
        for ref in (H, bref):
            rt = git('show', f'{ref}:scripts/check-tests-lane-readers.tsv')
            if rt.returncode != 0: continue
            for ln in rt.stdout.splitlines():
                if not ln.strip() or ln.lstrip().startswith('#'): continue
                cols = ln.split('\t')
                if len(cols) >= 3 and all(c.strip() for c in cols[:3]) and any(_rm(cols[0].strip(), f) for f in files):
                    readers.add((cols[1].strip(), cols[2].strip()))
        A = dict(head=H, mb=mb, readers=sorted(readers), aff=sorted(set(lit(m.group(1))) | set(lit(m.group(2)))), glob=m.group(3) == 'True', files=files,
                 crates=sorted(set(crates)), serves=[b for a, b in serves if a in files], labels=[l.strip() for l in r.stdout.splitlines() if l.startswith('   ')])
        af = akey(); tmp = f'{af}.{os.getpid()}'; json.dump(A, open(tmp, 'w')); os.replace(tmp, af)   # the key after the fetch
    except Exception as e:
        print(f'UNREADABLE affected set at {H[:8]} ({type(e).__name__}: {str(e)[:100]})'); sys.exit(0)
aff, crates = set(A['aff']), sorted(A['crates'], key=len, reverse=True)
rd_crates = {c for c, b in A.get('readers', [])}; rd_bins = {b for c, b in A.get('readers', []) if b != '*'}
stems = set()
for f in A['files'] + A['serves']:
    b = os.path.basename(f); s0 = re.sub(r'\.(sh|py)$', '', b); stems |= {s0, b}
    if s0.startswith('test-'): stems.add(s0[5:])
    if s0.endswith('-test'): stems.add(s0[:-5])
def crate_of(x):
    x = re.sub(r'^T:', '', x); x = re.sub(r'\[.*$', '', x); x = re.sub(r'^clippy-', '', x)
    for c in crates:
        if x == c or x.startswith(c + '-'): return c
    return None
for x in steps:
    if x.startswith('-'): continue                                 # a cargo flag (--features, --test-threads): not a step
    if x.endswith('/'):                                            # a dir token (Flutter steps: chat/, frontend/, packages/sampleci_core/)
        if any(f.startswith(x) for f in A['files']): continue
        print(f'REFUSE step {x}: dir {x} is untouched by the change at {H[:8]} (rule 2)'); sys.exit(3)
    c = crate_of(x)
    if c is not None:
        if A['glob'] or c in aff or c in rd_crates: continue   # rd_crates: a reader of a changed file (READERS_TSV)
        print(f'REFUSE step {x}: crate {c} is outside the change (affected at {H[:8]}: {",".join(sorted(aff)) or "none"}; rule 2)'); sys.exit(3)
    g = re.sub(r'^T:', '', x); g = re.sub(r'\+.*$', '', g); gb = os.path.basename(g); g0 = re.sub(r'\.(sh|py)$', '', gb)
    if g in A['files'] or gb in stems or g0 in stems or ('test-' + g0) in stems or g0 in rd_bins: continue
    print(f'REFUSE step {x}: gate {g0} serves no file the change touches at {H[:8]} (rule 2: only the one or two gates the change touches)'); sys.exit(3)
sys.exit(0)
PY
)
  rc=$?
  case "$out" in UNREADABLE*) echo "$(date -u +%FT%TZ) RULE2-UNREADABLE #$p $tag: ${out#UNREADABLE } (allowed, logged)" >> "${RULE2_LOG:-$rr/rule2.log}"; return 0;; esac
  if [ $rc = 3 ]; then
    echo "RULE2-REFUSE #$p ${out#REFUSE }"; echo "$(date -u +%FT%TZ) RULE2-REFUSE #$p $tag: ${out#REFUSE }" >> "${RULE2_LOG:-$rr/rule2.log}"; return 3
  fi
  [ $rc = 0 ] || { echo "$(date -u +%FT%TZ) RULE2-UNREADABLE #$p $tag: helper rc=$rc ${out:0:160} (allowed, logged)" >> "${RULE2_LOG:-$rr/rule2.log}"; return 0; }
  return 0
}
