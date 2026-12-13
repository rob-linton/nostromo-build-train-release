#!/bin/bash
# STAGED (L6 12 Dec): grade the scheduled whole-suite rows at <sha40> against scripts/ci-baselines/*-failing.tsv at that sha.
# Pulls the host raw logs read-only through bh.sh; GREEN only if every grade passes AND each log has per-binary results
# (a log with no "test result:" line is NO DATA, never green). On GREEN writes last-green-wholesuite.sha (the skip rule).
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34): usage now sched-wholesuite-grade.sh <sha40> [main|int] (default main, as before).
#   main: crsched + crapisched against the baselines (unchanged) + the GATES34 rows crschedg/crschedgc + the feature variants
#         gatedcrschedv + the lint rows crlint/crlintt.
#   int:  the SAME at int's tip (Captain via XO: both branches): crschedi + crapischedi against the baselines AT THAT SHA,
#         crschedgi/crschedgic, gatedcrschedvi, crlinti/crlintit.
#   The gate list is rr/lintcut/gates34-sched.sh G34_ALL (SCHED_G34_DEF overrides, tests).
# GATES34 grade, per gate script, from the gaterow row's own lines: GREEN = every "GATEEV-VERDICT script=<gate> " line has rc=0
# src=repo bad=0, every "GATEEV-STRICT script=<gate> " line sbad=0, and its "== rc=0 T:<gate stem>..." step line is there.
# RED = any of those fails. MISSING = no GATEEV line for it in a row that ended (DETACHED-END): a red too. PENDING = the row has
# not ended: no verdict yet. GREEN for the skip rule now needs the three gates green as well (lint stays outside the skip rule).
# OWNER lines (scheduled reds get an owner within one tick): every final red (a gate, a lint step "== rc!=0 T:clippy-...", a
# baseline-graded failing test) goes to a lane by rr/lintcut/sched-owners.tsv (first matching ERE on the red item; no match = XO).
# One line per lane: "OWNER <lane> <branch> <sha8>: <red>; <red> (suspects: #PR ...)", a zero-leak red FIRST (ZEROLEAK_RE on the
# item). Suspects = the first-parent merges since the branch's last green sha that touched the gate's inputs (all merges for a
# lint or test red), at most 8. Each new OWNER line is appended once to state/owners.log, which the grade tick reads.
# RED-OWNER NET, both branches: when the branch's gates, variants and lint are all final and GREEN at <sha>, the sha40 is appended
# to rr/main-last-green.txt (main) or rr/int-last-green.txt (int) (newest last, never twice; MAIN_LAST_GREEN_FILE /
# INT_LAST_GREEN_FILE override). When one is RED, the grade runs rr/main-red-owner.sh <sha40> (main; MAIN_RED_OWNER overrides) or
# rr/branch-red-owner.sh --branch int <sha40> (int: merges from rr/automerge-l9.log; INT_RED_OWNER overrides), each reading the
# green from its file, and its MAIN-RED-OWNER / INT-RED-OWNER line joins the owner output (stdout and state/owners.log).
# Optimiser spec 13 Dec 2026, staged by L6: the net and the OWNER suspects now count from each red check's OWN last green
#   (lastgreen.py's $LASTGREEN_DIR/<br>.tsv; lgof below), one owner call per distinct last green; no per-check green = as above.
# Exit: 0 GREEN, 1 RED, 2 NO DATA, 3 PENDING (a row still running; reds already final are owned anyway).
# Test hooks: SCHED_LOG_DIR=<dir> reads <dir>/<tag>-<sha8>-*.log instead of bh.sh; SCHED_STATE_DIR, SCHED_OWNERS override paths.
# L6 12 Dec (schedpath, host paths checked 08:4xZ): every row log on the host is ~/review_lane/detached/<tag>-<sha8>-<slot>.log
#   (gaterow, rows runner, gated, feit, cut33pp alike); raw/ holds almost no row logs, so the old raw/<tag>-... read found nothing.
#   A cut33pp row (crapisched, crapischedi: L6_PPTAG=<tag>) keeps its step outputs in ~/review_lane/raw/<tag>/<sha8>-<step>.out
#   (queue-X-cut33pp.sh:17,21), never raw/cut33pp/ for these tags. SCHED_HOST_ROOT=<dir> reads that same layout under a local dir
#   (<dir>/detached/..., <dir>/raw/<tag>/...; the test fixture). SCHED_LOG_DIR (flat) still works; its outputs are <dir>/<tag>/<sha8>-*.out.
#   The api leg of a cut33pp row is nextest output, which ci-test-baseline-grade.py cannot parse (it reads cargo's "Running" and
#   "test ... FAILED" lines): each nextest "FAIL [..] <binary-id> <test>" line is added to the graded log in cargo form, so a new
#   api failure is graded against the baseline instead of passing unseen (real case: crapi5d7e-7a5e22c4, api-full rc=100).
# Proof hooks (real rows, any tag): SCHED_TAG_WS (whole-suite tags), SCHED_TAG_G (gate row stem; <stem>c is its non-DB row),
#   SCHED_TAG_V (variants row), SCHED_TAG_L (lint rows); set to empty to skip that part. Unset = the scheduled tags below.
# L6 12 Dec (schedpend): a whole-suite row without its DETACHED-END line is PENDING, never NO DATA: the grade tick (every 10 min,
#   from the fire) treats rc 2 as final, so a row still queued or running was graded NO DATA once and never again. And rc 2 while
#   anything is pending is rc 3 (grade again next tick); NO DATA is final only for a row that ended with 0 result lines.
# L6 12 Dec (zlfloor v3; observer MUST-FIX): + the per-binary floor (rr/lintcut/zl-floor.py) over the ended whole-suite rows: a
#   zero-leak or listed security binary that ran 0 tests is red, passing zero-leak nextest binaries count, none at all = MISSING.
# PARALLEL GATES (XO order 14 Dec 2026, observer YES on the optimiser's measurement), staged by L6: a fire now places ONE row per gate
#   (gates34-sched.sh g34_gate_waverows: stem <GT>g<k>, k = g34_gkey <script>). Each gate is graded from ITS OWN row's log with the
#   same g34_grade rules (GREEN/RED/MISSING/PENDING/NOT-RUN per gate unchanged; the line still names <GT>-<sha8>). Its row never
#   launched (no log and no state.db row for the stem at the sha): NOT-RUN at once when the gate ledger (state/g34-gates.log) says
#   NOROW, NOTOKENS, NO-PICK or REFUSED for it; otherwise PENDING until SCHED_G34_NOTRUN_AFTER_S (21600 s, the tick's final clock;
#   waves + the 4 h pick loop end before it) past the fire, then NOT-RUN. A row that launched and has not ended stays PENDING; one that
#   ended without GATEEV stays MISSING. A fire launched before the install (rows <GT> and <GT>c, no per-gate ledger line) grades
#   exactly as before (g34m below). The zero-leak floor reads the per-gate rows' gate logs the same way.
# In plain English: check the twice-daily results, and name who fixes each failure, worst (a data leak) first.
set -u; S=${1:?sha40}; BR=${2:-main}; [[ "$S" =~ ^[0-9a-f]{40}$ ]] || exit 2; case "$BR" in main|int) ;; *) echo "GRADE-ERROR branch '$BR' is not main or int"; exit 2;; esac
# proof mode (any SCHED_TAG_* set): needs its own SCHED_STATE_DIR, and never writes a green or last-green file
PROOF=${SCHED_TAG_WS+1}${SCHED_TAG_G+1}${SCHED_TAG_V+1}${SCHED_TAG_L+1}${SCHED_TAG_CR+1}${SCHED_COV+1}; [ -z "$PROOF" ] || [ -n "${SCHED_STATE_DIR:-}" ] || { echo "GRADE-ERROR proof hooks (SCHED_TAG_*) need SCHED_STATE_DIR"; exit 2; }
C=/home/reviewer/src/sample_project6; W=${SCHED_STATE_DIR:-/var/tmp/example-lane/rr/lintcut/state}; O=$W/grade-${S:0:8}${BR/main/}; mkdir -p $O
H=${L6_SCHED_HOST:-worker_b}; s8=${S:0:8}; rc=0; pend=0
# L6 12 Dec (attempt fix; L8 and L2: int a9f2d3cc graded crschedgi-a9f2d3cc-m, a moved notrun row, as "ended, no GATEEV": 11 gates
#   MISSING while crschedgi-a9f2d3cc-2f still ran). fetch grades ONE attempt per <tag>-<sha8>: the newest one in the train's state.db
#   (rows.stem = <tag>, rows.sha8; newest = launched_at, else queued_at, else started_at) that is neither a notrun row cancelled while
#   queued or moved by the slot mover, nor a tag with a VOID line in rr/void-rows.txt (a stopped rc=143 row is never graded RED).
#   No such attempt, or the chosen one has no log yet: one not-ended marker line, which every grader below reads as PENDING (never
#   MISSING). state.db without any row for the stem, or unreadable: as before (every attempt's log). SCHED_STATE_DB, SCHED_VOID_ROWS:
#   test overrides.
attempt() {  # attempt <tag>: prints "<slot> <state>", "SKIP <why>" or "ALL"; then one "DROP <tag> <rc>" line per dropped attempt
  python3 -I - "${SCHED_STATE_DB:-/home/reviewer/train-v3/state.db}" "${SCHED_VOID_ROWS:-/var/tmp/example-lane/rr/void-rows.txt}" "$1" "$s8" <<'PY' 2>/dev/null || echo ALL
import os, sqlite3, sys
db, vf, stem, s8 = sys.argv[1:5]
if not os.path.isfile(db): print('ALL'); sys.exit(0)
void = set()
if os.path.isfile(vf):
    for l in open(vf, errors='replace'):
        f = l.split()
        if len(f) >= 2 and f[1].startswith('VOID'): void.add(f[0])
c = sqlite3.connect('file:' + db + '?mode=ro', uri=True, timeout=20)
rows = c.execute("select tag, slot, state, coalesce(notrun, ''), coalesce(launched_at, queued_at, started_at, 0), rc from rows where stem = ? and sha8 = ?", (stem, s8)).fetchall()
if not rows: print('ALL'); sys.exit(0)
ok, why, drop = [], [], []
for tag, slot, st, nr, t, rc in rows:
    if st == 'notrun' and ('cancelled-while-queued' in nr or 'moved-by-slot-mover' in nr): why.append(f'{tag} notrun ({nr})'); drop.append((tag, rc)); continue
    if tag in void: why.append(f'{tag} VOID'); drop.append((tag, rc)); continue
    ok.append((float(t or 0), slot, st))
print('%s %s' % max(ok)[1:] if ok else 'SKIP ' + '; '.join(why))
for tag, rc in drop: print('DROP %s %s' % (tag, rc if rc is not None else '-'))
PY
}
# Observer 12 Dec (A4 condition): a FAIL inside a dropped (VOID or moved) attempt at the SAME sha is evidence. The newest attempt
#   still grades its rows, and each dropped attempt prints one line:
#     PRIOR-ATTEMPT-FAIL <row id> <failed tests or gate:<script>> (gate <g>)  a failed test ("test X ... FAILED", nextest "FAIL [")
#       or a GATEEV-VERDICT rc other than 0 and 143. <g> = each failing verdict's script, else the row's own gate (SCHED_STEM_GATE),
#       else "-". <g> in rr/security-gates.txt: RED (kind gate) until rr/prior-fail-explained.txt has a CHECKED line for it (v3,
#       below); otherwise an owner line for the gate's lane (kind note: not a red, the green file is still written).
#     PRIOR-ATTEMPT-KILLED <row id> ...  rc 143 with no such FAIL (killed mid-run, e.g. the last "test X ..." line unfinished): not a fail.
SECG=${SCHED_SECURITY_GATES:-/var/tmp/example-lane/rr/security-gates.txt}; PFX=${SCHED_PRIOR_EXPLAINED:-/var/tmp/example-lane/rr/prior-fail-explained.txt}
# attempt-v3 (observer with the XO, 13 Dec; the rule is the header of rr/prior-fail-explained.txt). A security PRIOR-ATTEMPT-FAIL is
#   explained ONLY by a CHECKED line "<row id> <cause> <evidence path> <rerun row id> CHECKED <observer|xo> <UTC stamp>": the row id
#   is the dropped attempt's; cause killed-mid-test|disk-wipe|host-OOM|infra-timeout; the rerun row is in state.db at the same sha8,
#   ended, rc 0. Anything else (not CHECKED, another cause or checker, a bad stamp, a rerun not green) is PRIOR-EXPLAINED-REFUSED
#   <row id> <reason>, and the gate stays RED. Append-only: the grader records each entry's row id and the sha256 of its first 4
#   fields in PFH (its own state dir; appending " CHECKED ..." keeps the hash). A recorded row id gone, or its hash changed:
#   PRIOR-EXPLAINED-TAMPER <row id>, and the whole file is refused (no line explains). Read once per grade, before any fetch.
#   Lines for gates outside the security set never matter (still recorded). SCHED_PRIOR_HASHES: test override.
PFH=${SCHED_PRIOR_HASHES:-$W/prior-explained.hashes}
pfx_load() {  # writes $O/pfx.ok ("<row id>\t<cause> (CHECKED ...)") and $O/pfx.refused ("<row id>\t<reason>"); prints TAMPER lines
  python3 -I - "$PFX" "$PFH" "${SCHED_STATE_DB:-/home/reviewer/train-v3/state.db}" "$O" <<'PY' || echo "PRIOR-EXPLAINED-TAMPER - the check itself failed (rc $?): no line explains"
import hashlib, os, re, sqlite3, sys
pf, hf, db, out = sys.argv[1:5]
CAUSES = ('killed-mid-test', 'disk-wipe', 'host-OOM', 'infra-timeout')
ent = []
if os.path.isfile(pf):
    for l in open(pf, errors='replace'):
        t = l.strip()
        if not t or t.startswith('#'): continue
        f = t.split(); ent.append((f[0], hashlib.sha256(' '.join(f[:4]).encode()).hexdigest(), f))
rec = {}
if os.path.isfile(hf):
    for l in open(hf):
        p = l.split()
        if len(p) == 2: rec.setdefault(p[0], p[1])
tamper, seen = [], {}
for rid, h, f in ent:
    if rid in rec and rec[rid] != h: tamper.append(rid + ' first-4-fields-changed')
    elif rid in seen and seen[rid] != h: tamper.append(rid + ' a second line with the same row id differs')
    seen.setdefault(rid, h)
for rid in rec:
    if rid not in seen: tamper.append(rid + ' recorded-line-removed')
new = [(r, h) for r, h in seen.items() if r not in rec]
if new:
    with open(hf, 'a') as w:
        for r, h in new: w.write(f'{r} {h}\n')
ok, ref = {}, {}
c = None
if os.path.isfile(db):
    c = sqlite3.connect('file:' + db + '?mode=ro', uri=True, timeout=20)
for rid, h, f in ent:
    if tamper: ref[rid] = 'the whole file is refused (PRIOR-EXPLAINED-TAMPER)'; continue
    why = None
    if len(f) == 4: why = 'not CHECKED'
    elif len(f) != 7 or f[4] != 'CHECKED': why = 'malformed (want <row id> <cause> <evidence path> <rerun row id> CHECKED <observer|xo> <UTC stamp>)'
    elif f[1] not in CAUSES: why = 'cause %s is not one of %s' % (f[1], '|'.join(CAUSES))
    elif f[5] not in ('observer', 'xo'): why = 'checker %s is not observer or xo' % f[5]
    elif not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?Z', f[6]): why = 'stamp %s is not a UTC ISO time' % f[6]
    else:
        m = re.search(r'-([0-9a-f]{8})-[^-]+$', rid); s8 = m.group(1) if m else '?'
        r = c.execute('select sha8, state, rc from rows where tag = ?', (f[3],)).fetchone() if c else None
        if r is None: why = 'rerun %s is not in state.db' % f[3]
        elif r[0] != s8: why = 'rerun %s is at sha8 %s, not %s' % (f[3], r[0], s8)
        elif r[1] != 'ended' or str(r[2]) != '0': why = 'rerun %s is state=%s rc=%s, not ended rc 0' % (f[3], r[1], r[2])
    if why: ref[rid] = why
    else: ok[rid] = '%s (CHECKED %s %s; evidence %s; rerun %s ended rc 0)' % (f[1], f[5], f[6], f[2], f[3]); ref.pop(rid, None)
with open(os.path.join(out, 'pfx.ok'), 'w') as w:
    for k, v in ok.items(): w.write(f'{k}\t{v}\n')
with open(os.path.join(out, 'pfx.refused'), 'w') as w:
    for k, v in ref.items():
        if k not in ok: w.write(f'{k}\t{v}\n')
for t in tamper: print('PRIOR-EXPLAINED-TAMPER ' + t)
PY
}
SCHED_STEM_GATE=${SCHED_STEM_GATE:-crsched=scripts/check-tests-lane.sh crschedi=scripts/check-tests-lane.sh}
rawlog() {  # rawlog <row id> <outfile>: one attempt's row log, read-only
  if [ -n "${SCHED_LOG_DIR:-}" ]; then cat "$SCHED_LOG_DIR"/$1.log > $2 2>/dev/null
  elif [ -n "${SCHED_HOST_ROOT:-}" ]; then cat "$SCHED_HOST_ROOT"/detached/$1.log > $2 2>/dev/null
  else bash /var/tmp/lane-fleet/bh.sh $H run "cat ~/review_lane/detached/$1.log 2>/dev/null" > $2 2>/dev/null; fi; }
priorscan() {  # priorscan <log> <db rc>: "FAIL <names>" + one "GATE <script>" per failing verdict, or "KILLED <last test line>", or nothing
  awk -v rc="$2" '/^-- tail$/ {tl = 1} tl {next}
    /^test .* \.\.\. FAILED$/ {f[$2] = 1; next}
    /^ *FAIL \[/ {n = $NF; f[$(NF - 1) "::" n] = 1; next}
    /^test / {last = $0}
    /^GATEEV-VERDICT / {s = ""; r = ""; for (i = 2; i <= NF; i++) { if ($i ~ /^script=/) s = substr($i, 8); if ($i ~ /^rc=/) r = substr($i, 4) }
      if (r != "0" && r != "143" && s != "") g[s] = 1}
    /^DETACHED-END rc=/ {e = $2; sub(/^rc=/, "", e)}
    END { x = ""; for (k in f) x = x (x ? "," : "") k; for (k in g) x = x (x ? "," : "") "gate:" k
      if (x != "") { print "FAIL " x; for (k in g) print "GATE " k; exit }
      if (rc == "143" || e == "143") print "KILLED " (last != "" ? last : "(no test line)") }' "$1"; }
prior() {  # prior <stem> <DROP lines>: the evidence of each dropped attempt, once per grade
  local t r x gs g c
  while read -r _ t r; do [ -n "$t" ] || continue
    grep -qxF "$t" $O/prior.seen 2>/dev/null && continue; echo "$t" >> $O/prior.seen
    rawlog $t $O/prior-$t.log; x=$(priorscan $O/prior-$t.log "$r")
    case "$x" in
      KILLED*) echo "PRIOR-ATTEMPT-KILLED $t ${x#KILLED } (rc 143 mid-run: not a fail)";;
      FAIL*) gs=$(sed -n 's/^GATE //p' <<< "$x"); x=$(head -n 1 <<< "$x"); x=${x#FAIL }
        [ -n "$gs" ] || gs=$(tr ' ' '\n' <<< "$SCHED_STEM_GATE" | sed -n "s|^$1=||p"); [ -n "$gs" ] || gs=-
        for g in $gs; do
          if grep -qxF -- "$g" "$SECG" 2>/dev/null; then c=$(awk -F'\t' -v t="$t" '$1 == t {print $2; exit}' $O/pfx.ok 2>/dev/null)
            if [ -n "$c" ]; then echo "PRIOR-ATTEMPT-FAIL $t $x (gate $g) EXPLAINED: $c"; continue; fi
            c=$(awk -F'\t' -v t="$t" '$1 == t {print $2; exit}' $O/pfx.refused 2>/dev/null); [ -n "$c" ] && echo "PRIOR-EXPLAINED-REFUSED $t $c"
            echo "PRIOR-ATTEMPT-FAIL $t $x (gate $g) RED: security gate, needs a CHECKED line for $t in $(basename $PFX)"
            rc=$(( rc == 0 ? 1 : rc )); printf 'PRIOR-ATTEMPT-FAIL %s %s (gate %s; security, unexplained)\tgate\t%s\n' "$t" "$x" "$g" "$g" >> $REDS
          else echo "PRIOR-ATTEMPT-FAIL $t $x (gate $g)"; printf 'PRIOR-ATTEMPT-FAIL %s %s (gate %s)\tnote\t%s\n' "$t" "$x" "$g" "$g" >> $REDS; fi; done;;
    esac; done <<< "$2"; }
fetch() {  # fetch <tag> <outfile>: the chosen attempt's row log detached/<tag>-<sha8>-<slot>.log (attempt fix), read-only
  local a d g=*; a=$(attempt $1); d=$(grep '^DROP ' <<< "$a"); a=$(head -n 1 <<< "$a"); [ -n "$d" ] && prior $1 "$d"
  case "$a" in
    SKIP*) echo "GRADE ATTEMPT $1-$s8 none to grade: ${a#SKIP } (graded PENDING)"; echo "ATTEMPT-SKIPPED $1-$s8 ${a#SKIP }" > $2; return;;
    ALL|'') ;;
    *) g=${a%% *};;
  esac
  if [ -n "${SCHED_LOG_DIR:-}" ]; then cat "$SCHED_LOG_DIR"/$1-$s8-$g.log > $2 2>/dev/null
  elif [ -n "${SCHED_HOST_ROOT:-}" ]; then cat "$SCHED_HOST_ROOT"/detached/$1-$s8-$g.log > $2 2>/dev/null
  else bash /var/tmp/lane-fleet/bh.sh $H run "cat ~/review_lane/detached/$1-$s8-$g.log 2>/dev/null" > $2 2>/dev/null; fi
  if [ "$g" != '*' ] && [ ! -s $2 ]; then case "${a#* }" in queued|running) echo "ATTEMPT-NOLOG-YET $1-$s8-$g ${a#* }" > $2;; esac; fi; }
fetchout() {  # fetchout <pptag> <outfile>: a cut33pp row's step outputs raw/<pptag>/<sha8>-*.out, read-only
  if [ -n "${SCHED_LOG_DIR:-}" ]; then cat "$SCHED_LOG_DIR"/$1/$s8-*.out > $2 2>/dev/null
  elif [ -n "${SCHED_HOST_ROOT:-}" ]; then cat "$SCHED_HOST_ROOT"/raw/$1/$s8-*.out > $2 2>/dev/null
  else bash /var/tmp/lane-fleet/bh.sh $H run "cat ~/review_lane/raw/$1/$s8-*.out 2>/dev/null" > $2 2>/dev/null; fi; }
fetchgl() {  # fetchgl <tag> <outfile>: the row's full gate logs raw/gate-logs/<tag>-<sha8>-*.log, read-only (zlfloor v3.1)
  if [ -n "${SCHED_LOG_DIR:-}" ]; then cat "$SCHED_LOG_DIR"/gate-logs/$1-$s8-*.log > $2 2>/dev/null
  elif [ -n "${SCHED_HOST_ROOT:-}" ]; then cat "$SCHED_HOST_ROOT"/raw/gate-logs/$1-$s8-*.log > $2 2>/dev/null
  else bash /var/tmp/lane-fleet/bh.sh $H run "cat ~/review_lane/raw/gate-logs/$1-$s8-*.log 2>/dev/null" < /dev/null > $2 2>/dev/null; fi; }
nx2cargo() {  # nx2cargo <log>: each nextest "FAIL [ 1.0s] (i/n) <crate>::<bin> <test>" line (also SIGSEGV/SIGABRT/TIMEOUT) once, in
  # the cargo form ci-test-baseline-grade.py reads: target = <bin> (a lib binary id "<crate>" = the crate name with _ for -)
  awk 'match($0, /^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) +\[ *[0-9.]+s\] +(\([0-9]+\/[0-9]+\) +)?/) { r = substr($0, RLENGTH + 1); n = split(r, a, / +/)
    if (n < 2) next; b = a[1]; t = a[2]; if (b ~ /::/) { sub(/^[^:]*::/, "", b); sub(/^(bin|test|bench|example)\//, "", b) } else gsub(/-/, "_", b)
    if (s[b " " t]++) next; print "     Running nextest " a[1] " (nextest/deps/" b "-0000000000000000)"; print "test " t " ... FAILED" }' "$1"; }
REDS=$O/reds.txt; : > $REDS   # "<item>\t<kind>\t<gate-or-->"
rm -f $O/prior.seen $O/pfx.ok $O/pfx.refused   # attempt-v3: $O is reused by every tick; v2 kept prior.seen, so a later tick skipped the evidence
pfx_load   # attempt-v3: the explained file, checked once per grade (append-only sidecar), before any fetch
if true; then   # both branches (was main only)
git -C $C show $S:scripts/ci-test-baseline-grade.py > $O/grade.py; for b in sample_project-api sample_storage-api; do git -C $C show $S:scripts/ci-baselines/$b-failing.tsv > $O/$b.tsv; done
cat $O/sample_project-api.tsv <(grep -v '^#' $O/sample_storage-api.tsv) > $O/all.tsv
BT="crsched crapisched"; [ "$BR" = int ] && BT="crschedi crapischedi"; BT=${SCHED_TAG_WS-$BT}; BTE=
for t in $BT; do
  fetch $t $O/$t.log   # the row log; a cut33pp row (crapi*) adds its step outputs raw/<tag>/<sha8>-*.out
  case "$t" in crapi*) fetchout $t $O/$t.out; cat $O/$t.out >> $O/$t.log;; esac
  nx2cargo $O/$t.log > $O/$t.nx; cat $O/$t.nx >> $O/$t.log
  grep -q '^DETACHED-END ' $O/$t.log || { echo "GRADE $t-$s8 PENDING (row not ended: no DETACHED-END yet)"; pend=1; continue; }
  BTE="$BTE $t"   # zlfloor v3: ended whole-suite rows, for the per-binary floor below
  n=$(grep -c 'test result:' $O/$t.log); [ "$n" -gt 0 ] || { echo "GRADE $t-$s8 NO DATA (0 result lines)"; rc=2; continue; }
  python3 -I $O/grade.py --log $O/$t.log --baseline $O/all.tsv > $O/$t.grade 2>&1; g=$?; echo "GRADE $t-$s8 rc=$g binaries=$n :: $(tail -n 1 $O/$t.grade)"
  if [ $g != 0 ]; then rc=1
    # the failing tests the log names (the baseline grade decides red; these are its candidates, for the owner line)
    ft=$(grep -oE '^test [^ ]+ \.\.\. FAILED' $O/$t.log | awk '{print $2}' | sort -u | head -n 20)
    [ -n "$ft" ] || ft="$t baseline grade rc=$g"
    while read -r x; do printf '%s: %s\ttest\t-\n' "$t" "$x" >> $REDS; done <<< "$ft"; fi
  # L6 13 Dec (XO YES, serial tail; install-first, observer reviews after; L6 decision Q2): a row with a T:api-full-serial-tail step
  # (queue-X-cut33pp.sh, when rr/serial-tail-tests.txt lists tests) is graded on that step too. Its "== rc=N" line with N != 0, or
  # any SERIAL-TAIL NOT-RUN / NAME-MISSING / COUNT MISMATCH / LIST-MALFORMED line, is RED with the line quoted as the reason: those
  # leave no FAIL line, so the baseline grade above cannot see them. One "GRADE TAIL <row> GREEN|RED ..." line either way. A row with
  # no tail step is graded exactly as before. In plain English: the serial tail's verdict counts in the scheduled grade.
  trc=$(grep -aE '^== rc=[0-9]+ T:api-full-serial-tail$' $O/$t.log | tail -n 1 | sed -E 's/^== rc=([0-9]+) .*/\1/')
  tbad=$(grep -aE '^SERIAL-TAIL (NOT-RUN|NAME-MISSING|COUNT MISMATCH|LIST-MALFORMED)' $O/$t.log | cut -c1-240)
  if [ -n "$trc$tbad" ]; then
    if [ "${trc:-0}" = 0 ] && [ -z "$tbad" ]; then echo "GRADE TAIL $t-$s8 GREEN rc=0 :: $(grep -aE '^SERIAL-TAIL (COUNT OK|n=)' $O/$t.log | tail -n 2 | paste -sd';' | sed 's/;/; /g')"
    else rc=$(( rc == 0 ? 1 : rc )); twhy=${tbad:-"T:api-full-serial-tail rc=$trc (no SERIAL-TAIL verdict line: a tail test failed, see its FAIL lines)"}
      echo "GRADE TAIL $t-$s8 RED rc=${trc:-none} :: $(head -n 4 <<< "$twhy" | paste -sd';' | sed 's/;/; /g')"
      while IFS= read -r x; do printf '%s: T:api-full-serial-tail rc=%s: %s\ttest\t-\n' "$t" "${trc:-none}" "$x" >> $REDS; done <<< "$twhy"; fi
  fi
done
# zlfloor v3 (observer MUST-FIX): the per-binary floor over the ENDED whole-suite rows (rr/lintcut/zl-floor.py, lists at <sha>): a
# zero-leak binary that failed or ran 0 tests, or a listed security binary that ran 0 tests, is a red (zero-leak owned first).
GT=crschedg; LT="crlint crlintt"; VT=gatedcrschedv; [ "$BR" = int ] && { GT=crschedgi; LT="crlinti crlintit"; VT=gatedcrschedvi; }
GT=${SCHED_TAG_G-$GT}; LT=${SCHED_TAG_L-$LT}; VT=${SCHED_TAG_V-$VT}   # proof hooks; unset = the scheduled tags
# zlfloor v3.1 (observer condition via XO 10:2xZ item 4): the cut-ready non-backend rows, tags <CP><group> (precut-tags.sh
# CUTREADY_GROUPS; crsched<group> at main, crschedi<group> at int; SCHED_TAG_CR overrides, empty = none). A row with no log yet is
# PENDING until SCHED_MISSING_AFTER_S (default 18000 s = 5 h; slot picking gives up after 4 h) past the fire (state/fired-<br>.sha
# mtime when it holds this sha; SCHED_FIRED_AT=<epoch> overrides), then MISSING, a red. Graded below (GRADE STEPS lines).
. "${PRECUT_TAGS_DEF:-/var/tmp/example-lane/rr/lintcut/precut-tags.sh}"
CP=crsched; [ "$BR" = int ] && CP=crschedi; CRT=${SCHED_TAG_CR-$(cutready_tags $CP | paste -sd' ') ${CP}sec}   # + L4's CI security jobs row
FA=; [ "$(cat $W/fired-$BR.sha 2>/dev/null)" = "$S" ] && FA=$(stat -c %Y $W/fired-$BR.sha); FA=${SCHED_FIRED_AT:-$FA}
mf=1; [ -n "$FA" ] && [ $(( $(date +%s) - FA )) -lt ${SCHED_MISSING_AFTER_S:-18000} ] && mf=0
# PARALLEL GATES (header): the gate definitions are sourced here now (were sourced at the GATES34 grade below; definitions only), as the
# floor below already needs the per-gate stems. g34m: the gate form at this sha, "pergate" or "two" (the old <GT>/<GT>c rows).
. "${SCHED_G34_DEF:-/var/tmp/example-lane/rr/lintcut/gates34-sched.sh}"
g34m() { g34_gled_any "$GT" "$s8" && { echo pergate; return; }
  { [ "$(attempt $GT | head -n 1)" != ALL ] || [ "$(attempt ${GT}c | head -n 1)" != ALL ]; } && { echo two; return; }
  [ -f "${SCHED_STATE_DB:-/home/reviewer/train-v3/state.db}" ] && { echo pergate; return; }
  if [ -n "${SCHED_LOG_DIR:-}" ]; then ls "$SCHED_LOG_DIR"/$GT-$s8-*.log "$SCHED_LOG_DIR"/${GT}c-$s8-*.log > /dev/null 2>&1 && echo two || echo pergate
  elif [ -n "${SCHED_HOST_ROOT:-}" ]; then ls "$SCHED_HOST_ROOT"/detached/$GT-$s8-*.log "$SCHED_HOST_ROOT"/detached/${GT}c-$s8-*.log > /dev/null 2>&1 && echo two || echo pergate
  else echo two; fi; }   # no state.db at all: as before
G34M=two; [ -n "$GT" ] && G34M=$(g34m)
gnr=1; [ -n "$FA" ] && [ $(( $(date +%s) - FA )) -lt ${SCHED_G34_NOTRUN_AFTER_S:-21600} ] && gnr=0   # 1 = past the never-launched clock
declare -A G34F=()
g34pf() { [ -n "${G34F[$1]:-}" ] && return 0; G34F[$1]=1; fetch $1 $O/$1.log; }   # g34pf <stem>: fetch a per-gate row once per grade
g34pw() { local w; w=$(g34_gled_last "$1-$s8"); echo "${w%% *}"; }   # g34pw <stem>: its newest ledger word
g34pnr() { [ -s $O/$1.log ] && return 1; case "$(g34pw $1)" in NOROW|NOTOKENS|NO-PICK|REFUSED) return 0;; esac; [ $gnr = 1 ]; }   # 0 = never launched, final
g34pv() { local g=$1 st=$2 w; w=$(g34pw $st)   # g34pv <gate> <stem>: the GRADE G34 line of one per-gate row
  if [ -s $O/$st.log ]; then G34_ALL="$g" g34_grade $O/$st.log $O/$st.log $GT $s8; return; fi
  case "$w" in NOROW|NOTOKENS|NO-PICK|REFUSED) echo "GRADE G34 $g $GT-$s8 NOT-RUN (row never launched: $w for $st-$s8 in the gate ledger)"; return;; esac
  if [ $gnr = 1 ]; then echo "GRADE G34 $g $GT-$s8 NOT-RUN (row never launched: no row or log for $st-$s8${w:+, ledger $w}, ${SCHED_G34_NOTRUN_AFTER_S:-21600} s after the fire)"
  else echo "GRADE G34 $g $GT-$s8 PENDING (row $st-$s8 not launched yet${w:+, ledger $w})"; fi; }
for t in $CRT; do fetch $t $O/$t.log; done; [ -n "$VT" ] && fetch $VT $O/$VT.log
# zlfloor v3.1 (observer ruling 1c): + the full gate logs (raw/gate-logs/<tag>-<sha8>-*.log) of the ended whole-suite rows (their own
# check-tests-lane log) and the ended gates34 rows <GT>/<GT>c: a row log keeps only a tail of a gaterow step. They only resolve what
# the row logs left uncovered; a listed binary that ran in no graded log is NOT-COVERED, a red.
zfl=(); for t in $BTE; do zfl+=(--log "$t=$O/$t.log"); done
if [ ${#zfl[@]} -gt 0 ]; then
  for t in $BTE; do fetchgl $t $O/$t.gl; [ -s $O/$t.gl ] && zfl+=(--gatelog "$t=$O/$t.gl"); done
  allend=1; [ "$(wc -w <<< "$BTE")" = "$(wc -w <<< "$BT")" ] || allend=0
  # v3.1: the ended cut-ready and variants row logs too (RESULT lines: crs3/<CP>s3 runs the sample_storage-api test-hooks binaries)
  for t in $CRT $VT; do if grep -q '^DETACHED-END ' $O/$t.log 2>/dev/null; then zfl+=(--gatelog "$t-row=$O/$t.log"); else allend=0; fi; done
  for t in $CRT; do grep -q '^DETACHED-END ' $O/$t.log 2>/dev/null && zfl+=(--log "$t-row=$O/$t.log"); done   # cargo sections (crks: keyservice)
  if [ -n "$GT" ] && [ "$G34M" = two ]; then for t in $GT ${GT}c; do fetch $t $O/$t.rowfl
    if grep -q '^DETACHED-END ' $O/$t.rowfl; then fetchgl $t $O/$t.gl; [ -s $O/$t.gl ] && zfl+=(--gatelog "$t=$O/$t.gl"); else allend=0; fi; done
  elif [ -n "$GT" ]; then for g in $G34_ALL; do t=$(g34_gstem $GT $g); g34pf $t   # PARALLEL GATES: each per-gate row; a never-launched one is final
    if grep -q '^DETACHED-END ' $O/$t.log; then fetchgl $t $O/$t.gl; [ -s $O/$t.gl ] && zfl+=(--gatelog "$t=$O/$t.gl"); elif ! g34pnr $t; then allend=0; fi; done; fi
  python3 -I "${ZL_FLOOR:-/var/tmp/example-lane/rr/lintcut/zl-floor.py}" --git $C --sha $S "${zfl[@]}" > $O/floor.out 2>&1; fr=$?
  [ -s $O/floor.out ] || echo "FLOOR-ERROR no output (rc=$fr)" > $O/floor.out
  grep -E '^(ZERO-LEAK|FLOOR)' $O/floor.out | sed 's/^/GRADE /'
  [ $fr = 0 ] || { rc=$(( rc == 0 ? 1 : rc )); printf 'FLOOR could not look (rc=%s)\ttest\t-\n' "$fr" >> $REDS; }
  # NOT-COVERED is final only when every whole-suite and gates34 row has ended (a running row may still cover it): else PENDING
  zn=0; while read -r k b v _; do case "$k $v" in "ZERO-LEAK GREEN") zn=$((zn + 1));;
    "ZERO-LEAK NOT-COVERED"|"FLOOR NOT-COVERED") if [ $allend = 1 ]; then rc=$(( rc == 0 ? 1 : rc )); printf '%s %s %s\ttest\t-\n' "$k" "$b" "$v" >> $REDS; else pend=1; fi;;
    "ZERO-LEAK RED"|"ZERO-LEAK RAN-0-TESTS"|"FLOOR RAN-0-TESTS"|"FLOOR RED") [ "$k" = ZERO-LEAK ] && zn=$((zn + 1)); rc=$(( rc == 0 ? 1 : rc )); printf '%s %s %s\ttest\t-\n' "$k" "$b" "$v" >> $REDS;; esac; done < $O/floor.out
  if [ $zn = 0 ] && [ $allend = 0 ]; then pend=1
  elif [ $zn = 0 ]; then echo "GRADE ZERO-LEAK MISSING (no zero-leak binary in the whole-suite rows)"; rc=$(( rc == 0 ? 1 : rc )); printf 'ZERO-LEAK MISSING in %s\ttest\t-\n' "$BT" >> $REDS; fi
fi
fi
# GATES34: every scheduled gate, from its two rows <GT> (DB) and <GT>c (non-DB); a gate's row has ended when its log has DETACHED-END
# (PARALLEL GATES: gates34-sched.sh is sourced above now; G34M=pergate grades each gate from its own row <GT>g<k>, g34pv above)
if [ -n "$GT" ]; then
if [ "$G34M" = two ]; then fetch $GT $O/$GT.db.log; fetch ${GT}c $O/$GT.nd.log; cat $O/$GT.db.log $O/$GT.nd.log > $O/$GT.log; ANL=$O/$GT.nd.log
else for g in $G34_ALL; do g34pf "$(g34_gstem $GT $g)"; done; ANL=$O/$(g34_gstem $GT Documentation/verification/check-anchors.py).log; fi
while read -r l; do set -- $l; g=$3; v=$5
  # L6 13 Dec (XO MINUTE 13:2xZ): check-anchors is n/a on INT scheduled grades, as on main's local-gates.tsv (triggered only by its
  #   own files). Int's anchor reds come from code merges and are cut-owned (Captain 09:06Z order; #86328: the cut runs fix-anchors
  #   --apply and check-anchors must end rc=0 there). Main grades are unchanged. In plain English: int no longer goes red on anchors.
  if [ "$BR" = int ] && [ "$g" = Documentation/verification/check-anchors.py ]; then echo "$l [N/A on int: cut-owned, XO 13:2xZ]"; continue; fi
  # L6 13 Dec (XO MINUTE 13:3xZ, optimiser): on MAIN scheduled grades check-anchors reports a DRIFT COUNT (its "GATEEV-BAD FAILED : N"
  #   line), never a red; PENDING still waits. It stays a HARD gate in the pre-cut set after the fix-anchors PR (#86328), not here.
  if [ "$BR" = main ] && [ "$g" = Documentation/verification/check-anchors.py ] && [ "$v" != GREEN ] && [ "$v" != PENDING ]; then
    adc=$(grep -aE '^GATEEV-BAD +FAILED +: *[0-9]+' $ANL 2>/dev/null | grep -oE '[0-9]+ *$' | tr -d ' ' | sort -nu | tail -n 1)
    echo "$l [DRIFT on main: ${adc:-?} anchor(s), reported not red; hard at the pre-cut set, XO 13:3xZ]"; continue; fi
  echo "$l"
  case "$v" in GREEN) ;; PENDING) pend=1;; *) rc=$(( rc == 0 ? 1 : rc )); printf '%s %s at %s\tgate\t%s\n' "$g" "$v" "$GT" "$g" >> $REDS;; esac
done < <(if [ "$G34M" = two ]; then g34_grade $O/$GT.db.log $O/$GT.nd.log $GT $s8; else for g in $G34_ALL; do g34pv "$g" "$(g34_gstem $GT $g)"; done; fi)
fi
# feature variants (every gated-rows.tsv row): a red step or MISSING is a red; part of the skip rule and the green file
if [ -n "$VT" ]; then
fetch $VT $O/$VT.log; vl=$(g34_vgrade $O/$VT.log $VT $s8); echo "$vl"; set -- $vl
# L6 14 Dec (ONE SERVER PRODUCT keep list): the observer's CLUSTER-KEEP-UNLISTED-FAIL lines, informational, after the GRADE line (never in REDS)
declare -F g34_vkeepnotes >/dev/null && g34_vkeepnotes $O/$VT.log
case "$4" in GREEN) ;; PENDING) pend=1;; *) rc=$(( rc == 0 ? 1 : rc )); printf '%s %s\tgate\t-\n' "$VT" "${vl#GRADE VAR $VT-$s8 }" >> $REDS;; esac
fi
# lint rows: a red step is a red (owner line); not part of the skip rule (as before)
lred=0; for t in $LT; do fetch $t $O/$t.log; grep -q '^DETACHED-END ' $O/$t.log || pend=1
  while read -r _ r l; do [ -n "$l" ] || continue; lred=1; echo "GRADE LINT $t-$s8 $l ${r}"; printf '%s %s at %s\tlint\t-\n' "$l" "$r" "$t" >> $REDS; done < <(grep -aE '^== rc=[1-9][0-9]* T:' $O/$t.log); done
# zlfloor v3.1: the cut-ready rows (logs fetched above): a red step, a step that ran 0 tests, or MISSING is a red (kind gate: it
# blocks the green file like a gate); PENDING waits
# L4's CI security row (crschedsec / crschedisec) is graded by its BUILDCHECK-VERDICT lines (gates34-sched.sh g34_buildcheck): each failing
# step is its own red line, MISSING (past the deadline) is red, and the BUILDCHECK-REPORT counts are printed and never gate.
for t in $CRT; do if g34_is_buildcheck "$t"; then v=
    while read -r l; do echo "$l"; case "$l" in "GRADE BUILDCHECK "*) set -- $l; v=$4;; "BUILDCHECK-RED "*) printf '%s %s\tgate\t-\n' "$t" "${l#BUILDCHECK-RED * }" >> $REDS;; esac
    done < <(g34_buildcheck $O/$t.log $t $s8 $mf)
    case "$v" in GREEN) ;; PENDING) pend=1;; RED) rc=$(( rc == 0 ? 1 : rc ));; *) rc=$(( rc == 0 ? 1 : rc )); printf '%s %s\tgate\t-\n' "$t" "${v:-NO-GRADE}" >> $REDS;; esac; continue; fi
  sl=$(g34_sgrade $O/$t.log $t $s8 $mf); echo "$sl"; set -- $sl
  case "$4" in GREEN) ;; PENDING) pend=1;; *) rc=$(( rc == 0 ? 1 : rc )); printf '%s %s\tgate\t-\n' "$t" "${sl#GRADE STEPS $t-$s8 }" >> $REDS;; esac; done
# zlfloor v3.1 (XO final scope (e)): L4's coverage inventory for this main fire (sched-wholesuite-v2.sh writes
# state/coverage-<sha8>.rc): 0 GREEN (and, outside proof mode, its tsv becomes the baseline); 1 a NEW NOWHERE row = RED (the
# baseline stays until the gap is closed or the XO accepts it by copying the tsv over the baseline); anything else = RED (could not
# look); no rc yet = PENDING until the same deadline as a missing row, then RED. SCHED_COV=0 skips it (a proof hook).
# Observer 12 Dec: the generator is the pinned rr/lintcut copy. Missing, another sha (now, or the sha the run recorded in .gen), or the
# run's own .notrun = NOT-RUN: a red that is never GREEN and never reaches the baseline copy. SCHED_COV_GEN: a proof hook (tests).
if [ "$BR" = main ] && [ "${SCHED_COV:-1}" != 0 ]; then cf=$W/coverage-$s8
  COVGEN=${SCHED_COV_GEN:-/var/tmp/example-lane/rr/lintcut/check-coverage-inventory.py}; COVPIN=dfa3dc4a619573ff; gs=$(sha256sum < "$COVGEN" 2>/dev/null | cut -c1-16); nr=
  if [ ! -s "$COVGEN" ]; then nr="generator missing"; elif [ "$gs" != $COVPIN ]; then nr="sha $gs != $COVPIN"
  elif [ -s $cf.notrun ]; then nr=$(sed -n '1s/^NOT-RUN //p' $cf.notrun); [ -n "$nr" ] || nr="unreadable .notrun"
  elif [ -s $cf.rc ] && [ "$(cat $cf.gen 2>/dev/null)" != $COVPIN ]; then nr="sha $(cat $cf.gen 2>/dev/null || echo none) != $COVPIN"; fi
  if [ -n "$nr" ]; then echo "GRADE COVERAGE $s8 NOT-RUN $nr"; rc=$(( rc == 0 ? 1 : rc )); printf 'COVERAGE NOT-RUN %s\tgate\t-\n' "$nr" >> $REDS
  elif [ -s $cf.rc ]; then cr=$(cat $cf.rc)
    case "$cr" in
      0) echo "GRADE COVERAGE $s8 GREEN (no new NOWHERE row vs the baseline; $(grep -vc '^#' $cf.tsv 2>/dev/null) rows)"; [ -z "$PROOF" ] && cp $cf.tsv $W/coverage-baseline.tsv;;
      1) cl=$(grep -m1 '^NEW-NOWHERE' $cf.out | cut -c1-300)   # rc 1 is also what a python traceback exits with: no NEW-NOWHERE line = could not look
        if [ -n "$cl" ]; then echo "GRADE COVERAGE $s8 RED ($cl)"; printf 'COVERAGE %s\tgate\t-\n' "$cl" >> $REDS
        else echo "GRADE COVERAGE $s8 RED (could not look: rc=1 and no NEW-NOWHERE line; $(tail -n 1 $cf.out 2>/dev/null | cut -c1-160))"; printf 'COVERAGE could not look rc=1\tgate\t-\n' >> $REDS; fi
        rc=$(( rc == 0 ? 1 : rc ));;
      *) cl=$(tail -n 1 $cf.out 2>/dev/null | cut -c1-200); echo "GRADE COVERAGE $s8 RED (could not look: rc=$cr ${cl})"; rc=$(( rc == 0 ? 1 : rc )); printf 'COVERAGE could not look rc=%s\tgate\t-\n' "$cr" >> $REDS;;
    esac
  elif [ $mf = 1 ]; then echo "GRADE COVERAGE $s8 MISSING (no inventory rc for this fire)"; rc=$(( rc == 0 ? 1 : rc )); printf 'COVERAGE MISSING\tgate\t-\n' >> $REDS
  else echo "GRADE COVERAGE $s8 PENDING (the inventory is still running)"; pend=1; fi; fi
# Optimiser spec 13 Dec 2026, staged by L6: per-check last greens. lastgreen.py (run by the grade tick before each grade) writes
#   $LASTGREEN_DIR/<br>.tsv (default /home/reviewer/train-v3/lastgreen): "check, last green sha40 or -, its tick, newest sha40,
#   newest verdict, merges". lgof maps one reds.txt line to its check key, as lastgreen.py names checks from this grade's own
#   GRADE lines: a gate item "<script> <V> at <tag>" (gate column = the script) is "G34 <script>"; a lint item "<T:step> rc=N at
#   <tag>" is "LINT <T:step>"; any other gate item whose first word is a row tag "<tag> ..." is "VAR|STEPS|BUILDCHECK <tag>". Whole-suite
#   test reds, ZERO-LEAK/FLOOR, COVERAGE and PRIOR-ATTEMPT-FAIL have no check key: they keep the old behaviour. A last green equal
#   to <sha> (the check was graded green here on an earlier tick, red now) counts as none. Prints "<sha40>\t<key>" or nothing.
LGD=${LASTGREEN_DIR:-/home/reviewer/train-v3/lastgreen}
lgof() {  # lgof <item> <kind> <gate-or-->
  awk -F'\t' -v it="$1" -v k="$2" -v g="$3" -v s="$S" 'BEGIN { split(it, w, " "); t = w[1]
      if (k == "lint") c["LINT " t] = 1
      else if (k == "gate") { if (g != "-" && index(it, g " ") == 1) c["G34 " g] = 1
        else if (t ~ /^[a-z][a-z0-9]*$/) { c["VAR " t] = 1; c["STEPS " t] = 1; c["BUILDCHECK " t] = 1 } } }
    !/^#/ && ($1 in c) && $2 ~ /^[0-9a-f]{40}$/ && $2 != s { print $2 "\t" $1; exit }' "$LGD/$BR.tsv" 2>/dev/null; }
# red-owner net, both branches: gates + variants + lint, all final
mro=; if true; then
  gred=$(cut -f2 $REDS | grep -c gate)
  if [ "$BR" = main ]; then MLG=${MAIN_LAST_GREEN_FILE:-/var/tmp/example-lane/rr/main-last-green.txt}; ROC=(env MAIN_LAST_GREEN_FILE=$MLG bash "${MAIN_RED_OWNER:-/var/tmp/example-lane/rr/main-red-owner.sh}"); RTAG=MAIN-RED-OWNER
  else MLG=${INT_LAST_GREEN_FILE:-/var/tmp/example-lane/rr/int-last-green.txt}; ROC=(env INT_LAST_GREEN_FILE=$MLG bash "${INT_RED_OWNER:-/var/tmp/example-lane/rr/branch-red-owner.sh}" --branch int); RTAG=INT-RED-OWNER; fi
  if [ -n "$PROOF" ]; then echo "PROOF-MODE no green file written, no red-owner run"
  elif [ "$gred" = 0 ] && [ $lred = 0 ] && [ $pend = 0 ]; then grep -qxF "$S" "$MLG" 2>/dev/null || echo "$S" >> "$MLG"; echo "${RTAG%%-*}-GREEN $s8 appended to $(basename "$MLG") (gates + variants + lint green)"
  elif [ "$gred" != 0 ] || [ $lred = 1 ]; then
    # Optimiser spec 13 Dec 2026, staged by L6: one owner call per DISTINCT per-check last green, "<sha40> <that green>", so the
    #   suspects are the merges since THAT check last passed; its line ends "(last green of: <check>, ...)". Any gate or lint red
    #   with no last green (no key, "-", missing from the tsv, tsv unreadable) adds the old call (green from the file) once.
    : > $O/lgnet.tsv; fb=0
    while IFS=$'\t' read -r it k g; do case "$k" in gate|lint) ;; *) continue;; esac
      x=$(lgof "$it" "$k" "$g"); if [ -n "$x" ]; then echo "$x" >> $O/lgnet.tsv; else fb=1; fi; done < $REDS
    for lg in $(cut -f1 $O/lgnet.tsv | awk '!s[$0]++'); do
      ks=$(awk -F'\t' -v s="$lg" '$1 == s && !d[$2]++ {n++; if (n <= 4) o = o (o ? ", " : "") $2} END {print o (n > 4 ? " +" (n - 4) " more" : "")}' $O/lgnet.tsv)
      l=$(timeout 180 "${ROC[@]}" "$S" "$lg" 2>&1 | grep -m1 "^$RTAG"); mro+="${mro:+$'\n'}${l:-$RTAG COULD-NOT-LOOK the owner script printed no line} (last green of: $ks)"; done
    if [ $fb = 1 ] || [ -z "$mro" ]; then l=$(timeout 180 "${ROC[@]}" "$S" 2>&1 | grep -m1 "^$RTAG"); mro+="${mro:+$'\n'}${l:-$RTAG COULD-NOT-LOOK the owner script printed no line}"; fi
  fi; fi
# OWNER lines
ZL=${ZEROLEAK_RE:-'zero.?leak|vector-security-suites'}; OWN=${SCHED_OWNERS:-/var/tmp/example-lane/rr/lintcut/sched-owners.tsv}
LGF=$W/last-green-wholesuite.sha; [ "$BR" = int ] && LGF=$W/last-green-int.sha; LG=$(cat $LGF 2>/dev/null)
gin() {  # the inputs of a gate (for suspects): the script, plus its suite or battery files
  case "$1" in scripts/check-vector-security-suites.sh) echo "$1 scripts/vector-security-suites.py scripts/vector-security-suites.tsv scripts/check-vector-security-suite-manifest.py backend/crates/sample_project-ann backend/crates/sample_project-vector backend/crates/vectordrop-api backend/crates/vectordrop-core";;
    scripts/governance-safety-battery.sh) echo "$1 scripts/verify-column-seal-runtime.sh scripts/verify-cross-rack-durability.py scripts/verify-sampleci-artifacts.sh chat/scripts/e2e/both_halves_matrix.py backend/crates/sample_project-iceberg";;
    *) echo "$1";; esac; }
# Optimiser spec 13 Dec 2026, staged by L6: sus <gate-or-> [<base sha40>]: the base is the red item's per-check last green (lgof),
#   else LG as before (LG needs everything green, so it was almost never set).
sus() { local b=${2:-$LG}; [[ "$b" =~ ^[0-9a-f]{40}$ ]] || { echo "no last green sha"; return; }
  local p; if [ "$1" = - ]; then p=; else p="-- $(gin $1)"; fi
  git -C $C log --first-parent --format=%s "$b..$S" $p 2>/dev/null | grep -oE '#[0-9]+' | awk '!s[$0]++' | head -n 8 | tr '\n' ' ' | sed 's/ $//'; }
if [ -s $REDS ]; then
  awk -F'\t' -v of="$OWN" 'BEGIN { while ((getline l < of) > 0) { if (l ~ /^#/ || l !~ /\t/) continue; split(l, a, "\t"); n++; re[n] = a[1]; ln[n] = a[2] } }
    { o = "XO"; for (i = 1; i <= n; i++) if ($1 ~ re[i]) { o = ln[i]; break }; print o "\t" $0 }' $REDS > $O/owned.tsv
  for lane in $(cut -f1 $O/owned.tsv | awk '!s[$0]++'); do
    items=$( { awk -F'\t' -v l="$lane" -v z="$ZL" '$1 == l && tolower($2) ~ z {print "ZERO-LEAK " $2}' $O/owned.tsv
               awk -F'\t' -v l="$lane" -v z="$ZL" '$1 == l && tolower($2) !~ z {print $2}' $O/owned.tsv; } | paste -sd';' | sed 's/;/; /g')
    # Optimiser spec 13 Dec 2026, staged by L6: one sus per distinct (gate, per-check last green) pair of the lane's items
    su=$(awk -F'\t' -v l="$lane" '$1 == l' $O/owned.tsv | while IFS=$'\t' read -r _ it k g; do x=$(lgof "$it" "$k" "$g"); echo "$g ${x%%$'\t'*}"; done |
      sort -u | while read -r g b; do sus $g $b < /dev/null; echo; done | tr ' ' '\n' | grep -E '^#' | awk '!s[$0]++' | head -n 8 | tr '\n' ' ' | sed 's/ $//')
    ol="OWNER $lane $BR $s8: $items (suspects: ${su:-none found})"; echo "$ol"
    cut -d' ' -f2- $W/owners.log 2>/dev/null | grep -qxF "$ol" || echo "$(date -u +%FT%TZ) $ol" >> $W/owners.log
  done
fi
# Optimiser spec 13 Dec 2026, staged by L6: mro may now hold several lines (one per distinct last green): log each once
if [ -n "$mro" ]; then while IFS= read -r m; do echo "$m"; grep -qF -- "$m" $W/owners.log 2>/dev/null || echo "$(date -u +%FT%TZ) $m" >> $W/owners.log; done <<< "$mro"; fi
[ $pend = 1 ] && [ $rc != 1 ] && rc=3   # schedpend: was rc = 0 only, so a NO DATA (2) beside a running row was final
if [ $rc = 0 ] && [ -z "$PROOF" ]; then echo $S > $LGF; fi
echo "GRADE-END $BR $s8 rc=$rc"; exit $rc
