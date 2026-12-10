#!/bin/bash
# gateev-grade-pass.sh: L9 10 Dec (observer YES, driver (i); XO minute). The launch-end net for #85654/#85747's class: after each
# signer round (called once at the end of launch-missing.sh), grade with the LIVE signer (--grade-gateev, read-only) every GATEEV
# block in the ended rows of the heads the LAST round actually graded (a SKIPPED-UNCHANGED head has no newly ended row: the skip
# signature keys every row's mtime/end). Bounded: GG_TIMEOUT (60 s); a timeout logs ONE "GATEEV-GRADE COULD-NOT-LOOK timeout" line.
# Records only counted-0 lines whose reason is NOT "rc N" (the step passed but the signer will not credit it; plain reds are R:
# lines already), deduped per (log, script), in $OUT. The FIRST pass is a baseline (no page); from the second pass each NEW line
# pages once to $PG as "GG-PAGE <log> <script> :: <reason>". Writes nothing else.
set -u; L=${GG_LOG:-/var/tmp/lane-nine/autosign-timer.log}; OUT=${GG_OUT:-/var/tmp/lane-nine/gateev-grade.log}; PG=${GG_PAGE:-/var/tmp/lane-nine/lm-pages.log}
SIG=${GG_SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; BASE=${GG_BASELINE:-/var/tmp/lane-nine/gateev-grade.baseline}; TO=${GG_TIMEOUT:-150}
# v2 L9 10 Dec (observer YES + XO minute): run DETACHED by launch-missing (setsid), one at a time under its own lock; a pass that
# finds one running logs "GG-SKIP busy" and exits. Bound 150 s (was 60 s inline). Lines whose reason is the CLI-context artefact
# "the PR file list could not be read" (--grade-gateev passes no backend_touched; not a signer refusal) are never recorded.
exec 8>"${GG_LOCK:-/var/tmp/lane-nine/gateev-grade.lock}"; flock -n 8 || { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) GG-SKIP busy" >> "$OUT"; exit 0; }
s=$(grep -n '^== .* round [0-9]* ready' "$L" | tail -n 1 | cut -d: -f1); [ -n "$s" ] || exit 0
h=$(tail -n +"$s" "$L" | grep -E '^#[0-9]+ [0-9a-f]{8} ' | grep -v 'SKIPPED-UNCHANGED' | awk '{print $2}' | sort -u | tr '\n' ' ')
[ -n "${h// /}" ] || exit 0
o=$(timeout "$TO" python3 "$SIG" --grade-gateev $h 2>/dev/null); rc=$?
now=$(date -u +%Y-%m-%dT%H:%M:%SZ)
if [ $rc = 124 ]; then echo "$now GATEEV-GRADE COULD-NOT-LOOK timeout (${TO} s, $(wc -w <<< "$h") heads)" >> "$OUT"; exit 0; fi
grep -q '^GATEEV-GRADE COULD-NOT-LOOK' <<< "$o" && echo "$now $(grep -m1 '^GATEEV-GRADE COULD-NOT-LOOK' <<< "$o")" >> "$OUT"
while read -r _ lg sc n why; do
  [ "$n" = 0 ] || continue; [[ "$why" =~ ^rc\ [0-9]+$ ]] && continue
  [[ "$why" == *"the PR file list could not be read"* ]] && continue
  grep -qF -- " GG $lg $sc :: " "$OUT" 2>/dev/null && continue
  echo "$now GG $lg $sc :: $why" >> "$OUT"
  [ -e "$BASE" ] && echo "$now GG-PAGE $lg $sc :: $why" >> "$PG"
done < <(grep -E '^GATEEV-GRADE [^ ]+\.log ' <<< "$o")
[ -e "$BASE" ] || echo "$now baseline pass" > "$BASE"
exit 0
