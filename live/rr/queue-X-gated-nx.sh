#!/bin/bash
# CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4 (L6 12 Dec, XO resume order): a change past 40 launched jobs gets no further train job until the XO decides (rr/overbudget.sh). Before the slot pick. PR = L6_PLACE_PR, else L6_HEADCHECK word 1, else from the tag/hint.
. /var/tmp/example-lane/rr/overbudget.sh; _obp=${L6_HEADCHECK:-}; _obp=${L6_PLACE_PR:-${_obp%% *}}; if l6_overbudget "$_obp" "${L6_NX_TAGPFX:-gatednx}${L6_TAGSFX:-} ${SLOTPICK_TAGHINT:-}"; then exit 3; fi
# CAPTAIN ORDER 12 Dec 02:29 AEDT rule 2 (L6 12 Dec, XO): a lane HAND row on a DRAFT runs only what the change touches (rr/rule2.sh, L9). Above the slot pick, after rule 4. l6_rule2 returns 3 to refuse (|| exit 3); a missing helper refuses too (fail closed). Tokens: rr/rule2-tok.sh.
. /var/tmp/example-lane/rr/rule2-tok.sh; . /var/tmp/example-lane/rr/rule2.sh; l6_rule2 "$_obp" "${L6_NX_TAGPFX:-gatednx}${L6_TAGSFX:-} ${SLOTPICK_TAGHINT:-}" "$(printf '%s' "${L6_GATED_ONLY:-}" | sed -E 's/^\^T:\(//; s/\)\$$//; s/\\//g' | tr '|' ' ' | sed -E 's/[^ ]+/T:&/g') ${L6_GATED_MODE:-}" || exit 3
# XO follow-up (a) 12 Dec: gatednx tags read as automatic in the helper, so a WIDE gated-rows flag in L6_GATED_MODE (--all, --transitive,
# --mig-all, --lock-all) is judged under a hand-row tag l6nx<PR>: refused on a DRAFT (rule 2), allowed on a ready PR. PR = rule 4's, else L6_TAGSFX digits.
case " ${L6_GATED_MODE:-} " in *" --all "*|*" --transitive "*|*" --mig-all "*|*" --lock-all "*) _r2p=${_obp:-$(grep -oE '^[0-9]{4,6}' <<< "${L6_TAGSFX:-}")}; l6_rule2 "$_r2p" "l6nx${_r2p} ${SLOTPICK_TAGHINT:-}" "${L6_GATED_MODE:-}" || exit 3;; esac
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# L6 1 Dec NEXTEST variant (Captain order, XO lever: nextest-lanes, one private PG db + redis per running test). Same rows as queue-X-gated.sh;
# each '$TL cargo test' becomes scripts/nextest-lanes.sh --slots ${L6_NX_SLOTS:-12} on the main PG (127.0.0.1), plus a separate '$TL cargo test --doc' L6 2 Dec 16:1xZ (XO MAJOR, worker_b disk PG checkpoint stall): NX now targets the RAM PG 127.0.0.12 (tmpfs, fsync off) via L6_NX_PG; every --fresh test reset is DROP + CREATE FILE_COPY, each forcing an immediate checkpoint on the disk cluster.
# step for whole-crate rows (nextest runs no doctests). Tag gatednx<SFX>. Prove MATCH against the serial row before any switch. Original header: queue the feature-gated rows a PR needs (gated-rows.py, direct crates; all rows on a Cargo.lock/Cargo.toml/migrations change). args: <head40> <base40>. Slot from L6_SLOT. Prints GATED-NONE when no row applies.
(
set -u; cd /var/tmp/example-lane/rr
# L6 16 Dec (L9 ask, #87120 gated87120ge11e "error: Can't mix --doc with other target selecting options"): the -doc step drops the base step's target selectors (--tests --lib --bins --examples --benches --all-targets) and --no-fail-fast; cargo refuses --doc beside any of them, so the step compiled nothing (NO DATA).
l6_docargs() { local a=" ${1/--no-fail-fast/} "; local x; for x in tests lib bins examples benches all-targets; do a=${a// --$x / }; done; a=${a# }; echo "${a% }"; }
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
( . ./slot${L6_SLOT}-q.sh; P="$P|^test result|panicked|FAILED|left:|right:|^error|^ *--> |^     Running|^running [0-9]+ test|STEPSECS|Summary \\["
eval "$(declare -f q | sed 's/head -n 40/head -n 6000/; s/grep -E -A4/grep -E -A12/; s/tail -n 8/tail -n 12/')"; L6_NEED=80; L6_CAP=260
. /var/tmp/example-lane/rr/q-faildetail.sh   # FD (L7 draft): a failing step keeps its panic/assert lines and every [test-lane] line
APIF="s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness"
# L6 13 Dec (XO fold ruling): at a fold sha a sample_project-api row naming --test <stem> stays a serial cargo test (not nextest-lanes), so
# the fold translator (l6_fold_wrap_q below) rewrites it into one run per stem; l6fold=1 only at a fold sha (one git cat-file)
. "${L6_FOLD_TX_SH:-/var/tmp/example-lane/rr/fold-translate.sh}" || { echo "ERROR: fold translator (fold-translate.sh) missing; nothing launched"; exit 2; }; l6_fold_kind "$H"; [ $? = 0 ] && l6fold=1 || l6fold=0
NX="SAMPLECI_TEST_PG_HOST=${L6_NX_PG:-127.0.0.12} ../scripts/nextest-lanes.sh --slots ${L6_NX_SLOTS:-12} --"
X=(); for r in "${R[@]}"; do r=${r//\$APIF/$APIF}; lab=${r%%|*}; cmd=${r#*|}
# L6 14 Dec (XO order, observer-accepted ONE SERVER PRODUCT split): the label sample_project-api[cluster-mode] runs only L4's keep list
# (rr/cluster-keep.tsv; G34_CLUSTER_KEEP overrides). rr/cluster_keep.py rebuilds its command from the row's own prefix and flags: every
# B stem in one cargo test, then one cargo test per ARM stem with `-- --exact <its paths>` (the fold translator applies one libtest tail
# to every stem of a command, so each ARM stem needs its own); at a pre-fold sha (l6fold=0) the "<stem>::" path prefix is stripped.
# kx=1 keeps it serial cargo test, never nextest-lanes, so the row log has per-stem Running and test result lines for the grader
# (lintcut/gates34-sched.sh g34_vkeep). A malformed keep file or a keep stem with no tests/<stem>.rs at $H refuses the launch
# (CLUSTER-KEEP-REFUSED <why>, then ERROR; nothing launched). In plain English: the cluster label runs only the tests L4 listed.
 kx=0; if [ "$lab" = "T:${G34_CLUSTER_KEEP_LABEL:-sample_project-api[cluster-mode]}" ]; then cmd=$(python3 -I "${G34_CLUSTER_KEEP_PY:-/var/tmp/example-lane/rr/cluster_keep.py}" cmd --keep "${G34_CLUSTER_KEEP:-/var/tmp/example-lane/rr/cluster-keep.tsv}" --fold "$l6fold" --git "$GR" --sha "$H" <<< "$cmd") || { echo "ERROR: CLUSTER-KEEP refused for $lab at ${H:0:8} (CLUSTER-KEEP-REFUSED above); nothing launched"; exit 2; }; r="$lab|$cmd"; kx=1; fi
 if [ "$kx" = 0 ] && [[ "$cmd" == *'$TL cargo test --locked '* ]] && ! { [ -n "${L6_NX_EXCLUDE:-}" ] && [[ "$lab" =~ $L6_NX_EXCLUDE ]]; } && ! { [ "$l6fold" = 1 ] && [[ "$cmd" == *sample_project-api* ]] && [[ "$cmd" =~ --test[=\ ] ]]; }; then args=${cmd#*'$TL cargo test --locked '}; pre=${cmd%%'$TL cargo test --locked '*}; args=${args% -- --test-threads=1}
  r="$lab|${pre}$NX --locked $args"
  # L6 8 Dec (XO 16:06 AEDT item 3): the -doc step only when the crate has a doctest, decided from the crate's source AT $H (a doc
  # comment line opening a ``` fence, or a doc = include_str!). No fence = the step would run 0 doctests = NO DATA, so it is dropped
  # with one DOC-DROPPED line. Also KEEP (XO 16:24, observer): a file with a block doc comment (/** or /*!) and a ``` fence, or a
  # #[doc = "..."] / #![doc = "..."] attribute and a ``` fence (file-level match, so it over-keeps, never over-drops). Fail safe: a crate name not found exactly once in a Cargo.toml at $H keeps the step (DOC-KEPT-UNSURE).
  if [[ "$args" != *"--test "* ]]; then dc=$(sed -nE 's/(^|.* )-p ([A-Za-z0-9_-]+).*/\2/p' <<< "$args"); dm=$(git -C $GR grep -l -E "^name *= *\"$dc\"" $H -- '*Cargo.toml' 2>/dev/null | sed "s/^$H://")
   if [ -z "$dc" ] || [ "$(grep -c . <<< "$dm")" != 1 ]; then echo "DOC-KEPT-UNSURE ${lab} crate='${dc}' tomls=$(grep -c . <<< "$dm") at ${H:0:8}" >&2; X+=("${lab%]}-doc]|${pre}$TL cargo test --locked $(l6_docargs "$args") --doc")
   elif git -C $GR grep -q -E '^[[:space:]]*(///|//!)[[:space:]]*```|doc *= *include_str' $H -- "${dm%/Cargo.toml}/src" \
     || git -C $GR grep -q --all-match -E -e '/\*[*!]' -e '```' $H -- "${dm%/Cargo.toml}/src" \
     || git -C $GR grep -q --all-match -E -e '#!?\[doc *= *"' -e '```' $H -- "${dm%/Cargo.toml}/src"; then X+=("${lab%]}-doc]|${pre}$TL cargo test --locked $(l6_docargs "$args") --doc")
   else echo "DOC-DROPPED ${lab%]}-doc] crate=$dc has no doctest at ${H:0:8} (no doc-comment fence under ${dm%/Cargo.toml}/src)" >&2; fi; fi
 fi; r=${r//\$TL/$TL}; c0=${r#*|}; r="${r%%|*}|( l6t0=\$(date +%s); $c0; l6r=\$?; echo STEPSECS=\$(( \$(date +%s)-l6t0 )); exit \$l6r )"; case "$r" in *'$TL'*|*'$APIF'*) echo "ERROR unexpanded $r"; exit 9;; esac; X+=("$r"); done
[ -n "${L6_GATED_SHOW:-}" ] && printf '%s\n' "${X[@]}" | cut -c1-160 >&2
. "${L6_FOLD_TX_SH:-/var/tmp/example-lane/rr/fold-translate.sh}" && l6_fold_wrap_q || { echo "ERROR: fold translator (fold-translate.sh) missing or no q(); nothing launched"; exit 2; }   # L6 13 Dec (XO ruling): q translates `cargo test -p sample_project-api --test <stem>` at a fold sha (FOLD-TX), sets L6_KEEP_X for fold markers, refuses = ERROR, no launch; pre-fold: byte-identical
q ${L6_NX_TAGPFX:-gatednx}${L6_TAGSFX:-}-${H:0:8}-${L6_SLOT} $H "${X[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error|^FOLD-TX|DOC-DROPPED|DOC-KEPT-UNSURE|^CLUSTER-KEEP'
)
