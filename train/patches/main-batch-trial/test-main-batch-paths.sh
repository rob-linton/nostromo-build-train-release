#!/bin/bash
# test-main-batch-paths.sh [<script dir>]: OFFLINE stub arms F, G, H, I (+ P, B) for the build train's main-branch batching (K0).
# Companion to the other lane's test-k0-main-batch.sh (arms A to E); nothing is sourced from it.
#   F  a batch launch that FAILS falls back to singles; nothing is left credited or stuck
#   G  a batch REVOKED by the merge step's preflight is not re-credited: its members get singles
#   H  route B (receipt line "DEFERRED-TO-UNION: check-consumer-workspaces-test") never rides or lands from a batch
#   I  what happens when a main batch stalls: the K0 stall guard (rr/HOLD-MAIN), a batch row that never ends, a hold mid-batch
#   P  what a batch union actually PLANS (the real union-check.sh planner, dry mode only)
#   B  INTEGRATION branch (added for FINDING-7): after a red batch, no member is credited by a row that did not plan its change
# Script dir: $1, else MBT_SC, else K0_SC, else ./scripts-live. It must hold union-chain.sh and union-status.sh; batch-preflight.sh,
# automerge.sh and union-check.sh are taken from it when present, else from ./scripts-live (a NOTE line says so).
# What runs: COPIES of union-chain.sh, union-status.sh, batch-preflight.sh (whole files, every path seam pointed into the mktemp
# dir), union-check.sh (ONLY with UNION_DRY=1: it exits before any placement or launch), and an EXTRACT of automerge.sh (its
# HOLD lines and its union gate, "turn() {" to the TREE-EQ line: automerge.sh hard-codes RR and its log, so the file itself is
# never run). Every live path in the extract is rewritten into the mktemp dir, and the test refuses to run a copy that names a
# live path it has no seam for. A PATH guard makes gh, ssh, scp, systemctl, systemd-run, aws, sudo, cargo, curl, flutter, rsync
# and any network git verb exit 3 and be recorded; a recorded call fails the test.
# Verdict words: PASS; FAIL (the path does not behave as asserted); "FAIL ... [FINDING-n]" (the assertion is the behaviour the
# code's own comments promise, and the live code does not do it: see README.md). RESULT counts every FAIL; exit 1 on any FAIL.
# Writes only under its own mktemp dir (base MBT_TMP, else TMPDIR, else /tmp). MBT_KEEP=1 keeps the dir.
set -u
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SC=${1:-${MBT_SC:-${K0_SC:-$HERE/scripts-live}}}; SC=$(cd "$SC" 2>/dev/null && pwd) || { echo "FAIL script dir unreadable"; exit 9; }
REALGIT=$(command -v git); OPATH=$PATH
T=$(mktemp -d "${MBT_TMP:-${TMPDIR:-/tmp}}/mbt.XXXXXX") || { echo "FAIL mktemp"; exit 9; }
if [ -n "${MBT_KEEP:-}" ]; then echo "NOTE keeping $T"; else trap 'rm -rf "$T"' EXIT; fi
export HOME=$T GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
pass=0; fail=0; findings=0
ok() { if eval "$2"; then echo "PASS $1"; pass=$((pass + 1)); else echo "FAIL $1"; fail=$((fail + 1)); fi; }
# bad <label = the SAFE behaviour> <condition for it> <FINDING-n>: PASS if the code does the safe thing, else a FAIL tied to a finding
bad() { if eval "$2"; then echo "PASS $1 ($3 does not reproduce by this check on this script set)"; pass=$((pass + 1)); else echo "FAIL $1 [$3]"; fail=$((fail + 1)); findings=$((findings + 1)); fi; }
has() { grep -qF -- "$1" <<< "$2"; }

# ---- the mirrored layout: $L9 stands for /var/tmp/lane-nine, $L6 for /var/tmp/example-lane, $T/src for /home/reviewer/src ----
L9=$T/l9; L6=$T/l6; U=$L9/union; RR=$L6/rr; OKD=$L6/gated-ok; R=$T/src/sample_project; ST=$T/stub; Q=$RR/automerge-queue.txt
mkdir -p "$U" "$RR" "$OKD" "$R" "$ST" "$T/guard" "$T/ghfix" "$T/ctl" "$T/tmp"
pick() { if [ -f "$SC/$1" ]; then echo "$SC/$1"; else echo "NOTE $1 is not in $SC: using $HERE/scripts-live/$1" >&2; echo "$HERE/scripts-live/$1"; fi; }
F_CHAIN=$SC/union-chain.sh; F_STATUS=$SC/union-status.sh; F_PRE=$(pick batch-preflight.sh); F_AM=$(pick automerge.sh); F_UCK=$(pick union-check.sh)
for f in "$F_CHAIN" "$F_STATUS" "$F_PRE" "$F_AM" "$F_UCK"; do [ -f "$f" ] || { echo "FAIL missing script $f"; exit 9; }; echo "SCRIPT $(sha256sum < "$f" | cut -c1-64)  $f"; done

# ---- safety audit BEFORE anything runs: every live path a copy names must be one this test overrides ----
audit() { local f=$1 n=$2 body p badp=; shift 2
  if [ "$n" -gt 0 ]; then body=$(head -n "$n" "$f"); else body=$(cat "$f"); fi
  for p in $(grep -oE '(/var/tmp|/home/[a-z]+|/tmp)/[A-Za-z0-9_./-]*' <<< "$body" | sed 's#[/.]*$##' | sort -u); do case " $* " in *" $p "*) ;; *) badp="$badp $p";; esac; done
  [ -z "$badp" ] || { echo "AUDIT ${f##*/}: names live path(s) this test has no seam for:$badp"; return 1; }; }
aud=0
# union-chain.sh: UNION_G, UNION_DIR, UNION_RR, UNION_CHECK, UNION_STATUS, UNION_DEAD, UNION_STARTED
audit "$F_CHAIN" 0 /home/reviewer/src/sample_project /var/tmp/lane-nine/union /var/tmp/example-lane/rr /var/tmp/lane-nine/union-check.sh /var/tmp/lane-nine/union-status.sh /var/tmp/lane-nine/union-dead.sh /var/tmp/lane-nine/union-started.sh /var/tmp/lane-nine || aud=1
# union-status.sh: UNION_DIR, UNION_POLL (its union-ctl.sh is a sibling of the copy: a guard stub here)
audit "$F_STATUS" 0 /var/tmp/lane-nine/union /var/tmp/example-lane/rr/poll-detached.sh || aud=1
# batch-preflight.sh: UNION_DIR, AM_CIGRADE, AM_OK_DIR, AM_BATCHMIG (and AM_GH for gh)
audit "$F_PRE" 0 /var/tmp/lane-nine/union /var/tmp/example-lane/rr/ci-grade.py /var/tmp/example-lane/gated-ok /var/tmp/lane-nine/batch-migration-check.sh || aud=1
# union-check.sh is run ONLY with UNION_DRY=1; its dry exit must come before the first placement / launch / gh / ssh line
dry=$(grep -n 'UNION-DRY tree=' "$F_UCK" | head -n 1 | cut -d: -f1); dng=$(grep -nE 'update-ref|queue-X-l9union|systemd-run|slotpick\.sh|(^|[^A-Za-z_])gh |ssh ' "$F_UCK" | head -n 1 | cut -d: -f1)
if [[ "${dry:-}" =~ ^[0-9]+$ ]] && [ "$dry" -lt "${dng:-999999}" ] && grep -q '^\[ "${UNION_DRY:-0}" = 1 \] && { echo "UNION-DRY .*exit 0; }' "$F_UCK"; then
  audit "$F_UCK" "$dry" /home/reviewer/src/sample_project /home/reviewer/src/sample_project6 /var/tmp/lane-nine/union /var/tmp/example-lane/rr/gated-rows.py || aud=1   # UNION_G, (R6: assigned, unused before the dry exit), UNION_DIR, UNION_GATED_ROWS
else echo "AUDIT union-check.sh: no dry exit before its first placement/launch line (dry=${dry:-none} first=${dng:-none})"; aud=1; fi
# automerge.sh: never run; the extract below may name only the three live roots this test rewrites
amx() { sed -n '/^\[ -e \$RR\/HOLD-ALL \] && /p; /^\[ "\$T" = main \] && \[ -e \$RR\/HOLD-MAIN \] && /p' "$F_AM"; sed -n '/^turn() {/,/^else turn; say "TREE-EQ /p' "$F_AM" | grep -v '^DMD=0; dmb='; }
for p in $(amx | grep -oE '(/var/tmp|/home/[a-z]+|/tmp)/[A-Za-z0-9_./-]*' | sort -u); do case "$p" in /var/tmp/lane-nine|/var/tmp/lane-nine/*|/var/tmp/example-lane|/var/tmp/example-lane/*|/home/reviewer/src|/home/reviewer/src/*) ;; *) echo "AUDIT automerge.sh extract: live path outside the rewritten roots: $p"; aud=1;; esac; done
amx | grep -q 'batch-revoked-main.txt' && amx | grep -q 'credited from a batch' && amx | grep -q 'HOLD-MAIN' && amx | grep -q 'union-status.sh' || { echo "AUDIT automerge.sh extract: the union gate / HOLD lines were not found (the file's shape changed)"; aud=1; }
[ $aud = 0 ] || { echo "FAIL safety audit: refusing to run any copy"; echo "RESULT pass=0 fail=1 findings=0 (audit)"; exit 9; }
echo "PASS AUDIT: every live path named by the copies is overridden by a seam this test sets (union-check.sh: dry exit at line $dry, first launch line $dng)"; pass=$((pass + 1))

# ---- guards: an unstubbed external call fails loudly and is recorded ----
mkguard() { printf '#!/bin/bash\necho "%s $*" >> %q/guard.log; echo "GUARD: unstubbed call: %s $*" >&2; exit 3\n' "$2" "$T" "$2" > "$1"; chmod +x "$1"; }
mkpyguard() { printf 'import sys\nopen(%s, "a").write("%s " + " ".join(sys.argv[1:]) + "\\n"); sys.exit(3)\n' "\"$T/guard.log\"" "$2" > "$1"; }
for c in gh ssh scp systemctl systemd-run aws sudo cargo curl flutter rsync; do mkguard "$T/guard/$c" "$c"; done
cat > "$T/guard/git" <<EOF
#!/bin/bash
i=1; while [ \$i -le \$# ]; do a=\${!i}; case "\$a" in -C|-c) i=\$((i + 2)); continue;; -*) i=\$((i + 1)); continue;;
  fetch|pull|push|ls-remote|clone|remote|submodule) echo "git \$*" >> "$T/guard.log"; echo "GUARD: network git: \$*" >&2; exit 3;; *) break;; esac; done
exec "$REALGIT" "\$@"
EOF
chmod +x "$T/guard/git"
for s in union-ctl.sh union-check.sh union-dead.sh union-started.sh batch-migration-check.sh union-wait-child.sh union-prune.sh; do mkguard "$L9/$s" "l9/$s"; done
for s in qedit.py autosign-l9.py; do mkpyguard "$L9/$s" "l9/$s"; done
for s in poll-detached.sh premerge-sim.sh merge-pinned.sh merge-int.sh slotpick.sh bh.sh queue-X-l9union.sh main-tip-guard.sh; do mkguard "$RR/$s" "rr/$s"; done
for s in ci-grade.py gaterow-need.py gated-rows.py qedit.py; do mkpyguard "$RR/$s" "rr/$s"; done
cp "$F_CHAIN" "$L9/union-chain.sh"; cp "$F_STATUS" "$L9/union-status.sh"; cp "$F_PRE" "$L9/batch-preflight.sh"; cp "$F_UCK" "$ST/union-check-real.sh"

# ---- stubs (each replaces one external thing; README.md says what each replaced) ----
gen() { sed "s#@T@#$T#g" > "$1"; chmod +x "$1"; }
gen "$ST/uc.sh" <<'EOF'
#!/bin/bash
# STUB for union-check.sh (the LAUNCH). Records the call; on success writes the PENDING row union-check.sh writes at its last line.
T=@T@; M=$1; lab=$4; t=$(git -C "$UNION_G" rev-parse "$M^{tree}") || { echo "UNION-ERROR stub: no tree for $M"; exit 2; }
np=$(wc -w <<< "${UNION_PLAN_PAIRS:-}"); att() { echo "$lab $t pairs=$np $1" >> $T/attempts; }
if [ -e $T/ctl/fail-all ] || { [ "$np" -gt 0 ] && [ -e $T/ctl/fail-batch ]; } || [ -e "$T/ctl/fail-$lab" ]; then att ERROR
  echo "UNION-ERROR launch: slotpick: HOLD: PACE: stub(1 start(s) in the last 120s): no start anywhere (exit 4; retry next round) HELD-NOT-LAUNCHED"; exit 2; fi
if [ "$np" -gt 0 ] && [ -e $T/ctl/silent-batch ]; then att SILENT; exit 1; fi   # a launch that dies printing nothing
pp=; [ "$np" -gt 0 ] && [ ! -e $T/ctl/no-pairs-line ] && pp=" plan-pairs=$np"
echo "PENDING l9union$lab-${M:0:8}-x $M branch=$UNION_BRANCH crates=[] gated=[] tools=[] chat=0: fe=0: cg=0 cwt=0$pp" > "$UNION_DIR/$t"
att OK; echo "$lab $t $UNION_BRANCH pairs=$np" >> $T/launches; echo "UNION-TREE $t TAG l9union$lab-${M:0:8}-x"
EOF
gen "$ST/ucplan.sh" <<'EOF'
#!/bin/bash
# Arm P: asks the REAL union-check.sh copy (UNION_DRY=1: plan only, it exits before any placement or launch) what it would
# plan for exactly the arguments and UNION_PLAN_PAIRS the chain passes, records it, then acts as the launch stub.
T=@T@; np=$(wc -w <<< "${UNION_PLAN_PAIRS:-}")
d=$(UNION_DRY=1 UNION_GATED_ROWS=$T/stub/gated-rows.py bash $T/stub/union-check-real.sh "$@" 2>&1 | tail -n 1)
echo "$4 pairs=$np :: $d" >> $T/plans; exec bash $T/stub/uc.sh "$@"
EOF
printf 'print("GATED stub")\nprint("   stubset")\n' > "$ST/gated-rows.py"
printf '#!/bin/bash\nexit 0\n' > "$ST/poll.sh"   # poll-detached.sh: the row has not ended (union-status then prints the PENDING line as it is)
printf '#!/bin/bash\nUNION_POLL=%q exec bash %q "$@"\n' "$ST/poll.sh" "$L9/union-status.sh" > "$ST/us.sh"
gen "$ST/dead.sh" <<'EOF'
#!/bin/bash
echo "$1" >> @T@/dead.log; cat @T@/dead-answer
EOF
gen "$ST/started.sh" <<'EOF'
#!/bin/bash
a=$(cat @T@/started-answer); case "$a" in AGO*) echo "STARTED $(( $(date +%s) - ${a#AGO } ))";; *) echo "$a";; esac
EOF
gen "$RR/ec2-cancel-queued.sh" <<'EOF'
#!/bin/bash
echo "cancel $1 ${L6_CANCEL_REASON:-}" >> @T@/cancel.log; echo "cancelled $1 (stub)"
EOF
gen "$RR/ec2-stop-started.sh" <<'EOF'
#!/bin/bash
echo "stop $*" >> @T@/cancel.log; echo "stopped $1 (stub)"
EOF
gen "$RR/union-cwt-check.sh" <<'EOF'
#!/bin/bash
echo "cwt $1" >> @T@/cwt.log; cat @T@/cwt-answer
EOF
gen "$ST/gh-am.sh" <<'EOF'
#!/bin/bash
# STUB for gh as batch-preflight.sh calls it (AM_GH): "pr view <n> --json ..." answered from the fixture files
echo "gh $*" >> @T@/amgh.log; [ "$1 $2" = "pr view" ] || exit 3
case "$*" in *statusCheckRollup*) cat @T@/ghfix/$3.ci 2>/dev/null || exit 1;; *) cat @T@/ghfix/$3.view 2>/dev/null || exit 1;; esac
EOF
printf 'import json,sys\nprint(json.load(sys.stdin)["ci"])\n' > "$ST/cigrade.py"   # STUB for ci-grade.py
ghset() { printf '{"state":"%s","isDraft":false,"baseRefName":"main","headRefOid":"%s","labels":[]}\n' "${3:-OPEN}" "$2" > "$T/ghfix/$1.view"; printf '{"ci":"%s"}\n' "${4:-GREEN}" > "$T/ghfix/$1.ci"; }

# ---- the scratch repo: four queued changes on different parts of the tree (so the planner arm can tell them apart) ----
cd "$R" || exit 9; git init -q . 2>/dev/null; gc() { git -c user.name=t -c user.email=t@t.invalid "$@"; }
mkdir -p backend/crates/core/src chat/lib frontend/lib docs
printf '[workspace]\n' > backend/Cargo.toml; printf 'pub fn a() {}\n' > backend/crates/core/src/lib.rs; printf '// a\n' > chat/lib/a.dart
printf '// c\n' > chat/lib/c.dart; printf '// b\n' > frontend/lib/b.dart; printf '# notes\n' > docs/notes.md
git add . ; gc commit -qm base; TIP=$(git rev-parse HEAD)
br() { git checkout -q -b "$1" "$TIP"; printf '%s\n' "$3" >> "$2"; gc commit -qam "$1"; git rev-parse HEAD; }
H1=$(br h1 backend/crates/core/src/lib.rs 'pub fn one() {}')   # #1: a backend crate   (single plan: the whole workspace)
H2=$(br h2 chat/lib/a.dart '// two')                           # #2: chat              (single plan: chat)
H3=$(br h3 frontend/lib/b.dart '// three')                     # #3: frontend          (single plan: frontend)
H5=$(br h5 docs/notes.md 'five')                               # #5: docs only         (single plan: nothing to compile)
H6=$(br h6 chat/lib/c.dart '// six')                           # #6: chat (a second chat change, used as a chat tail)
git checkout -q --detach "$TIP"; cd "$T" || exit 9
seq 1 100 > "$T/open"; : > "$T/held"; : > "$T/merged"; : > "$T/titles"

run() { ( cd "$T" && env -i PATH="$T/guard:$OPATH" HOME="$T" TMPDIR="$T/tmp" LC_ALL=C GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null \
  UNION_CHAIN_BRANCH="${BRV:-main}" UNION_G="$R" UNION_DIR="$U" UNION_RR="$RR" UNION_CHECK="${UCS:-$ST/uc.sh}" UNION_STATUS="$ST/us.sh" \
  UNION_HELD="$T/held" UNION_OPEN="$T/open" UNION_MERGED="$T/merged" UNION_TITLES="$T/titles" UNION_NOFETCH=1 \
  UNION_TIP="${TIPV:-$TIP}" UNION_REMOTE_TIP="${TIPV:-$TIP}" UNION_MAIN="$TIP" UNION_DEAD="$ST/dead.sh" UNION_STARTED="$ST/started.sh" \
  ${MIFT:+UNION_MAIN_INFLIGHT=$MIFT} ${NARROWV:+UNION_NARROW=$NARROWV} ${BNV:+UNION_BATCH_N=$BNV} bash "$L9/union-chain.sh" "$@" 2>&1 ); }
# the merge step's union gate: an EXTRACT of automerge.sh (HOLD lines + "turn() {" .. the TREE-EQ line), live roots rewritten
{ echo '#!/bin/bash'; echo 'set -uo pipefail'
  echo '# header written by the test: the inputs automerge.sh computes on lines 15-76 (P, H, T, RR, CT = the merged tree, HT, DMD, BF, C) and its say()'
  echo 'P=$1 H=$2 CT=$3 T=main RR=@@L6@@/rr HT=not-the-merged-tree DMD=0 BF=unused C=unused; LOG=$RR/automerge.log; say(){ echo "$(date -u +%TZ) $*" | tee -a $LOG; }'
  amx | sed 's#/var/tmp/lane-nine#@@L9@@#g; s#/var/tmp/example-lane#@@L6@@#g; s#/home/reviewer/src#@@SRC@@#g'
  echo 'echo "MERGE-STEP-REACHED #$P"   # written by the test: stands for automerge.sh lines 119-131 (the merge itself), never run'
} > "$T/am-gate.tpl"
if grep -qE '/var/tmp|/home/reviewer' "$T/am-gate.tpl"; then echo "FAIL the automerge.sh extract still names a live path after the rewrite: not run"; echo "RESULT pass=$pass fail=1 findings=0 (audit)"; exit 9; fi
sed "s#@@L9@@#$L9#g; s#@@L6@@#$L6#g; s#@@SRC@@#$T/src#g" "$T/am-gate.tpl" > "$T/am-gate.sh"; bash -n "$T/am-gate.sh" || { echo "FAIL the automerge.sh extract does not parse"; exit 9; }
# UNION_DIR is set here because the union-status.sh COPY (not rewritten) would otherwise read its live default directory
am() { ( cd "$T" && env -i PATH="$T/guard:$OPATH" HOME="$T" TMPDIR="$T/tmp" LC_ALL=C UNION_DIR="$U" UNION_POLL="$ST/poll.sh" AM_GH="$ST/gh-am.sh" AM_CIGRADE="$ST/cigrade.py" \
  AM_OK_DIR="$OKD" AM_BATCHMIG="$L9/batch-migration-check.sh" bash "$T/am-gate.sh" "$@" 2>&1 ); }

tqm() { : > "$Q"; local x; for x in "$@"; do echo "$x main" >> "$Q"; done; }
clr() { : > "$T/launches"; : > "$T/attempts"; : > "$T/plans"; }
fresh() { rm -rf "$U"; mkdir -p "$U"; rm -f "$RR"/HOLD-* "$RR/automerge.log" "$T"/ctl/* "$T/dead.log" "$T/cancel.log" "$T/amgh.log" "$T/cwt.log"; clr
  touch "$RR/MAIN-CHAIN-ON" "$RR/MAIN-BATCH-ON"; echo UNKNOWN > "$T/dead-answer"; echo UNKNOWN > "$T/started-answer"; echo "CWT-OK stub" > "$T/cwt-answer"
  local h; for h in $H1 $H2 $H3 $H5 $H6; do echo graded > "$OKD/$h"; done; ghset 1 $H1; ghset 2 $H2; ghset 3 $H3; ghset 5 $H5; ghset 6 $H6
  tqm "1 $H1" "2 $H2" "3 $H3" "5 $H5"; }
routeb() { printf 'graded\n  DEFERRED-TO-UNION: check-consumer-workspaces-test\n' > "$OKD/$1"; }
pl() { awk -v p="$1" '$1 == p {print $3}' "$U/chain-main.txt"; }; sm() { awk -v p="$1" '$1 == p {print $4}' "$U/chain-main.txt"; }
nl() { wc -l < "$T/launches" | tr -d ' '; }; natt() { grep -c -- "$1" "$T/attempts"; }
singles() { local x; for x in "$@"; do grep -qx "$x main pairs=0" "$T/launches" || return 1; done; }
ncred() { grep -l '^PASS-BATCH ' "$U"/* 2>/dev/null | wc -l | tr -d ' '; }
nrows() { ls "$U" | grep -cE '^[0-9a-f]{40}$'; }
setst() { echo "$2" > "$U/$1"; }; agef() { touch -d "@$(( $(date +%s) - $2 ))" "$1"; }
now() { date +%s; }
# batch_credited: the four-member batch launched, its tail PASSed, the chain credited members 1..3 (arms A and B's end state)
batch_credited() { fresh; run > /dev/null; setst "$T5" "PASS l9unionc5-x"; run > /dev/null; clr; }

# the chained trees and sims of the standard queue (they are a function of the base and the heads only)
fresh; o=$(run); T1=$(pl 1); T2=$(pl 2); T3=$(pl 3); T5=$(pl 5); S1=$(sm 1); S5=$(sm 5); TT=${T5:0:12}
ok 'SETUP: flag on, four members: ONE batch launch on the member-4 tree with 4 plan pairs (arm A holds on this script set)' \
  '[ "$(nl)" = 1 ] && grep -qx "c5 $T5 main pairs=4" "$T/launches" && [[ "$T1$T2$T3$T5" =~ ^[0-9a-f]{160}$ ]]'

echo "== ARM F: a batch launch that fails"
fresh; touch "$T/ctl/fail-batch"; o=$(MIFT=9 run)
ok 'F1: the batch launch (4 plan pairs) is tried once, the picker refuses (UNION-ERROR), the chain logs BATCH-LAUNCH-ERROR ... back to singles' \
  '[ "$(natt "pairs=4 ERROR$")" = 1 ] && has "BATCH-LAUNCH-ERROR #5 batch tree ${T5:0:8}" "$o" && has "back to singles" "$o"'
ok 'F1: in the SAME run each of the four members gets its own single (no plan pairs) on its own chained tree' \
  '[ "$(nl)" = 4 ] && singles "c1 $T1" "c2 $T2" "c3 $T3" "c5 $T5"'
ok 'F1: nothing credited or left behind: no cover record, no PASS-BATCH, no batch-main record; the tail is in batch-error-main.txt once' \
  '[ ! -s "$U/batch-covers.txt" ] && [ "$(ncred)" = 0 ] && [ ! -e "$U/batch-main.txt" ] && [ "$(wc -l < "$U/batch-error-main.txt")" = 1 ] && grep -q "^$T5 " "$U/batch-error-main.txt"'
ok 'F1: every member tree has its own PENDING row (no member is left without a union)' \
  'grep -q "^PENDING l9unionc1-" "$U/$T1" && grep -q "^PENDING l9unionc2-" "$U/$T2" && grep -q "^PENDING l9unionc3-" "$U/$T3" && grep -q "^PENDING l9unionc5-" "$U/$T5"'
rm -f "$T/ctl/fail-batch"; for t in $T1 $T2 $T3 $T5; do setst $t "CANCELLED x dead-pending"; done; clr; o=$(MIFT=9 run)
ok 'F2: a later run with a healthy picker and the rows gone does NOT retry that batch: four singles again, no launch with plan pairs' \
  '[ "$(natt "pairs=[1-9]")" = 0 ] && [ "$(nl)" = 4 ] && singles "c1 $T1" "c2 $T2" "c3 $T3" "c5 $T5" && grep -q "fallback single: the batch launch on ${T5:0:8} failed earlier" "$U/chain-main.log"'
echo "$T5 $(( $(now) - 90000 )) aged-by-the-test" > "$U/batch-error-main.txt"; for t in $T1 $T2 $T3 $T5; do setst $t "CANCELLED x dead-pending"; done; clr; o=$(MIFT=9 run)
ok 'F2 control: the same fixture with the error record 25 h old (past its 24 h life) launches ONE batch with 4 plan pairs: the record is what forced singles' \
  '[ "$(nl)" = 1 ] && grep -qx "c5 $T5 main pairs=4" "$T/launches"'
fresh; touch "$T/ctl/fail-batch"; o=$(run)
ok 'F3: default in-flight cap 3: the failed batch launch uses no slot: three singles launch, the fourth DEFERs to a later run' \
  '[ "$(nl)" = 3 ] && singles "c1 $T1" "c2 $T2" "c3 $T3" && has "DEFER #5" "$o"'
fresh; touch "$T/ctl/fail-all"; o=$(MIFT=9 run); rc=$?
ok 'F4: the picker refuses EVERYTHING: one batch try and four single tries, all refused; no row, no cover record, no credit, all four still chain members, run exits 0' \
  '[ $rc = 0 ] && [ "$(natt "pairs=4 ERROR$")" = 1 ] && [ "$(natt "pairs=0 ERROR$")" = 4 ] && [ "$(nrows)" = 0 ] && [ ! -s "$U/batch-covers.txt" ] && [ "$(ncred)" = 0 ] && [ "$(wc -l < "$U/chain-main.txt")" = 4 ]'
rm -f "$T/ctl/fail-all"; clr; o=$(MIFT=9 run)
ok 'F4: the next run (picker healthy) launches the four singles; the batch is not tried again' '[ "$(nl)" = 4 ] && [ "$(natt "pairs=[1-9]")" = 0 ]'
fresh; touch "$T/ctl/fail-batch"; MIFT=9 run > /dev/null; rm -f "$T/ctl/fail-batch"; setst $T5 "PASS l9unionc5-x"; rm -f "$U/$T1" "$U/$T2" "$U/$T3"; clr; o=$(MIFT=9 run)
ok 'F5: after a failed batch launch the tail OWN single PASSing credits nobody: NO-CREDIT #1, its own union is launched, no PASS-BATCH written' \
  'has "NO-CREDIT #1 " "$o" && [ "$(ncred)" = 0 ] && [ "$(nl)" = 1 ] && singles "c1 $T1"'
batch_credited
ok 'F5 control: the same tail PASS after a batch launch that WORKED credits members 1, 2, 3 (so F5 would fail if the fallback left a cover record)' \
  '[ "$(ncred)" = 3 ] && grep -q "for=#1$" "$U/$T1" && grep -q "for=#3$" "$U/$T3"'
fresh; touch "$T/ctl/silent-batch"; o=$(MIFT=9 run)
bad 'F6: a batch launch that fails WITHOUT printing UNION-ERROR (it dies printing nothing) leaves no cover record and falls back to singles' \
  '[ ! -s "$U/batch-covers.txt" ] && [ "$(nl)" = 4 ]' FINDING-3
clr; o2=$(MIFT=9 run)
ok 'F6 (what the code does): that failure writes a cover record for a union that never started, launches no single, records no batch error, and the next run tries the same batch again' \
  'grep -q "^$T5 " "$U/batch-covers.txt" && [ ! -e "$U/batch-error-main.txt" ] && has "PLAN-PAIRS-MISSING #5" "$o" && [ "$(natt "pairs=4 SILENT$")" = 1 ] && [ "$(nl)" = 0 ]'
fresh; MIFT=9 run > /dev/null; agef "$U/$T5" 1860; echo DEAD > "$T/dead-answer"; touch "$T/ctl/fail-batch"; clr; o=$(MIFT=9 run)
ok 'F7 setup: a batch row that WAS launched dies (DEAD after 31 min), its relaunch is refused: BATCH-LAUNCH-ERROR, four singles; the first launch cover record is still there' \
  'has "DEAD-PENDING #5" "$o" && has "BATCH-LAUNCH-ERROR #5" "$o" && [ "$(nl)" = 4 ] && grep -q "^$T5 " "$U/batch-covers.txt"'
rm -f "$T/ctl/fail-batch"; setst $T1 "PASS l9unionc1-x"; setst $T2 "PASS l9unionc2-x"; rm -f "$U/$T3"; setst $T5 "PASS l9unionc5-x"; clr; o=$(MIFT=9 run)
bad 'F7: the tail own SINGLE (launched with no plan pairs) PASSing does not credit member 3, whose own row was cleared: NO-CREDIT, own union' \
  '! grep -q "^PASS-BATCH" "$U/$T3" 2>/dev/null && has "NO-CREDIT #3" "$o"' FINDING-2

echo "== ARM G: a batch revoked by the merge step's preflight"
batch_credited; o=$(am 1 $H1 $T1)
ok 'G0 control: all later members fine: the merge step takes the PASS-BATCH credit for #1 (preflight BATCH-OK 3, marker written, no revocation) and reaches the merge' \
  'has "UNION-OK #1 merged tree ${T1:0:8} (PASS-BATCH" "$o" && has "MERGE-STEP-REACHED #1" "$o" && grep -q "BATCH-OK 3 #2 #3 #5" "$U/batch-preflight-main-$TT" && [ ! -e "$U/batch-revoked-main.txt" ] && [ "$(ncred)" = 3 ]'
batch_credited; ghset 3 9999999999999999999999999999999999999999; o=$(am 1 $H1 $T1)
ok 'G1: a later member (#3) moved its head: the real batch-preflight.sh (main arm) says BATCH-BROKEN and the merge step REFUSES #1 before the merge' \
  'has "REFUSE #1 batch preflight: BATCH-BROKEN #3 head moved" "$o" && ! has MERGE-STEP-REACHED "$o"'
ok 'G1: the three prefix credits are deleted, the tail keeps its own PASS, batch-revoked-main.txt names the tail tree, no preflight marker' \
  '[ "$(ncred)" = 0 ] && [ ! -e "$U/$T1" ] && [ ! -e "$U/$T2" ] && [ ! -e "$U/$T3" ] && [ "$(cat "$U/$T5")" = "PASS l9unionc5-x" ] && [ "$(wc -l < "$U/batch-revoked-main.txt")" = 1 ] && grep -q "^$TT " "$U/batch-revoked-main.txt" && [ ! -e "$U/batch-preflight-main-$TT" ]'
cp -r "$U" "$T/u-revoked"; clr; o=$(run)
ok 'G2: the chain does not re-credit the revoked batch: BATCH-REVOKED, members 1, 2, 3 each get a single (no plan pairs), no PASS-BATCH, no batch launch' \
  'has "BATCH-REVOKED #5 batch tree ${T5:0:8}" "$o" && [ "$(nl)" = 3 ] && singles "c1 $T1" "c2 $T2" "c3 $T3" && [ "$(ncred)" = 0 ] && [ "$(natt "pairs=[1-9]")" = 0 ]'
clr; o=$(run)
ok 'G3: while the three singles are PENDING a further run launches nothing and credits nothing' '[ "$(nl)" = 0 ] && [ "$(ncred)" = 0 ]'
for p in 1 2 3; do x=T$p; setst ${!x} "PASS l9unionc$p-x"; done; clr; o=$(run); : > "$T/amgh.log"; a=$(am 1 $H1 $T1)
ok 'G3: the singles PASS: nothing more is launched, and the merge step takes #1 on its OWN single (not a batch credit; the preflight is not asked)' \
  '[ "$(nl)" = 0 ] && [ "$(ncred)" = 0 ] && has "UNION-OK #1 merged tree ${T1:0:8} (PASS l9unionc1-x)" "$a" && has "MERGE-STEP-REACHED #1" "$a" && [ ! -s "$T/amgh.log" ]'
rm -rf "$U"; cp -r "$T/u-revoked" "$U"; rm -f "$U/batch-revoked-main.txt"; clr; o=$(run)
ok 'G2 control: the same state WITHOUT batch-revoked-main.txt: the chain re-credits members 1, 2, 3 from the tail PASS (the revocation file is what stops it)' \
  '[ "$(ncred)" = 3 ] && [ "$(nl)" = 0 ]'
rm -rf "$U"; cp -r "$T/u-revoked" "$U"; clr; o=$(MIFT=2 run); l1=$(nl); for p in 1 2; do x=T$p; setst ${!x} "PASS l9unionc$p-x"; done; clr; o2=$(run)
ok 'G4: in-flight cap 2: two singles now and #3 DEFERred; a later run still does not credit #3 from the revoked batch: it gets its own single' \
  '[ "$l1" = 2 ] && has "DEFER #3" "$o" && has "BATCH-REVOKED #5" "$o2" && [ "$(nl)" = 1 ] && singles "c3 $T3" && [ "$(ncred)" = 0 ]'
rm -rf "$U"; cp -r "$T/u-revoked" "$U"; tqm "1 $H1" "2 $H2" "5 $H5"; clr; o=$(run); N5=$(pl 5)
ok 'G5 (what the code does): the broken member #3 leaves the queue: the chain re-sims #5 (a NEW tail tree) and launches a NEW batch of 3 (3 plan pairs); the revocation names only the old tail' \
  '[ "$N5" != "$T5" ] && [ "$(nl)" = 1 ] && grep -qx "c5 $N5 main pairs=3" "$T/launches" && [ "$(ncred)" = 0 ]'
batch_credited; am 1 $H1 $T1 > /dev/null; ghset 3 9999999999999999999999999999999999999999; : > "$T/amgh.log"; a2=$(am 2 $H2 $T2); a1=$(am 1 $H1 $T1)
ok 'G6 (what the code does): once the marker batch-preflight-main-<tail> exists the preflight is never asked again for that batch: #2, and #1 again, pass the gate though #3 has since moved its head' \
  'has "UNION-OK #2 " "$a2" && has "MERGE-STEP-REACHED #2" "$a2" && has "MERGE-STEP-REACHED #1" "$a1" && [ ! -s "$T/amgh.log" ] && [ ! -e "$U/batch-revoked-main.txt" ]'

echo "== ARM H: route B (DEFERRED-TO-UNION: check-consumer-workspaces-test)"
fresh; routeb $H2; tqm "2 $H2" "1 $H1" "3 $H3" "5 $H5"; o=$(run); B2=$(pl 2)
ok 'H1: a route-B member at the head of the queue: ONE launch, its own single (no plan pairs), reason "route B"; no cover record' \
  '[ "$(nl)" = 1 ] && grep -qx "c2 $B2 main pairs=0" "$T/launches" && grep -q "route B (deferred check-consumer-workspaces-test): own single" "$U/chain-main.log" && [ ! -s "$U/batch-covers.txt" ]'
fresh; tqm "2 $H2" "1 $H1" "3 $H3" "5 $H5"; o=$(run)
ok 'H1 control: the same queue with a plain receipt for #2: ONE batch launch with 4 plan pairs (the receipt line is what kept it out)' \
  '[ "$(nl)" = 1 ] && grep -q "^c5 [0-9a-f]* main pairs=4$" "$T/launches"'
fresh; routeb $H2; o=$(run)
ok 'H2: route B in the middle (#1, #2 route B, #3, #5): the window stops in front of it: one launch, #1 alone (a batch of 1, 1 plan pair); nothing for #2, #3, #5' \
  '[ "$(nl)" = 1 ] && grep -qx "c1 $T1 main pairs=1" "$T/launches"'
setst $T1 "PASS l9unionc1-x"; clr; o=$(run); l2=$(cat "$T/launches"); clr; o=$(run)
ok 'H2: #1 PASSes: the next run launches #2 as its own single (no plan pairs); while it is PENDING nothing is launched for #3 and #5 (they wait behind it)' \
  '[ "$l2" = "c2 $T2 main pairs=0" ] && [ "$(nl)" = 0 ]'
setst $T2 "PASS l9unionc2-x"; clr; o=$(run)
ok 'H2: #2 PASSes on its own single: #3 and #5 then run as ONE batch of 2 whose cover record lists #3 and #5 and not the route-B tree' \
  '[ "$(nl)" = 1 ] && grep -qx "c5 $T5 main pairs=2" "$T/launches" && [ "$(awk -v t=$T5 "\$1 == t {print \$3, \$4, NF}" "$U/batch-covers.txt")" = "$T3 $T5 4" ]'
setst $T5 "PASS l9unionc5-x"; clr; o=$(run)
ok 'H2: the batch PASSes: only #3 is credited; the route-B member keeps its own plain PASS (never PASS-BATCH)' \
  '[ "$(ncred)" = 1 ] && grep -q "^PASS-BATCH .* for=#3$" "$U/$T3" && [ "$(cat "$U/$T2")" = "PASS l9unionc2-x" ]'
batch_credited; routeb $H2; : > "$T/amgh.log"; o=$(am 2 $H2 $T2)
ok 'H3: merge step: a route-B member whose merged tree has only a PASS-BATCH credit is REFUSED ("it needs its own single union"); the preflight is not asked, nothing is merged' \
  'has "REFUSE #2 route B (deferred check-consumer-workspaces-test) credited from a batch" "$o" && ! has MERGE-STEP-REACHED "$o" && [ ! -s "$T/amgh.log" ]'
batch_credited; o=$(am 2 $H2 $T2)
ok 'H3 control: the same credit with a plain receipt passes the gate (so the receipt line is what refused it)' 'has "UNION-OK #2 " "$o" && has "MERGE-STEP-REACHED #2" "$o"'
fresh; routeb $H2; run > /dev/null; setst $T2 "PASS l9unionc2-x"; o=$(am 2 $H2 $T2); echo "CWT-MISSING stub" > "$T/cwt-answer"; o2=$(am 2 $H2 $T2)
ok 'H3 control: route B with its OWN single PASS passes the gate when the deferred-step check answers CWT-OK, and is refused when it does not (union-cwt-check.sh is a stub here)' \
  'has "UNION-OK #2 merged tree ${T2:0:8} (PASS l9unionc2-x)" "$o" && has "CWT-OK #2" "$o" && has "MERGE-STEP-REACHED #2" "$o" && has "REFUSE #2 deferred check-consumer-workspaces-test: CWT-MISSING" "$o2" && ! has MERGE-STEP-REACHED "$o2"'
batch_credited; routeb $H3; o=$(am 1 $H1 $T1)
ok 'H4: preflight (real copy, main arm): a LATER member that is route B breaks the batch: #1 refused, credits dropped, batch revoked' \
  'has "REFUSE #1 batch preflight: BATCH-BROKEN #3 route B" "$o" && [ "$(ncred)" = 0 ] && grep -q "^$TT " "$U/batch-revoked-main.txt"'
clr; o=$(run)
ok 'H4 (what the code does): the chain then cuts its window in front of the route-B #3 and launches #1 + #2 as a NEW batch of 2 (tail = the #2 tree), not as singles' \
  '[ "$(nl)" = 1 ] && grep -qx "c2 $T2 main pairs=2" "$T/launches"'
batch_credited; routeb $H2; clr; o=$(MIFT=9 run); o=$(MIFT=9 run)
bad 'H5: a route-B member that already carries a PASS-BATCH credit (its receipt gained the line after the credit) gets its own single from the chain, as the merge step refusal says it needs' \
  'grep -q "^c2 " "$T/launches"' FINDING-5

echo "== ARM I: a stalled main batch (K0 stall guard, a batch row that never ends, HOLD-MAIN mid-batch)"
batch_credited; tqm "2 $H2" "3 $H3" "5 $H5"; o=$(TIPV=$S1 run)
ok 'I1: #1 has landed (the tip tree is a credited batch prefix): the chain prints BATCH-PREFIX and starts the clock (batch-main-tip); no hold yet' \
  'has "BATCH-PREFIX main tip ${S1:0:8} (tree ${T1:0:8}) is an untested batch prefix" "$o" && grep -q "^$T1 [0-9]*$" "$U/batch-main-tip" && [ ! -e "$RR/HOLD-MAIN" ]'
echo "$T1 $(( $(now) - 2640 ))" > "$U/batch-main-tip"; o=$(TIPV=$S1 run)
ok 'I1 control: 44 min on the same prefix (clock back-dated by the test): still no HOLD-MAIN' '[ ! -e "$RR/HOLD-MAIN" ] && ! has BATCH-STALLED "$o"'
echo "$T1 $(( $(now) - 2760 ))" > "$U/batch-main-tip"; o=$(TIPV=$S1 run)
ok 'I1: 46 min on the same prefix: BATCH-STALLED, the chain WRITES rr/HOLD-MAIN and marks the clock "held"' \
  'has "BATCH-STALLED main: tip ${S1:0:8}" "$o" && grep -q "untested batch prefix for 46 min (union-chain.sh K0)" "$RR/HOLD-MAIN" && grep -q "^$T1 [0-9]* held$" "$U/batch-main-tip"'
a=$(am 2 $H2 $T2); h1=$(cat "$RR/HOLD-MAIN")
ok 'I1: with that HOLD-MAIN the merge step refuses the next credited member at its HOLD line, before the union gate' 'has "REFUSE #2 HOLD-MAIN:" "$a" && ! has "UNION-OK" "$a" && ! has MERGE-STEP-REACHED "$a"'
o=$(TIPV=$S1 run); tqm; o2=$(TIPV=$S5 run); tqm "2 $H2" "3 $H3" "5 $H5"
ok 'I2 (what the code does): nothing in the chain releases the hold it wrote: it is still there, unchanged, after another run AND after a run where the tip is the fully tested tail tree' \
  '[ "$(cat "$RR/HOLD-MAIN" 2>/dev/null)" = "$h1" ] && ! has BATCH-PREFIX "$o2"'
echo "$T1 $(( $(now) - 2760 )) held" > "$U/batch-main-tip"; rm -f "$RR/HOLD-MAIN"; o=$(TIPV=$S1 run)
ok 'I3: a person removes HOLD-MAIN: the next run logs BATCH-HOLD-CLEARED and restarts the 45-min clock (no new hold at once)' \
  'grep -q "BATCH-HOLD-CLEARED main" "$U/chain-main.log" && [ ! -e "$RR/HOLD-MAIN" ] && [ $(( $(now) - $(awk "{print \$2}" "$U/batch-main-tip") )) -lt 60 ]'
echo "$T1 $(( $(now) - 2760 ))" > "$U/batch-main-tip"; o=$(TIPV=$S1 run)
ok 'I3: 46 min later with the tip still on that prefix the hold is written AGAIN (it returns every 45 min until the tip moves)' '[ -e "$RR/HOLD-MAIN" ]'
batch_credited; tqm; TIPV=$S5 run > /dev/null; tqm "1 $H1" "2 $H2" "3 $H3" "5 $H5"; o=$(run)
ok 'I1 control: a tip that is NOT a credited prefix (the tail tree, or the base) starts no clock and writes no hold' '[ ! -e "$U/batch-main-tip" ] && [ ! -e "$RR/HOLD-MAIN" ] && ! has BATCH-PREFIX "$o"'
# I4: a batch union that neither passes nor fails
fresh; run > /dev/null; agef "$U/$T5" 1740; echo DEAD > "$T/dead-answer"; clr; o=$(run)
ok 'I4 control: a batch row PENDING 29 min is not even liveness-checked: nothing is asked, cancelled or launched' '[ ! -s "$T/dead.log" ] && [ "$(nl)" = 0 ] && grep -q "^PENDING" "$U/$T5"'
agef "$U/$T5" 1860; clr; o=$(run)
ok 'I4: PENDING 31 min and its host says DEAD: the row is rewritten CANCELLED and the SAME batch (4 plan pairs) is relaunched in that run' \
  'has "DEAD-PENDING #5" "$o" && [ "$(nl)" = 1 ] && grep -qx "c5 $T5 main pairs=4" "$T/launches" && [ -s "$T/dead.log" ]'
fresh; run > /dev/null; agef "$U/$T5" 5700; echo LIVE > "$T/dead-answer"; echo "AGO 6000" > "$T/started-answer"; clr; o=$(run)
ok 'I4: LIVE but running over the 92-min cap since its start: the row is cancelled (ec2-cancel-queued.sh, a stub here) and the batch relaunched' \
  'grep -q "^cancel l9unionc5-.* dead-pending-cap$" "$T/cancel.log" && has "DEAD-PENDING #5" "$o" && [ "$(nl)" = 1 ] && grep -qx "c5 $T5 main pairs=4" "$T/launches"'
fresh; run > /dev/null; agef "$U/$T5" 5700; echo LIVE > "$T/dead-answer"; echo UNKNOWN > "$T/started-answer"; clr; o=$(run)
ok 'I4 control: LIVE over the cap but its start cannot be read: CAP-KEEP, not cancelled, nothing launched' 'has "CAP-KEEP #5" "$o" && [ ! -s "$T/cancel.log" ] && [ "$(nl)" = 0 ]'
fresh; run > /dev/null; agef "$U/$T5" 46800; echo UNKNOWN > "$T/dead-answer"; clr; o=$(run)
ok 'I5 (what the code does): PENDING 13 h and its host cannot be read (UNKNOWN): the chain has NO time limit: the row stays PENDING, nothing is launched, members 1-3 have no row of their own' \
  'grep -q "^PENDING" "$U/$T5" && [ "$(nl)" = 0 ] && [ ! -e "$U/$T1" ] && [ ! -e "$U/$T2" ] && [ ! -e "$U/$T3" ] && [ -s "$T/dead.log" ] && ! has DEAD-PENDING "$o"'
# I6: HOLD-MAIN appears mid-batch
fresh; echo "FOREIGN-TIP 0000 written by the test (a hold from another source)" > "$RR/HOLD-MAIN"; o=$(run); setst $T5 "PASS l9unionc5-x"; o2=$(run); a=$(am 1 $H1 $T1)
ok 'I6 (what the code does): with rr/HOLD-MAIN present the chain still launches the batch and still credits its prefixes (it never reads HOLD-MAIN to stop); the merge step refuses every member' \
  '[ "$(nl)" = 1 ] && grep -qx "c5 $T5 main pairs=4" "$T/launches" && [ "$(ncred)" = 3 ] && has "REFUSE #1 HOLD-MAIN:" "$a" && ! has MERGE-STEP-REACHED "$a"'
rm -f "$RR/HOLD-MAIN"; a=$(am 1 $H1 $T1)
ok 'I6 control: the hold removed: the same member passes the gate (the HOLD line is what refused it)' 'has "MERGE-STEP-REACHED #1" "$a"'
batch_credited; tqm "2 $H2" "3 $H3" "5 $H5"; echo "HAND hold written by the test" > "$RR/HOLD-MAIN"; TIPV=$S1 run > /dev/null; echo "$T1 $(( $(now) - 2760 ))" > "$U/batch-main-tip"; o=$(TIPV=$S1 run)
ok 'I7: a hold from another source is on while the tip sits on a prefix for 46 min: the chain logs BATCH-STALLED but does not overwrite that hold or mark the clock "held"' \
  'has "BATCH-STALLED main" "$o" && [ "$(cat "$RR/HOLD-MAIN")" = "HAND hold written by the test" ] && ! grep -q held "$U/batch-main-tip"'
rm -f "$RR/HOLD-MAIN"; o=$(TIPV=$S1 run)
ok 'I7 (what the code does): the moment that other hold is released the chain writes its OWN HOLD-MAIN (the 45-min clock ran through the other hold and is not restarted)' \
  'grep -q "union-chain.sh K0" "$RR/HOLD-MAIN" 2>/dev/null'
# I8: the stall guard on a tip that WAS tested by its own single (after a revoked batch)
batch_credited; ghset 3 9999999999999999999999999999999999999999; am 1 $H1 $T1 > /dev/null; ghset 3 $H3; run > /dev/null
for p in 1 2 3; do x=T$p; setst ${!x} "PASS l9unionc$p-x"; done; tqm "2 $H2" "3 $H3" "5 $H5"; o=$(TIPV=$S1 run); echo "$T1 $(( $(now) - 2760 ))" > "$U/batch-main-tip" 2>/dev/null; o2=$(TIPV=$S1 run)
bad 'I8: batch revoked, #1 then passed its OWN single and landed: the tip tree was tested by itself, so the guard does not call it an untested prefix and writes no HOLD-MAIN after 46 min' \
  '! has "is an untested batch prefix" "$o" && [ ! -e "$RR/HOLD-MAIN" ]' FINDING-4

echo "== ARM P: what a batch union plans (real union-check.sh planner, UNION_DRY=1)"
plan() { awk -v l="$1" -v n="$2" '$1 == l && $2 == "pairs=" n {sub(/^[^:]*:: /, ""); print; exit}' "$T/plans"; }
fresh; rm -f "$RR/MAIN-BATCH-ON"; o=$(UCS=$ST/ucplan.sh MIFT=9 run)
ok 'P0 control (flag off, four singles): each single plans its own change: #1 the whole backend workspace, #2 chat, #3 frontend, #5 (docs only) nothing to compile' \
  'has "crates=[__ALL__]" "$(plan c1 0)" && has "chat=1:" "$(plan c2 0)" && has "fe=1:" "$(plan c3 0)" && has "UNION-NOTHING" "$(plan c5 0)" && ! has "crates=[__ALL__]" "$(plan c2 0)"'
fresh; o=$(UCS=$ST/ucplan.sh run); bp=$(plan c5 4)
bad 'P1: the ONE batch union for #1 (backend crate), #2 (chat), #3 (frontend), #5 (docs) plans every member single plan: the backend workspace, chat and frontend ("no check is lighter than the singles")' \
  'has "crates=[__ALL__]" "$bp" && has "chat=1:" "$bp" && has "fe=1:" "$bp"' FINDING-1
echo "     P1 planner output for the batch of 4 (tail #5, docs only): ${bp:-<none>}"
fresh; o=$(UCS=$ST/ucplan.sh NARROWV=0 run); bp0=$(plan c5 4)
ok 'P1 control: the same batch with UNION_NARROW=0 (the two-sided rule): the plan holds the backend workspace, chat and frontend (so P1 can pass, and the narrow rule is what empties it)' \
  'has "crates=[__ALL__]" "$bp0" && has "chat=1:" "$bp0" && has "fe=1:" "$bp0"'
fresh; tqm "1 $H1" "3 $H3" "6 $H6"; o=$(UCS=$ST/ucplan.sh run); bp6=$(plan c6 3)
bad 'P2: a batch of #1 (backend crate), #3 (frontend), #6 (chat, the tail) plans the backend workspace and frontend as well as chat' \
  'has "crates=[__ALL__]" "$bp6" && has "fe=1:" "$bp6" && has "chat=1:" "$bp6"' FINDING-1
echo "     P2 planner output for the batch of 3 (tail #6, chat): ${bp6:-<none>}"
fresh; o=$(UCS=$ST/ucplan.sh run); bp=$(plan c5 4)
# only when the real planner itself answered "nothing to compile" for this batch does the test write the status union-check.sh:68 writes for it
if has UNION-NOTHING "$bp"; then setst $T5 "PASS nothing-to-compile 00:00:00Z for=#5"; clr; o=$(run); fi
bad 'P3: a batch holding a backend crate, a chat and a frontend change is not passed as "nothing to compile" with members 1-3 then credited from it' \
  '! has UNION-NOTHING "$bp" || [ "$(ncred)" = 0 ]' FINDING-1
fresh; touch "$T/ctl/no-pairs-line"; o=$(run); setst $T5 "PASS l9unionc5-x"; clr; o2=$(run)
bad 'P4: a batch whose row did not record plan-pairs= (the chain logs PLAN-PAIRS-MISSING "this batch must not be credited") is not credited' \
  'has "PLAN-PAIRS-MISSING #5" "$o" && [ "$(ncred)" = 0 ]' FINDING-6

echo "== ARM B: a red batch on the INTEGRATION branch (the bisect route; real union-check.sh planner, UNION_DRY=1)"
# The merge bar: a member may be credited (PASS-BATCH) only by a row whose plan held that member's own change. Each launch's plan
# is what the REAL planner answers (dry) for the arguments the chain passes (stub/ucplan.sh, as in arm P). "Script default" = no
# UNION_BATCH_N in the environment, which is how union-prune-loop.sh runs the integration chain; "batching on" = UNION_BATCH_N=4.
QI=$RR/automerge-queue-int.txt
tqi() { : > "$QI"; local x; for x in "$@"; do echo "$x integration/ExampleOrg-agents" >> "$QI"; done; }
runi() { BRV=integration UCS=$ST/ucplan.sh run "$@"; }
sig() { case "$1" in 1) echo 'crates=[__ALL__]';; 2) echo 'chat=1:';; 3) echo 'fe=1:';; esac; }   # the mark of each member's own single plan (P0)
# uncovered: for every member tree holding a PASS-BATCH credit, the row that credit names; printed when that row's plan lacks the member's mark
uncovered() { local p x t line lab pln out=
  for p in 1 2 3; do x=T$p; t=${!x}; line=$(cat "$U/$t" 2>/dev/null); case "$line" in PASS-BATCH*) ;; *) continue;; esac
    lab=$(sed -nE 's/^PASS-BATCH l9union(c[0-9]+)-.*/\1/p' <<< "$line"); pln=$(grep "^${lab:-no-label} " "$T/plans" | tail -n 1)
    has "$(sig $p)" "$pln" || out="$out #$p<-${lab:-?}"; done; echo "${out# }"; }
allpass() { local p x; for p in 1 2 3; do x=T$p; grep -q '^PASS' "$U/${!x}" 2>/dev/null || return 1; done; }
# bworld <culprit PR or 0>: drives the integration chain to rest. After each run every PENDING row gets its verdict from one rule:
# a row on a tree that holds the culprit's change goes red (FAIL, control green), every other row passes. Verdicts are written by the test.
bworld() { local cul=$1 r p x t st tag n; fresh; tqi "1 $H1" "2 $H2" "3 $H3" "5 $H5"; : > "$T/b.log"; : > "$T/b.launches"
  for r in 1 2 3 4 5 6 7 8; do runi >> "$T/b.log"; cat "$T/launches" >> "$T/b.launches"; : > "$T/launches"; n=0
    for p in 1 2 3 5; do x=T$p; t=${!x}; st=$(cat "$U/$t" 2>/dev/null); case "$st" in PENDING*) ;; *) continue;; esac; n=$((n + 1)); tag=$(awk '{print $2}' <<< "$st")
      if [ "$cul" = 5 ] && [ $p = 5 ]; then setst $t "FAIL $tag red: T:x (control GREEN on integration)"; else setst $t "PASS $tag"; fi; done
    [ $n = 0 ] && break; done; }
binfo() { echo "     $1: launches in order: $(awk '{print $1}' "$T/b.launches" | paste -sd' '); credits: $(grep -h '^PASS-BATCH' "$U/$T1" "$U/$T2" "$U/$T3" 2>/dev/null | sed -E 's/^PASS-BATCH l9union(c[0-9]+)-.* (for=#[0-9]+)$/\2<-\1/' | paste -sd' '); not covered by the crediting row plan: ${2:-none}"; }
fresh; echo "c2 pairs=0 :: UNION-DRY tree=x crates=[] gated=[] tools=[] chat=1: fe=0:" > "$T/plans"; setst $T1 "PASS-BATCH l9unionc2-0000-x of 000000000000 (prefix 1 of 2) for=#1"; u1=$(uncovered)
echo "c2 pairs=0 :: UNION-DRY tree=x crates=[__ALL__] gated=[s] tools=[] chat=1: fe=0:" > "$T/plans"; u2=$(uncovered)
ok 'B0 control (the checker alone, no chain run): a hand-written credit of #1 (backend crate) from a row that planned chat only is flagged; the same credit from a row that planned the backend workspace is accepted' \
  '[ "$u1" = "#1<-c2" ] && [ -z "$u2" ]'
bworld 5; ub=$(uncovered)
bad 'B1: integration, script default, #1 backend, #2 chat, #3 frontend, #5 red: no member is credited by a row that did not plan its own change; #1-#3 end passed and the red #5 is left out' \
  '[ -z "$ub" ] && allpass && grep -q "CHAIN-SKIP #5 chained tree" "$T/b.log"' FINDING-7
binfo "B1" "$ub"
BNV=4 bworld 5; ub=$(uncovered); bp2=$(grep '^c2 ' "$T/plans" | tail -n 1)
ok 'B2 setup: integration with batching on (UNION_BATCH_N=4): the first launch is ONE row on the four-member tail tree, and it goes red' \
  '[ "$(head -n 1 "$T/b.launches")" = "c5 $T5 integration pairs=0" ] && grep -q "CHAIN-KEEP #5\|CHAIN-SKIP #5" "$T/b.log"'
b2f=$fail
bad 'B2: after that red batch of four, no member is credited by a row that did not plan its own change (every member its own single, or a bisect row whose plan covers each member it credits); #1-#3 end passed, #5 left out' \
  '[ -z "$ub" ] && allpass && grep -q "CHAIN-SKIP #5 chained tree" "$T/b.log"' FINDING-7
binfo "B2" "$ub"; echo "     B2 the row on the #2 tree planned: ${bp2:-<no such row>}"
NARROWV=0 BNV=4 bworld 5; ub=$(uncovered)
# While B2 fails, this run is its CONTROL (the check can pass: two-sided plans hold the earlier members). Once B2 passes, the same
# run is a check of the fix under union-check.sh's own rollback switch (UNION_NARROW=0), tied to the same finding.
if [ $fail -gt $b2f ]; then
  ok 'B2 control (UNION_NARROW=0, the two-sided plans union-check.sh keeps as its rollback): the same red batch: every credit comes from a row whose plan held the credited member change (so B2 can pass by the bisect route; the narrow base is what leaves #1 unplanned)' \
    '[ -z "$ub" ] && allpass'
else
  bad 'B2n: the same red batch under the UNION_NARROW=0 rollback: still no member credited by a row that did not plan its own change' '[ -z "$ub" ] && allpass' FINDING-7
  binfo "B2n" "$ub"; fi
bworld 0; ub=$(uncovered)
bad 'B3: integration, script default, all four green: no member is credited by a row that did not plan its own change' '[ -z "$ub" ] && allpass' FINDING-1
binfo "B3" "$ub"
BNV=4 bworld 0; ub=$(uncovered)
bad 'B4: integration with batching on (UNION_BATCH_N=4), all four green: the batch row plan covers every member it credits' '[ -z "$ub" ] && allpass' FINDING-1
binfo "B4" "$ub"

# ---- B5: FINDING-2 on the INTEGRATION branch (a cover record is keyed by the tail TREE, so a later row on that tree inherits it) ----
# Applies only to a script set that records a cover for an integration batch launch (lane 9's swap of 6 Dec 08:16Z onward).
# Every step but two is the chain's own: the test writes row verdicts, clears the red row (a person re-running a flake) and
# removes member 3's status file (its row was cleared), as arm F7 does on main.
fresh; tqi "1 $H1" "2 $H2" "3 $H3" "5 $H5"; BNV=4 runi > /dev/null
if [ -s "$U/batch-covers.txt" ]; then
  ok 'B5 setup: integration, batching on: the batch of four writes ONE cover record on the tail tree that lists all four member trees' \
    '[ "$(wc -l < "$U/batch-covers.txt")" = 1 ] && [ "$(awk -v t=$T5 "\$1 == t {print NF - 2}" "$U/batch-covers.txt")" = 4 ]'
  tag=$(awk '{print $2}' "$U/$T5"); setst $T5 "FAIL $tag red: T:x (control GREEN on integration)"; clr; BNV=4 runi > /dev/null; l1=$(awk '{print $1}' "$T/launches" | paste -sd' ')
  setst $T1 "PASS l9unionc1-x"; setst $T2 "PASS l9unionc2-x"; setst $T3 "PASS l9unionc3-x"; clr; o=$(BNV=4 runi)
  ok 'B5 setup: the batch goes red: #1, #2, #3 each get their own single; they pass; the red #5 is left out (CHAIN-SKIP); nothing is credited' \
    '[ "$l1" = "c1 c2 c3" ] && has "CHAIN-SKIP #5 chained tree" "$o" && [ "$(ncred)" = 0 ] && [ "$(nl)" = 0 ]'
  rm -f "$U/$T5"; clr; o=$(BNV=4 runi); p5=$(grep '^c5 ' "$T/plans" | tail -n 1)
  ok 'B5 setup: the red row is cleared (a flake is re-run): the chain launches #5 ALONE on the same tail tree; that row plans only the docs change (no chat, no frontend)' \
    '[ "$(cat "$T/launches")" = "c5 $T5 integration pairs=0" ] && has "members 4..4" "$o" && ! has "chat=1:" "$p5" && ! has "fe=1:" "$p5"'
  tag=$(awk '{print $2}' "$U/$T5"); setst $T5 "PASS $tag"; rm -f "$U/$T3"; o=$(BNV=4 runi); ub=$(uncovered)
  bad 'B5: that lone row passing does not credit #3 (frontend), whose own row was cleared: NO-CREDIT and its own union (the red batch cover record must not carry over to a later row on the same tree)' \
    '! grep -q "^PASS-BATCH" "$U/$T3" 2>/dev/null && [ -z "$ub" ]' FINDING-2
  echo "     B5: #3 status: $(cut -c1-100 "$U/$T3" 2>/dev/null || echo none); the row that passed planned: ${p5:-<none>}; cover records on the tail tree: $(grep -c "^$T5 " "$U/batch-covers.txt")"
else echo "NOTE B5 not run: this script set writes no cover record for an integration batch launch (FINDING-8 applies to it instead: see B6)"; fi
# ---- B6: FINDING-8 (integration credits had no cover record: a member in FRONT of the window could be credited by a batch that never planned it) ----
fresh; tqi "1 $H1" "2 $H2" "3 $H3" "5 $H5"; setst $T1 "PASS l9unionc1-x"; o=$(BNV=4 runi); p5=$(grep '^c5 ' "$T/plans" | tail -n 1)
ok 'B6 setup: #1 has its own PASS: the batch is members 2..4, ONE row on the tail tree whose plan holds chat and frontend and not the backend workspace' \
  '[ "$(cat "$T/launches")" = "c5 $T5 integration pairs=0" ] && has "members 2..4" "$o" && has "chat=1:" "$p5" && has "fe=1:" "$p5" && ! has "crates=[__ALL__]" "$p5"'
tag=$(awk '{print $2}' "$U/$T5"); rm -f "$U/$T1"; setst $T5 "PASS $tag"; : > "$T/launches"; o=$(BNV=4 runi); ub=$(uncovered)
bad 'B6: the status file in FRONT of the window is gone when the batch passes: #1 (backend) is not credited by the batch that never planned it' \
  '! grep -q "^PASS-BATCH" "$U/$T1" 2>/dev/null && [ -z "$ub" ]' FINDING-8
echo "     B6: #1 status: $(cut -c1-100 "$U/$T1" 2>/dev/null || echo none); launches in that run: $(awk '{print $1}' "$T/launches" | paste -sd' '); not covered by the crediting row plan: ${ub:-none}"
b6l=$(awk '{print $1}' "$T/launches" | paste -sd' '); if grep -q '^PENDING' "$U/$T1" 2>/dev/null; then tag=$(awk '{print $2}' "$U/$T1"); setst $T1 "PASS $tag"; BNV=4 runi > /dev/null; ub=$(uncovered)
  ok 'B6 control: #1 got its own union; when it passes, #2 and #3 ARE credited from the batch that planned them (the cover check refuses only the member the batch did not plan)' \
    '[ "$b6l" = c1 ] && grep -q "^PASS-BATCH" "$U/$T2" && grep -q "^PASS-BATCH" "$U/$T3" && [ -z "$ub" ]'
else echo "NOTE B6 control not run: #1 was given no union of its own in that run"; fi

echo "== GUARD"
ok 'GUARD: no gh, ssh, scp, systemctl, systemd-run, aws, sudo, cargo, curl, flutter, rsync, network git or unstubbed train helper was called by any run' '[ ! -s "$T/guard.log" ]'
[ -s "$T/guard.log" ] && sort "$T/guard.log" | uniq -c
echo "RESULT pass=$pass fail=$fail (of which tied to a finding: $findings)"
[ $fail = 0 ]
