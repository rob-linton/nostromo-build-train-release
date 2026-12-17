#!/bin/bash
# A196 fixture: auto-one.sh's cv9 (the carry read) on the two real #87461 gated-only launch records (env stored as a string).
# Usage: fixture.sh <auto-one.sh>. Fails on the live file (no LAB for either), passes on the staged one.
set -u; A=${1:?}; D=$(cd "$(dirname "$0")/fixture" && pwd); W=$(mktemp -d); trap 'rm -rf "$W"' EXIT; f=0
s=$(grep -n '^cv9() {' "$A" | cut -d: -f1); e=$(awk -v s=$s 'NR>s && /^PY$/{print NR; exit}' "$A"); sed -n "$((s+1)),$((e-1))p" "$A" > $W/cv9.py
H=d13170fcebf836ee3f638bb69876b8265d649b6c
run() { AUTOONE_RSJ="$1" python3 -I $W/cv9.py "$D/launch" b3f0ae71 $H 17461 2>&1; }
ck() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; f=$((f+1)); fi; }
o=$(run null)
ck '1 a queued/running gated-only row (hand form ^T:\(label\)$, env a string) carries its label' 'grep -qx "LAB sample_project-api\[embedded-frontend\]" <<<"$o"'
ck '1 one LAB line per record, the bare label' '[ "$(grep -c "^LAB " <<<"$o")" = 2 ] && ! grep -q "LAB (" <<<"$o"'
o=$(run '{"gated87461g-b3f0ae71-t": ["ended", ["sample_project-api[embedded-frontend]"], ["sample_project-api[embedded-frontend]"]], "gated87461gd992-b3f0ae71-t": ["ended", [], ["sample_project-api[embedded-frontend]"]]}')
ck '2 an ended record counts only where the label ran green' '[ "$(grep -c "^LAB sample_project-api\[embedded-frontend\]$" <<<"$o")" = 1 ]'
o=$(run '{"gated87461g-b3f0ae71-t": ["ended", [], []], "gated87461gd992-b3f0ae71-t": ["ended", [], []]}')
ck '3 ended red or not run: not carried' '! grep -q "^LAB " <<<"$o"'
echo "fixture: $f failed"; exit $((f > 0))
