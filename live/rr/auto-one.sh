#!/bin/bash
# auto-one.sh (NEW; installs as rr/auto-one.sh). L6 12 Dec (optimiser and Captain throughput order via L6: AUTO l6one for every
# ready PR head, no hand step; Captain ONE BUILD PER PR HEAD). Usage:
#   auto-one.sh --sweep                 every open, ready (non-draft) FLEET PR on main or integration/ExampleOrg-agents, at its current
#                                       head (one gh pr list); at most AUTOONE_MAX_PER_SWEEP (12; was 4, optimiser PR-hour cut 12 Dec) new placements per sweep
#   auto-one.sh <PR> <head40> <base>    one head
# Called by autocover.sh at the end of each pass (detached, one at a time, every AUTOONE_EVERY_S, 300 s). Kill switch rr/AUTO-ONE-OFF.
# AUTO_ONE_DRY=1: decide and print the row, place nothing, write no marker.
#
# The row: l6one<PR> through /tmp/lane_six/queue-X-l1-rows-run.sh (its own rule-4 budget, rule-2 and HEADGATE guards apply), steps in order:
#   (a) T:rustfmt|cargo fmt --all -- --check                            when any .rs file changed (the signer's bare literal)
#   (b) T:flutter-analyze, the exact literal in autosign-l9.py CI_SUB_STEPS   when a frontend/ .dart or pubspec file changed
#   (c) T:frontend-unit (the s-feu form: cd ../frontend, flutter test)   when anything under frontend/ changed
#   (d) the named tests per changed crate: L9's rowsets <PR>-<h4>.named for THIS head when it exists, else rr/named-cover.py
#       (its Rust lines); T:clippy-* lines are left out while rr/CLIPPY-AT-CUT exists (the cut lints the workspace)
#   (e) chat/ changed: T:analyze (the s-ch15450 chat form) + named-cover.py's T:chat-named-tests line
# The gate row is NOT placed here: autocover's own one-row cover (cover<PR>one, COVER-ONE-ROW) already runs the head's per-PR gates
# after the GATES34 filters, so a separate l6ong would be a third row. Two rows per head at most: l6one + cover<PR>one.
# Guards, each a logged SKIP with its reason (rr/auto-one.log; a reason is logged once per head until it changes):
#   guest_gate.py not FLEET or GUEST (DENY / UNKNOWN); draft; base not main or integration/ExampleOrg-agents; a marker for this head
#   (placed once, never twice); /tmp/lane_six/live-dup-check.sh <h8> shows a LIVE hand launcher with this head, or an l6one<PR> record;
#   over budget (rr/overbudget.sh, rule 4); no step missing (COVERAGE below: only what the head's launched rows lack is placed).
# In plain English: every ready pull request gets its own test row automatically, once per pushed commit, without a person placing it.
# v9 (L6 13 Dec, STAGED; optimiser spec, five items + one cargo shape per row kind). AUTOONE_V9=0 = v8 exactly; rr/AUTO-ONE-OFF stops all.
#   (1) After the v8 guards, ONE read of the signer's COMPLETE reasons for this head (why_read: the signer's own back-test grade,
#       `<PR>:<head40> --json`, run the way its whole_crate_view runs it: private refs/l9wc/, no writer script, no FETCH_HEAD; every
#       why[] line, its GATE-PER-PR notes and its FEATURE-GATE-MISSING rows). v9_plan maps every reason to at most ONE test row
#       (l6one<PR>: the v8 steps + a gated-rows.tsv step per "G: gated row <label> ... (missing)" and per FEATURE-GATE row
#       (featgate-rows.py), + a named-cover line per "T: unit <crate>" no step carries) and ONE gate row (cover<PR>one through
#       rr/queue-X-coversplit.sh, autocover's own one-row form and per-PR lock: every "A: arm bad <g> rc=NOT-RUN", "A: arm CB <g>",
#       "N: NOT-ARM gate <g>", "gate=<tok>" and XO-REQUIRE script). A reason no row can clear is one NOTE line. A read that fails
#       (LOOK fail) = v8 behaviour for this head, logged WHY-UNREAD.
#   (2) No named-cover line for a crate a launch record at this head already tests (a cargo test -p <crate> step), or that a step
#       of this row already tests: per crate, not per head.
#   (3) Each row is put through the real strip first (rr/headgate.sh l6_strip_at_cut, log /dev/null): a row the strip would empty
#       is not placed (SKIP ... STRIP-EMPTY-PREDICTED), so no slot is picked for "STRIPPED-AT-CUT EMPTY".
#   (4) A gate the signer requires per PR at this head (GATE-PER-PR kept, or still named by an A/N/gate=/XO-REQUIRE reason) is
#       never stripped from auto-one's rows: its moved-to-cut rule lines are left out of a per-head copy of the list
#       (launch/.autoone-sac-<PR>-<h8>.txt), passed as L6_SAC_LIST (the strip's own list override) to both rows.
#   (5) READY: a PR that was a draft at the previous sweep (launch/.autoone-drafts.prev) goes first in this sweep, ahead of the
#       cap; with no arm result yet ("A: no arm result"), its kept gates go into the gate row then, not after the arm.
#   Shapes (optimiser 13 Dec): the row's named steps "( @TL@ cargo test --locked --no-fail-fast -p <pkg> [--features F] --test ..
#       -- --test-threads=1 )" of one package and one feature set become ONE cargo call (AUTOONE_MERGE_SHAPES=1 = on; DEFAULT OFF, observer 13 Dec Q6). Never merged:
#       different packages or features (that changes what the tests compile with), --lib/filter steps, gated-label steps.
set -u; RR=${AUTOONE_RR:-/var/tmp/example-lane/rr}; G=${AUTOONE_GIT:-/home/reviewer/src/sample_project6}; LOG=${AUTOONE_LOG:-$RR/auto-one.log}
ROWS=${AUTOONE_ROWS:-/tmp/lane_six/queue-X-l1-rows-run.sh}; DUPCHK=${AUTOONE_DUPCHK:-/tmp/lane_six/live-dup-check.sh}; RS=${AUTOONE_ROWSETS:-/var/tmp/lane-nine/rowsets-1937}
SIGNER=${AUTOONE_SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; DRY=${AUTO_ONE_DRY:-0}; now=$(date -u +%FT%TZ)
lg() { echo "$now $*" >> "$LOG"; [ "$DRY" = 1 ] && echo "$*"; return 0; }
skip() { local p=$1 h8=$2 m; shift 2; m="$RR/launch/.autoone-skip-$p-$h8"
  if [ "$DRY" = 1 ] || [ "$(cat "$m" 2>/dev/null)" != "$*" ]; then lg "SKIP #$p $h8 $*"; [ "$DRY" = 1 ] || echo "$*" > "$m"; fi; return 1; }
[ -e "${AUTOONE_OFF:-$RR/AUTO-ONE-OFF}" ] && { lg "AUTO-ONE-OFF: nothing placed (rr/AUTO-ONE-OFF exists)"; exit 0; }
# L6 12 Dec (coordinator 08:5xZ, AUTO-ONE v6): T:frontend-unit is read at run time from /tmp/lane_six/s-feu.txt (AUTOONE_FEU_FILE), the one
# source of truth: L6's form prints the failing test names ([E] lines + 25 lines after each) and exits with flutter's rc, where a bare
# "| tail -n 60" hid them. A missing file, or one with no T:frontend-unit| line, falls back to the old literal below. Label kept (coverage).
FEU=$(grep -a -m1 '^T:frontend-unit|' "${AUTOONE_FEU_FILE:-/tmp/lane_six/s-feu.txt}" 2>/dev/null) || \
FEU="T:frontend-unit|bash -o pipefail -c 'export PATH=\$HOME/opt/node-v24.22.3/bin:\$HOME/flutter/bin:\$PATH; cd ../frontend && flutter pub get > /dev/null || exit 9; flutter test 2>&1 | tail -n 60'"
CHA="T:analyze|bash -o pipefail -c 'export PATH=\$HOME/opt/node-v24.22.3/bin:\$HOME/flutter/bin:\$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null && flutter analyze --no-fatal-infos lib test 2>&1 | tail -n 15'"
# (b) the signer's own literal, read from its source (no copy to drift)
# v10 (L6 12 Dec, optimiser via coordinator): T:flutter-analyze is /tmp/lane_six/s-ci-rffa.txt line 2 (AUTOONE_RFFA_FILE), and it must equal
# "T:flutter-analyze|" + the signer's CI_SUB_STEPS literal; any difference or a missing file prints nothing (the head then SKIPs).
fa_literal() { python3 -I - "$SIGNER" "${AUTOONE_RFFA_FILE:-/tmp/lane_six/s-ci-rffa.txt}" <<'PY' 2>/dev/null
import ast, sys
sig = None
for n in ast.walk(ast.parse(open(sys.argv[1]).read())):
    if isinstance(n, ast.Assign) and any(getattr(t, 'id', None) == 'CI_SUB_STEPS' for t in n.targets):
        sig = 'T:flutter-analyze|' + ast.literal_eval(n.value)['T:flutter-analyze']; break
L = open(sys.argv[2]).read().split('\n')
if len(L) > 1 and sig and L[1] == sig:
    print(L[1])
PY
}
# v10: which CI contexts the change needs, by the poster's own path filters (ci-status-post.py:23-24, = main ci.yml :163 Rust and
# :176 Dart). Read at run time from the poster's source (ast, never executed); the copy below is the fallback, byte-exact, and
# test-autoone-v4.sh fails if it drifts from the poster. stdin: the changed paths; prints "rust=0|1 dart=0|1 src=poster|copy".
ci_need() { python3 -I -c '
import ast, re, sys
R = {"RUST_RE": r"""(\.rs$|(^|/)Cargo\.(toml|lock)$|^rust-toolchain|^backend/|^\.github/workflows/ci\.yml$|^scripts/check-test-lane-coverage\.py$)""",
     "DART_RE": r"""(\.dart$|(^|/)pubspec\.(yaml|lock)$|^frontend/|^packages/|(^|/)analysis_options\.ya?ml$|^\.github/workflows/ci\.yml$)"""}
src = "copy"
try:
    got = {}
    for n in ast.walk(ast.parse(open(sys.argv[1]).read())):
        if (isinstance(n, ast.Assign) and len(n.targets) == 1 and getattr(n.targets[0], "id", None) in R and isinstance(n.value, ast.Call)
                and n.value.args and isinstance(n.value.args[0], ast.Constant) and isinstance(n.value.args[0].value, str)):
            got[n.targets[0].id] = n.value.args[0].value
    if set(got) == set(R):
        R, src = got, "poster"
except Exception:
    pass
fl = [l for l in sys.stdin.read().split("\n") if l]
rust = any(re.search(R["RUST_RE"], f) for f in fl); dart = any(re.search(R["DART_RE"], f) for f in fl)
print("rust=%d dart=%d src=%s" % (rust, dart, src))' "${AUTOONE_POSTER:-/home/reviewer/src/build-train/train/bin/ci-status-post.py}"; }
steps() {  # steps <PR> <head40> <base-ref>: the l6one steps, one per line (empty = none)
  local p=$1 H=$2 b=$3 mb fl nf nc
  mb=$(git -C "$G" merge-base "$b" "$H" 2>/dev/null) || return 2
  fl=$(git -C "$G" diff --name-only "$mb" "$H" 2>/dev/null) || return 2
  hv() { [[ " ${AUTOONE_HAVE:-} " == *" $1 "* ]]; }
  cn=$(ci_need <<< "$fl")   # v10: the poster's RUST_RE / DART_RE decide (v5-v9 used .rs only and frontend/*.dart|pubspec only)
  [[ " $cn " == *" rust=1 "* ]] && ! hv rustfmt && echo "T:rustfmt|cargo fmt --all -- --check"
  if [[ " $cn " == *" dart=1 "* ]] && ! hv flutter-analyze; then x=$(fa_literal); [ -n "$x" ] && echo "$x" || echo "AUTOONE-ERROR T:flutter-analyze: /tmp/lane_six/s-ci-rffa.txt line 2 missing or not the signer's CI_SUB_STEPS literal"; fi
  [[ " $cn " == *" rust="* ]] || echo "AUTOONE-ERROR could not classify the changed paths (ci_need gave: ${cn:-nothing})"
  grep -q '^frontend/' <<< "$fl" && ! hv frontend-unit && echo "$FEU"
  nc=; hv named || nc=$(NAMED_COVER_LOG=${NAMED_COVER_LOG:-/dev/null} timeout 300 python3 -I "$RR/named-cover.py" "$p" "$H" "$b" 2>/dev/null)
  nf="$RS/$p-${H:0:4}.named"
  if hv named; then :
  elif [ -s "$nf" ]; then grep -E '^T:' "$nf" | { if [ -e "${CLIPPY_AT_CUT_FILE:-$RR/CLIPPY-AT-CUT}" ]; then grep -v '^T:clippy-'; else cat; fi; } | grep -vE '^T:(frontend|chat)-named-tests\|'
  else grep -E '^T:' <<< "$nc" | grep -vE '^T:(frontend|chat)-named-tests\|'; fi
  if grep -q '^chat/' <<< "$fl"; then hv analyze || echo "$CHA"; grep -E '^T:chat-named-tests\|' <<< "$nc"; fi
  return 0; }
# ---- v9 (STAGED) ------------------------------------------------------------------------------------------------------------
# why_read <PR> <head40>: the signer's own grade of this head, every reason. Lines: "LOOK ok|fail <why>", "WHY <reason>" (all of
# why[], in order), "KEPT <gate> <why>" (its GATE-PER-PR notes), "FGM <json>" (its fgmissing rows). AUTOONE_WHY_CMD (tests) replaces it.
why_read() {
  if [ -n "${AUTOONE_WHY_CMD:-}" ]; then timeout "${AUTOONE_WHY_TIMEOUT_S:-300}" $AUTOONE_WHY_CMD "$1" "$2" 2>/dev/null </dev/null; return; fi
  timeout "${AUTOONE_WHY_TIMEOUT_S:-300}" python3 -I - "$SIGNER" "$1" "$2" 2>/dev/null </dev/null 7>&- 8>&- <<'PY'
import contextlib, importlib.util, io, json, re, sys
path, p, H = sys.argv[1:4]; argv = sys.argv
def done(*l): print('\n'.join(l)); sys.exit(0)
try:   # as wholecrate-due.py loads it: the signer's top level must not read our arguments
    sys.argv = ['x']; sp = importlib.util.spec_from_file_location('autosign', path); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
except BaseException as e: done(f'LOOK fail the signer could not be loaded ({type(e).__name__})')
priv = getattr(m, '_wc_private_sh', None)
if not callable(priv) or not callable(getattr(m, 'main', None)) or not callable(getattr(m, 'sh', None)): done('LOOK fail the signer has no _wc_private_sh/main/sh')
refused, reused, buf, real = [], [], io.StringIO(), m.sh
try:   # = whole_crate_view: back-test grade, refs/l9wc/, no FETCH_HEAD, a writer script refused
    sys.argv = ['autosign-l9', f'{p}:{H}', '--json']; m.sh = priv(real, refused, reused, p, H)
    with contextlib.redirect_stdout(buf): m.main()
except SystemExit: pass
except BaseException as e: done(f'LOOK fail the grade raised {type(e).__name__}')
finally: m.sh = real; sys.argv = argv
t = buf.getvalue(); i = t.find('{')
try: r = json.JSONDecoder().raw_decode(t[i:])[0].get(p) if i >= 0 else None
except (ValueError, AttributeError): r = None
if refused: done('LOOK fail a writer was needed: ' + '; '.join(x[:80] for x in refused[:2]))
if not isinstance(r, dict) or r.get('head') != H or 'verdict' not in r: done('LOOK fail no grade of this head in the output')
o = [f"LOOK ok verdict={r['verdict']} reasons={len(r.get('why') or [])}"]
o += ['WHY ' + ' '.join(str(w).split()) for w in r.get('why') or []]
for x in r.get('ignored') or []:
    k = re.match(r'GATE-PER-PR: (\S+) kept: (.*)', str(x))
    if k: o.append(f'KEPT {k.group(1)} ' + ' '.join(k.group(2).split()))
o += ['FGM ' + json.dumps(x, sort_keys=True) for x in r.get('fgmissing') or [] if isinstance(x, dict)]
done(*o)
PY
}
# cv9 <PR> <h8> <head40>: what the launch records at this head carry, per item (v8's CV reads labels only): "LAB <label>" (every
# T:<label>| step), "TOK <scripts/... token>" (gaterow tokens), "CRATE <pkg>" (a cargo test step with -p <pkg>), "NCRATE <pkg>" (the
# same in a -named/-lib step or a named row: cover<PR>g1281, l6one<PR>, l6nr<PR>; item 2), "UNREADABLE <file>".
cv9() { python3 -I - "$RR/launch" "$2" "$3" "$1" <<'PY' 2>/dev/null
import glob, json, os, re, shlex, sys
d, h8, H, p = sys.argv[1:5]
for f in sorted(glob.glob(os.path.join(d, '*-' + h8 + '-*.json'))):
    try: r = json.load(open(f)); toks = shlex.split(r.get('args') or '') if r.get('sha') == H else []
    except Exception: print('UNREADABLE ' + os.path.basename(f)); continue
    if r.get('sha') != H: continue
    for t in toks:
        if t.startswith('T:') and '|' in t:
            lab, cmd = t[2:].split('|', 1); print('LAB ' + lab)
            if re.search(r'\bcargo\s+(test|nextest)\b', cmd):
                for c in re.findall(r'(?:^|\s)-p\s+([A-Za-z0-9_.-]+)', cmd):
                    print('CRATE ' + c)
                    b = os.path.basename(f)
                    if lab.endswith(('-named', '-lib')) or b.startswith(('cover' + p + 'g1281-', 'l6one' + p, 'l6nr' + p)): print('NCRATE ' + c)
        else:
            for w in t.split():
                if w.startswith('scripts/'): print('TOK ' + w)
    gl = (r.get('env') or {}).get('L6_GATED_ONLY') if isinstance(r.get('env'), dict) else None
    if gl: print('LAB ' + re.sub(r'^\^?T:', '', gl).replace('\\', '').rstrip('$'))
PY
}
# v9_plan <PR> <head40> <base-ref> <h8> <whyfile> <carryfile> <stepsfile>: prints "STEP <step>" (the test row, in order), "GATE <token>"
# (the gate row), "KEEP <gate>" (gates the signer requires per PR here), "SAC <file> <n>" (the per-head strip list, item 4), "NOTE <text>".
v9_plan() { FA9=$(fa_literal) FEU9="$FEU" CHA9="$CHA" python3 -I - "$@" "$RR" "$G" <<'PY' 2>&1
import hashlib, json, os, re, subprocess, sys
p, H, B, h8, wf, cf, sf, RR, G = sys.argv[1:10]; E = os.environ.get
why, kept, fgm = [], {}, []
for l in open(wf).read().split('\n'):
    if l.startswith('WHY '): why.append(l[4:])
    elif l.startswith('KEPT '): g, _, w = l[5:].partition(' '); kept[g] = w
    elif l.startswith('FGM '):
        try: fgm.append(json.loads(l[4:]))
        except ValueError: pass
lab, tok, crate, ncrate = set(), set(), set(), set()
for l in open(cf).read().split('\n'):
    k, _, v = l.partition(' ')
    if k == 'LAB': lab.add(v)
    elif k == 'TOK': tok.add(v)
    elif k == 'CRATE': crate.add(v)
    elif k == 'NCRATE': ncrate.add(v)
S = [l for l in open(sf).read().split('\n') if l]
out, notes = [], []
def note(x): notes.append(x)
def run(cmd, t=300):
    try: return subprocess.run(cmd, capture_output=True, text=True, timeout=t, stdin=subprocess.DEVNULL).stdout
    except Exception as e: note(f'{os.path.basename(cmd[1]) if len(cmd) > 1 else cmd[0]} could not run ({type(e).__name__})'); return ''
def slab(s): return s.split('|', 1)[0][2:] if s.startswith('T:') and '|' in s else ''
def pkgs(s): return set(re.findall(r'(?:^|\s)-p\s+([A-Za-z0-9_.-]+)', s.split('|', 1)[1])) if '|' in s and re.search(r'\bcargo\s+(test|nextest)\b', s) else set()
def have_lab(l): return l in lab or any(slab(s) == l for s in S)
def crate_tested(c): return c in crate or any(c in pkgs(s) for s in S)
# gated-rows.tsv: label -> command ($TL becomes the rows-run placeholder @TL@)
GR = {}
try:
    for l in open(E('AUTOONE_GATED_TSV') or f'{RR}/gated-rows.tsv'):
        c = l.rstrip('\n').split('\t')
        if not l.startswith('#') and len(c) >= 3 and c[1].strip(): GR[c[1].strip()] = c[2].strip()
except OSError: note('gated-rows.tsv unreadable: no gated step')
def gated(label, why_):
    if have_lab(label): note(f'{why_}: T:{label} is carried at this head or in this row'); return
    if label not in GR: note(f'{why_}: T:{label} is not in gated-rows.tsv (hand row)'); return
    S.append(f'T:{label}|( ' + GR[label].replace('$TL', '@TL@') + ' )')
# (2) named-cover, read once, only when a unit reason needs it
NC = None
def nc_lines():
    global NC
    if NC is None:
        cmd = (E('AUTOONE_NAMED_COVER') or f'python3 -I {RR}/named-cover.py').split() + [p, H, B]
        NC = [l for l in run(cmd).split('\n') if l.startswith('T:')]
    return NC
# gate tokens: the arm's own (armcover-list.py, args kept), else the head's local-gates.tsv row when there is exactly one
AC = None
def arm_tokens():
    global AC
    if AC is None: AC = run((E('AUTOONE_ARMCOVER') or f'python3 -I {RR}/armcover-list.py').split() + [p, H]).split()
    return AC
LG = None
def lg_token(g):
    global LG
    if LG is None:
        LG = {}
        try: txt = subprocess.run(['git', '-C', G, 'show', f'{H}:scripts/local-gates.tsv'], capture_output=True, text=True, timeout=60).stdout
        except Exception: txt = ''
        for l in txt.split('\n'):
            c = l.split('\t')
            if l.startswith('#') or len(c) < 4 or c[1].strip() == 'excluded': continue
            LG.setdefault(c[0].strip(), []).append(c[3].strip())
    a = LG.get(g) or []
    if len(a) != 1: return None, f'{len(a)} local-gates.tsv rows'
    return (g if a[0] in ('-', '') else g + '+' + '+'.join(a[0].split())), None
def carried(t):
    g = t.split('+', 1)[0]; st = os.path.splitext(os.path.basename(g))[0]
    if t in tok or ('+' not in t and st in lab): return True
    return any(x.startswith(f'cover{p}g' + hashlib.md5(t.encode()).hexdigest()[:4] + f'-{h8}-') for x in os.listdir(f'{RR}/launch')) if os.path.isdir(f'{RR}/launch') else False
GT, KEEP = [], []
def gate(g, why_, t=None):
    if g not in KEEP: KEEP.append(g)
    if t is None:
        t = next((x for x in arm_tokens() if x.split('+', 1)[0] == g), None)
        if t is None:
            t, err = lg_token(g)
            if t is None: note(f'{why_}: {g} has {err}: no token (the arm or a hand row places it)'); return
    if carried(t): note(f'{why_}: {t} is carried at this head'); return
    if t not in GT: GT.append(t)
noarm = any(w.startswith('A: no arm result') for w in why)
for w in why:
    m = re.match(r'G: gated row (\S+) has no rc-0 step at this head \(missing\)$', w)
    if m: gated(m.group(1), 'G'); continue
    m = re.match(r'A: arm (?:bad (\S+) rc=NOT-RUN|CB (\S+) rc=)', w)
    if m: gate(m.group(1) or m.group(2), 'A'); continue
    m = re.match(r'N: NOT-ARM gate (\S+) needs ', w)
    if m: gate(m.group(1), 'N'); continue
    m = re.search(r' gate=(scripts/\S+)', w)
    if w.startswith('T: ') and m: gate(m.group(1).split('+', 1)[0], 'T gate', m.group(1)); continue
    if w.startswith('T: ') and 'FEATURE-GATE' in w: continue   # the FGM rows below
    m = re.match(r'T: unit (?:backend/crates|tools)/([A-Za-z0-9_.-]+): no green step at this head ran a test of it$', w)
    if m:
        c = m.group(1)
        if crate_tested(c): note(f'T {c}: a cargo test step for it is carried at this head or in this row (no named cover)'); continue
        add = [l for l in nc_lines() if c in pkgs(l) and not l.startswith('T:clippy-')]
        if add: S.extend(add)
        else: note(f'T {c}: named-cover.py printed no line for it (hand row)')
        continue
    if re.match(r'T: unit frontend: no green step', w):
        if not have_lab('frontend-unit'): S.append(E('FEU9'))
        continue
    if re.match(r'T: unit chat: no green step', w):
        if not have_lab('analyze'): S.append(E('CHA9'))
        S.extend(l for l in nc_lines() if l.startswith('T:chat-named-tests|') and l not in S)
        continue
    m = re.match(r'C: CI .*needs a green (T:rustfmt|T:flutter-analyze) step', w)
    if m:
        k = m.group(1)[2:]
        if not have_lab(k):
            x = 'T:rustfmt|cargo fmt --all -- --check' if k == 'rustfmt' else E('FA9')
            if x: S.append(x)
            else: note('C: T:flutter-analyze literal unreadable (hand row)')
        continue
    m = re.match(r'R: XO-REQUIRE (.+) green at ', w)
    if m:
        for it in m.group(1).split():
            if it.startswith('scripts/'): gate(it.split('+', 1)[0], 'XO-REQUIRE', it)
            elif it.startswith('T:') and it[2:] in GR: gated(it[2:], 'XO-REQUIRE')
            else: note(f'XO-REQUIRE {it}: no row form known (hand row)')
        continue
    note('not placeable here: ' + w[:160])
# FEATURE-GATE: the signer's own missing rows -> the gated-rows.tsv label the signer credits (featgate-rows.py --missing)
if fgm:
    import tempfile
    fd, tf = tempfile.mkstemp(prefix='autoone-fgm-')
    try:
        with os.fdopen(fd, 'w') as fh: json.dump({p: dict(head=H, missing=fgm)}, fh)
        o = run((E('AUTOONE_FEATGATE') or f'python3 -I {RR}/featgate-rows.py').split() + [p, H, '--missing', tf])
    finally:
        try: os.remove(tf)
        except OSError: pass
    for l in o.split('\n'):
        if l.startswith('FG-LABEL '): gated(l[9:].strip(), 'FEATURE-GATE')
        elif l.startswith(('FG-NOROW ', 'FG-NONE ')): note('FEATURE-GATE ' + l)
# (5) READY: no arm yet: the gates the signer keeps per PR go in now
if noarm:
    for g in kept: gate(g, 'KEPT at READY (no arm result)')
for g in kept:
    if g not in KEEP: KEEP.append(g)
# (2) a named-cover / .named step for a crate a launch record at this head already tests is not placed again
S2 = []
for s in S:
    l_, ps = slab(s), pkgs(s)
    if ps and l_ not in GR and ps <= ncrate:
        note(f'NAMED-CARRIED {l_}: {" ".join(sorted(ps))} is tested by a launch record at this head'); continue
    if s not in S2: S2.append(s)
S = S2
# shapes: one cargo call per (package, features) for the plain --test steps
NR = re.compile(r'T:([^|]+)\|\( @TL@ cargo test --locked --no-fail-fast ((?:--manifest-path \S+ )?)-p (\S+)((?: --features \S+)?) ((?:--test \S+ )+)-- --test-threads=1 \)$')
if E('AUTOONE_MERGE_SHAPES', '0') == '1':  # default OFF (observer 13 Dec Q6): on only with a per-binary floor in the grade
    grp, order = {}, []
    for i, s in enumerate(S):
        m = NR.fullmatch(s)
        if not m or m.group(1) in GR: continue
        k = (m.group(2), m.group(3), ','.join(sorted(m.group(4).replace('--features', '').strip().split(',')) if m.group(4).strip() else []))
        grp.setdefault(k, []).append((i, m)); order.append(k)
    drop, put = set(), {}
    for k, ms in grp.items():
        if len(ms) < 2: continue
        tests = []
        for _, m in ms:
            for t in m.group(5).split()[1::2]:
                if t not in tests: tests.append(t)
        lb = f'{k[1]}-named'; n = 2
        while any(slab(x) == lb for j, x in enumerate(S) if j not in [i for i, _ in ms]): lb = f'{k[1]}-named{n}'; n += 1
        put[ms[0][0]] = (f'T:{lb}|( @TL@ cargo test --locked --no-fail-fast {k[0]}-p {k[1]}' + (f' --features {k[2]}' if k[2] else '')
                         + ' ' + ' '.join('--test ' + t for t in tests) + ' -- --test-threads=1 )')
        drop |= {i for i, _ in ms[1:]}
        note(f'SHAPES {k[1]}[{k[2] or "default"}]: {len(ms)} cargo test calls -> 1 ({len(tests)} --test targets)')
    fs = {}
    for k in grp: fs.setdefault((k[0], k[1]), set()).add(k[2])
    for (mp, pk), v in fs.items():
        if len(v) > 1: note(f'SHAPES {pk}: {len(v)} feature sets kept as separate calls (merging changes what a test compiles with)')
    S = [put.get(i, s) for i, s in enumerate(S) if i not in drop]
# (4) the per-head strip list: moved-to-cut rules that would strip a gate the signer requires here are left out
sac, nd = '', 0
src = E('L6_SAC_LIST') or f'{RR}/moved-to-cut.txt'
if KEEP:
    try:
        keepf = []
        for l in open(src):
            c = l.rstrip('\n').split('\t'); rx = c[0].strip()
            if l.strip() and not l.lstrip().startswith('#') and not rx.startswith('@'):
                try: r_ = re.compile(rx)
                except re.error: r_ = None
                if r_ and any(r_.search(g) or r_.search('T:' + os.path.splitext(os.path.basename(g))[0]) for g in KEEP):
                    nd += 1; keepf.append('# v9 not applied at #%s %s (the signer requires the gate per PR): %s' % (p, h8, l.rstrip('\n'))); continue
            keepf.append(l.rstrip('\n'))
        if nd:
            sac = os.path.join(E('AUTOONE_SAC_DIR') or f'{RR}/launch', f'.autoone-sac-{p}-{h8}.txt')
            with open(sac + '.new', 'w') as fh: fh.write('\n'.join(keepf) + '\n')
            os.replace(sac + '.new', sac)
    except OSError as e: note(f'SAC list not written ({type(e).__name__}): the live list applies')
for s in S: print('STEP ' + s)
for t in GT: print('GATE ' + t)
for g in KEEP: print('KEEP ' + g)
if sac: print(f'SAC {sac} {nd}')
for n_ in notes: print('NOTE ' + ' '.join(n_.split()))
PY
}
# strip_predict <PR> <tag> <head40> rows|gates <item>...: the real strip (rr/headgate.sh), nothing logged; rc 3 = it would empty the row.
strip_predict() { ( . "${AUTOONE_HEADGATE:-$RR/headgate.sh}" 2>/dev/null || exit 0; declare -F l6_strip_at_cut >/dev/null || exit 0
  L6_SAC_RR=${L6_SAC_RR:-$RR} L6_SAC_LOG=/dev/null l6_strip_at_cut "$@" > /dev/null 2>&1 ) 7>&- 8>&-; }
one() {  # one <PR> <head40> <base-branch> [<mergeable> <mergeStateStatus>]
  local p=$1 H=$2 bb=$3 h8=${2:0:8} mg=${4:-} ms=${5:-} gv o r S lab bm pm
  [[ "$p" =~ ^[0-9]{3,6}$ ]] && [[ "$H" =~ ^[0-9a-f]{40}$ ]] || { lg "SKIP #$p bad args"; return 1; }
  [ "$DRY" = 1 ] || [ ! -e "$RR/launch/.autoone-$p-$h8" ] || return 0   # placed (or decided) once per head
  case "$bb" in main|integration/ExampleOrg-agents) ;; *) skip "$p" "$h8" "base '$bb' is not main or integration/ExampleOrg-agents (stacked: hand rows)"; return 1;; esac
  # v11 (L6 12 Dec, XO 09:2xZ lift condition via coordinator): a head that cannot merge gets no row. GitHub's mergeable/mergeStateStatus
  # (from the sweep's one gh pr list; a single-head call asks gh pr view): CONFLICTING or DIRTY = SKIP. UNKNOWN (GitHub still
  # computing, usual right after a push) or an unreadable answer does not skip: the next sweep reads it again.
  if [ -z "$mg$ms" ]; then read -r mg ms < <(timeout 60 gh pr view "$p" -R ExampleOrg/sample_project --json mergeable,mergeStateStatus -q '"\(.mergeable) \(.mergeStateStatus)"' 2>/dev/null </dev/null); fi
  if [ "$mg" = CONFLICTING ] || [ "$ms" = DIRTY ]; then skip "$p" "$h8" "CONFLICTING (mergeable=$mg mergeStateStatus=$ms): no row until it is rebased"; return 1; fi
  gv=$(timeout 90 python3 "$RR/guest_gate.py" sha "$H" 2>/dev/null | head -n 1); case "$gv" in FLEET*|GUEST*) ;; *) skip "$p" "$h8" "guest_gate says ${gv:-nothing}: no row"; return 1;; esac
  # a hand launcher still waiting with this head (live-dup-check LIVE line) = a placement is under way: the hand placement wins
  # (a launcher that holds this head may also hold other PRs' rows: only LIVE lines naming THIS PR count)
  o=$(timeout 60 bash "$DUPCHK" "$h8" . 2>/dev/null); lv=$(grep '^LIVE' <<< "$o" | grep -E "(^|[^0-9])$p([^0-9]|$)")
  [ -z "$lv" ] || { skip "$p" "$h8" "live-dup-check: $(head -n 2 <<< "$lv" | tr '\n' ' ' | cut -c1-200)"; return 1; }
  grep -qE "(^| )l6one${p}[a-z]*-${h8}-" <<< "$o" && { skip "$p" "$h8" "live-dup-check: an l6one$p row is launched at this head"; return 1; }
  # COVERAGE (one build per head): what the head's launched rows already carry. A launch record at <h8> whose "sha" is this head
  # and whose args hold a step label counts for that step: T:rustfmt|, T:flutter-analyze|, T:frontend-unit|, T:analyze| (chat);
  # the named tests count when a named row ran (cover<PR>g1281, l6one/l6nr<PR>, or any "-named|" / "-lib|" step). l6one<PR> then
  # carries ONLY what is missing; nothing missing = no row (a SKIP "covered" line).
  # v9 (L6 12 Dec 09:2xZ, coordinator order after the 09:10Z duplicates): a record's "args" is the shell-quoted argv (printf %q:
  # T:rustfmt\|cargo\ fmt...), so v5-v7's literal grep for "T:<k>|" never matched a real record and 9 of 12 first placements
  # repeated hand steps. The args are now parsed like the shell does (python shlex.split) and each step token's label read as the
  # text between "T:" and its first "|". A record at this head that cannot be read or parsed makes the head SKIP (never a guess
  # that could place a duplicate). Tested on copies of real records (fixtures-real/: rows-run, gaterow, cover forms).
  CV=$(python3 -I - "$RR/launch" "$h8" "$H" "$p" <<'PY'
import glob, json, os, shlex, sys
d, h8, H, p = sys.argv[1:5]; have = set(); bad = []
for f in sorted(glob.glob(os.path.join(d, '*-' + h8 + '-*.json'))):
    b = os.path.basename(f)
    try:
        r = json.load(open(f))
    except Exception:
        bad.append(b); continue
    if r.get('sha') != H:
        continue
    if b.startswith(('cover' + p + 'g1281-', 'l6one' + p, 'l6nr' + p)):
        have.add('named')
    try:
        toks = shlex.split(r.get('args') or '')
    except ValueError:
        bad.append(b); continue
    for t in toks:
        if t.startswith('T:') and '|' in t:
            lab = t[2:].split('|', 1)[0]
            if lab in ('rustfmt', 'flutter-analyze', 'frontend-unit', 'analyze'):
                have.add(lab)
            if lab.endswith(('-named', '-lib')):
                have.add('named')
if bad:
    print('UNREADABLE ' + ' '.join(bad[:3]))
else:
    print(' '.join(sorted(have)))
PY
)
  case "$CV" in UNREADABLE*) skip "$p" "$h8" "coverage: launch record(s) at this head could not be read: ${CV#UNREADABLE }"; return 1;; esac
  CV=" $CV"
  export AUTOONE_HAVE="$CV "
  git -C "$G" cat-file -e "$H^{commit}" 2>/dev/null || { [ "$DRY" = 1 ] || timeout 120 git -C "$G" fetch -q origin "$H" 2>/dev/null; }
  git -C "$G" cat-file -e "$H^{commit}" 2>/dev/null || { skip "$p" "$h8" "head not in the clone (fetch failed)"; return 1; }
  [ "$DRY" = 1 ] || timeout 120 git -C "$G" fetch -q origin "+refs/heads/$bb:refs/remotes/origin/$bb" 2>/dev/null
  # v11: MIGRATION-ORDER-BAD, pc-base's own check (/tmp/lane_six/pc-base.sh:16): the lowest 14-digit stamp of a migration the head adds
  # (a name under backend/migrations/ the base lacks) must be above the base's highest stamp. Not above = SKIP (it cannot land).
  bm=$(git -C "$G" ls-tree --name-only "origin/$bb" backend/migrations/ 2>/dev/null | sed "s#.*/##" | grep -oE "^[0-9]{14}" | sort | tail -n 1)
  pm=$(comm -13 <(git -C "$G" ls-tree --name-only "origin/$bb" backend/migrations/ 2>/dev/null | sort) <(git -C "$G" ls-tree --name-only "$H" backend/migrations/ 2>/dev/null | sort) | sed "s#.*/##" | grep -oE "^[0-9]{14}" | sort | head -n 1)
  if [ -n "$pm" ] && [ -z "$bm" ]; then skip "$p" "$h8" "MIGRATION-ORDER-UNKNOWN: base max unreadable (origin/$bb)"; return 1; fi
  if [ -n "$pm" ] && ! [ "$pm" \> "$bm" ]; then skip "$p" "$h8" "MIGRATION-ORDER-BAD PR min $pm <= base max $bm"; return 1; fi
  mapfile -t S < <(steps "$p" "$H" "origin/$bb")
  if [ "${AUTOONE_V9:-1}" != 1 ] && [ ${#S[@]} = 0 ]; then skip "$p" "$h8" "no step missing (changes need none, or the launched rows carry:${CV:- nothing})"; [ "$DRY" = 1 ] || : > "$RR/launch/.autoone-$p-$h8"; return 1; fi
  if printf '%s\n' "${S[@]}" | grep -q '^AUTOONE-ERROR'; then skip "$p" "$h8" "$(printf '%s\n' "${S[@]}" | grep -m1 '^AUTOONE-ERROR')"; return 1; fi
  . "$RR/overbudget.sh"; if ob=$(l6_overbudget "$p" "l6one$p" 2>&1); then skip "$p" "$h8" "budget: $(tr '\n' ' ' <<< "$ob" | cut -c1-200)"; return 1; fi
  # v9 (STAGED, header): the signer's complete reasons -> one test row + one gate row; strip predicted; kept gates never stripped.
  local GT=() SAC= v9t pe= ge= wl
  if [ "${AUTOONE_V9:-1}" = 1 ]; then
    v9t=$(mktemp -d "${TMPDIR:-/tmp}/autoone-v9.XXXXXX")
    why_read "$p" "$H" > "$v9t/why"; wl=$(grep -m1 '^LOOK ' "$v9t/why")
    if [[ "$wl" != "LOOK ok"* ]]; then lg "WHY-UNREAD #$p $h8 ${wl:-no answer from the signer}: v8 steps only, no gate row"
    else
      cv9 "$p" "$h8" "$H" > "$v9t/carry"; printf '%s\n' "${S[@]}" > "$v9t/steps"
      AUTOONE_SAC_DIR=$([ "$DRY" = 1 ] && echo "$v9t" || echo "$RR/launch") v9_plan "$p" "$H" "origin/$bb" "$h8" "$v9t/why" "$v9t/carry" "$v9t/steps" > "$v9t/plan"
      if [ $? != 0 ] || grep -qvE '^(STEP|GATE|KEEP|SAC|NOTE) ' "$v9t/plan"; then lg "PLAN-ERROR #$p $h8 $(grep -vE '^(STEP|GATE|KEEP|SAC|NOTE) ' "$v9t/plan" | tail -n 1 | cut -c1-200): v8 steps only, no gate row"
      else
        mapfile -t S < <(sed -n 's/^STEP //p' "$v9t/plan"); mapfile -t GT < <(sed -n 's/^GATE //p' "$v9t/plan"); SAC=$(sed -n 's/^SAC \([^ ]*\) .*/\1/p' "$v9t/plan" | head -n 1)
        lg "WHY #$p $h8 ${wl#LOOK ok }: test steps ${#S[@]}, gate tokens ${#GT[@]}; kept per PR: $(sed -n 's/^KEEP //p' "$v9t/plan" | tr '\n' ' ')${SAC:+; strip list $SAC ($(sed -n 's/^SAC [^ ]* //p' "$v9t/plan") rule(s) not applied)}"
        while IFS= read -r wl; do lg "NOTE #$p $h8 ${wl#NOTE }"; done < <(grep '^NOTE ' "$v9t/plan")
      fi
    fi
    # (3) the real strip, before any slot is picked: a row it would empty is not placed
    if [ ${#S[@]} -gt 0 ]; then L6_SAC_LIST=${SAC:-${L6_SAC_LIST:-}} strip_predict "$p" "l6one$p l6one$p #$p" "$H" rows "${S[@]}"; [ $? = 3 ] && { pe="l6one$p (${#S[@]} step(s))"; S=(); }; fi
    if [ ${#GT[@]} -gt 0 ] && [ ! -e "${AUTOONE_ONEROW_SWITCH:-$RR/COVER-ONE-ROW}" ]; then lg "NOTE #$p $h8 rr/COVER-ONE-ROW is absent: no gate row from auto-one (coversplit would split it); autocover places ${GT[*]}"; GT=(); fi
    if [ ${#GT[@]} -gt 0 ]; then L6_SAC_LIST=${SAC:-${L6_SAC_LIST:-}} strip_predict "$p" "cover${p}one cover${p}one #$p" "$H" gates "${GT[@]}"; [ $? = 3 ] && { ge="cover${p}one (${GT[*]})"; GT=(); }; fi
    rm -rf "$v9t"
    if [ ${#S[@]} = 0 ] && [ ${#GT[@]} = 0 ]; then
      if [ -n "$pe$ge" ]; then skip "$p" "$h8" "STRIP-EMPTY-PREDICTED: the strip would empty ${pe}${pe:+${ge:+ and }}${ge}: nothing placed"
      else skip "$p" "$h8" "no step or gate missing (changes need none, or the launched rows carry:${CV:- nothing})"; fi
      [ "$DRY" = 1 ] || : > "$RR/launch/.autoone-$p-$h8"; return 1; fi
    [ -z "$pe$ge" ] || lg "STRIP-EMPTY-PREDICTED #$p $h8 ${pe}${pe:+${ge:+ and }}${ge}: that row is not placed"
  fi
  lab=$(printf '%s ' "${S[@]%%|*}")
  if [ "$DRY" = 1 ]; then
    [ ${#S[@]} = 0 ] || { lg "DRY #$p $h8 would place l6one$p ($bb): ${lab% }"; printf '  %s\n' "${S[@]}" | cut -c1-2000; }
    [ ${#GT[@]} = 0 ] || lg "DRY #$p $h8 would place cover${p}one ($bb) gates: ${GT[*]}${SAC:+ (L6_SAC_LIST=$SAC)}"
    return 0; fi
  echo "PLACED $(date +%s) ${lab% }${GT[*]:+ GATES ${GT[*]}}" > "$RR/launch/.autoone-$p-$h8"; rm -f "$RR/launch/.autoone-skip-$p-$h8"   # autocover reads the labels (named-cover skip)
  if [ ${#S[@]} -gt 0 ]; then
  SLOTPICK_TAGHINT="l6one$p #$p" SLOTPICK_DB=1 L6_ENV_U=1 env ${SAC:+"L6_SAC_LIST=$SAC"} setsid bash "$ROWS" "l6one$p" "$H" "${S[@]}" >> "$RR/launch/.autoone-$p-$h8.out" 2>&1 < /dev/null 7>&- 8>&- &
  # v6: 7>&- 8>&-: the row waits hours for a slot; it must not hold the sweep lock (fd 7) or a PR lock (fd 8). v5 left fd 7 open in
  # l6one16313's rows-run (08:48:58Z), so every later sweep's flock -n failed silently.
  lg "PLACED #$p $h8 l6one$p ($bb, pid $!): ${lab% }"; fi
  # v9 the gate row: autocover's own form (queue-X-coversplit.sh, one row cover<PR>one) under autocover's per-PR lock, held by the
  # waiting row as cover_finish holds it, so no autocover pass covers the same gates while it waits; the held marker makes autocover
  # ask again once it ends (gates the arm adds later). A lock already held = autocover is covering this PR: no second row.
  if [ ${#GT[@]} -gt 0 ]; then
    o=$( ( exec 8>"$RR/launch/.autocover-$p.lock"; flock -n 8 || { echo BUSY; exit 0; }; : > "$RR/launch/.autocover-held-$p-$h8"
      L6_TAGSFX="#$p" WCG_CALLER=cover SLOTPICK_HOLD_WAIT_S=${AUTOONE_GATE_WAIT_S:-14400} env ${SAC:+"L6_SAC_LIST=$SAC"} setsid bash "${AUTOONE_COVERSPLIT:-$RR/queue-X-coversplit.sh}" "$p" "$H" "${GT[*]}" >> "$RR/launch/.autoone-gate-$p-$h8.out" 2>&1 < /dev/null 7>&- &
      echo "pid $!" ) 7>&- )
    if [ "$o" = BUSY ]; then lg "GATE-ROW-SKIP #$p $h8: autocover holds launch/.autocover-$p.lock (a cover is launching): its pass places ${GT[*]}"
    else lg "PLACED #$p $h8 cover${p}one ($bb, $o) gates: ${GT[*]}${SAC:+ (L6_SAC_LIST=$SAC)}"; fi; fi
  return 0; }
if [ "${1:-}" = --sweep ]; then
  l=$(timeout 90 gh pr list -R ExampleOrg/sample_project --state open --limit 1000 --json number,isDraft,baseRefName,headRefOid,mergeable,mergeStateStatus -q '.[] | "\(.number) \(.isDraft) \(.baseRefName) \(.headRefOid) \(.mergeable) \(.mergeStateStatus)"' 2>/dev/null) || { lg "SWEEP could not read the open PR list"; exit 0; }
  # v9 (5) READY: the PRs that were drafts at the previous sweep and are ready now go first (ahead of the cap)
  if [ "${AUTOONE_V9:-1}" = 1 ]; then pf="$RR/launch/.autoone-drafts.prev"; rdy=
    [ -r "$pf" ] && rdy=$(awk 'NR == FNR {d[$1] = 1; next} $2 == "false" && d[$1] {printf "%s ", $1}' "$pf" - <<< "$l")
    [ "$DRY" = 1 ] || { awk '$2 == "true" {print $1}' <<< "$l" > "$pf.new" && mv -f "$pf.new" "$pf"; }
    if [ -n "$rdy" ]; then lg "READY ${rdy% }: a draft at the last sweep, ready now: first in this sweep"
      l=$(awk -v r=" $rdy" 'index(r, " " $1 " ") {print; next} {o[++n] = $0} END {for (i = 1; i <= n; i++) print o[i]}' <<< "$l"); fi; fi
  n=0; while read -r p d bb H mg ms; do [ -n "$p" ] || continue; [ "$d" = false ] || continue   # drafts get nothing (rule 1)
    [ "$n" -lt "${AUTOONE_MAX_PER_SWEEP:-12}" ] || { lg "SWEEP cap ${AUTOONE_MAX_PER_SWEEP:-12} reached: the rest next sweep"; break; }
    if [ "$DRY" != 1 ] && [ -e "$RR/launch/.autoone-$p-${H:0:8}" ]; then continue; fi
    one "$p" "$H" "$bb" "${mg:-}" "${ms:-}" < /dev/null && { [ "$DRY" = 1 ] || n=$((n + 1)); }
  done <<< "$l"; exit 0; fi
[ $# = 3 ] || [ $# = 5 ] || { echo "usage: auto-one.sh --sweep | <PR> <head40> <base-branch> [<mergeable> <mergeStateStatus>]"; exit 2; }
one "$@"
