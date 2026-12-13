#!/bin/bash
# fixture.sh staged|live (L6 14 Dec 2026, staging only). PARALLEL GATES (XO order, observer YES on the optimiser's measurement) +
# API-ONE + FIRE WAVES rebased onto the current live files. Drives the staged copies in this dir (staged) or the live snapshots in
# ./live (live) with fakes: temp state dirs, a fake api-full probe and clock, fake state.db files, fake slotpick / gaterow / cut33pp
# launchers that only log, a tiny fake git repo for local-gates.tsv, a fake host root for row logs, a fake zero-leak floor. Reads the
# dev clone only through read-only git (show/log/rev-parse at its HEAD); nothing reads or writes rr/, ~/train-v3 or any host, and no
# network. Cases a..h are the API-ONE + WAVES fixture (/tmp/lane_six/apione-stage/fixture.sh, unchanged); p*, o*, n* are new.
# Prints PASS/FAIL per case, then "N failed"; exit 0 only when every case passes.
set -u
# Runs from the repo as `bash train/patches/pgates/fixture.sh [staged|live]`: the staged copies (= the installed bytes of 13 Dec 16:55Z)
# sit beside it and the pre-install snapshots in ./live, as in the staging dir.
D=$(cd "$(dirname "$0")" && pwd); M=${1:-staged}; case "$M" in staged|live) ;; *) echo "usage: fixture.sh staged|live"; exit 2;; esac
T=$(mktemp -d /tmp/lane_six/pgates-fx.XXXXXX); FAILN=0; PASSN=0
if [ "$M" = staged ]; then API1=$D/api-one.sh; else API1=$D/live/api-one.sh; fi   # there is no live helper: live cases that need it fail
F() { if [ "$M" = staged ]; then echo "$D/$1"; else echo "$D/live/$1"; fi; }
pass() { echo "PASS $1"; PASSN=$((PASSN + 1)); }; fail() { echo "FAIL $1: $2"; FAILN=$((FAILN + 1)); }
SHA=1111111111111111111111111111111111111111; S8=${SHA:0:8}
mkdb() { python3 -I - "$1" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.execute("create table if not exists rows (tag text primary key, host text, slot text, sha8 text, sha text, stem text, kind text, pr integer, launched_at integer, queued_at integer, started_at integer, ended_at integer, state text, rc integer, notrun text, steps text, secs integer, load_start real, load_end real, script text, log_mtime integer, updated_at integer)")
c.execute("create table if not exists events (t integer, kind text, data text)"); c.commit()
PY
}
dbrow() { python3 -I - "$@" <<'PY'
import sqlite3, sys, time
db, tag, sha, state, steps = sys.argv[1:6]; n = int(time.time())
c = sqlite3.connect(db)
c.execute("insert or replace into rows (tag, sha, state, steps, launched_at, started_at, ended_at, updated_at, secs) values (?,?,?,?,?,?,?,?,?)",
          (tag, sha, state, steps or None, n, n, n if state in ('ended', 'notrun') else None, n, 60)); c.commit()
PY
}
# api-one env for a case: own state dir, log, probe file, fast poll
a1env() { local k=$1; mkdir -p "$T/$k"; echo "APIFULL n=${2:-0}" > "$T/$k/probe"; mkdb "$T/$k/db"
  export API_ONE_STATE_DIR=$T/$k/st API_ONE_LOG=$T/$k/api-one.log API_ONE_POLL_S=0.2 API_ONE_PROBE_CMD="cat $T/$k/probe" API_ONE_DB=$T/$k/db API_ONE_SH=$API1; }
waitfor() { local i; for i in $(seq 1 "$2"); do eval "$1" && return 0; sleep 0.1; done; return 1; }

# (a) a scheduled suite waits while a PR api-full runs, and starts when it ends
a1env a 1
( timeout 20 bash "$API1" crapisched $SHA > "$T/a/out" 2>&1; echo $? > "$T/a/rc" ) &
sleep 1.5
if [ -e "$T/a/rc" ]; then fail a-waits "returned while a PR api-full ran: $(head -c 200 "$T/a/out")"
else echo "APIFULL n=0" > "$T/a/probe"
  if waitfor '[ -e "$T/a/rc" ]' 40 && grep -q "API-ONE WAIT crapisched $S8 api-full running n=1" "$T/a/api-one.log" && grep -q "API-ONE START crapisched $S8" "$T/a/api-one.log"; then pass a-waits-while-pr-apifull-runs
  else fail a-waits "no WAIT/START or no exit after the PR row ended: $(tail -n 3 "$T/a/api-one.log" 2>/dev/null)"; fi; fi
wait

# (a2) the crapi4h launcher calls the helper and waits (sandbox run of sched-api4h)
sandbox_sched() { local k=$1 script=$2 tag=$3; mkdir -p "$T/$k/rr/lintcut/state" "$T/$k/git"
  git -C "$T/$k/git" init -q 2>/dev/null; git -C "$T/$k/git" -c user.name=fx -c user.email=fx@invalid commit -q --allow-empty -m fx
  local sha; sha=$(git -C "$T/$k/git" rev-parse HEAD); echo "$sha" > "$T/$k/sha"
  printf '#!/bin/bash\necho x\n' > "$T/$k/rr/slotpick.sh"
  printf '#!/bin/bash\necho "DETACHED-LAUNCH fake $L6_PPTAG $1 slot=$L6_SLOT"; echo "$(date +%%s.%%N) LAUNCH $L6_PPTAG" >> %s\n' "$T/$k/launch.log" > "$T/$k/rr/queue-X-cut33pp.sh"
  a1env "$k" 1; mkdb "$T/$k/db"
  dbrow "$T/$k/db" "crapi4h-22222222-1" 2222222222222222222222222222222222222222 running ""   # the old A5 guard skips on this
  dbrow "$T/$k/db" "$tag-${sha:0:8}-x" "$sha" ended '[[1, "T:api-full"]]'                       # red at this tip: decide RUNs, grade returns at once
  ( sleep 1.5; echo "APIFULL n=0" > "$T/$k/probe" ) &
  ( L6_SCHED_GO=fixture API4H_GIT=$T/$k/git API4H_RR=$T/$k/rr API4H_DB=$T/$k/db API4H_SHA=$sha API4H_MIN_FREE_GB=0 API4H_PICK_TRIES=1 API4H_GRADE_WAIT_S=5 \
      timeout 30 bash "$script" > "$T/$k/out" 2>&1 ) ; wait; }
sandbox_sched a2 "$(F sched-api4h.sh)" crapi4h
ls1=$(grep -n "API-ONE START crapi4h" "$T/a2/out" | head -n 1 | cut -d: -f1); ll=$(grep -n 'DETACHED-LAUNCH fake crapi4h' "$T/a2/out" | head -n 1 | cut -d: -f1)
if grep -q "API-ONE WAIT crapi4h" "$T/a2/out" && [ -n "$ls1" ] && [ -n "$ll" ] && [ "$ls1" -lt "$ll" ]; then pass a2-crapi4h-launcher-waits-in-helper
else fail a2-crapi4h-launcher "no WAIT/START before the launch: $(grep -E 'API|LAUNCH|SKIP' "$T/a2/out" | head -n 4 | tr '\n' '|')"; fi

# (b) the 10-min gap line (scaled to 3 s) of queue-X-cut33pp.sh: extract and run it
GB=$T/gap.sh
if grep -q '^# >>> APIFULL-GAP' "$(F queue-X-cut33pp.sh)"; then awk '/^# >>> APIFULL-GAP/{f=1} f; /^# <<< APIFULL-GAP/{f=0}' "$(F queue-X-cut33pp.sh)" > "$GB"
else grep -F 'L6_APIFULL_STAMP' "$(F queue-X-cut33pp.sh)" > "$GB"; fi
gaprun() { # gaprun <case> <secs since last stamp> env...: runs the block, prints elapsed seconds (integer, rounded down)
  local k=$1 ago=$2; shift 2; mkdir -p "$T/$k"; echo "$(( $(date +%s) - ago )) 2026-12-13T00:00:00Z other-$S8 waited=0s" > "$T/$k/starts.log"
  printf '16448 # main red #3 (fixture)\n' > "$T/$k/crit.txt"; printf '# written 0\n16448\t%s\n' 3333333333333333333333333333333333333333 > "$T/$k/heads.tsv"
  local t0 t1; t0=$(date +%s.%N)
  env -u SLOTPICK_CRIT -u L6_PPTAG -u L6_PP_SKIP_API L6_APIFULL_STAMP=$T/$k/starts.log L6_APIFULL_GAP_S=3 L6_APIFULL_GAP_LOG=$T/$k/gap.log \
    L6_CRIT_PRS=$T/$k/crit.txt L6_PR_HEADS=$T/$k/heads.tsv "$@" bash -c 'set -u; H=${FXH:-1111111111111111111111111111111111111111}; S=${H:0:8}; . "$0"' "$GB" > /dev/null 2>&1
  t1=$(date +%s.%N); awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.1f\n", b - a}'; }
lines() { wc -l 2>/dev/null < "$1" || echo 0; }
e=$(gaprun bh 0); n=$(lines "$T/bh/starts.log"); h=$(grep -c "^APIFULL-GAP HOLD cut33pp-$S8 [1-3]$" "$T/bh/gap.log" 2>/dev/null)
awk -v e="$e" 'BEGIN{exit !(e >= 2 && e <= 4.5)}' && [ "$n" = 2 ] && [ "$h" = 1 ] && pass b1-hand-row-honours-gap-and-logs-one-hold || fail b1-hand-row "elapsed ${e}s (want 2-4.5), stamps $n (want 2), HOLD lines ${h:-0} (want exactly 1 'APIFULL-GAP HOLD cut33pp-$S8 <secs>')"
e=$(gaprun bw 1 L6_PPTAG=l6wf16058); n=$(lines "$T/bw/starts.log"); h=$(grep -c "^APIFULL-GAP HOLD l6wf16058-$S8 [1-3]$" "$T/bw/gap.log" 2>/dev/null)
awk -v e="$e" 'BEGIN{exit !(e >= 1 && e <= 3.5)}' && [ "$n" = 2 ] && [ "$h" = 1 ] && pass b2-w1-row-waits-rest-of-gap-never-more || fail b2-w1-row "elapsed ${e}s (want 1-3.5: the rest of the gap, never more), stamps $n, HOLD lines ${h:-0}"
e=$(gaprun bs 0 L6_PPTAG=crapisched); n=$(lines "$T/bs/starts.log")
awk -v e="$e" 'BEGIN{exit !(e < 1)}' && [ "$n" = 1 ] && [ ! -s "$T/bs/gap.log" ] && pass b3-scheduled-tag-skips-gap || fail b3-scheduled-tag "elapsed ${e}s (want <1), stamps $n (want 1: no stamp), gap log $(lines "$T/bs/gap.log")"
e=$(gaprun bc 0 SLOTPICK_CRIT=1); n=$(lines "$T/bc/starts.log")
awk -v e="$e" 'BEGIN{exit !(e < 1)}' && [ "$n" = 2 ] && grep -q 'crit=SLOTPICK_CRIT=1' "$T/bc/starts.log" && [ ! -s "$T/bc/gap.log" ] && pass b4-crit-env-no-wait-still-stamps || fail b4-crit-env "elapsed ${e}s (want <1), stamps $n (want 2)"
e=$(gaprun bt 0 L6_PPTAG=l6wf16448); n=$(lines "$T/bt/starts.log")
awk -v e="$e" 'BEGIN{exit !(e < 1)}' && [ "$n" = 2 ] && grep -q 'crit=crit-prs:16448' "$T/bt/starts.log" && pass b5-crit-pr-from-tag-no-wait-still-stamps || fail b5-crit-tag "elapsed ${e}s (want <1), stamps $n (want 2)"
e=$(gaprun bx 0 FXH=3333333333333333333333333333333333333333); n=$(lines "$T/bx/starts.log")
awk -v e="$e" 'BEGIN{exit !(e < 1)}' && [ "$n" = 2 ] && grep -q 'crit=crit-prs:16448' "$T/bx/starts.log" && pass b6-crit-pr-from-sha-no-wait-still-stamps || fail b6-crit-sha "elapsed ${e}s (want <1), stamps $n (want 2)"
e=$(gaprun bk 0 L6_PP_SKIP_API=1); n=$(lines "$T/bk/starts.log")
awk -v e="$e" 'BEGIN{exit !(e < 1)}' && [ "$n" = 1 ] && pass b7-skip-api-skips-gap || fail b7-skip-api "elapsed ${e}s, stamps $n"
e=$(gaprun bo 30); n=$(lines "$T/bo/starts.log")
awk -v e="$e" 'BEGIN{exit !(e < 1)}' && [ "$n" = 2 ] && [ ! -s "$T/bo/gap.log" ] && pass b8-hand-row-past-gap-no-hold || fail b8-past-gap "elapsed ${e}s (want <1), stamps $n, gap log $(lines "$T/bo/gap.log")"

# (c) order with 3 scheduled suites waiting: crapi4h, then crapisched, then cra5int (asked in the reverse order)
a1env c 1
for t in cra5int crapisched crapi4h; do ( timeout 30 bash "$API1" $t $SHA > "$T/c/$t.out" 2>&1; echo $? > "$T/c/$t.rc" ) & sleep 0.4; done
echo "APIFULL n=0" > "$T/c/probe"
st() { grep -oE "API-ONE START [a-z0-9]+" "$T/c/api-one.log" 2>/dev/null | awk '{print $3}' | paste -sd' '; }
waitfor '[ -n "$(st)" ]' 40; sleep 1; o1=$(st)
bash "$API1" --release crapi4h $SHA >/dev/null 2>&1; waitfor '[ "$(st | wc -w)" -ge 2 ]' 40; sleep 1; o2=$(st)
bash "$API1" --release crapisched $SHA >/dev/null 2>&1; waitfor '[ "$(st | wc -w)" -ge 3 ]' 40; o3=$(st)
[ "$o1" = crapi4h ] && [ "$o2" = "crapi4h crapisched" ] && [ "$o3" = "crapi4h crapisched cra5int" ] && pass c-order-crapi4h-crapisched-cra5int-one-at-a-time \
  || fail c-order "starts after free: '$o1', after 1st release: '$o2', after 2nd: '$o3' (want crapi4h | crapi4h crapisched | crapi4h crapisched cra5int)"
wait

# (d) the 45-min ceiling with the DEFAULT ceiling and a fake clock (600 s per read): starts anyway, logs the exact line
a1env d 1; unset API_ONE_CEILING_S; echo 0 > "$T/d/clock"
printf '#!/bin/bash\nc=$(cat %s); echo $((c + 600)) > %s; echo $c\n' "$T/d/clock" "$T/d/clock" > "$T/d/clock.sh"
API_ONE_NOW_CMD="bash $T/d/clock.sh" timeout 20 bash "$API1" crapisched $SHA > "$T/d/out" 2>&1; rc=$?
[ $rc = 0 ] && grep -qx "API-ONE CEILING crapisched waited 45 min" "$T/d/out" && grep -qx "API-ONE CEILING crapisched waited 45 min" "$T/d/api-one.log" \
  && pass d-ceiling-45-min-logged-exactly || fail d-ceiling "rc=$rc, out: $(tr '\n' '|' < "$T/d/out" | head -c 300)"

# (e) A5 waits instead of skipping: no A5INT-SKIP api4h-running, it calls the helper and launches after it
sandbox_sched e "$(F sched-a5int.sh)" cra5int
if grep -q 'SKIP api4h-running' "$(F sched-a5int.sh)" || grep -q 'A5INT-SKIP' "$T/e/out"; then fail e-a5-waits "skipped: $(grep -m1 SKIP "$T/e/out")"
elif grep -q "API-ONE WAIT cra5int" "$T/e/out" && grep -q "API-ONE START cra5int" "$T/e/out" && grep -q 'LAUNCH cra5int' "$T/e/launch.log" 2>/dev/null; then pass e-a5-waits-not-skips
else fail e-a5-waits "no helper WAIT/START + launch: $(grep -E 'A5INT|API' "$T/e/out" | head -n 4 | tr '\n' '|')"; fi

# (f) waves: at most 8 rows per wave, 1 s apart (scaled 600 s), longest first, unknown tags last in added order
mkdir -p "$T/f"
( cd "$T/f" && G34_WAVE_SIZE=8 G34_WAVE_INTERVAL_S=1 timeout 30 bash -c '
  . "$1" 2>/dev/null; declare -F g34_wave_add >/dev/null || { echo NO-WAVE-FUNCS; exit 3; }
  fl() { echo "$(date +%s.%N) $1 $2" >> wave.log; }
  for t in crschedchat crlint crschedzstd crzzz1 crschedg crschedfe-full crscheds3 crschedgi crschedsec gatedcrschedv crschedgc crsched3bin \
           crschedhooks crschedssf crschedisec crschedgic gatedcrschedvi crsched crlinti crzzz2 crschedcon; do
    case $t in crlint|crlinti) n=2;; *) n=1;; esac; g34_wave_add $n $t fl $t $n; done
  g34_wave_go > go.out; wait' _ "$(F gates34-sched.sh)" > "$T/f/out" 2>&1 )
FW=$(python3 -I - "$T/f/wave.log" <<'PY'
import sys
try: L = [l.split() for l in open(sys.argv[1])]
except OSError: print('NO-LOG'); sys.exit()
L.sort(key=lambda x: float(x[0])); waves = []; prev = None
for t, tag, n in L:
    if prev is None or float(t) - prev > 0.6: waves.append([])
    waves[-1].append((tag, int(n))); prev = float(t)
print(' / '.join(','.join(t for t, _ in w) + f'={sum(n for _, n in w)}' for w in waves))
PY
)
WANT="crschedgi,crschedg,gatedcrschedvi,crsched,gatedcrschedv,crschedisec,crschedsec,crschedgic=8 / crlinti,crlint,crschedgc,crsched3bin,crscheds3,crschedssf=8 / crschedhooks,crschedfe-full,crschedzstd,crschedchat,crschedcon,crzzz1,crzzz2=7"
[ "$FW" = "$WANT" ] && pass f-waves-max-8-longest-first || fail f-waves "got '$FW' want '$WANT' ($(head -c 120 "$T/f/out"))"

# (f2) the fire queues every non-API row through the waves; crapisched asks the helper before its pick (static, on the fire script)
W=$(F sched-wholesuite-v2.sh)
if grep -qE '^ *g34_rows |^ *cutready_sched crsched|sched-lint.sh \$(S|IT) crlint|^\( pickrun crsched ' "$W"; then fail f2-fire-uses-waves "a row still launches outside the waves: $(grep -nE '^ *g34_rows |^ *cutready_sched crsched|sched-lint.sh \$(S|IT) crlint|^\( pickrun crsched ' "$W" | head -n 2 | cut -c1-80 | tr '\n' '|')"
elif [ "$(grep -c 'g34_wave_go' "$W")" -ge 2 ] && grep -q '^( g34_api1 crapisched \$S; L6_PPTAG=crapisched pickrun crapisched' "$W"; then pass f2-fire-uses-waves-and-api-one
else fail f2-fire-uses-waves "no g34_wave_go on both paths or crapisched does not ask api-one first"; fi

# (g) int-after-main twin + rule 1: crapischedi waits for main's END, then api-one admits it (main's admission falls away), no deadlock
mkdir -p "$T/g/rr" "$T/g/twin"; MS=4444444444444444444444444444444444444444; IT=5555555555555555555555555555555555555555
a1env g 1; mkdb "$T/g/db"
echo y > "$T/g/twin/crapisched-${MS:0:8}.slot"; echo x > "$T/g/twin/crsched-${MS:0:8}.slot"
dbrow "$T/g/db" "crsched-${MS:0:8}-x" $MS running ""; dbrow "$T/g/db" "crapisched-${MS:0:8}-y" $MS running ""
printf '#!/bin/bash\ncase "$*" in *df*) echo 900;; *) echo REUSE-HOLD-REMOVED;; esac\n' > "$T/g/bh.sh"
printf '#!/bin/bash\necho "DETACHED-LAUNCH fake"; echo "$(date +%%s.%%N) LAUNCH $L6_PPTAG slot=$L6_SLOT" >> %s\n' "$T/g/launch.log" > "$T/g/rr/queue-X-cut33pp.sh"
printf '#!/bin/bash\necho "DETACHED-LAUNCH fake"; echo "$(date +%%s.%%N) LAUNCH $2 slot=$L6_SLOT" >> %s\n' "$T/g/launch.log" > "$T/g/rr/queue-X-gaterow.sh"
echo "APIFULL n=0" > "$T/g/probe"; bash "$API1" crapisched $MS > /dev/null 2>&1   # main admitted (as the fire does)
echo "APIFULL n=1" > "$T/g/probe"                                                 # main's api-full now runs
( cd "$T/g/rr" && G34_TWIN_DIR=$T/g/twin G34_STATEDB=$T/g/db G34_BH=$T/g/bh.sh G34_TWIN_POLL_S=0.2 G34_TWIN_ABSENT_S=600 timeout 30 bash -c '
  . "$1" 2>/dev/null; L6_SCHED_GO=fx; g34_whole crschedi "$2" "fixture" "$3"; wait' _ "$(F gates34-sched.sh)" $IT $MS > "$T/g/out" 2>&1 ) &
sleep 1.5; early=$(grep -c 'LAUNCH crapischedi' "$T/g/launch.log" 2>/dev/null)
dbrow "$T/g/db" "crapisched-${MS:0:8}-y" $MS ended '[[0, "T:api-full"]]'; dbrow "$T/g/db" "crsched-${MS:0:8}-x" $MS ended '[[0, "T:x"]]'; echo "APIFULL n=0" > "$T/g/probe"
waitfor 'grep -q "LAUNCH crapischedi slot=y" "$T/g/launch.log" 2>/dev/null' 80
if [ "${early:-0}" = 0 ] && grep -q 'LAUNCH crapischedi slot=y' "$T/g/launch.log" 2>/dev/null && grep -q "API-ONE START crapischedi ${IT:0:8}" "$T/g/api-one.log" \
   && [ "$(grep -c 'TWIN-END crapisched' "$T/g/out")" = 1 ]; then pass g-int-after-main-then-api-one-no-deadlock
else fail g-twin-rule1 "early launches ${early:-0}, launch log: $(tr '\n' '|' < "$T/g/launch.log" 2>/dev/null), helper: $(grep crapischedi "$T/g/api-one.log" 2>/dev/null | tail -n 2 | tr '\n' '|')"; fi
wait

# (h) a PR/W1/sync tag passes the helper at once even while an api-full runs
a1env h 1
t0=$(date +%s.%N); timeout 10 bash "$API1" l6wf16058 $SHA > "$T/h/out" 2>&1; rc=$?; t1=$(date +%s.%N)
[ $rc = 0 ] && awk -v a="$t0" -v b="$t1" 'BEGIN{exit !(b - a < 1)}' && grep -q 'API-ONE PASS l6wf16058' "$T/h/out" && pass h-pr-tag-never-held-by-helper || fail h-pr-tag "rc=$rc out=$(head -c 120 "$T/h/out")"


# ===================== PARALLEL GATES cases (new) =====================
# gate stem key, computed here independently of gates34-sched.sh (the oracle for the tag names)
gkey() { python3 -I -c 'import hashlib,sys
h = hashlib.md5(sys.argv[1].encode()).hexdigest()
print(next((h[i:i+4] for i in range(29) if any(c in "abcdef" for c in h[i:i+4])), h[:4]))' "$1"; }
G34DEF=$(F gates34-sched.sh); LIVEDEF=$D/live/gates34-sched.sh
ALLG=$(bash -c '. "$1" >/dev/null 2>&1; echo $G34_ALL' _ "$LIVEDEF"); NDG=$(bash -c '. "$1" >/dev/null 2>&1; echo $G34_ND' _ "$LIVEDEF")
isnd() { case " $NDG " in *" $1 "*) return 0;; esac; return 1; }
glabel() { local b; b=$(basename "$1"); echo "${b%.sh}"; }
LONG="scripts/full-surface-classification-lane.sh scripts/check-vector-security-suites.sh scripts/check-sampleci-package-manifest.sh"

# a fake repo whose scripts/local-gates.tsv names every gate (package manifest +--build, vector UX --self-test); $1 = gates to leave out
mkrepo() { local r=$1 g; shift; mkdir -p "$r/scripts"; git -C "$r" init -q 2>/dev/null; : > "$r/scripts/local-gates.tsv"
  for g in $ALLG; do case " $* " in *" $g "*) continue;; esac
    case "$g" in scripts/check-sampleci-package-manifest.sh) a=--build;; scripts/check-vector-ux-acceptance.py) a=--self-test;; *) a=-;; esac
    printf '%s\tx\tx\t%s\n' "$g" "$a" >> "$r/scripts/local-gates.tsv"; done
  git -C "$r" add -A >/dev/null; git -C "$r" -c user.name=fx -c user.email=fx@invalid commit -q -m fx; git -C "$r" rev-parse HEAD; }
# a sandbox rr dir: slotpick prints a slot (or HOLD with FX_HOLD=1); gaterow records "<tag>|<tokens>|<SLOTPICK_DB>" and prints the launch line
mkrr() { local r=$1; mkdir -p "$r"
  printf '#!/bin/bash\n[ "${FX_HOLD:-0}" = 1 ] && { echo HOLD; exit 0; }; echo q\n' > "$r/slotpick.sh"
  printf '#!/bin/bash\necho "$2|$3|$SLOTPICK_DB" >> %s\n[ "${FX_REFUSE:-0}" = 1 ] && { echo "ERROR gate key refused (fixture)"; exit 2; }\necho "$2-${1:0:8}-$L6_SLOT DETACHED-LAUNCH rc=0"\n' "$r/calls.log" > "$r/queue-X-gaterow.sh"; }

# (p1/p2) a full two-tip fire's queue, as sched-wholesuite-v2.sh queues it, through the waves (interval 0: the WAVE lines carry the wave number)
mkdir -p "$T/p"; mkrr "$T/p/rr"; PS=$(mkrepo "$T/p/git"); W2=$(F sched-wholesuite-v2.sh)
python3 -I - "$W2" > "$T/p/waverows.sh" <<'PY'
import sys
L = open(sys.argv[1]).read().split('\n'); out = []; on = False
for l in L:
    if l.startswith('g34_waverows() {'): on = True
    if on: out.append(l)
    if on and '"$(g34_tokens "$sha" $G34_ND)" "$note"; }' in l: break
print('\n'.join(out))
PY
( cd "$T/p/rr" && G34_GIT=$T/p/git G34_LEDGER=$T/p/ledger G34_PICK_SLEEP_S=0 G34_WAVE_INTERVAL_S=0 G34_WAVE_SIZE=8 timeout 120 bash -c '
  . "$1"; . "$2"; [ -s "$3" ] && . "$3"
  fl() { :; }; IT=$4; S=$4
  if declare -F g34_wave_add >/dev/null && declare -F g34_waverows >/dev/null; then
    g34_wave_add 2 crlinti fl; g34_waverows crschedgi $IT fx; g34_wave_add 1 gatedcrschedvi fl
    for g in $CUTREADY_GROUPS; do g34_wave_add 1 "$(cutready_tag crschedi $g)" fl; done; g34_wave_add 1 crschedisec fl
    g34_wave_add 1 crsched fl; g34_waverows crschedg $S fx; g34_wave_add 1 gatedcrschedv fl
    for g in $CUTREADY_GROUPS; do g34_wave_add 1 "$(cutready_tag crsched $g)" fl; done; g34_wave_add 1 crschedsec fl; g34_wave_add 2 crlint fl
    g34_wave_go; wait
  else echo "NO-WAVES: the live fire calls g34_rows (two rows per tip, launched at once)"; g34_rows crschedgi $IT fx; g34_rows crschedg $S fx; wait; fi' \
  _ "$G34DEF" "$D/live/precut-tags.sh" "$T/p/waverows.sh" "$PS" > "$T/p/go.out" 2>&1 )
P1=$(python3 -I - "$T/p/rr/calls.log" "$ALLG" "$NDG" <<'PY'
import sys, hashlib
def key(g):
    h = hashlib.md5(g.encode()).hexdigest()
    return next((h[i:i+4] for i in range(29) if any(c in 'abcdef' for c in h[i:i+4])), h[:4])
allg, nd = sys.argv[2].split(), set(sys.argv[3].split())
try: calls = [l.rstrip('\n').split('|') for l in open(sys.argv[1]) if l.strip()]
except OSError: print('no gaterow call at all'); sys.exit()
bad = []
for tag, toks, db in calls:
    t = toks.split()
    if len(t) != 1: bad.append(f'{tag}: {len(t)} gates in one row (serial)'); continue
    g = t[0].split('+')[0]
    for p in ('crschedgi', 'crschedg'):
        if tag == p + 'g' + key(g): break
    else: bad.append(f'{tag}: not <tag>g<key({g})>'); continue
    if db != ('0' if g in nd else '1'): bad.append(f'{tag}: SLOTPICK_DB={db} for {g}')
    want = {'scripts/check-vector-security-suites.sh': '+--all', 'scripts/check-bin-target-tests.sh': '+--all',
            'scripts/check-sampleci-package-manifest.sh': '+--build', 'scripts/check-vector-ux-acceptance.py': '+--self-test'}.get(g, '')
    if t[0] != g + want: bad.append(f'{tag}: token {t[0]} (want {g + want})')
for p in ('crschedgi', 'crschedg'):
    got = sorted(c[0] for c in calls if c[0].startswith(p + 'g') and len(c[0]) == len(p) + 5)
    if got != sorted(p + 'g' + key(g) for g in allg): bad.append(f'{p}: {len(got)} per-gate rows, want one per gate ({len(allg)})')
keys = [key(g) for g in allg]
if len(set(keys)) != len(keys): bad.append('two gates share a key')
if any(k.isdigit() for k in keys): bad.append('an all-digit key (read as a PR number)')
print('OK' if not bad else '; '.join(bad[:4]) + (f' (+{len(bad) - 4} more)' if len(bad) > 4 else ''))
PY
)
[ "$P1" = OK ] && pass p1-one-row-per-gate-own-slot-pick-same-tokens-and-db-split || fail p1-one-row-per-gate "$P1"
# ledger: every per-gate stem QUEUED then LAUNCHED
nl=0; for g in $ALLG; do for p in crschedgi crschedg; do k="${p}g$(gkey "$g")-${PS:0:8}"
  awk -F'\t' -v k="$k" '$3 == k {w = w " " $4} END {exit !(w == " QUEUED LAUNCHED")}' "$T/p/ledger" 2>/dev/null || nl=$((nl + 1)); done; done
[ $nl = 0 ] && pass p1b-ledger-queued-then-launched-per-gate || fail p1b-ledger "$nl stems without 'QUEUED LAUNCHED' in the ledger"
# (p2) long gates head wave 1; every wave <= 8 rows
P2=$(python3 -I - "$T/p/go.out" "$LONG" "$(gkey scripts/full-surface-classification-lane.sh) $(gkey scripts/check-vector-security-suites.sh) $(gkey scripts/check-sampleci-package-manifest.sh)" <<'PY'
import sys, re
w = {}
for l in open(sys.argv[1]):
    m = re.search(r'WAVE (\d+) (\S+) \((\d+) row', l)
    if m: w.setdefault(int(m.group(1)), []).append((m.group(2), int(m.group(3))))
if not w: print('no WAVE line (no wave launcher)'); sys.exit()
k = sys.argv[3].split(); want = [p + 'g' + x for x in k for p in ('crschedgi', 'crschedg')]
first = [t for t, _ in w[1]][:6]; bad = []
if first != want: bad.append(f'wave 1 starts {first}, want {want}')
for n, items in sorted(w.items()):
    if sum(x for _, x in items) > 8: bad.append(f'wave {n} has {sum(x for _, x in items)} rows')
print('OK' if not bad else '; '.join(bad))
PY
)
[ "$P2" = OK ] && pass p2-long-gates-head-wave-1-waves-max-8 || fail p2-long-gates-first "$P2"
LAYOUT=$(python3 -I - "$T/p/go.out" <<'PY'
import sys, re
w = {}
for l in open(sys.argv[1]):
    m = re.search(r'WAVE (\d+) (\S+) \((\d+) row', l)
    if m: w.setdefault(int(m.group(1)), []).append((m.group(2), int(m.group(3))))
print(' | '.join(f'w{n}={sum(x for _, x in i)}' for n, i in sorted(w.items())))
PY
); echo "INFO two-tip fire layout: $LAYOUT"
# (p3) the ledger writer: a pick that never comes = NO-PICK; gaterow with no launch line = REFUSED; no tsv row = NOROW, not queued
mkdir -p "$T/p3"; mkrr "$T/p3/rr"; P3S=$(mkrepo "$T/p3/git" scripts/config-safety-battery.sh)
( cd "$T/p3/rr" && G34_GIT=$T/p3/git G34_LEDGER=$T/p3/ledger G34_PICK_SLEEP_S=0 timeout 120 bash -c '
  . "$1"; declare -F g34_gpick >/dev/null || exit 3
  FX_HOLD=1 g34_gpick crschedggaaaa "$2" 1 scripts/x.sh fx > /dev/null; FX_REFUSE=1 g34_gpick crschedggbbbb "$2" 1 scripts/x.sh fx > /dev/null
  G34_WAVE=(); g34_gate_waverows crschedg "$2" fx > norow.out; echo "${#G34_WAVE[@]}" > n.out' _ "$G34DEF" "$P3S" ) > /dev/null 2>&1
cs=$(gkey scripts/config-safety-battery.sh); w1=$(awk -F'\t' -v k="crschedggaaaa-${P3S:0:8}" '$3 == k {w = $4} END {print w}' "$T/p3/ledger" 2>/dev/null)
w2=$(awk -F'\t' -v k="crschedggbbbb-${P3S:0:8}" '$3 == k {w = $4} END {print w}' "$T/p3/ledger" 2>/dev/null)
w3=$(awk -F'\t' -v k="crschedgg$cs-${P3S:0:8}" '$3 == k {w = $4} END {print w}' "$T/p3/ledger" 2>/dev/null); nq=$(cat "$T/p3/rr/n.out" 2>/dev/null)
[ "$w1" = NO-PICK ] && [ "$w2" = REFUSED ] && [ "$w3" = NOROW ] && [ "$nq" = $(( $(wc -w <<< "$ALLG") - 1 )) ] && pass p3-ledger-no-pick-refused-norow \
  || fail p3-ledger-words "NO-PICK '$w1', REFUSED '$w2', NOROW '$w3', queued ${nq:-?} (want $(( $(wc -w <<< "$ALLG") - 1 )))"

# ---------- the grader ----------
GS=$(git -C /home/reviewer/src/sample_project6 rev-parse HEAD); G8=${GS:0:8}   # any commit in the clone (read-only git show / log)
# glog <gate> <green|red|noev|vecnr|running> [<own row: 1>]: one gate's section as gaterow leaves it in a row log
gsec() { local g=$1 k=$2 l; l=$(glabel "$g")
  case "$k" in noev) echo "== rc=0 T:$l"; return;; running) echo "STEP T:$l started"; return;; esac
  local rc=0 bad=0; [ "$k" = red ] && { rc=1; bad=1; }
  case "$g" in scripts/check-vector-security-suites.sh) [ "$k" = vecnr ] && echo "SCOPE mode=changed rows=0 of 99" || echo "SCOPE mode=all rows=99 of 99";;
    scripts/full-surface-classification-lane.sh) echo "FULL-SURFACE VERDICT=PASS arms=debug:pass,release:pass executed_tests=40 release_executed_tests=40";;
    scripts/check-vector-wire-conformance.sh) echo "  VECTOR-WIRE-CONFORMANCE VERDICT=PASS";;
    scripts/milvus-pymilvus-e2e.sh) echo "=== pymilvus e2e exit code: 0 ===";;
    scripts/test-sampleci-memory-dropin.sh) echo "test-sampleci-memory-dropin: ALL PASS";;
    Documentation/verification/check-anchors.py) echo "verification doc anchors: 12 citations"; echo "GATEEV-BAD FAILED : ${FX_ANCH:-0}";; esac
  if [ "$g" = Documentation/verification/check-anchors.py ]; then echo "GATEEV-VERDICT script=$g rc=$rc src=repo checks=3 bad=2"
  else echo "GATEEV-VERDICT script=$g rc=$rc src=repo checks=4 bad=$bad"; fi
  echo "GATEEV-STRICT script=$g strict=1 sbad=0"; echo "STEPSECS=12"; echo "== rc=$rc T:$l"; }
rowlog() { local f=$1 end=$2; shift 2; { echo "REMOTE-RUN START tag=fx sha=$GS"; while [ $# -gt 0 ]; do gsec "$1" "$2"; shift 2; done
  [ "$end" = 1 ] && echo "DETACHED-END rc=0 utc=2026-12-14T00:00:00Z"; } > "$f"; }
gdbrow() { python3 -I - "$@" <<'PY'
import sqlite3, sys, time
db, tag, state = sys.argv[1:4]; stem, s8, slot = tag.rsplit('-', 2); n = int(time.time())
c = sqlite3.connect(db)
c.execute("create table if not exists rows (tag text primary key, host text, slot text, sha8 text, sha text, stem text, kind text, pr integer, launched_at integer, queued_at integer, started_at integer, ended_at integer, state text, rc integer, notrun text, steps text, secs integer, load_start real, load_end real, script text, log_mtime integer, updated_at integer)")
c.execute("insert or replace into rows (tag, slot, sha8, stem, state, launched_at, ended_at, rc) values (?,?,?,?,?,?,?,?)", (tag, slot, s8, stem, state, n, n if state == 'ended' else None, 0 if state == 'ended' else None)); c.commit()
PY
}
# grade <case dir> <grader> <gates34 def> <branch> [env...]: proof-mode run with everything else switched off; stdout to <dir>/<name>.out
grade() { local k=$1 gr=$2 def=$3 br=$4 nm=$5; shift 5; rm -rf "$k/st"; mkdir -p "$k/st" "$k/lg"; : > "$k/empty"
  printf 'import sys\nopen(%s, "w").write("\\n".join(sys.argv[1:]) + "\\n")\nprint("ZERO-LEAK fx-binary GREEN")\nprint("FLOOR fx-binary GREEN")\n' "'$k/floor-$nm.args'" > "$k/zlfloor-$nm.py"
  env SCHED_STATE_DIR=$k/st SCHED_HOST_ROOT=$k/host SCHED_VOID_ROWS=$k/empty SCHED_PRIOR_EXPLAINED=$k/empty SCHED_PRIOR_HASHES=$k/st/h \
    SCHED_SECURITY_GATES=$k/empty SCHED_OWNERS=$k/empty LASTGREEN_DIR=$k/lg SCHED_TAG_V= SCHED_TAG_L= SCHED_TAG_CR= SCHED_COV=0 PRECUT_TAGS_DEF=/dev/null \
    SCHED_G34_DEF=$def G34_LEDGER=$k/ledger ZL_FLOOR=$k/zlfloor-$nm.py SCHED_STATE_DB=$k/db "$@" timeout 300 bash "$gr" "$GS" "$br" > "$k/$nm.out" 2>&1; echo $? > "$k/$nm.rc"; }
GRL=$D/live/sched-wholesuite-grade.sh; GRM=$(F sched-wholesuite-grade.sh)
wsrow() { mkdir -p "$1/host/detached"; { echo "     Running tests/fx.rs (target/debug/deps/fx-0000000000000000)"; echo "test fx::a ... ok"
  echo "test result: ok. 1 passed; 0 failed; 0 ignored"; echo "DETACHED-END rc=0 utc=2026-12-14T00:00:00Z"; } > "$1/host/detached/$2-$G8-w.log"; gdbrow "$1/db" "$2-$G8-w" ended; }

# (o) OLD two-row fires grade exactly as the live grader does (same inputs, every line and the exit code), main and int, several states
DBG=""; NDG2=""; for g in $ALLG; do if isnd "$g"; then NDG2="$NDG2 $g"; else DBG="$DBG $g"; fi; done
oldcase() { local cn=$1 k=$T/o-$1 br=$2 gt=$3 dbst=$4 ndst=$5 usedb=$6 i; shift 6; mkdir -p "$k/host/detached" "$k/host/raw/gate-logs"
  local da=() na=(); for i in $DBG; do da+=("$i" "${FXK[$i]:-green}"); done; for i in $NDG2; do na+=("$i" "${FXK[$i]:-green}"); done
  rowlog "$k/host/detached/$gt-$G8-3.log" "$dbst" "${da[@]}"; rowlog "$k/host/detached/${gt}c-$G8-8.log" "$ndst" "${na[@]}"
  echo "gate log" > "$k/host/raw/gate-logs/$gt-$G8-3.log"
  if [ "$usedb" = 1 ]; then gdbrow "$k/db" "$gt-$G8-3" $([ "$dbst" = 1 ] && echo ended || echo running); gdbrow "$k/db" "${gt}c-$G8-8" $([ "$ndst" = 1 ] && echo ended || echo running); fi
  [ "$br" = main ] && wsrow "$k" crsched || wsrow "$k" crschedi
  grade "$k" "$GRL" "$LIVEDEF" "$br" live SCHED_TAG_WS="$([ "$br" = main ] && echo crsched || echo crschedi)" SCHED_FIRED_AT=$(date +%s) "$@"
  grade "$k" "$GRM" "$G34DEF" "$br" mode SCHED_TAG_WS="$([ "$br" = main ] && echo crsched || echo crschedi)" SCHED_FIRED_AT=$(date +%s) "$@"
  if cmp -s "$k/live.out" "$k/mode.out" && cmp -s "$k/live.rc" "$k/mode.rc" && cmp -s "$k/floor-live.args" "$k/floor-mode.args" && [ "$(grep -c '^GRADE G34 ' "$k/live.out")" = "$(wc -w <<< "$ALLG")" ]; then pass "o-$cn-old-two-row-fire-grades-as-live ($br)"
  else fail "o-$cn-old-two-row" "differs from live: $(diff "$k/live.out" "$k/mode.out" | head -n 4 | tr '\n' '|' | cut -c1-300) rc $(cat "$k/live.rc")/$(cat "$k/mode.rc")"; fi; }
declare -A FXK=()
oldcase green main crschedg 1 1 1
FXK=([scripts/governance-safety-battery.sh]=red [scripts/check-bin-target-tests.sh]=red); FX_ANCH=3 oldcase redanch main crschedg 1 1 1
FXK=([scripts/check-share-cap-guard.sh]=noev [scripts/check-vector-security-suites.sh]=vecnr [scripts/milvus-pymilvus-e2e.sh]=running); oldcase running-int int crschedgi 0 1 1
FXK=([scripts/check-retrieval-eval.sh]=noev [Documentation/verification/check-anchors.py]=red); oldcase nodb-int int crschedgi 1 1 0 SCHED_STATE_DB=$T/none.db
FXK=(); oldcase nodb-main main crschedg 1 0 0 SCHED_STATE_DB=$T/none.db

# (n) PER-GATE fire: each gate from its own row; never launched = NOT-RUN (ledger word at once, else after the clock); launched not ended = PENDING
newcase() { local k=$T/n-$1 br=$2 gt=$3 age=$4 g st s; shift 4; mkdir -p "$k/host/detached" "$k/host/raw/gate-logs"; : > "$k/ledger"
  for g in $ALLG; do st=$gt"g"$(gkey "$g"); s=${NK[$g]:-green}
    printf '1\tt\t%s-%s\tQUEUED\t%s\n' "$st" "$G8" "$g" >> "$k/ledger"
    case "$s" in
      never) ;;                                                     # queued, never launched: no row, no log
      norow|nopick) printf '1\tt\t%s-%s\t%s\t%s\n' "$st" "$G8" "$([ $s = norow ] && echo NOROW || echo NO-PICK)" "$g" >> "$k/ledger";;
      queued) printf '1\tt\t%s-%s\tLAUNCHED\tslot q\n' "$st" "$G8" >> "$k/ledger"; gdbrow "$k/db" "$st-$G8-q" queued;;
      running) printf '1\tt\t%s-%s\tLAUNCHED\tslot q\n' "$st" "$G8" >> "$k/ledger"; rowlog "$k/host/detached/$st-$G8-q.log" 0 "$g" running; gdbrow "$k/db" "$st-$G8-q" running;;
      *) printf '1\tt\t%s-%s\tLAUNCHED\tslot q\n' "$st" "$G8" >> "$k/ledger"; rowlog "$k/host/detached/$st-$G8-q.log" 1 "$g" "$s"; gdbrow "$k/db" "$st-$G8-q" ended
         echo "gate log $g" > "$k/host/raw/gate-logs/$st-$G8-q.log";;
    esac; done
  [ "$br" = main ] && wsrow "$k" crsched || wsrow "$k" crschedi
  grade "$k" "$GRL" "$LIVEDEF" "$br" live SCHED_TAG_WS="$([ "$br" = main ] && echo crsched || echo crschedi)" SCHED_FIRED_AT=$(( $(date +%s) - age )) "$@"
  grade "$k" "$GRM" "$G34DEF" "$br" mode SCHED_TAG_WS="$([ "$br" = main ] && echo crsched || echo crschedi)" SCHED_FIRED_AT=$(( $(date +%s) - age )) "$@"; }
# the per-gate oracle: the LIVE g34_grade over each launched gate's own log alone must give the same line
oracle() { local k=$1 gt=$2 g st f; for g in $ALLG; do st=$gt"g"$(gkey "$g"); f=$(ls "$k"/host/detached/$st-$G8-*.log 2>/dev/null | head -n 1)
    [ -n "$f" ] && bash -c '. "$1"; G34_ALL="$2" g34_grade "$3" "$3" "$4" "$5"' _ "$LIVEDEF" "$g" "$f" "$gt" "$G8"; done; }
vline() { grep -F "GRADE G34 $2 " "$1" | head -n 1 | awk '{print $5}'; }
declare -A NK=()
NK=([scripts/governance-safety-battery.sh]=red [scripts/check-vector-wire-conformance.sh]=running [scripts/milvus-pymilvus-e2e.sh]=never
    [scripts/config-safety-battery.sh]=norow [scripts/test-sampleci-memory-dropin.sh]=nopick [scripts/check-share-cap-guard.sh]=noev
    [scripts/test-secrets-off-argv-s13y.sh]=queued [scripts/check-vector-security-suites.sh]=vecnr)
newcase fresh main crschedg 3600
k=$T/n-fresh; o=$k/mode.out
v_never=$(vline $o scripts/milvus-pymilvus-e2e.sh); v_norow=$(vline $o scripts/config-safety-battery.sh); v_nopick=$(vline $o scripts/test-sampleci-memory-dropin.sh)
v_run=$(vline $o scripts/check-vector-wire-conformance.sh); v_q=$(vline $o scripts/test-secrets-off-argv-s13y.sh); v_noev=$(vline $o scripts/check-share-cap-guard.sh)
[ "$v_norow" = NOT-RUN ] && [ "$v_nopick" = NOT-RUN ] && pass n1-ledger-norow-nopick-grade-not-run-at-once || fail n1-norow-nopick "config-safety '$v_norow', memory-dropin '$v_nopick' (want NOT-RUN)"
[ "$v_never" = PENDING ] && pass n2-queued-not-launched-pending-before-clock || fail n2-never-before-clock "milvus '$v_never' (want PENDING 1 h after the fire)"
[ "$v_run" = PENDING ] && [ "$v_q" = PENDING ] && pass n3-launched-not-ended-pending || fail n3-launched-pending "running '$v_run', queued '$v_q' (want PENDING)"
[ "$v_noev" = MISSING ] && pass n4-ended-without-gateev-missing || fail n4-missing "share-cap '$v_noev' (want MISSING)"
oracle "$k" crschedg > "$k/oracle.out"; mis=0; while read -r l; do grep -qxF "$l" "$o" || mis=$((mis + 1)); done < "$k/oracle.out"
[ -s "$k/oracle.out" ] && [ $mis = 0 ] && pass "n5-each-launched-gate-graded-from-own-log-byte-identical ($(wc -l < "$k/oracle.out") gates)" || fail n5-own-log "$mis of $(wc -l < "$k/oracle.out") oracle lines not in the grade: $(while read -r l; do grep -qxF "$l" "$o" || echo "$l"; done < "$k/oracle.out" | head -n 2 | tr '\n' '|' | cut -c1-240)"
[ "$(grep -c '^GRADE G34 ' $o)" = "$(wc -w <<< "$ALLG")" ] && pass n6-one-grade-line-per-gate-none-absent || fail n6-count "$(grep -c '^GRADE G34 ' $o) GRADE G34 lines (want $(wc -w <<< "$ALLG"))"
# every line that is not a G34 gate line, an OWNER line or the exit line reads as live on the same inputs
ol=$(grep -vE '^(GRADE G34 |OWNER |GRADE-END )' "$k/live.out"); om=$(grep -vE '^(GRADE G34 |OWNER |GRADE-END )' $o)
[ "$ol" = "$om" ] && pass n7-other-grade-lines-as-live || fail n7-other-lines "$(diff <(echo "$ol") <(echo "$om") | head -n 4 | tr '\n' '|' | cut -c1-300)"
# past the clock: the never-launched gate is NOT-RUN; the per-gate gate logs reach the floor
newcase late main crschedg 30000; k=$T/n-late; o=$k/mode.out
v=$(vline $o scripts/milvus-pymilvus-e2e.sh); vr=$(vline $o scripts/check-vector-wire-conformance.sh)
[ "$v" = NOT-RUN ] && [ "$vr" = PENDING ] && pass n8-never-launched-not-run-after-clock-running-still-pending || fail n8-after-clock "milvus '$v' (want NOT-RUN), running wire '$vr' (want PENDING)"
gl=$(grep -cE '^crschedgg[0-9a-f]{4}=.*/crschedgg[0-9a-f]{4}[.]gl$' "$k/floor-mode.args" 2>/dev/null)
[ "${gl:-0}" -ge 10 ] && pass "n9-floor-reads-per-gate-gate-logs ($gl)" || fail n9-floor "per-gate --gatelog args: ${gl:-0} (want >= 10): $(head -c 200 "$k/floor-mode.args" 2>/dev/null | tr '\n' ' ')"
# int + no state.db at all: the ledger still selects the per-gate form; check-anchors N/A note kept on int; NOT-RUN after the clock
NK=([scripts/milvus-pymilvus-e2e.sh]=never [Documentation/verification/check-anchors.py]=red); newcase intnodb int crschedgi 30000 SCHED_STATE_DB=$T/none.db
k=$T/n-intnodb; o=$k/mode.out
[ "$(vline $o scripts/milvus-pymilvus-e2e.sh)" = NOT-RUN ] && grep -q '^GRADE G34 Documentation/verification/check-anchors.py crschedgi-.* \[N/A on int: cut-owned, XO 13:2xZ\]$' $o \
  && [ "$(vline $o scripts/check-retrieval-eval.sh)" = GREEN ] && pass n10-int-no-statedb-ledger-picks-per-gate || fail n10-int-nodb "milvus '$(vline $o scripts/milvus-pymilvus-e2e.sh)', anchors '$(grep -F 'check-anchors.py' $o | head -n 1 | cut -c1-160)', retrieval '$(vline $o scripts/check-retrieval-eval.sh)'"
# main drift note still reads the anchors gate's own log (its FAILED count)
NK=([Documentation/verification/check-anchors.py]=red); FX_ANCH=5 newcase drift main crschedg 3600; o=$T/n-drift/mode.out
grep -q '^GRADE G34 Documentation/verification/check-anchors.py crschedg-.* \[DRIFT on main: 5 anchor(s), reported not red; hard at the pre-cut set, XO 13:3xZ\]$' $o \
  && pass n11-main-anchors-drift-count-from-own-row || fail n11-drift "$(grep -F 'check-anchors.py' $o | head -n 1 | cut -c1-220)"

# (q) the pre-cut keeps its two serial rows (precut-rows-template.sh g34_rows, unchanged): precut-grade.sh (live copy) reads the same
#     lines with the staged gates34-sched.sh as with the live one, and --list-tags is unchanged
k=$T/q; mkdir -p "$k/host/detached" "$k/host/raw/gate-logs"; da=(); na=()
for i in $DBG; do da+=("$i" green); done; for i in $NDG2; do na+=("$i" green); done; na[1]=red
rowlog "$k/host/detached/crg34-$G8-3.log" 1 "${da[@]}"; rowlog "$k/host/detached/crg34c-$G8-8.log" 0 "${na[@]}"
printf 'import sys\nprint("ZERO-LEAK fx-binary GREEN")\n' > "$k/zl.py"
for nm in live mode; do def=$LIVEDEF; [ $nm = mode ] && def=$G34DEF
  PRECUT_HOST_ROOT=$k/host PRECUT_TAGS_DEF=$D/live/precut-tags.sh SCHED_G34_DEF=$def ZL_FLOOR=$k/zl.py timeout 300 bash "$D/live/precut-grade.sh" "$GS" r99 > "$k/$nm.out" 2>&1; echo $? >> "$k/$nm.out"
  PRECUT_TAGS_DEF=$D/live/precut-tags.sh SCHED_G34_DEF=$def bash "$D/live/precut-grade.sh" --list-tags r99 > "$k/$nm.list" 2>&1; done
if cmp -s "$k/live.out" "$k/mode.out" && cmp -s "$k/live.list" "$k/mode.list" && [ "$(grep -c 'PRECUT-GRADE GRADE G34 ' "$k/live.out")" = "$(wc -w <<< "$ALLG")" ]; then pass q-precut-grade-unchanged-with-staged-gates34
else fail q-precut "$(diff "$k/live.out" "$k/mode.out" | head -n 3 | tr '\n' '|' | cut -c1-240) list $(cmp -s "$k/live.list" "$k/mode.list" && echo same || echo differs) g34 lines $(grep -c 'PRECUT-GRADE GRADE G34 ' "$k/live.out")"; fi

echo "$PASSN passed, $FAILN failed"; echo "fixture dir: $T"
[ $FAILN = 0 ]
