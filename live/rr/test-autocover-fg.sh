#!/bin/bash
# L6 7 Dec (XO 21:00, MINOR): STALE vs live autocover: the feature-gated branch exists only in rr/autocover.sh.new (5 Dec, never installed);
# the live autocover (2030047c) has none, so against it every gated case FAILs by design. Run it against a file that has the branch.
grep -q featgate "${1:-/nonexistent}" 2>/dev/null || { echo "SKIP: no feature-gated branch in ${1:-?} (live autocover has none; see header)"; exit 0; }
# test-autocover-fg.sh <autocover.sh> (L6 5 Dec 19:0xZ, XO ruling on (a)): autocover launches feature-gated rows ONLY for a PR the
# signer's FEATURE-GATE-MISSING file names, at that file's head, once per head. Stubs in a temp RR: featgate-rows.py prints
# labels from a file and records its args/env; queue-X-gated.sh records its env and writes a launch record. No slotpick, no ssh.
AC=${1:?autocover.sh}; T=$(mktemp -d); bad=0; P=99901; G=/home/reviewer/src/sample_project6
H=$(git -C $G rev-parse origin/main); h8=${H:0:8}; H2=$(git -C $G rev-parse origin/main~1)
mkdir -p $T/rr/launch $T/ha; cp /var/tmp/example-lane/rr/tlhold-int.sh $T/rr/
printf '%s\n' 'print("NONE")' > $T/rr/armcover-list.py
cat > $T/rr/featgate-rows.py <<'S'
import sys, os
d = os.path.dirname(os.path.abspath(__file__))
open(d + '/fgcalls', 'a').write(f'{sys.argv[1]} {sys.argv[2]} {os.environ.get("FEATGATE_MISSING", "")}\n')
for l in open(d + '/out'):
    print(l.rstrip('\n'))
S
cat > $T/rr/queue-X-gated.sh <<'S'
D=$(dirname "$0"); n=$(ls "$D"/launch/ | grep -c '^gatednx'); t=gatednx${L6_TAGSFX}-${1:0:8}-s$n
printf '{"tag": "%s", "sha": "%s"}' $t $1 > "$D/launch/$t.json"; printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$L6_TAGSFX" "$L6_GATED_ONLY" "$SLOTPICK_HOLD_WAIT_S" "$L6_GATED_MODE" "$1" "$2" >> "$D/calls"
echo "$t DETACHED-LAUNCH rc=0 tag=$t"
S
fgm() { printf '{"%s": {"head": "%s", "missing": [{"crate": "backend/crates/x"}]}, "_written": "t"}' $P ${1:-$H} > $T/fgm.json; }
run() { env AUTOCOVER_RR=$T/rr AUTOCOVER_HA=$T/ha AUTOCOVER_STAMP=$T/stamp AUTOCOVER_LOG=$T/log AUTOCOVER_HEAD=$H AUTOCOVER_FGM=${FGMF-$T/fgm.json} \
  AUTOCOVER_GATED_WAIT_S=77 OPEN="${OPENL- $P }" "$@" bash "$AC" >/dev/null 2>&1; }
settle() { for i in $(seq 1 40); do [ "$(ls $T/rr/launch | grep -c '^gatednx')" -ge "${1:-0}" ] && sleep 0.5 && return; sleep 0.25; done; }
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=$((bad+1)); fi; }
ng() { ls $T/rr/launch/ | grep -c '^gatednx'; }
reset() { rm -rf $T/rr/launch/* $T/rr/launch/.autocover-* $T/rr/calls $T/rr/fgcalls $T/log $T/fgm.json $T/ha/*; touch $T/stamp; }
SIX='FG-LABEL sampleci-mcp[mcp-server]
FG-LABEL sampleci-agent[runner]
FG-LABEL sample_project-api[gated-features]
FG-LABEL sample_storage-api[test-hooks]
FG-LABEL sampleci-agent[pg]
FG-LABEL sample_project-storage[fault-injection]'
# 1. the signer names the PR at its origin head: six labels, chunk 4 -> rows fg0 (4) and fg1 (2), --all mode, head as base
reset; fgm; printf '%s\n' "$SIX" > $T/rr/out; run; settle 2
ok "1 signer-named head: 2 gated rows launched" '[ $(ng) = 2 ]'
ok "1 chunks fg0 and fg1" '[ "$(cut -f1 $T/rr/calls | sort | tr "\n" " ")" = "fg0 fg1 " ]'
r0=$(awk -F'\t' '$1=="fg0"{print $2}' $T/rr/calls); r1=$(awk -F'\t' '$1=="fg1"{print $2}' $T/rr/calls)
ok "1 fg0 regex matches its 4 labels exactly" '[[ "T:sampleci-mcp[mcp-server]" =~ $r0 ]] && [[ "T:sample_project-api[gated-features]" =~ $r0 ]] && [[ "T:sample_storage-api[test-hooks]" =~ $r0 ]] && [[ "T:sampleci-agent[runner]" =~ $r0 ]] && ! [[ "T:sampleci-agent[pg]" =~ $r0 ]]'
ok "1 fg1 regex: the other 2 only; no partial match" '[[ "T:sampleci-agent[pg]" =~ $r1 ]] && [[ "T:sample_project-storage[fault-injection]" =~ $r1 ]] && ! [[ "T:sampleci-agent[runner]" =~ $r1 ]] && ! [[ "T:sampleci-agent[pgx]" =~ $r1 ]] && ! [[ "XT:sampleci-agent[pg]" =~ $r1 ]]'
ok "1 L6_GATED_MODE=--all, head passed as head and base, wait 77" '[ "$(cut -f4 $T/rr/calls | sort -u)" = "--all" ] && [ "$(cut -f5 $T/rr/calls | sort -u)" = "$H" ] && [ "$(cut -f6 $T/rr/calls | sort -u)" = "$H" ] && [ "$(cut -f3 $T/rr/calls | sort -u)" = 77 ]'
ok "1 featgate-rows.py asked for this PR and head, with the signer file" '[ "$(sort -u $T/rr/fgcalls)" = "$P $H $T/fgm.json" ]'
ok "1 NO launcher-yield wait file (normal priority)" '! ls $T/rr/launch/.autocover-wait-* >/dev/null 2>&1'
ok "1 marker, GATED-BG and two GATED-LAUNCH lines" '[ -e $T/rr/launch/.autocover-fg-$P-$h8 ] && grep -q "GATED-BG #$P $h8" $T/log && [ $(grep -c "GATED-LAUNCH #$P" $T/log) = 2 ]'
# 2. the next pass: nothing new (once per head), and featgate-rows.py is not asked again
run; sleep 2; ok "2 same head again: still 2 rows, no second ask" '[ $(ng) = 2 ] && [ $(wc -l < $T/rr/fgcalls) = 1 ]'
# 3. the signer's entry is for an older head -> nothing, no marker
reset; fgm $H2; printf '%s\n' "$SIX" > $T/rr/out; run; sleep 1
ok "3 signer head is not the origin head: nothing, GATED-SKIP, no marker" '[ $(ng) = 0 ] && grep -q "GATED-SKIP #$P signer head ${H2:0:8}" $T/log && ! ls $T/rr/launch/.autocover-fg-* >/dev/null 2>&1'
# 4. no signer file (the batch that writes it not applied) -> nothing at all
reset; printf '%s\n' "$SIX" > $T/rr/out; run; sleep 1; ok "4 no signer file: nothing, no GATED line, featgate-rows.py never run" '[ $(ng) = 0 ] && ! grep -q GATED $T/log 2>/dev/null && [ ! -e $T/rr/fgcalls ]'
# 5. not open
reset; fgm; printf '%s\n' "$SIX" > $T/rr/out; OPENL=" 12345 " run; sleep 1; ok "5 PR not open: nothing, GATED-SKIP not open" '[ $(ng) = 0 ] && grep -q "GATED-SKIP #$P not open" $T/log'
# 6. a hand featured/gated row at this head -> GATED-EXISTS
for hr in gated85000x l6ft$P; do reset; fgm; printf '%s\n' "$SIX" > $T/rr/out; echo '{}' > $T/rr/launch/$hr-$h8-q.json; run; sleep 1
  ok "6 hand row $hr at this head: nothing launched, GATED-EXISTS" '[ $(ng) = 0 ] && grep -q "GATED-EXISTS #$P" $T/log'; done
# 7. switched off
reset; fgm; printf '%s\n' "$SIX" > $T/rr/out; run AUTOCOVER_GATED=0; sleep 1; ok "7 AUTOCOVER_GATED=0: nothing, no marker, no ask" '[ $(ng) = 0 ] && ! ls $T/rr/launch/.autocover-fg-* >/dev/null 2>&1 && [ ! -e $T/rr/fgcalls ]'
# 8. dry run
reset; fgm; printf '%s\n' "$SIX" > $T/rr/out; run AUTOCOVER_DRY=1; sleep 1; ok "8 dry: GATED-DRY, nothing, no marker" '[ $(ng) = 0 ] && grep -q "GATED-DRY #$P" $T/log && ! ls $T/rr/launch/.autocover-fg-* >/dev/null 2>&1'
# 9. no tsv row clears the crate -> GATED-NOROW logged once (marker), nothing launched
reset; fgm; echo 'FG-NOROW backend/crates/x no gated-rows.tsv row for x passes the signer fg_why' > $T/rr/out; run; sleep 1
ok "9 NOROW only: GATED-NOROW, marker, nothing" '[ $(ng) = 0 ] && grep -q "GATED-NOROW #$P $h8 FG-NOROW backend/crates/x" $T/log && [ -e $T/rr/launch/.autocover-fg-$P-$h8 ]'
# 10. a label plus a NOROW: the label launches, the NOROW is logged
reset; fgm; printf 'FG-LABEL sampleci-nas[test-fakes]\nFG-NOROW backend/crates/y none\n' > $T/rr/out; run; settle 1
ok "10 label + NOROW: 1 row, both logged" '[ $(ng) = 1 ] && grep -q "GATED-NOROW #$P" $T/log && grep -q "GATED-BG #$P $h8: 1 label" $T/log'
# 11. FG-NONE (e.g. an unreadable tree) -> GATED-NONE, no marker (retried next pass)
reset; fgm; echo 'FG-NONE #99901 cannot read the head tree' > $T/rr/out; run; sleep 1
ok "11 FG-NONE: nothing, GATED-NONE, no marker" '[ $(ng) = 0 ] && grep -q "GATED-NONE #$P" $T/log && ! ls $T/rr/launch/.autocover-fg-* >/dev/null 2>&1'
# 12. a new arm alone (no signer entry) gives no gated rows (the selector trigger is gone)
reset; printf '%s\n' "$SIX" > $T/rr/out; printf 'ARM %s head=%s x\nARM-DONE %s\n' $P $h8 $P > $T/ha/run-$P-par.log; touch -d '10 minutes ago' $T/stamp
echo '{}' > $T/ha/l6-$P-res-x-par.json; run; sleep 1; ok "12 new arm, no signer entry: no gated rows, featgate-rows.py not run" '[ $(ng) = 0 ] && [ ! -e $T/rr/fgcalls ]'
echo "--- log"; sed "s/^/  /" $T/log 2>/dev/null | cut -c1-170 | tail -n 3
rm -rf "${T:?}"; echo "TEST-AUTOCOVER-FG $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad)")"; exit $bad
