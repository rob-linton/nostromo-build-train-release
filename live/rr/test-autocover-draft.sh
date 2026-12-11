#!/bin/bash
# test-autocover-draft.sh <autocover.sh> (L6 12 Dec; XO: Captain rule 1, drafts get no automatic covers): (d1) a DRAFT PR whose arm lands
# gets NO cover and the log says "SKIP #N draft"; (d2) the same PR when ready launches both gates as before. Harness = test-autocover-bg.sh's
# stubs (temp RR, made-up coversplit; nothing real is launched; OPEN and DRAFTS preset, no GitHub). The pre-12-Dec autocover.sh FAILS (d1); the pre-wcdraft file FAILS (d3) and (d5).
# In plain English: proves a pull request still being worked on gets no automatic test runs, and a ready one still does.
AC=$1; LP=${2:-}; T=$(mktemp -d); bad=0; P=99901; H=cc61c6f5$(printf '0%.0s' $(seq 32)); h8=${H:0:8}
mkdir -p $T/rr/launch $T/ha; cp /var/tmp/example-lane/rr/tlhold-int.sh $T/rr/
printf '%s\n' 'print("scripts/check-a.sh scripts/check-b.sh")' > $T/rr/armcover-list.py
cat > $T/rr/queue-X-coversplit.sh <<'S'
D=$(dirname "$0"); P=$1; H=$2; for g in $3; do k=$(printf '%s' "$g" | md5sum | cut -c1-4)
  w=0; while [ -e "$D/busy" ] && [ $w -lt "${SLOTPICK_HOLD_WAIT_S:-0}" ]; do sleep 1; w=$((w+1)); done
  [ "$g" = scripts/check-b.sh ] && [ -e "$D/die-before-b" ] && kill -9 0   # the launch job dies hard (its OWN process group) before gate b
  if [ -e "$D/busy" ]; then echo "COVERSPLIT #$P ${H:0:8} $g -> NO LAUNCH LINE"; continue; fi
  n=$(ls "$D"/launch/ | wc -l); t=cover${P}g$k-${H:0:8}-x$n; printf '{"tag": "%s", "sha": "%s", "args": "%s %s %s "}' $t $H $H cover${P}g$k $g > "$D/launch/$t.json"
  echo "COVERSPLIT #$P ${H:0:8} $g -> $t DETACHED-LAUNCH rc=0 tag=$t"; done
S
arm() { printf 'ARM %s head=%s x\nARM-DONE %s\n' $P $h8 $P > $T/ha/run-$P-par.log; touch -d '10 minutes ago' $T/stamp; echo '{}' > $T/ha/l6-$P-res-x-par.json; }
run() { AUTOCOVER_RR=$T/rr AUTOCOVER_HA=$T/ha AUTOCOVER_STAMP=$T/stamp AUTOCOVER_LOG=$T/log AUTOCOVER_HEAD=$H AUTOCOVER_WAIT_S=${W:-20} OPEN=" $P " bash "$AC" >/dev/null 2>&1; }
settle() { for i in $(seq 1 40); do flock -n $T/rr/launch/.autocover-$P.lock true 2>/dev/null && return; sleep 0.5; done; }
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=$((bad+1)); fi; }
na() { ls $T/rr/launch/ | grep -c "^cover${P}g$(printf '%s' scripts/check-a.sh | md5sum | cut -c1-4)-"; }
nb() { ls $T/rr/launch/ | grep -c "^cover${P}g$(printf '%s' scripts/check-b.sh | md5sum | cut -c1-4)-"; }
reset() { rm -rf $T/rr/launch/* $T/rr/launch/.autocover-* $T/rr/busy $T/rr/die-before-b $T/log; arm; }
reset; DRAFTS=" $P " run; settle; ok "(d1) draft: nothing launched, SKIP draft logged" '[ $(na) = 0 ] && [ $(nb) = 0 ] && grep -q "SKIP #$P draft" $T/log'
reset; run; settle; ok "(d2) ready (not a draft): both gates launched as before" '[ $(na) = 1 ] && [ $(nb) = 1 ]'
# (d3)-(d6) L6 12 Dec: the whole-crate held loop and the docs-only re-ask loop (no new arm) skip a draft and keep its marker; a ready
# PR still re-asks. The pre-15:2xZ-12-Dec file FAILS d3 and d5 (it launched drafts #85985 and #84942 from the whole-crate loop).
noarm() { rm -rf $T/rr/launch/* $T/rr/launch/.autocover-* $T/rr/launch/.wholecrate-* $T/rr/busy $T/rr/die-before-b $T/log $T/ha/*; touch $T/stamp; echo on > $T/wcsw; }
wcm() { echo "$(date +%s)" > $T/rr/launch/.wholecrate-held-$P-$h8; }
dom() { echo "$(( $(date +%s) - 100 ))" > $T/rr/launch/.autocover-docsonly-$P-$h8; printf '{"%s": {"t": %s, "H": "%s"}}' $P $(date +%s) $H > $T/sc.json; }
noarm; wcm; WC_SWITCH=$T/wcsw DRAFTS=" $P " run; settle; ok "(d3) draft, whole-crate marker: nothing launched, WC-DRAFT logged, marker kept" '[ $(na) = 0 ] && [ $(nb) = 0 ] && grep -q "WC-DRAFT #$P" $T/log && [ -e $T/rr/launch/.wholecrate-held-$P-$h8 ]'
noarm; wcm; WC_SWITCH=$T/wcsw run; settle; ok "(d4) ready, whole-crate marker: re-asked, gates launched" '[ $(na) = 1 ] && [ $(nb) = 1 ]'
noarm; dom; AUTOCOVER_SKIP_CACHE=$T/sc.json DRAFTS=" $P " run; settle; ok "(d5) draft, docs-only marker: nothing launched, DOCS-ONLY-DRAFT logged, marker kept" '[ $(na) = 0 ] && [ $(nb) = 0 ] && grep -q "DOCS-ONLY-DRAFT #$P" $T/log && [ -e $T/rr/launch/.autocover-docsonly-$P-$h8 ]'
noarm; dom; AUTOCOVER_SKIP_CACHE=$T/sc.json run; settle; ok "(d6) ready, docs-only marker: re-asked, gates launched" '[ $(na) = 1 ] && [ $(nb) = 1 ] && grep -q "DOCS-ONLY-REASK #$P" $T/log'
rm -rf $T; echo "TEST-AUTOCOVER-DRAFT $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad)")"; exit $bad
