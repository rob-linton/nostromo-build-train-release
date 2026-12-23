# headgate.sh (L6 12 Dec; optimiser order, measured: 69 rows / 13.8 row-hours were launched more than 1 min after the same PR
# already had rows at a NEWER commit). Sourced by the row runners (/tmp/lane_six/queue-X-l1-rows-run.sh, rr/queue-X-gaterow.sh) AFTER
# rr/slotdefault.sh, so it runs after the slot pick and right before the launch.
# l6_headgate <PR-or-empty> <head40> <tagprefix>: returns 3 and prints ONE line "HEADGATE-REFUSED <tag> <sha8> #<PR>: head now
# <head8> <state>" when the row's sha is no longer the PR's current GitHub head (or the PR is MERGED/CLOSED). Returns 0 otherwise:
#   - rr/HEADGATE-OFF exists (kill switch; L6_HEADGATE_OFF_FILE overrides the path): everything passes, nothing printed;
#   - no numeric PR (PR-less rows: cr* cut/release rows, l6dnsched, the lr local-sha form): passes, nothing printed;
#   - the tag stem matches a line of rr/headgate-allow.txt (L6_HEADGATE_ALLOW overrides; one bash regex per line, # comments):
#     passes with "HEADGATE-ALLOW <tag> <sha8> (allowlist: <pattern>)" (named diagnostic and red-before stems);
#   - the head read fails (gh rc != 0, timeout, empty or not "<40 hex> <STATE>"): passes with "HEADGATE-LOOKFAIL ..." (fail open);
#   - head == sha and OPEN: passes silently.
# Only headRefOid is compared, never the base: a stacked child whose base branch moved but whose own head did not is NOT stale.
# Every refusal and every lookfail appends one line to rr/headgate.log (L6_HEADGATE_LOG overrides):
#   "<UTC> HEADGATE-REFUSED pr=<PR> tag=<tag> old=<sha8> new=<head8> state=<state>" / "<UTC> HEADGATE-LOOKFAIL pr= tag= old= why=".
# The head is read the way the launcher's cur() does: gh pr view from the sample_project6 clone, under `timeout 20`
# (L6_HEADGATE_TIMEOUT_S, L6_HEADGATE_CLONE and L6_HEADGATE_GH override, for tests).
# In plain English: just before a row starts, ask GitHub whether its commit is still the change's latest one; if not, do not run it.
l6_headgate() {
  local p=${1:-} h=${2:-} t=${3:-} rr=/var/tmp/example-lane/rr af pat o rc now st why
  local lg=${L6_HEADGATE_LOG:-$rr/headgate.log} stem=${t%%[ -]*}
  [ -e "${L6_HEADGATE_OFF_FILE:-$rr/HEADGATE-OFF}" ] && return 0
  [[ "$p" =~ ^[0-9]{1,6}$ ]] || return 0
  af=${L6_HEADGATE_ALLOW:-$rr/headgate-allow.txt}
  if [ -r "$af" ]; then
    while IFS= read -r pat || [ -n "$pat" ]; do
      pat=${pat%%[[:space:]]#*}; pat=${pat%"${pat##*[![:space:]]}"}; pat=${pat#"${pat%%[![:space:]]*}"}
      [ -n "$pat" ] && [[ "$pat" != \#* ]] || continue
      if [[ "$stem" =~ $pat ]]; then echo "HEADGATE-ALLOW $t ${h:0:8} (allowlist: $pat)"; return 0; fi
    done < "$af"
  fi
  o=$(cd "${L6_HEADGATE_CLONE:-/home/reviewer/src/sample_project6}" 2>/dev/null && timeout "${L6_HEADGATE_TIMEOUT_S:-20}" ${L6_HEADGATE_GH:-gh} pr view "$p" --json headRefOid,state -q '.headRefOid+" "+.state' 2>/dev/null </dev/null); rc=$?
  o=$(printf '%s' "$o" | head -n 1)
  if [ $rc != 0 ] || ! [[ "$o" =~ ^([0-9a-f]{40})\ (OPEN|MERGED|CLOSED)$ ]]; then
    why="gh rc=$rc answer '${o:0:60}'"; [ $rc = 124 ] && why="gh timeout ${L6_HEADGATE_TIMEOUT_S:-20} s"
    echo "HEADGATE-LOOKFAIL $t ${h:0:8} #$p: $why; launching as given"
    echo "$(date -u +%FT%TZ) HEADGATE-LOOKFAIL pr=$p tag=$t old=${h:0:8} why=$why" >> "$lg" 2>/dev/null
    return 0
  fi
  now=${BASH_REMATCH[1]}; st=${BASH_REMATCH[2]}
  [ "$now" = "$h" ] && [ "$st" = OPEN ] && return 0
  echo "HEADGATE-REFUSED $t ${h:0:8} #$p: head now ${now:0:8} $st"
  echo "$(date -u +%FT%TZ) HEADGATE-REFUSED pr=$p tag=$t old=${h:0:8} new=${now:0:8} state=$st" >> "$lg" 2>/dev/null
  return 3
}
# l6_headgate_pr <runner's _obp> "<tag> <hint>" <head40>: prints the PR the headgate checks, or nothing (PR-less row). The runners'
# own derivation (rule 4, overbudget.sh: L6_PLACE_PR, else L6_HEADCHECK word 1, else from the tag/hint) with three guards:
#   1. a tag stem starting "cr" or "l6dnsched" is PR-less BY DESIGN (cut, release, scheduled and deny-audit rows): nothing, whatever
#      digits the stem, the hint or the environment carry;
#   2. "-" (rawgate's L6_PLACE_PR) is an explicit "no PR": nothing;
#   3. an explicit PR whose companion head (L6_PLACE_HEAD for L6_PLACE_PR, word 2 of L6_HEADCHECK) names ANOTHER sha is a stale
#      export (okhead exports L6_PLACE_PR into the launcher's shell, so a later lr row inherits it): ignored, the tag rules decide.
# Tag rules, as overbudget.sh: cover<PR>/gated<PR>/gatednx<PR> then a non-digit or the end; else "#<PR>" in the hint; else the
# stem's last 5 digits (followed only by letters).
l6_headgate_pr() {
  local p=${1:-} t=${2:-} h=${3:-} tag stem ch
  tag=${t%%[ ]*}; stem=${tag%%-*}
  case "$stem" in cr*|l6dnsched*) return 0;; esac
  [ "$p" = - ] && return 0
  if [[ "$p" =~ ^[0-9]{4,6}$ ]]; then
    if [ -n "${L6_PLACE_PR:-}" ]; then ch=${L6_PLACE_HEAD:-}; else ch=${L6_HEADCHECK:-}; ch=${ch#* }; ch=${ch%% *}; [ "$ch" = "${L6_HEADCHECK:-}" ] && ch=; fi
    if [ -z "$ch" ] || [ "$ch" = "$h" ]; then echo "$p"; return 0; fi
  fi
  if [[ "$tag" =~ ^(cover|gated)(nx)?([0-9]{4,6})([^0-9]|$) ]]; then echo "${BASH_REMATCH[3]}"
  elif [[ "$t" =~ \#([0-9]{4,6}) ]]; then echo "${BASH_REMATCH[1]}"
  elif [[ "$stem" =~ ([0-9]{5})[a-z]*$ ]]; then echo "${BASH_REMATCH[1]}"
  fi
  return 0
}
# DRAFT ONE-ROW GUARD. L6 12 Dec (Captain 08:09Z (a) / optimiser (A)). A PR that is a DRAFT gets at most ONE row per head, and that
# row is narrow: T:rustfmt plus named tests of the changed crates (the crates themselves are rule 2's check, rr/rule2.sh). No gate
# scripts, no gated variants (gated<PR>* rows or a step labelled with an rr/gated-rows.tsv label), no covers (cover<PR>*), no arm rows
# (a<PR>r: clippy + fmt + test set). The full set (l6one + l6ong, covers, arms) runs when the PR is ready.
# l6_draftone <PR-or-empty> "<tag> <hint>" <head40-or-empty> <pre|post> <step>...: returns 3 and prints ONE line
#   "REFUSE-DRAFT <tag> #<PR> <head8>: <why>"   (why: second row at this draft head / gate in a draft row / gated variant / cover /
#   arm row / wide or un-named step), and appends "<UTC> REFUSE-DRAFT pr= tag= head= phase= why=" to rr/draft-one.log.
# Called twice: "pre" from rr/rule2.sh's l6_rule2 (every rule-2 seam, steps = rule 2's tokens) and "post" right after l6_headgate in
# the two runners (/tmp/lane_six/queue-X-l1-rows-run.sh, rr/queue-X-gaterow.sh: after the slot pick, steps = the raw "T:<label>|<cmd>"
# steps or the gate list), so two rows that both passed "pre" while waiting for a slot cannot both launch.
# Returns 0 (nothing printed) when: rr/DRAFT-ONE-OFF exists (kill switch; L6_DRAFTONE_OFF_FILE overrides); no numeric PR, or a
# cr*/l6dnsched* stem (PR-less rows); the stem matches rr/headgate-allow.txt (the same allowlist as l6_headgate; logged
# DRAFTONE-ALLOW); the PR is not a draft; or this is the first narrow row at that head.
# Draft state: rule 2's own cache ($RULE2_DIR/cache/<PR>.json, written by rr/rule2.sh, "draft"/"head", RULE2_TTL 60 s), else ONE
# gh read written back into that cache in the same format. Head: the row's sha (post), else L6_HEADCHECK "<PR> <head40>" naming
# this PR, else L6_PLACE_HEAD when L6_PLACE_PR is this PR, else the cached head.
# "One row per head" counts what overbudget.sh counts (state.db rows, plus rr/launch/<tag>.json records of the last 15 min that
# state.db has not read yet), narrowed to this PR at this head40; a notrun or lost row does not count. A mover's relaunch
# (L6_MOVED=1) is the same row and is not counted against itself.
# FAIL OPEN: an unreadable draft state or launch count prints "DRAFTONE-LOOKFAIL <tag> #<PR>: <why>; launching as given" and logs it.
# In plain English: while a change is still a draft, it gets one small test run per commit; everything else waits until it is ready.
l6_draftone() {   # L6 12 Dec (Captain 08:09Z (a) / optimiser (A))
  local p=${1:-} t=${2:-} h=${3:-} ph=${4:-pre} rr=${L6_DRAFTONE_RR:-/var/tmp/example-lane/rr} tag stem af pat out rc lg
  if [ $# -ge 4 ]; then shift 4; else set --; fi
  [ -e "${L6_DRAFTONE_OFF_FILE:-$rr/DRAFT-ONE-OFF}" ] && return 0
  lg=${L6_DRAFTONE_LOG:-$rr/draft-one.log}; tag=${t%%[ ]*}; stem=${tag%%-*}
  case "$stem" in cr*|l6dnsched*) return 0;; esac
  [[ "$p" =~ ^[0-9]{1,6}$ ]] || return 0
  # L6 23 Dec (observer ruling, the narrow flag form): a row the FILL-DRAFTS filler placed carries L6_FILL_DRAFT=<PR>:<head40>, set by
  # auto-one.sh from its own loop variables at placement (never from a change's text). It passes only when it names THIS PR and, where
  # the row's head is known, THIS head; a stale or foreign flag falls through to the checks below, so an unflagged draft row is refused
  # exactly as before. L6_* is recorded in the launch record, so a mover relaunch keeps it.
  if [[ "${L6_FILL_DRAFT:-}" =~ ^([0-9]{1,6}):([0-9a-f]{40})$ ]] && [ "${BASH_REMATCH[1]}" = "$p" ] && { [ -z "$h" ] || [ "${BASH_REMATCH[2]}" = "$h" ]; }; then
    echo "$(date -u +%FT%TZ) DRAFTONE-FILL pr=$p tag=$tag head=${BASH_REMATCH[2]:0:8} phase=$ph (filler row)" >> "$lg" 2>/dev/null; return 0
  fi
  af=${L6_HEADGATE_ALLOW:-$rr/headgate-allow.txt}
  if [ -r "$af" ]; then
    while IFS= read -r pat || [ -n "$pat" ]; do
      pat=${pat%%[[:space:]]#*}; pat=${pat%"${pat##*[![:space:]]}"}; pat=${pat#"${pat%%[![:space:]]*}"}
      [ -n "$pat" ] && [[ "$pat" != \#* ]] || continue
      if [[ "$stem" =~ $pat ]]; then echo "$(date -u +%FT%TZ) DRAFTONE-ALLOW pr=$p tag=$tag phase=$ph (allowlist: $pat)" >> "$lg" 2>/dev/null; return 0; fi
    done < "$af"
  fi
  out=$(L6_DRAFTONE_RR=$rr python3 -I - "$p" "$tag" "$h" "$ph" "$@" <<'PY' 2>&1
import glob, json, os, re, sqlite3, subprocess, sys, time
p, tag, h, ph, steps = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]
E = os.environ.get; rr = E('L6_DRAFTONE_RR'); D = E('RULE2_DIR', '/var/tmp/lane-nine/rule2'); TTL = int(E('RULE2_TTL', '60'))
GH = (E('L6_DRAFTONE_GH') or E('RULE2_GH') or 'gh').split(); DB = E('L6_DRAFTONE_DB', '/home/reviewer/train-v3/state.db')
def done(code, msg): print(msg); sys.exit(code)
cf = f'{D}/cache/{p}.json'; st = None
try:
    c = json.load(open(cf))
    if time.time() - c['ts'] < TTL and isinstance(c.get('draft'), bool) and re.fullmatch(r'[0-9a-f]{40}', c.get('head', '')): st = c
except Exception: pass
if st is None:
    try:
        r = subprocess.run([*GH, 'pr', 'view', p, '-R', 'ExampleOrg/sample_project', '--json', 'isDraft,headRefOid,baseRefName'], capture_output=True,
                           text=True, timeout=int(E('L6_DRAFTONE_TIMEOUT_S', '30')), stdin=subprocess.DEVNULL)
        d = json.loads(r.stdout) if r.returncode == 0 else None
        if not (isinstance(d, dict) and isinstance(d.get('isDraft'), bool) and re.fullmatch(r'[0-9a-f]{40}', d.get('headRefOid', ''))): raise ValueError(f'gh rc={r.returncode}')
        st = dict(ts=time.time(), draft=d['isDraft'], head=d['headRefOid'], base=d.get('baseRefName', ''))
        try:
            os.makedirs(f'{D}/cache', exist_ok=True); tmp = f'{cf}.{os.getpid()}'; json.dump(st, open(tmp, 'w')); os.replace(tmp, cf)
        except OSError: pass
    except Exception as e:
        done(4, f'draft state unreadable ({type(e).__name__}: {str(e)[:80]})')
if not st['draft']: sys.exit(0)
hc = (E('L6_HEADCHECK') or '').split()
if re.fullmatch(r'[0-9a-f]{40}', h): H = h
elif len(hc) >= 2 and hc[0] == p and re.fullmatch(r'[0-9a-f]{40}', hc[1]): H = hc[1]
elif E('L6_PLACE_PR') == p and re.fullmatch(r'[0-9a-f]{40}', E('L6_PLACE_HEAD') or ''): H = E('L6_PLACE_HEAD')
else: H = st['head']
H8 = H[:8]
def refuse(why): done(3, f'{H8} {why}')
stem = tag.split('-')[0]
if re.match(r'cover\d', stem): refuse('cover (cover<PR>* rows run when the PR is ready)')
if re.match(r'gated', stem): refuse('gated variant (gated<PR>* row)')
if re.fullmatch(r'a\d{4,6}r?', stem): refuse('arm row (a<PR>r: clippy + fmt + test set; runs when the PR is ready)')
labels = set()
try:
    for ln in open(f'{rr}/gated-rows.tsv'):
        cols = ln.rstrip('\n').split('\t')
        if not ln.startswith('#') and len(cols) >= 2 and cols[1].strip(): labels.add(cols[1].strip())
except OSError: pass
GATE = re.compile(r'(?:^|[\s"\'=/.(])((?:scripts|deploy|Documentation|docs|tools|\.claude|keyservice)/[A-Za-z0-9_./-]+\.(?:sh|py))')
WRAP = {'scripts/test-lane.sh', 'scripts/nextest-lanes.sh'}   # the test-lane wrapper that @TL@ stands for, and the nextest lane wrapper (L6 14 Dec nextest-v1): not gates
WIDE = {'--all', '--workspace', 'all', 'all-gates', '--all-gates', '--every-gate', 'every-gate', 'gates:all', '--transitive', '--lock-all', '--mig-all'}
def segs(cmd): return [s.split() for s in re.split(r'[;&|()]|\$\(|`', cmd)]
def rustfmt(lab, cmd):
    if lab.startswith('T:rustfmt'): return True
    subs = [w[w.index('cargo') + 1:] for w in segs(cmd) if 'cargo' in w]
    subs = [next((x for x in s if not x.startswith(('+', '-'))), '') for s in subs]
    return bool(subs) and all(x == 'fmt' for x in subs)
def named(cmd):
    seen = False
    for w in segs(cmd):
        if 'cargo' in w:
            w = w[w.index('cargo'):]; sub = next((x for x in w[1:] if not x.startswith(('+', '-'))), '')
            if sub == 'fmt': continue
            if sub not in ('test', 'nextest'): return False
            pre = w[:w.index('--')] if '--' in w else w
            if not any(x in ('--test', '--lib', '--bin', '--doc') or x.startswith(('--test=', '--bin=')) for x in pre): return False
            seen = True
        elif any(x.endswith('nextest-lanes.sh') for x in w):
            # L6 14 Dec (nextest-v1, XO): a named nextest step is ../scripts/nextest-lanes.sh ... -- ... -E 'binary(...)/test(...)';
            # segs() splits at '(' so the -E word is followed by its 'binary / 'test token. No -E filter = a whole crate: refused.
            post = w[w.index('--') + 1:] if '--' in w else []
            e = post[post.index('-E') + 1] if '-E' in post and post.index('-E') + 1 < len(post) else ''
            if not e.strip('\'"').startswith(('binary', 'test')): return False
            seen = True
        elif 'flutter' in w and 'test' in w:
            if not any(x.endswith('_test.dart') for x in w): return False
            seen = True
    return seen
for s in steps:
    lab, cmd = (s.split('|', 1) if '|' in s else ('', s)); lab = lab.strip()
    l0 = re.sub(r'^T:', '', lab or cmd.strip())
    if l0 in labels: refuse(f'gated variant T:{l0} (an rr/gated-rows.tsv label)')
    g = [x for x in GATE.findall(cmd) if x not in WRAP]
    if g: refuse(f'gate in a draft row ({g[0]})')
    if '|' not in s:                       # a token (rule 2's seam tokens, a gate list word): only the wide words are judged here
        x = s.strip(); xl = x.lower()
        if xl in WIDE or 'check-tests-lane' in xl or xl == 't:tests-lane': refuse(f'wide step {x} (only T:rustfmt and named tests on a draft)')
        continue
    if rustfmt(lab, cmd) or named(cmd): continue
    refuse(f'step {lab or cmd.strip()[:40]} is not T:rustfmt or a named test (--test/--lib/--bin) of a changed crate')
def prof(tg):
    s0 = tg.split('-')[0]; m = re.match(r'^(cover|gated)(nx)?([0-9]{4,6})', s0) or re.search(r'([0-9]{5})[a-z]*$', s0)
    return int(m.group(m.lastindex)) if m else None
try:
    con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True, timeout=10)
    n, known = [], set()
    for tg, pr, sha, sha8, state in con.execute('select tag, pr, sha, sha8, state from rows where sha = ? or sha8 = ?', (H, H8)):
        known.add(tg)
        if (sha and sha != H) or state in ('notrun', 'lost'): continue
        if (pr if pr is not None else prof(tg)) != int(p): continue
        n.append(tg)
    for f in glob.glob(os.path.join(rr, 'launch', f'*-{H8}-*.json')):
        tg = os.path.basename(f)[:-5]
        if tg in known or os.path.getmtime(f) < time.time() - 900 or prof(tg) != int(p): continue
        if json.load(open(f)).get('sha') == H: n.append(tg)
except Exception as e:
    done(4, f'launch count unreadable ({type(e).__name__}: {str(e)[:80]})')
if n and E('L6_MOVED', '0') != '1': refuse(f'second row at this draft head (already launched: {n[0]}' + (f' and {len(n) - 1} more' if len(n) > 1 else '') + ')')
sys.exit(0)
PY
)
  rc=$?
  if [ $rc = 3 ]; then
    echo "REFUSE-DRAFT $tag #$p ${out%% *}: ${out#* }"
    echo "$(date -u +%FT%TZ) REFUSE-DRAFT pr=$p tag=$tag head=${out%% *} phase=$ph why=${out#* }" >> "$lg" 2>/dev/null; return 3
  fi
  if [ $rc != 0 ]; then
    echo "DRAFTONE-LOOKFAIL $tag #$p: ${out:0:160}; launching as given"
    echo "$(date -u +%FT%TZ) DRAFTONE-LOOKFAIL pr=$p tag=$tag phase=$ph why=rc=$rc ${out:0:160}" >> "$lg" 2>/dev/null
  fi
  return 0
}
# STRIP AT CUT. L6 12 Dec (Captain via the optimiser; same stage as (a)/(A)). Every row passes here (the two runners, right after
# l6_headgate and before l6_draftone): a step whose check MOVED TO THE CUT (rr/moved-to-cut.txt, format in that file) is stripped from
# ANY row, hand or automatic, one stdout line + one rr/strip-at-cut.log line each: "STRIPPED-AT-CUT <label|script> <tag> #<PR>".
# l6_strip_at_cut <PR-or-empty> "<tag> <hint>" <head40> <rows|gates> <step>...: sets the global array L6_SAC_STEPS to the kept steps
# (in order) and returns 0; when NOTHING is left it prints "STRIPPED-AT-CUT EMPTY <tag> #<PR> <head8>: every step moved to the cut"
# and returns 3 (the runner exits 3; lp.sh res() gives the slot back, as for REFUSE-DRAFT).
# Nothing is stripped (L6_SAC_STEPS = the steps as given) when: rr/STRIP-AT-CUT-OFF exists (kill switch; L6_SAC_OFF_FILE); no numeric
# PR (PR-less rows: cr*, crsched*, crg34*, gatedcr*, l6dnsched*, base-tip rows); the PR is in rr/CUT3-KEEP.txt; the stem is on
# rr/headgate-allow.txt; the list is unreadable. A rule with keep-if-edits keeps its step when the PR's diff (gh pr diff --name-only)
# edits one of those files; that diff unreadable = KEEP (fail open, logged STRIP-LOOKFAIL). v2 (L6 12 Dec, gates34 since 08:47Z): a rule
# with keep-if-gated:<label> (or :@label on @gated-rows-labels = each variant label) strips only when L9's signer says "no" for that
# label at this head (python3 rr/gates34.py says <PR> <head40> <label>...); yes/unknown/unreadable = KEEP, logged STRIP-KEPT-GATED.
# In plain English: checks that now run once at the release cut are taken out of every per-change run, unless the change edits them.
l6_strip_at_cut() {   # L6 12 Dec (Captain via the optimiser)
  local p=${1:-} t=${2:-} h=${3:-} k=${4:-rows} rr=${L6_SAC_RR:-/var/tmp/example-lane/rr} tag stem af pat out rc lg i=0 l
  if [ $# -ge 4 ]; then shift 4; else set --; fi
  L6_SAC_STEPS=("$@")
  [ -e "${L6_SAC_OFF_FILE:-$rr/STRIP-AT-CUT-OFF}" ] && return 0
  lg=${L6_SAC_LOG:-$rr/strip-at-cut.log}; tag=${t%%[ ]*}; stem=${tag%%-*}
  case "$stem" in cr*|gatedcr*|l6dnsched*) return 0;; esac
  [[ "$p" =~ ^[0-9]{1,6}$ ]] || return 0
  [ $# -gt 0 ] || return 0
  af=${L6_HEADGATE_ALLOW:-$rr/headgate-allow.txt}
  if [ -r "$af" ]; then
    while IFS= read -r pat || [ -n "$pat" ]; do
      pat=${pat%%[[:space:]]#*}; pat=${pat%"${pat##*[![:space:]]}"}; pat=${pat#"${pat%%[![:space:]]*}"}
      [ -n "$pat" ] && [[ "$pat" != \#* ]] || continue
      [[ "$stem" =~ $pat ]] && return 0
    done < "$af"
  fi
  out=$(L6_SAC_RR=$rr python3 -I - "$p" "$tag" "$h" "$k" "$@" <<'PY' 2>/dev/null
import fnmatch, os, re, subprocess, sys
p, tag, h, k, steps = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]
E = os.environ.get; rr = E('L6_SAC_RR')
def keep_all(why): print('KEEPALL\t' + why); sys.exit(0)
try:
    for ln in open(f'{rr}/CUT3-KEEP.txt'):
        if (ln.split() or [''])[0] == p: keep_all('CUT3-KEEP')
except OSError: pass
rules = []
try:
    for ln in open(E('L6_SAC_LIST') or f'{rr}/moved-to-cut.txt'):
        ln = ln.rstrip('\n')
        if not ln.strip() or ln.lstrip().startswith('#'): continue
        cols = ln.split('\t'); rx = cols[0].strip(); keep, when, gk = [], None, None
        for c in cols[1:]:
            c = c.strip()
            if c.startswith('keep-if-edits:'): keep = [g for g in c[14:].split(',') if g]
            elif c.startswith('when:'): when = c[5:]
            elif c.startswith('keep-if-gated:'): gk = c[14:].strip() or None   # L6 12 Dec v2: the signer decides per PR (rr/gates34.py says)
        if when and not os.path.exists(os.path.join(rr, when)): continue
        if rx == '@gated-rows-labels':
            try:
                for g in open(f'{rr}/gated-rows.tsv'):
                    gc = g.rstrip('\n').split('\t')
                    if not g.startswith('#') and len(gc) >= 2 and gc[1].strip(): rules.append((re.compile('^T:' + re.escape(gc[1].strip()) + '$'), keep, 'T:' + gc[1].strip(), gc[1].strip() if gk == '@label' else gk))
            except OSError: pass
            continue
        try: rules.append((re.compile(rx), keep, None, gk))
        except re.error: pass
except OSError: keep_all('list unreadable')
SCR = re.compile(r'(?:^|[\s"\'=(])(?:\.\./|\./)*((?:scripts|deploy|Documentation|docs|tools|\.claude|keyservice)/[A-Za-z0-9_./-]+\.(?:sh|py))')
files = None
def edited(globs):
    global files
    if files is None:
        try:
            r = subprocess.run((E('L6_SAC_GH') or 'gh').split() + ['pr', 'diff', p, '--name-only', '-R', 'ExampleOrg/sample_project'], capture_output=True, text=True,
                               timeout=int(E('L6_SAC_TIMEOUT_S', '30')), stdin=subprocess.DEVNULL)
            if r.returncode != 0: raise ValueError(f'gh rc={r.returncode}')
            files = r.stdout.split()
        except Exception as e:
            files = False; print(f'LOOKFAIL\t{type(e).__name__}: {str(e)[:80]}')
    if files is False: return True        # fail open: a diff we cannot read keeps the step
    return any(fnmatch.fnmatchcase(f, g) for f in files for g in globs)
dec = []
for s in steps:
    if k == 'gates': cands = [s, s.split('+', 1)[0]]
    else:
        lab, cmd = (s.split('|', 1) if '|' in s else (s if s.startswith('T:') else '', s))
        # L6 12 Dec: drop the GATEEV snip's own comparison ([ "$G" = scripts/check-bin-target-tests.sh ]) before the scan, or every
        # row-form gate step reads as check-bin-target-tests and is falsely stripped (l6cm16348 g065, 14:26Z)
        cands = ([lab.strip()] if lab.strip() else []) + SCR.findall(re.sub(r'"\$G" = \S+', '', cmd))
    hit = gl = None
    for rx, keep, name, g in rules:
        x = next((c for c in cands if rx.search(c)), None)
        if x is None: continue
        if keep and edited(keep): hit = None; break
        hit = name or (s.split('|', 1)[0].strip() if k == 'rows' and '|' in s and s.split('|', 1)[0].strip().startswith('T:') else x); gl = g; break
    dec.append((hit, gl))
# L6 12 Dec v2 (keep-if-gated): a rule with keep-if-gated:<label> strips its step only when L9's signer says "no" for that exact label
# at this head (rr/gates34.py says -> signer_says_gated); "yes", "unknown", a bad head or a failed read KEEP it. One read per row.
need = sorted({g for x, g in dec if x and g})
says = {}
if need:
    try:
        if not re.fullmatch(r'[0-9a-f]{40}', h): raise ValueError('no 40-hex head')
        r = subprocess.run(['python3', E('L6_SAC_GATES34') or f'{rr}/gates34.py', 'says', p, h, *need], capture_output=True, text=True,
                           timeout=int(E('L6_SAC_GATED_TIMEOUT_S', '90')), stdin=subprocess.DEVNULL)
        if r.returncode != 0: raise ValueError(f'gates34 says rc={r.returncode}')
        for ln in r.stdout.splitlines():
            w = ln.split()
            if len(w) == 3 and w[0] == 'SAYS' and w[2] in ('yes', 'no', 'unknown'): says[w[1]] = w[2]
    except Exception as e:
        print(f'LOOKFAIL\tgated decide {type(e).__name__}: {str(e)[:80]}')
for x, g in dec:
    if x and g and says.get(g) != 'no': print(f'KG\t{x}\t{g}\t{says.get(g, "unknown")}'); continue
    print('K' if x is None else 'S\t' + x)
PY
)
  rc=$?
  [ $rc = 0 ] && [ -n "$out" ] || { echo "$(date -u +%FT%TZ) STRIP-LOOKFAIL pr=$p tag=$tag why=helper rc=$rc: nothing stripped" >> "$lg" 2>/dev/null; return 0; }
  case "$out" in KEEPALL*) return 0;; esac
  L6_SAC_STEPS=()
  while IFS= read -r l; do
    case "$l" in
      LOOKFAIL*) echo "$(date -u +%FT%TZ) STRIP-LOOKFAIL pr=$p tag=$tag why=${l#LOOKFAIL?}: keep-if-edits steps kept" >> "$lg" 2>/dev/null;;
      K) L6_SAC_STEPS+=("${1}"); shift;;
      KG$'\t'*) L6_SAC_STEPS+=("${1}"); shift; l=${l#KG?}
        echo "$(date -u +%FT%TZ) STRIP-KEPT-GATED ${l%%$'\t'*} $tag #$p head=${h:0:8} (signer_says_gated ${l##*$'\t'} for $(l=${l#*$'\t'}; echo "${l%%$'\t'*}"): per PR)" >> "$lg" 2>/dev/null;;
      S$'\t'*) echo "STRIPPED-AT-CUT ${l#S?} $tag #$p"; echo "$(date -u +%FT%TZ) STRIPPED-AT-CUT ${l#S?} $tag #$p head=${h:0:8}" >> "$lg" 2>/dev/null; shift;;
    esac
  done <<< "$out"
  if [ $# -gt 0 ]; then L6_SAC_STEPS+=("$@"); fi   # never drop a step the helper did not answer for
  if [ ${#L6_SAC_STEPS[@]} = 0 ]; then
    echo "STRIPPED-AT-CUT EMPTY $tag #$p ${h:0:8}: every step moved to the cut; nothing launched"
    echo "$(date -u +%FT%TZ) STRIPPED-AT-CUT EMPTY $tag #$p head=${h:0:8}" >> "$lg" 2>/dev/null; return 3
  fi
  return 0
}
