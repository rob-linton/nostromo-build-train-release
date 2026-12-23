#!/bin/bash
# auto-restack (L6 24 Dec 2026; design: the optimiser, build-train train/patches/auto-restack/README.md @ae97fc21;
# XO GO "build and install, with the observer's four bounds ... Install first"). One pass: for each ready PR whose ONLY
# refusal is an inherited red (R: reds shared by >=3 other PRs, not named by main's newest tip check), ask GitHub to merge
# current main into its branch (Update branch, merge method). No local clone, no force push, no waiver.
# Bounds (observer): (1) clean merges only (GitHub refuses a conflict / moved head: SKIP); (2) holds respected (rr/HOLD-<PR>.txt,
# hold/train-hold/merge-only-hold labels, re-checked just before the PUT); a clean main merge keeps CLEAN/YES carry;
# (3) once per change per main fix (stamp rr/auto-restack/<PR>-<last GREEN main tip-check sha8>); (4) cost after the first hour
# (the optimiser reads rr/auto-restack.log + state.db rows at the new heads).
# Switches: rr/AUTO-RESTACK-OFF (off; re-checked before every merge), AUTO_RESTACK_DRY=1 (log DRY-RESTACK, no PUT, no stamp),
# AUTO_RESTACK_MAX (merges per pass, default 10). Receipts: rr/auto-restack.log. Owner L6.
set -u
RR=${AUTO_RESTACK_RR:-/var/tmp/example-lane/rr}
cd "$RR" || exit 1
LOG=$RR/auto-restack.log; ST=$RR/auto-restack; mkdir -p "$ST"
SIGNLOG=${AUTO_RESTACK_SIGNLOG:-/var/tmp/lane-nine/autosign-timer.log}
TCRUNS=${AUTO_RESTACK_TCRUNS:-/var/tmp/lane-nine/tipcheck/runs.jsonl}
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

# Planner (pure reads): prints "CAND <PR> <head40> <reds,> <key8> <tc>" or "SKIP <PR> <why>" per open, non-draft, base-main PR.
python3 - "$T/prs.json" "$SIGNLOG" "$TCRUNS" "$RR" > "$T/plan" 2>"$T/plan.err" 9>&- <<'PY'
import json, os, re, subprocess, sys, time, datetime
prs_f, signlog, tcruns, rr = sys.argv[1:5]
prs = json.load(open(prs_f))
head = {str(p['number']): p['headRefOid'] for p in prs}
HOLD_LABELS = {'hold', 'train-hold', 'merge-only-hold'}
# --- main gate: the newest main tip check with a verdict class; the key is the newest GREEN main tip (bound 3)
last = None; green = None
for l in open(tcruns, errors='replace'):
    try: d = json.loads(l)
    except Exception: continue
    if d.get('mode') != 'main' or d.get('class') not in ('GREEN', 'LINT-ONLY', 'RED'): continue
    last = d
    if d.get('class') == 'GREEN': green = d
if last is None or green is None:
    print('ABORT no main tip-check verdict / no GREEN main tip check on record'); sys.exit(0)
key = green['tip'][:8]
m = re.search(r' reds: (.*)$', last.get('verdict', ''))
tip_reds = re.findall(r'([A-Za-z0-9_.-]+)(?:\([^)]*\))?', m.group(1)) if (last['class'] != 'GREEN' and m) else []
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
    print(f'CAND {p} {pr["headRefOid"]} {",".join(labs)} {key} {tc}')
PY
if [ ! -s "$T/plan" ]; then lg "PASS-ABORT planner gave nothing: $(head -c 200 "$T/plan.err" | tr '\n' ' ')"; exit 0; fi
if grep -q '^ABORT' "$T/plan"; then lg "PASS-ABORT $(grep -m1 '^ABORT' "$T/plan")"; exit 0; fi

MAIN=$(gh api repos/$REPO/git/ref/heads/main --jq .object.sha </dev/null 9>&- 2>/dev/null); MAIN8=${MAIN:0:8}
n=0; c=0; s=0
while read -r kind P rest <&3; do
  if [ "$kind" = SKIP ]; then lg "SKIP #$P $rest"; s=$((s+1)); continue; fi
  read -r H REDS KEY TC <<<"$rest"; c=$((c+1))
  if [ $n -ge "$MAX" ]; then lg "SKIP #$P cap ($MAX this pass)"; continue; fi
  if [ -e "$ST/$P-$KEY" ]; then lg "SKIP #$P done for this fix (stamp auto-restack/$P-$KEY)"; continue; fi
  behind=$(gh api "repos/$REPO/compare/main...$H" --jq .behind_by </dev/null 9>&- 2>/dev/null)
  case $behind in ''|*[!0-9]*) lg "SKIP #$P compare failed"; continue ;; esac
  if [ "$behind" -eq 0 ]; then lg "SKIP #$P not behind main (reds=$REDS)"; continue; fi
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
