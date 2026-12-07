#!/bin/bash
# L6 7 Dec (XO 21:00, MINOR): STALE vs live autocover: the feature-gated branch exists only in rr/autocover.sh.new (5 Dec, never installed);
# the live autocover (2030047c) has none, so against it every gated case FAILs by design. Run it against a file that has the branch.
grep -q featgate "${1:-/nonexistent}" 2>/dev/null || { echo "SKIP: no feature-gated branch in ${1:-?} (live autocover has none; see header)"; exit 0; }
# test-autocover-gated.sh <autocover.sh> (L6 5 Dec 18:5xZ, XO GO part (a)): autocover's gated_launch, against stubs in a temp RR
# (gated-rows.py prints labels from a file; queue-X-gated.sh records its env and writes a launch record; no slotpick, no ssh).
# Real shas from the clone (main and its parent) so the clone lookups succeed without a fetch.
AC=${1:?autocover.sh}; T=$(mktemp -d); bad=0; P=99901; G=/home/reviewer/src/sample_project6
H=$(git -C $G rev-parse origin/main); B=$(git -C $G rev-parse origin/main~1); h8=${H:0:8}
mkdir -p $T/rr/launch $T/ha; cp /var/tmp/example-lane/rr/tlhold-int.sh $T/rr/
printf '%s\n' 'print("NONE")' > $T/rr/armcover-list.py
cat > $T/rr/gated-rows.py <<'S'
import sys, os
d = os.path.dirname(os.path.abspath(__file__)); L = [l.strip() for l in open(d + '/labels') if l.strip()]
if os.path.exists(d + '/fail'): sys.exit(1)
print(f'GATED files=3 changed_crates=[] rows={len(L)}')
for l in L: print('  ', l)
S
cat > $T/rr/queue-X-gated.sh <<'S'
D=$(dirname "$0"); n=$(ls "$D"/launch/ | grep -c '^gatednx'); t=gatednx${L6_TAGSFX}-${1:0:8}-s$n
printf '{"tag": "%s", "sha": "%s"}' $t $1 > "$D/launch/$t.json"; printf '%s\t%s\t%s\t%s\n' "$L6_TAGSFX" "$L6_GATED_ONLY" "$SLOTPICK_HOLD_WAIT_S" "$2" >> "$D/calls"
echo "$t DETACHED-LAUNCH rc=0 tag=$t"
S
arm() { printf 'ARM %s head=%s x\nARM-DONE %s\n' $P $h8 $P > $T/ha/run-$P-par.log; touch -d '10 minutes ago' $T/stamp; echo '{}' > $T/ha/l6-$P-res-x-par.json; touch $T/ha/l6-$P-res-x-par.json; }
run() { env AUTOCOVER_RR=$T/rr AUTOCOVER_HA=$T/ha AUTOCOVER_STAMP=$T/stamp AUTOCOVER_LOG=$T/log AUTOCOVER_HEAD=$H AUTOCOVER_GATED_BASE=${GB-$B} AUTOCOVER_GATED_WAIT_S=77 OPEN=" $P " "$@" bash "$AC" >/dev/null 2>&1; }
settle() { for i in $(seq 1 40); do [ "$(ls $T/rr/launch | grep -c '^gatednx')" -ge "${1:-0}" ] && sleep 0.5 && return; sleep 0.25; done; }
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=$((bad+1)); fi; }
ng() { ls $T/rr/launch/ | grep -c '^gatednx'; }
reset() { rm -rf $T/rr/launch/* $T/rr/launch/.autocover-* $T/rr/calls $T/rr/fail $T/log; arm; }
SIX='sampleci-mcp[mcp-server]
sampleci-agent[runner]
sample_project-api[gated-features]
sample_storage-api[test-hooks]
sampleci-agent[pg]
sample_project-storage[fault-injection]'
# 1. six labels, chunk 4 -> two rows: ag0 (4 labels) and ag1 (2), exact-label regexes, the base passed, wait 77, no wait file
reset; printf '%s\n' "$SIX" > $T/rr/labels; run; settle 2
ok "1 six labels: 2 gated rows launched" '[ $(ng) = 2 ]'
ok "1 chunks ag0 and ag1" '[ "$(cut -f1 $T/rr/calls | sort | tr "\n" " ")" = "ag0 ag1 " ]'
r0=$(awk -F'\t' '$1=="ag0"{print $2}' $T/rr/calls); r1=$(awk -F'\t' '$1=="ag1"{print $2}' $T/rr/calls)
ok "1 ag0 regex matches its 4 labels exactly" '[[ "T:sampleci-mcp[mcp-server]" =~ $r0 ]] && [[ "T:sample_project-api[gated-features]" =~ $r0 ]] && [[ "T:sample_storage-api[test-hooks]" =~ $r0 ]] && [[ "T:sampleci-agent[runner]" =~ $r0 ]] && ! [[ "T:sampleci-agent[pg]" =~ $r0 ]]'
ok "1 ag1 regex: the other 2 only; no partial match" '[[ "T:sampleci-agent[pg]" =~ $r1 ]] && [[ "T:sample_project-storage[fault-injection]" =~ $r1 ]] && ! [[ "T:sampleci-agent[runner]" =~ $r1 ]] && ! [[ "T:sampleci-agent[pgx]" =~ $r1 ]] && ! [[ "XT:sampleci-agent[pg]" =~ $r1 ]]'
ok "1 base passed to queue-X-gated.sh; wait 77 (slotpick waits, no bypass)" '[ "$(cut -f4 $T/rr/calls | sort -u)" = "$B" ] && [ "$(cut -f3 $T/rr/calls | sort -u)" = 77 ]'
ok "1 NO launcher-yield wait file for gated rows (normal priority)" '! ls $T/rr/launch/.autocover-wait-* >/dev/null 2>&1'
ok "1 marker written, GATED-BG and two GATED-LAUNCH lines logged" '[ -e $T/rr/launch/.autocover-gated-$P-$h8 ] && grep -q "GATED-BG #$P $h8" $T/log && [ $(grep -c "GATED-LAUNCH #$P" $T/log) = 2 ]'
# 2. a second arm for the same head: nothing new
arm; run; sleep 2; ok "2 same head again: still 2 rows (once per head)" '[ $(ng) = 2 ]'
# 3. no labels -> GATED-NONE, marker, nothing launched
reset; : > $T/rr/labels; run; sleep 1; ok "3 no labels: nothing launched, GATED-NONE, marker" '[ $(ng) = 0 ] && grep -q "GATED-NONE #$P" $T/log && [ -e $T/rr/launch/.autocover-gated-$P-$h8 ]'
# 4. a hand gated row already at this head -> GATED-EXISTS, nothing launched
reset; printf '%s\n' "$SIX" > $T/rr/labels; echo '{}' > $T/rr/launch/gated85000x-$h8-q.json; run; sleep 1
ok "4 existing gated record: nothing launched, GATED-EXISTS" '[ $(ng) = 0 ] && grep -q "GATED-EXISTS #$P" $T/log'
# 5. switched off
reset; printf '%s\n' "$SIX" > $T/rr/labels; run AUTOCOVER_GATED=0; sleep 1; ok "5 AUTOCOVER_GATED=0: nothing, no marker" '[ $(ng) = 0 ] && [ ! -e $T/rr/launch/.autocover-gated-$P-$h8 ]'
# 6. dry run
reset; printf '%s\n' "$SIX" > $T/rr/labels; run AUTOCOVER_DRY=1; sleep 1; ok "6 dry: GATED-DRY logged, nothing launched, no marker" '[ $(ng) = 0 ] && grep -q "GATED-DRY #$P" $T/log && [ ! -e $T/rr/launch/.autocover-gated-$P-$h8 ]'
# 7. base unreadable -> GATED-SKIP, no marker (retried at the next arm)
reset; printf '%s\n' "$SIX" > $T/rr/labels; GB=notasha run; sleep 1; ok "7 bad base: GATED-SKIP, nothing, no marker" '[ $(ng) = 0 ] && grep -q "GATED-SKIP #$P" $T/log && [ ! -e $T/rr/launch/.autocover-gated-$P-$h8 ]'
# 8. gated-rows.py fails -> GATED-ERROR, no marker
reset; printf '%s\n' "$SIX" > $T/rr/labels; : > $T/rr/fail; run; sleep 1; ok "8 gated-rows.py fails: GATED-ERROR, nothing, no marker" '[ $(ng) = 0 ] && grep -q "GATED-ERROR #$P" $T/log && [ ! -e $T/rr/launch/.autocover-gated-$P-$h8 ]'
# 9. a stale arm (not the origin head) gets no gated rows
reset; printf '%s\n' "$SIX" > $T/rr/labels; printf 'ARM %s head=deadbeef x\nARM-DONE %s\n' $P $P > $T/ha/run-$P-par.log; run; sleep 1
ok "9 stale arm: nothing launched" '[ $(ng) = 0 ] && ! grep -q GATED $T/log'
echo "--- log"; sed "s/^/  /" $T/log 2>/dev/null | cut -c1-170 | tail -n 3
rm -rf "${T:?}"; echo "TEST-AUTOCOVER-GATED $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad)")"; exit $bad
