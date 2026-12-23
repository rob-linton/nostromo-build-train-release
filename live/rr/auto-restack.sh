#!/bin/bash
# auto-restack (L6 24 Dec 2026; design: the optimiser, build-train train/patches/auto-restack/README.md @ae97fc21;
# XO GO "build and install, with the observer's four bounds ... Install first"). One pass: for each ready PR whose ONLY
# refusal is an inherited red (R: reds shared by >=3 other PRs, not named by main's newest tip check), ask GitHub to merge
# current main into its branch (Update branch, merge method). No local clone, no force push, no waiver.
# Bounds (observer): (1) clean merges only (GitHub refuses a conflict / moved head: SKIP); (2) holds respected (rr/HOLD-<PR>.txt,
# hold/train-hold/merge-only-hold labels, re-checked just before the PUT); a clean main merge keeps CLEAN/YES carry;
# (3) once per change per main fix (stamp rr/auto-restack/<PR>-<cure sha8>: the newest main first-parent sha at which EVERY
#     red step label of the PR is green in a PR-less ended row or a main tip check; observer YES 24 Dec, was the newest GREEN
#     main tip check); (4) cost after the first hour
# (the optimiser reads rr/auto-restack.log + state.db rows at the new heads).
# Switches: rr/AUTO-RESTACK-OFF (off; re-checked before every merge), AUTO_RESTACK_DRY=1 (log DRY-RESTACK, no PUT, no stamp),
# AUTO_RESTACK_MAX (merges per pass, default 10). Receipts: rr/auto-restack.log. Owner L6.
set -u
RR=${AUTO_RESTACK_RR:-/var/tmp/example-lane/rr}
cd "$RR" || exit 1
LOG=$RR/auto-restack.log; ST=$RR/auto-restack; mkdir -p "$ST"
SIGNLOG=${AUTO_RESTACK_SIGNLOG:-/var/tmp/lane-nine/autosign-timer.log}
TCRUNS=${AUTO_RESTACK_TCRUNS:-/var/tmp/lane-nine/tipcheck/runs.jsonl}
ROWSDB=${AUTO_RESTACK_ROWSDB:-/home/reviewer/train-v3/state.db}
GITD=${AUTO_RESTACK_GITD:-/var/tmp/lane-nine/dryG.git}   # read-only: main's first-parent chain (no fetch, no ref write)
export GIT_OPTIONAL_LOCKS=0 GIT_ALTERNATE_OBJECT_DIRECTORIES=${AUTO_RESTACK_ALT:-/home/reviewer/src/sample_project/.git/objects:/home/reviewer/src/sample_project2/.git/objects:/home/reviewer/src/sample_project3/.git/objects:/home/reviewer/src/sample_project4/.git/objects:/home/reviewer/src/sample_project5/.git/objects:/home/reviewer/src/sample_project6/.git/objects}
MAX=${AUTO_RESTACK_MAX:-10}; DRY=${AUTO_RESTACK_DRY:-0}
REPO=ExampleOrg/sample_project
ts() { date -u +%FT%TZ; }
lg() { echo "$(ts) $*" >> "$LOG"; }
off() { [ -e "$RR/AUTO-RESTACK-OFF" ]; }
off && { lg "OFF (rr/AUTO-RESTACK-OFF): nothing done"; exit 0; }
exec 9>"$RR/.auto-restack.lock"
flock -n 9 || { lg "BUSY: another pass holds rr/.auto-restack.lock"; exit 0; }
[ "$DRY" = 1 ] && MODE=DRY || MODE=LIVE

T=$(mktemp -d /var/tmp/auto-restack.XXXXXX) || exit 1
trap 'rm -rf "$T"' EXIT
gh pr list -R $REPO --state open --limit 400 \
   --json number,headRefOid,isDraft,baseRefName,isCrossRepository,labels > "$T/prs.json" </dev/null 9>&- 2>"$T/gh.err" \
   || { lg "PASS-ABORT gh pr list failed: $(head -c 160 "$T/gh.err" | tr '\n' ' ')"; exit 0; }

MAIN=$(gh api repos/$REPO/git/ref/heads/main --jq .object.sha </dev/null 9>&- 2>/dev/null); MAIN8=${MAIN:0:8}
case $MAIN in [0-9a-f]*) ;; *) lg "PASS-ABORT could not read main's tip"; exit 0 ;; esac
# Planner (pure reads): prints "CAND <PR> <head40> <reds,> <cure40> <tc>" or "SKIP <PR> <why>" per open, non-draft, base-main PR.
python3 - "$T/prs.json" "$SIGNLOG" "$TCRUNS" "$RR" "$MAIN" "$ROWSDB" "$GITD" > "$T/plan" 2>"$T/plan.err" 9>&- <<'PY'
import json, os, re, subprocess, sys, time, datetime, sqlite3
prs_f, signlog, tcruns, rr, main_tip, rowsdb, gitd = sys.argv[1:8]
prs = json.load(open(prs_f))
head = {str(p['number']): p['headRefOid'] for p in prs}
HOLD_LABELS = {'hold', 'train-hold', 'merge-only-hold'}
# --- main gate: the newest main tip check with a verdict class; the key is the newest GREEN main tip (bound 3)
last = None; tcs = []
for l in open(tcruns, errors='replace'):
    try: d = json.loads(l)
    except Exception: continue
    if d.get('mode') != 'main' or d.get('class') not in ('GREEN', 'LINT-ONLY', 'RED'): continue
    last = d; tcs.append(d)
if last is None:
    print('ABORT no main tip-check verdict on record'); sys.exit(0)
def tc_reds(d):
    m = re.search(r' reds: (.*)$', d.get('verdict', ''))
    return re.findall(r'([A-Za-z0-9_.-]+)(?:\([^)]*\))?', m.group(1)) if (d['class'] != 'GREEN' and m) else []
tip_reds = tc_reds(last)
def tfam(t):
    if t.startswith('clippy'): return 'clippy'
    if 'chat' in t: return 'chat'
    if 'frontend' in t: return 'frontend'
    return 'other'
TF = {tfam(t) for t in tip_reds}
def sfam(lab):   # a PR step label -> families; conservative: unknown matches any non-clippy tip red
    l = lab.lower(); f = set()
    if 'clippy' in l: f.add('clippy')
    if 'chat' in l or l in ('t:analyze',) or 'routing' in l: f.add('chat')
    if 'frontend' in l or 'sentence-case-ratchet' in l: f.add('frontend')
    if l == 't:flutter-analyze': f |= {'chat', 'frontend'}
    return f or {'unknown'}
def named(lab):
    f = sfam(lab)
    if f & TF: return True
    if 'other' in TF and f != {'clippy'}: return True
    if 'unknown' in f and (TF - {'clippy'}): return True
    return False
tc = f"{last['class']}@{last['tip'][:8]}"
# --- cure evidence (bound 3, observer YES 24 Dec): main's first-parent chain, PR-less ended rows, main tip checks
def fp_chain(g, tip):
    r = subprocess.run(['git', '-C', g, 'rev-list', '--first-parent', '-n', '4000', tip], capture_output=True, text=True)
    return r.stdout.split() if r.returncode == 0 else []
chain = fp_chain(gitd, main_tip)
if not chain:   # main's tip not in the read-only store yet: fall back to the tip check's own ref (older, never newer)
    chain = fp_chain(gitd, 'refs/l9/tc2/main')
if not chain:
    print('ABORT main first-parent chain unreadable'); sys.exit(0)
pos = {s_: i for i, s_ in enumerate(chain)}   # 0 = newest
def tc_green_labels(run_reds):
    """Families a main tip check shows green: the tip check runs chat, frontend and clippy tiers; any 'other' red, or an
    unparsed red, credits nothing (conservative)."""
    fams = {tfam(t) for t in run_reds}
    if 'other' in fams: return set()
    return {'chat', 'frontend', 'clippy'} - fams
def green_evidence(rows, tcruns_):
    """sha40 -> (set of exact row labels at rc 0, set of tip-check families green). Pure."""
    ev = {}
    for sha, steps in rows:
        try: st = json.loads(steps or '[]')
        except Exception: continue
        for rc, lab in st:
            if rc == 0 and 'RED' not in lab: ev.setdefault(sha, (set(), set()))[0].add(lab)
    for d in tcruns_:
        ev.setdefault(d['tip'], (set(), set()))[1].update(tc_green_labels(tc_reds(d)))
    return ev
def green_at(lab, e):
    labs, fams = e
    if lab in labs: return True
    f = sfam(lab)
    return 'unknown' not in f and bool(f) and f <= fams
def cure_of(labs, ev, pos_):
    """(cure40 or None, why). The newest main first-parent sha at which every label is green. Pure."""
    best = None
    for sha, e in ev.items():
        if sha not in pos_: continue
        if all(green_at(l, e) for l in labs) and (best is None or pos_[sha] < pos_[best]): best = sha
    if best: return best, ''
    miss = [l for l in labs if not any(sha in pos_ and green_at(l, e) for sha, e in ev.items())]
    return None, (f'no main row shows {",".join(miss)} green' if miss else f'no single main sha shows all of {",".join(labs)} green')
try:
    db = sqlite3.connect(f'file:{rowsdb}?mode=ro', uri=True)
    rws = list(db.execute("select sha, steps from rows where pr is null and state='ended' and ended_at > ?", (time.time() - 72 * 3600,)))
except Exception as e_:
    print(f'ABORT rows DB unreadable ({type(e_).__name__})'); sys.exit(0)
EV = green_evidence(rws, tcs)
# --- signer blocks from rounds in the last 24 h (byte offset of the first such round header)
cut = (datetime.datetime.utcnow() - datetime.timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%SZ')
off = 0
g = subprocess.run(['grep', '-b', '-E', r'^== [0-9TZ:-]+ round ', signlog], capture_output=True, text=True).stdout
for ln in g.splitlines():
    o, _, rest = ln.partition(':')
    if rest[3:23] >= cut: off = int(o); break
else:
    print('ABORT no signer round in 24 h'); sys.exit(0)
newest = {}   # pr -> (verdict words, reason lines) for its newest block AT ITS CURRENT HEAD
BL = re.compile(r'^#([0-9]+) ([0-9a-f]{8}) base=(\S+) (.*)$')
with open(signlog, 'rb') as f:
    f.seek(off)
    cur = None
    for raw in f:
        line = raw.decode('utf-8', 'replace').rstrip('\n')
        mb = BL.match(line)
        if mb:
            p, s8, base, words = mb.groups()
            cur = None
            if head.get(p, '')[:8] == s8:
                cur = {'base': base, 'words': words, 'lines': []}; newest[p] = cur
            continue
        if cur is not None and line.startswith('   '): cur['lines'].append(line.strip()); continue
        if not line.startswith('   '): cur = None
RS = re.compile(r'^([A-Z]): (.*)$'); RED = re.compile(r'^R: (T:\S+) newest rc=([0-9]+)\b')
def reds_of(b):
    """(only_r, labels, why): only R: reds with rc!=0 and nothing else that refuses."""
    rs = [l for l in b['lines'] if RS.match(l) and not l.startswith('S: ')]
    if any(l.startswith('FEATURE-GATE-MISSING') for l in b['lines']): return False, [], 'FEATURE-GATE-MISSING line'
    if not rs: return False, [], 'no reasons on record'
    if len(rs) >= 8: return False, [], f'{len(rs)} reasons shown (printer cap 8: cannot see them all)'
    labs = []
    for l in rs:
        if l.startswith('R: still running'): return False, [], 'a row still running'
        mr = RED.match(l)
        if not mr: return False, [], 'not only-R: ' + l[:90]
        if int(mr.group(2)) == 0: return False, [], 'rc 0 reason: ' + l[:90]
        labs.append(mr.group(1))
    return True, sorted(set(labs)), ''
redset = {}
for p, b in newest.items():
    ok, labs, _ = reds_of(b)
    for l in [mr.group(1) for mr in (RED.match(x) for x in b['lines']) if mr and int(mr.group(2)) != 0]:
        redset.setdefault(l, set()).add(p)
for pr in sorted(prs, key=lambda x: x['number']):
    p = str(pr['number'])
    if pr['isDraft'] or pr['baseRefName'] != 'main': continue
    if pr['isCrossRepository']: print(f'SKIP {p} fork head (not in {"ExampleOrg/sample_project"})'); continue
    if os.path.exists(f'{rr}/HOLD-{p}.txt'): print(f'SKIP {p} held (rr/HOLD-{p}.txt)'); continue
    hl = HOLD_LABELS & {l['name'] for l in pr['labels']}
    if hl: print(f'SKIP {p} held (label {",".join(sorted(hl))})'); continue
    b = newest.get(p)
    if b is None: print(f'SKIP {p} no signer verdict at head {pr["headRefOid"][:8]} in 24 h'); continue
    if 'SKIPPED-CONFLICTING' in b['words']: print(f'SKIP {p} conflicting with main (signer)'); continue
    if not b['words'].startswith('REFUSE'): print(f'SKIP {p} verdict {b["words"].split()[0]}'); continue
    ok, labs, why = reds_of(b)
    if not ok: print(f'SKIP {p} {why}'); continue
    uns = [l for l in labs if len(redset.get(l, set()) - {p}) < 3]
    if uns: print(f'SKIP {p} unshared red {",".join(uns)} (own red: left to its lane)'); continue
    nm = [l for l in labs if named(l)]
    if nm: print(f'SKIP {p} main red names {",".join(nm)} (tip check {tc}: {" ".join(tip_reds)[:80]})'); continue
    cure, cw = cure_of(labs, EV, pos)
    if not cure: print(f'SKIP {p} {cw}'); continue
    print(f'CAND {p} {pr["headRefOid"]} {",".join(labs)} {cure} {tc}')
PY
if [ ! -s "$T/plan" ]; then lg "PASS-ABORT planner gave nothing: $(head -c 200 "$T/plan.err" | tr '\n' ' ')"; exit 0; fi
if grep -q '^ABORT' "$T/plan"; then lg "PASS-ABORT $(grep -m1 '^ABORT' "$T/plan")"; exit 0; fi

n=0; c=0; s=0
while read -r kind P rest <&3; do
  if [ "$kind" = SKIP ]; then lg "SKIP #$P $rest"; s=$((s+1)); continue; fi
  read -r H REDS CURE TC <<<"$rest"; c=$((c+1)); KEY=${CURE:0:8}
  if [ $n -ge "$MAX" ]; then lg "SKIP #$P cap ($MAX this pass)"; continue; fi
  if [ -e "$ST/$P-$KEY" ]; then lg "SKIP #$P done for this fix (stamp auto-restack/$P-$KEY)"; continue; fi
  behind=$(gh api "repos/$REPO/compare/main...$H" --jq .behind_by </dev/null 9>&- 2>/dev/null)
  case $behind in ''|*[!0-9]*) lg "SKIP #$P compare failed"; continue ;; esac
  if [ "$behind" -eq 0 ]; then lg "SKIP #$P not behind main (reds=$REDS)"; continue; fi
  hc=$(gh api "repos/$REPO/compare/$CURE...$H" --jq .behind_by </dev/null 9>&- 2>/dev/null)
  case $hc in ''|*[!0-9]*) lg "SKIP #$P compare to cure ${CURE:0:8} failed"; continue ;; esac
  if [ "$hc" -eq 0 ]; then lg "SKIP #$P already contains the cure ${CURE:0:8} (its reds are its own; reds=$REDS)"; continue; fi
  # bound 2: re-check the switch and the holds just before the merge
  if off; then lg "OFF mid-pass (rr/AUTO-RESTACK-OFF): stopped before #$P"; break; fi
  if [ -e "$RR/HOLD-$P.txt" ]; then lg "SKIP #$P held (rr/HOLD-$P.txt, re-check)"; continue; fi
  live=$(gh pr view "$P" -R $REPO --json headRefOid,isDraft,state,baseRefName,labels \
     --jq '[.headRefOid,(.isDraft|tostring),.state,.baseRefName,([.labels[].name]|join(","))]|@tsv' </dev/null 9>&- 2>/dev/null)
  IFS=$'\t' read -r lh ld lst lb ll <<<"$live"
  if [ "$lh" != "$H" ] || [ "$ld" != false ] || [ "$lst" != OPEN ] || [ "$lb" != main ]; then
    lg "SKIP #$P moved before merge (head ${lh:0:8} draft=$ld state=$lst base=$lb)"; continue; fi
  case ",$ll," in *,hold,*|*,train-hold,*|*,merge-only-hold,*) lg "SKIP #$P held (label, re-check)"; continue ;; esac
  if [ "$MODE" = DRY ]; then lg "DRY-RESTACK #$P ${H:0:8} behind=$behind reds=$REDS main=$MAIN8 key=$KEY tc=$TC"; n=$((n+1)); continue; fi
  out=$(gh api -X PUT "repos/$REPO/pulls/$P/update-branch" -f expected_head_sha="$H" </dev/null 9>&- 2>&1); rc=$?
  if [ $rc -ne 0 ]; then lg "SKIP #$P update-branch refused (clean merges only): $(echo "$out" | tr '\n' ' ' | cut -c1-180)"; continue; fi
  echo "$(ts) $H reds=$REDS main=$MAIN8 tc=$TC" > "$ST/$P-$KEY"
  sleep 5
  new=$(gh pr view "$P" -R $REPO --json headRefOid --jq .headRefOid </dev/null 9>&- 2>/dev/null)
  [ -n "$new" ] && [ "$new" != "$H" ] && new8=${new:0:8} || new8=pending
  lg "RESTACK #$P ${H:0:8} -> $new8 reds=$REDS main=$MAIN8 key=$KEY tc=$TC"
  n=$((n+1)); sleep 5
done 3< "$T/plan"
lg "PASS $MODE cand=$c merged=$n skipped=$s max=$MAX main=$MAIN8"
