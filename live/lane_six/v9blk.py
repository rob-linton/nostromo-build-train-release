import hashlib, json, os, re, subprocess, sys
p, H, B, h8, wf, cf, sf, RR, G = sys.argv[1:10]; E = os.environ.get
why, kept, fgm = [], {}, []
for l in open(wf).read().split('\n'):
    if l.startswith('WHY '): why.append(l[4:])
    elif l.startswith('KEPT '): g, _, w = l[5:].partition(' '); kept[g] = w
    elif l.startswith('FGM '):
        try: fgm.append(json.loads(l[4:]))
        except ValueError: pass
lab, tok, crate, ncrate, glab, rtok, tokc, rtokl = set(), set(), set(), set(), set(), set(), set(), set()
rlab = set()
for l in open(cf).read().split('\n'):
    k, _, v = l.partition(' ')
    if k == 'LAB': lab.add(v)
    elif k == 'GLAB': glab.add(v)
    elif k == 'TOK': tok.add(v)
    elif k == 'RTOK': rtok.add(v)
    elif k == 'TOKC': tokc.add(v)   # RELOOK v3 (a)
    elif k == 'RTOKL': rtokl.add(tuple(v.split(' ', 1)))
    elif k == 'RLAB': rlab.add(v)   # optimiser 13 Dec RED-AT-HEAD
    elif k == 'CRATE': crate.add(v)
    elif k == 'NCRATE': ncrate.add(v)
S = [l for l in open(sf).read().split('\n') if l]
out, notes = [], []
def note(x): notes.append(x)
def run(cmd, t=300):
    try: return subprocess.run(cmd, capture_output=True, text=True, timeout=t, stdin=subprocess.DEVNULL).stdout
    except Exception as e: note(f'{os.path.basename(cmd[1]) if len(cmd) > 1 else cmd[0]} could not run ({type(e).__name__})'); return ''
def slab(s): return s.split('|', 1)[0][2:] if s.startswith('T:') and '|' in s else ''
def pkgs(s): return set(re.findall(r'(?:^|\s)-p\s+([A-Za-z0-9_.-]+)', s.split('|', 1)[1])) if '|' in s and re.search(r'\bcargo\s+(test|nextest)\b|nextest-lanes\.sh', s) else set()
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
LG = None; LGT = {}
def lg_token(g):
    global LG
    if LG is None:
        LG = {}
        try: txt = subprocess.run(['git', '-C', G, 'show', f'{H}:scripts/local-gates.tsv'], capture_output=True, text=True, timeout=60).stdout
        except Exception: txt = ''
        for l in txt.split('\n'):
            c = l.split('\t')
            if l.startswith('#') or len(c) < 4 or c[1].strip() == 'excluded': continue
            LG.setdefault(c[0].strip(), []).append(c[3].strip()); LGT.setdefault(c[0].strip(), []).append((c[3].strip(), c[2].strip()))
    a = LG.get(g) or []
    if len(a) != 1: return None, f'{len(a)} local-gates.tsv rows'
    return (g if a[0] in ('-', '') else g + '+' + '+'.join(a[0].split())), None
# L6 16 Dec (observer 10:47 AEDT): a gate with several argument rows and no bare one owes EACH row whose own trigger globs match a file
# the change touches, with that row's argument (a self-test row: the script itself; a check row: the files it guards). '!' globs
# exclude. A trigger written as prose (check-tests-lane-readers.py) is read as the paths it names plus the script itself.
# scripts/check-sampleci-package-manifest.sh: only its --self-test row follows this; its --build row (a two-hour package build, moved to
# the cut by the Captain) is never chosen here. No match, or the diff unreadable: [] = the token stays as the signer wrote it.
CHF = None
def row_tokens(g):
    global CHF
    import fnmatch
    if CHF is None:
        mb = run(['git', '-C', G, 'merge-base', H, B], 60).strip()
        CHF = [x for x in run(['git', '-C', G, 'diff', '--no-renames', '--name-only', mb, H], 60).split('\n') if x] if mb else []
    out_ = []
    for a, tr in LGT.get(g) or []:
        gl = [x.strip() for x in tr[5:].split(',')] if tr.startswith('glob:') else re.findall(r'(?:[\w.*-]+/)+[\w.*-]+', tr) + [g]
        pos = [x for x in gl if x and x[0] != '!']; neg = [x[1:] for x in gl if x[:1] == '!']
        if g == 'scripts/check-sampleci-package-manifest.sh' and a != '--self-test': continue
        if any(any(fnmatch.fnmatch(f, x) for x in pos) and not any(fnmatch.fnmatch(f, x) for x in neg) for f in CHF): out_.append(g + '+' + '+'.join(a.split()))
    return out_
RSJ = json.loads(E('AUTOONE_RSJ') or 'null')   # RELOOK item 2: with state.db read, a gate is carried by a queued/running record
def gran(ran, g):   # = cv9's gran: the gate script g's step is in a record's ran list
    b = os.path.basename(g.split('+', 1)[0]); ns = {b, os.path.splitext(b)[0], b[:-3] if b.endswith('.sh') else b}
    return any(r == n or r.startswith(n + '+') for r in ran for n in ns)
EXACT = E('AUTOONE_RELOOK', '1') == '1'   # RELOOK v3 (a); AUTOONE_RELOOK=0 keeps the v2 carried() below byte for byte
def tlb(t):   # = cv9's tlb: gaterow's label for token t
    b = os.path.basename(t.split('+', 1)[0]); return b[:-3] if b.endswith('.sh') else b
def recenv_cmdl(x):   # the launch record x has L6_GATEROW_CMDLINE=1 in its env
    try: ev = json.load(open(f'{RR}/launch/{x}')).get('env')
    except Exception: return False
    return 'L6_GATEROW_CMDLINE=1' in (str(ev) if not isinstance(ev, dict) else ' '.join(f'{a}={b}' for a, b in ev.items()))
def carried_exact(t):   # RELOOK v3 (a): the exact token, and its own label (T:<name>+self-test when the signer asks a self-test row)
    need = tlb(t) + '+self-test' if t in CM else tlb(t)
    if t in tok and (t not in CM or t in tokc): return 'held'
    if (t, need) in rtokl: return 'ran'
    if not os.path.isdir(f'{RR}/launch'): return ''
    for x in sorted(os.listdir(f'{RR}/launch')):
        if not (x.endswith('.json') and x.startswith(f'cover{p}g' + hashlib.md5(t.encode()).hexdigest()[:4] + f'-{h8}-')): continue
        e = None if RSJ is None else (RSJ.get(x[:-5]) or ['queued', [], []])   # a record state.db lacks = queued
        if e is None or e[0] in ('queued', 'running'):
            if t not in CM or recenv_cmdl(x): return 'held'
            continue
        if e[0] == 'ended' and need in (e[2] if len(e) > 2 else []): return 'ran'
    return ''
def carried(t):   # '' = not carried; else why (RELOOK v2 (a): an ENDED record whose gate step ran, red or green, carries too)
    if EXACT: return carried_exact(t)
    g = t.split('+', 1)[0]; st = os.path.splitext(os.path.basename(g))[0]
    if t in tok or ('+' not in t and st in (lab if RSJ is None else glab)): return 'held'
    if t in rtok: return 'ran'
    if not os.path.isdir(f'{RR}/launch'): return ''
    for x in os.listdir(f'{RR}/launch'):
        if not (x.endswith('.json') and x.startswith(f'cover{p}g' + hashlib.md5(t.encode()).hexdigest()[:4] + f'-{h8}-')): continue
        e = None if RSJ is None else (RSJ.get(x[:-5]) or ['queued', [], []])   # a record state.db lacks = queued
        if e is None or e[0] in ('queued', 'running'): return 'held'
        if e[0] == 'ended' and gran(e[2] if len(e) > 2 else [], g): return 'ran'
    return ''
GT, KEEP, CM = [], [], []   # CM: tokens from the signer's "needs a green self-test row" reason (RELOOK item 1: CMDL lines)
def gate(g, why_, t=None):
    if g not in KEEP: KEEP.append(g)
    if t is None:
        t = next((x for x in arm_tokens() if x.split('+', 1)[0] == g), None)
        if t is None:
            t, err = lg_token(g)
            if t is None: note(f'{why_}: {g} has {err}: no token (the arm or a hand row places it)'); return
    c_ = carried(t)
    if c_: note(f'{why_}: {t} is carried at this head' + (' (its record ended with the step run, red or green: no automatic rerun at an unchanged head)' if c_ == 'ran' else '')); return
    if t not in GT: GT.append(t)
RSN = {}   # RELOOK v3 (c): piece (T:<label> or gate token) -> the signer reason that put it in the row
def rsn(k, w): RSN.setdefault(k, w)
noarm = any(w.startswith('A: no arm result') for w in why)
for w in why:
    n0, g0 = len(S), len(GT)
    try:
        m = re.match(r'G: gated row (\S+) has no rc-0 step at this head \(missing\)$', w)
        if m: gated(m.group(1), 'G'); continue
        m = re.match(r'A: arm (?:bad (\S+) rc=NOT-RUN|CB (\S+) rc=)', w)
        if m: gate(m.group(1) or m.group(2), 'A'); continue
        m = re.match(r'N: NOT-ARM gate (\S+) needs ', w)
        if m: gate(m.group(1), 'N'); continue
        # optimiser 17 Dec (L6's design, #87260): a shell unit's own test ("T: unit deploy/x.sh: no green gate row T:test-x at this
        # head (its own test)") names only the label. Its script is the ONE local-gates.tsv script at the head with that label (tlb,
        # the signer's gate_row_label rule); it then goes down the same road as "gate=<script>" below. 0 or 2+ scripts: a hand row.
        # Off: AUTOONE_OWNGATE=0.
        own = None
        m = re.match(r'T: unit \S+: no green gate row T:(\S+) at this head \(its own test\)$', w) if E('AUTOONE_OWNGATE', '1') == '1' else None
        if m:
            lg_token('')   # reads LG once
            c_ = sorted(x for x in LG if tlb(x) == m.group(1))
            if len(c_) != 1: note(f'own test T:{m.group(1)}: {len(c_)} local-gates.tsv scripts carry that label (hand row)'); continue
            if not re.match(r'(?:scripts|Documentation|deploy|docs|\.claude|keyservice|bench)/', c_[0]):   # queue-X-gaterow.sh refuses a WHOLE gate list for one other path (tests/, tools/, chat/, frontend/)
                note(f'own test T:{m.group(1)}: the gate row refuses {c_[0]} (hand row)'); continue
            own = c_[0]
        m = re.search(r' gate=(scripts/\S+)', w)
        if w.startswith('T: ') and (m or own):
            if m and ' needs a green self-test row ' in w and m.group(1).endswith('+--self-test'): CM.append(m.group(1))
            # L6 16 Dec (L9 on #86949): a reason that names the gate without arguments takes them from the head's one local-gates.tsv
            # row (scripts/test-sampleci-agent-package-runtime-on.sh needs --self-test: run bare it printed its usage, rc 2, a false red).
            # 0 or 2+ rows, or a row with no arguments: the token stays as the signer wrote it. Off: AUTOONE_TGATE_ARGS=0.
            tg = own or m.group(1)
            if '+' not in tg and E('AUTOONE_TGATE_ARGS', '1') == '1':
                tt, er = lg_token(tg)
                if tt: tg = tt
                elif not any(x in ('-', '') for x in (LG.get(tg) or ['?'])):
                    tk = row_tokens(tg)
                    if tk:
                        note(f'T gate: {tg} has {er}; the change owes: ' + ' '.join(tk))
                        for t_ in tk:
                            if len(tk) > 1 and t_.endswith('+--self-test'): CM.append(t_)   # its own label T:<name>+self-test beside the check
                            gate(tg, 'T gate', t_)
                        continue
                    note(f'T gate: {tg} placed as the signer wrote it: the head has {er}' + (': ' + ' | '.join(LG[tg]) + ', none chosen for this change' if LG.get(tg) else ' for it'))
            gate(tg.split('+', 1)[0], 'T gate', tg); continue
        if w.startswith('T: ') and 'FEATURE-GATE' in w: continue   # the FGM rows below
        m = re.match(r'T: unit (?:backend/crates|tools)/([A-Za-z0-9_.-]+): no green step at this head ran a test of it$', w)
        if m:
            c = m.group(1)
            for s_ in S:
                if c in pkgs(s_): rsn('T:' + slab(s_), w)   # RELOOK v3 (c): a v8 step of this row answers this reason
            if crate_tested(c): note(f'T {c}: a cargo test step for it is carried at this head or in this row (no named cover)'); continue
            add = [l for l in nc_lines() if c in pkgs(l) and not l.startswith('T:clippy-')]
            if add: S.extend(add)
            else: note(f'T {c}: named-cover.py printed no line for it (hand row)')
            continue
        # L6 15 Dec (observer 19:27 AEDT: #86845 and #86852 waited on this by hand): a Flutter package under packages/ (ExampleOrg_ui,
        # sampleci_core, ...) is credited by a green step whose command cds into it and runs flutter test (signer t_unit_tested, kind
        # flutter: the step's paths name the unit). Placed only when <pkg>/pubspec.yaml exists at the head; plain pub get (sampleci_core
        # has no pubspec.lock); Flutter 3.44.2 or rc 7; the step's own rc is flutter's. Label T:<pkg with _ as ->-flutter-test, as the
        # hand rows l6su16845/l6su16852 that the signer credited.
        m = re.match(r'T: unit (packages/[A-Za-z0-9_][A-Za-z0-9_.-]*): no green step at this head ran a test of it$', w)   # observer (a): no leading dot
        if m:
            pk = m.group(1); lb = pk.split('/', 1)[1].replace('_', '-') + '-flutter-test'
            if have_lab(lb): continue
            if not run(['git', '-C', G, 'ls-tree', '--name-only', H, f'{pk}/pubspec.yaml'], 60).strip():
                note(f'T {pk}: no pubspec.yaml at the head (hand row)'); continue
            if not re.search(r'(?m)^\s+sdk:\s*flutter\s*$', run(['git', '-C', G, 'show', f'{H}:{pk}/pubspec.yaml'], 60)):   # L6: a pure Dart package (policy_stream_client) needs dart test, not flutter test
                note(f'T {pk}: not a Flutter package (no sdk: flutter in pubspec.yaml; dart test form not automated: hand row)'); continue
            # observer (b) 19:32 AEDT: --enforce-lockfile where the package has a pubspec.lock at the head; plain pub get only without one
            pg = 'flutter pub get --enforce-lockfile' if run(['git', '-C', G, 'ls-tree', '--name-only', H, f'{pk}/pubspec.lock'], 60).strip() else 'flutter pub get'
            S.append(f'T:{lb}|( set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | grep 3.44.2 > /dev/null || {{ echo NO-FLUTTER-3.44.2; exit 7; }}; cd ../{pk} && {pg} > /dev/null || exit 9; flutter test 2>&1 | tail -n 40 )')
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
            elif any(slab(s_) == k for s_ in S): rsn('T:' + k, w)   # RELOOK v3 (c): the v8 step answers this reason
            continue
        # optimiser 13 Dec (observer ruling B 12:3x AEDT for the Captain; XO minute 01:3xZ): a lock-file change (Dependency Review, CI
        # off) is credited by the signer from a green T:dependency-advisory-new step at the head (its depadv_credit: PASS, new=0 for
        # that lock). The step existed (rr/depadv-step.py, L6 12 Dec) and nothing placed it, so each case waited for a person
        # (#86347, #86393). It compares the head's lock files with the merge-base's; a NEW advisory fails it (rc 1), a scanner or
        # read fault fails it closed (rc 2). An unreadable merge-base or generator places nothing: the reason stands (hand row).
        m = re.match(r'C: CI NONE \(CI-DISABLED: (\S+) changed \(Dependency Review\).*no train advisory gate covers', w)
        if m:
            k = 'dependency-advisory-new'
            if not have_lab(k):
                mb = run(['git', '-C', G, 'merge-base', B, H], 60).strip()
                x = run(['python3', '-I', f'{RR}/depadv-step.py', H, mb], 60).strip() if re.fullmatch(r'[0-9a-f]{40}', mb) else ''
                if x.startswith('T:' + k + '|') and '\n' not in x: S.append(x)
                else: note(f'C: T:{k} not placed for {m.group(1)}: merge-base or generator unreadable (hand row)')
            elif any(slab(s_) == k for s_ in S): rsn('T:' + k, w)
            continue
        m = re.match(r'R: XO-REQUIRE (.+) green at ', w)
        if m:
            for it in m.group(1).split():
                if it.startswith('scripts/'): gate(it.split('+', 1)[0], 'XO-REQUIRE', it)
                elif it.startswith('T:') and it[2:] in GR: gated(it[2:], 'XO-REQUIRE')
                else: note(f'XO-REQUIRE {it}: no row form known (hand row)')
            continue
        # L6 23 Dec (Captain GO 23 Dec routing-eval own diff; XO stage GO): the signer's own-diff arm names a missing
        # T:routing-eval-base-digests step ("[own-diff arm: no T:routing-eval-base-digests step at this head (merge-base <mb12>)]").
        # Its step comes from the signer-side generator (after-cut/reval-own/mkevalbase.sh: the MERGE-BASE's own gate over git archive
        # <mb>, never the head's code), with the target = the signer's own base ref refs/l9s/base-<PR> in ITS clone (G there is
        # /home/reviewer/src/sample_project), read only and used when this clone holds that commit; else the base branch ref.
        # The generator's merge-base must equal the reason's <mb12>, else a NOTE and nothing placed. Never on a draft fill (headgate
        # refuses a non-named step on a draft): placed at READY. A test-kind step: it shares the l6one row. AUTOONE_EVB=0 = off.
        m = re.match(r'R: T:check-routing-eval-evidence newest rc=2 \(.*\[own-diff arm: no T:routing-eval-base-digests step at this head \(merge-base ([0-9a-f]{12})\)\]$', w)
        if m:
            k = 'routing-eval-base-digests'
            if E('AUTOONE_EVB', '1') != '1': note(f'R own-diff: T:{k} off (AUTOONE_EVB=0)'); continue
            if E('AUTOONE_FILL_DRAFT', '0') == '1': note(f'R own-diff: T:{k} not placed on a draft fill (headgate refuses a non-named step): placed at READY'); continue
            if have_lab(k): continue
            # XO 23 Dec 06:2xZ: only on hosts with the pinned flutter (3.44.2, read on worker_b 06:35Z). A step cannot pick its host, so
            # it is placed only while rr/SLOTPICK-AVOID keeps every non-worker_b host out (worker_a + worker_c), i.e. every slot slotpick
            # can choose is an worker_b slot; the step also carries the chat steps' NO-FLUTTER-3.44.2 exit-7 guard.
            try: av = set(open('/var/tmp/example-lane/rr/SLOTPICK-AVOID').read().split())
            except OSError: av = set()
            if not {'worker_a', 'worker_c'} <= av: note(f'R own-diff: T:{k} not placed: rr/SLOTPICK-AVOID does not exclude worker_a+worker_c, so a host without flutter 3.44.2 could be picked (hand row on worker_b)'); continue
            sb = run(['git', '-C', E('AUTOONE_EVB_SIGNER_GIT', '/home/reviewer/src/sample_project'), 'rev-parse', '-q', '--verify', f'refs/l9s/base-{p}^{{commit}}'], 60).strip()   # the signer's clone (read only)
            tr = sb if re.fullmatch(r'[0-9a-f]{40}', sb) and run(['git', '-C', G, 'rev-parse', '-q', '--verify', f'{sb}^{{commit}}'], 60).strip() == sb else B
            x = run([E('AUTOONE_EVB_GEN', '/var/tmp/lane-nine/after-cut/reval-own/mkevalbase.sh'), H, tr], 120).strip()
            mm = re.search(r'\( MB=([0-9a-f]{40}); ', x)
            if not (x.startswith('T:' + k + '|') and '\n' not in x and mm): note(f'R own-diff: T:{k}: the generator printed no step for {tr} (hand row)'); continue
            if mm.group(1)[:12] != m.group(1): note(f'R own-diff: T:{k} not placed: the signer names merge-base {m.group(1)}, {tr} gives {mm.group(1)[:12]} (hand row)'); continue
            S.append(x); continue
        note('not placeable here: ' + w[:160])
    finally:
        for s_ in S[n0:]: rsn('T:' + slab(s_), w)
        for t_ in GT[g0:]: rsn(t_, w)
# FEATURE-GATE: the signer's own missing rows -> the gated-rows.tsv label the signer credits (featgate-rows.py --missing)
n0 = len(S)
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
for s_ in S[n0:]: rsn('T:' + slab(s_), 'FEATURE-GATE (the signer\'s fgmissing row) ' + json.dumps(fgm, sort_keys=True)[:200])
# A193 (optimiser 18 Dec 2026; the observer and the XO asked): FEATURE-GATE at the FIRST launch. Before any row has run, the
# signer has no fgmissing row for this head, so the gated row went out one refusal later (24 h to 20:52Z 17 Dec: 38 heads on
# 31 PRs, median 8.5 min). featgate-rows.py --from-head asks the signer's own fg_why of the test steps planned here, and names
# the gated row only for a crate that a planned step tests and no planned step covers (the signer's "near" refusal, made in
# advance). Replayed on 258 heads: the same row as the later refusal on 20 of the 38, a row added on 4 of the other 220.
# Off: AUTOONE_FG_FIRST=0.
if not fgm and E('AUTOONE_FG_FIRST', '1') != '0' and any(w.startswith('T: unit ') and 'no green step at this head ran a test of it' in w for w in why):
    import tempfile
    fd, tf = tempfile.mkstemp(prefix='autoone-fgfirst-')
    n0 = len(S)
    try:
        with os.fdopen(fd, 'w') as fh: fh.write('\n'.join(s.split('|', 1)[1] for s in S if s.startswith('T:') and '|' in s) + '\n')
        o = run((E('AUTOONE_FEATGATE') or f'python3 -I {RR}/featgate-rows.py').split() + [p, H, '--from-head', B, '--planned', tf])
    finally:
        try: os.remove(tf)
        except OSError: pass
    for l in o.split('\n'):
        if l.startswith('FG-LABEL '): gated(l[9:].strip(), 'FEATURE-GATE-FIRST (A193)')
        elif l.startswith('FG-NOROW '): note('FEATURE-GATE-FIRST ' + l)
    for s_ in S[n0:]: rsn('T:' + slab(s_), 'FEATURE-GATE-FIRST (A193): a planned step tests the crate without the features its gated files need (the signer\'s fg_why)')
# (5) READY: no arm yet: the gates the signer keeps per PR go in now
if noarm:
    for g in kept:
        g0 = len(GT); gate(g, 'KEPT at READY (no arm result)')
        for t_ in GT[g0:]: rsn(t_, f'A: no arm result; GATE-PER-PR {g} kept: {kept[g]}')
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
# optimiser 13 Dec RED-AT-HEAD (XO ask 05:1xZ, install-first; waste seen right after the Captain's no-ceiling order: #86374 8be4b5c3
# had T:flutter-analyze re-placed at 04:56Z and 05:06Z and red both times): a test step whose label already ran RED at this head
# (an ended record, not green anywhere at the head, none queued or running) is not placed again. The head has not changed, so the
# result cannot; it is the owner's to fix or push. Gates already behave this way (RAN = CARRIED). AUTOONE_RED_REPLACE=1 turns
# this off. One NOTE a step, so it is never silent.
if E('AUTOONE_RED_REPLACE', '0') != '1':
    red_ = [s for s in S if slab(s) and slab(s) in rlab and slab(s) not in lab]
    if red_:
        S = [s for s in S if s not in red_]
        for s in red_: note(f'RED-AT-HEAD T:{slab(s)}: it already ran red at this head and the head has not changed; not placed again (the owner fixes it or pushes)')
for s in S: print('STEP ' + s)
for t in GT: print('GATE ' + t)
for t in GT:
    if t in CM and E('AUTOONE_RELOOK', '1') == '1': print('CMDL ' + t)
for g in KEEP: print('KEEP ' + g)
if EXACT:   # RELOOK v3 (c): one reason line per piece ("RSN <piece>\t<reason>"); a piece no reason named = a v8 changed-path step
    for s in S: print('RSN ' + 'T:' + slab(s) + '\t' + ' '.join(RSN.get('T:' + slab(s), 'the changed paths need it (v8 step, no signer reason names it)').split()))
    for t in GT: print('RSN ' + t + '\t' + ' '.join(RSN.get(t, '-').split()))
if sac: print(f'SAC {sac} {nd}')
for n_ in notes: print('NOTE ' + ' '.join(n_.split()))
