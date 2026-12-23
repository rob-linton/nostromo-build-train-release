#!/bin/bash
# L6 23 Dec (Captain 21:25 AEDT "accept your test cut suggestions", XO GO install-first): no per-PR feature-gated rows; the daily GitHub
# full run covers every feature. Only the release cut (L6_CUT_FULL=1) or rr/PER-PR-GATED-ON passes. Exit 0: a skip, not a failure.
[ "${L6_CUT_FULL:-0}" = 1 ] || [ -e /var/tmp/example-lane/rr/PER-PR-GATED-ON ] || { echo "GATED-OFF ${L6_TAGSFX:-?} ${1:0:8}: per-PR gated rows stopped (Captain 21:25 AEDT); nothing launched"; exit 0; }
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# L6 1 Dec (XO fix-now): queue the feature-gated rows a PR needs (gated-rows.py, direct crates; all rows on a Cargo.lock/Cargo.toml/migrations change). args: <head40> <base40>. Slot from L6_SLOT. Prints GATED-NONE when no row applies.
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; B=${2:?base}; [ ${#H} = 40 ] && [ ${#B} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
GR=/home/reviewer/src/sample_project6; for x in $B $H; do git -C $GR cat-file -e $x^{commit} 2>/dev/null || git -C $GR fetch -q origin $x 2>/dev/null; git -C $GR cat-file -e $x^{commit} 2>/dev/null || { echo "ERROR GATED-NOOBJ ${x:0:8} (fail closed)"; exit 2; }; done
GO=$(python3 gated-rows.py $GR $B $H ${L6_GATED_MODE:-}) || { echo "ERROR GATED-ROWS rc=$? ${H:0:8} (fail closed)"; exit 2; }
mapfile -t R < <(printf '%s' "$GO" | grep .)
if [ -n "${L6_GATED_ONLY:-}" ]; then F=(); for r in "${R[@]}"; do l=${r%%|*}; [[ "$l" =~ $L6_GATED_ONLY ]] && F+=("$r"); done; R=("${F[@]}"); fi
# L6 1 Dec (XO ruling 1(a), Captain's single-server ruling; L9 CHANGES #88): a PR-head launch never runs the labels in
# gated-rows.py PER_PR_EXCLUDE (cluster-mode), even with --all. L6_GATED_SWEEP=1 (an explicit sweep) keeps them.
if [ "${L6_GATED_SWEEP:-0}" != 1 ]; then EXC=" $(sed -n "s/^PER_PR_EXCLUDE = {\(.*\)}.*/\1/p" gated-rows.py | tr -d "'" | tr ',' ' ') "
  [ -n "${EXC// }" ] || { echo "ERROR PER_PR_EXCLUDE unreadable in gated-rows.py (fail closed)"; exit 2; }
  F=(); for r in "${R[@]}"; do l=${r%%|*}; case "$EXC" in *" ${l#T:} "*) echo "PER-PR-EXCLUDED $l (single-server ruling; L6_GATED_SWEEP=1 to run)" >&2;; *) F+=("$r");; esac; done; R=("${F[@]}"); fi
[ ${#R[@]} -gt 0 ] || { echo "GATED-NONE ${H:0:8}"; exit 0; }
( . ./slot${L6_SLOT}-q.sh; P="$P|^test result|panicked|FAILED|left:|right:|^error|^ *--> |^     Running|^running [0-9]+ test"
eval "$(declare -f q | sed 's/head -n 40/head -n 6000/; s/grep -E -A4/grep -E -A12/; s/tail -n 8/tail -n 12/')"; L6_NEED=80; L6_CAP=260
APIF="s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness"
X=(); for r in "${R[@]}"; do case "$r" in *pr_2026_10_12_s3_wal_pending_write_gate_tests*) r=${r//'$TL cargo '/'$TL --aof-redis cargo '};; esac; r=${r//\$TL/$TL}; r=${r//\$APIF/$APIF}; case "$r" in *'$TL'*|*'$APIF'*) echo "ERROR unexpanded $r"; exit 9;; esac; X+=("$r"); done
[ -n "${L6_GATED_SHOW:-}" ] && printf '%s\n' "${X[@]}" | cut -c1-160 >&2
q gated${L6_TAGSFX:-}-${H:0:8}-${L6_SLOT} $H "${X[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error'
)
