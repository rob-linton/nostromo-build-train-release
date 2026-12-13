#!/usr/bin/env bash
# fixture.sh: offline check of named-cover.py.nextest-v1 against the live rr/named-cover.py (git show/ls-tree only, no fetch,
# no row, no remote). Cases: (1) #86487 pre-fold int head, (2) #86460 fold main head, (3) a non-api crate change (must be
# byte-identical). Per case: old vs new output, one step per line (mapfile), bash -n on every step body, and the fold
# translator leaves each new nextest step unchanged (l6_fold_tx at the same sha).
set -u
# usage: fixture.sh [<reference named-cover.py>]; default = the pre-install snapshot beside this file, so it still runs after install.
ST=/var/tmp/l6-stage/nextest-named; OLD=${1:-$ST/named-cover.py.live-snapshot}; RR=/var/tmp/example-lane/rr; C=/home/reviewer/src/sample_project6
OUT=$ST/fixture-out; mkdir -p "$OUT"
export L6_FOLD_FETCH=0 L6_FOLD_GIT=$C NAMED_COVER_LOG=$OUT/autocover.log CLIPPY_AT_CUT_FILE=$RR/CLIPPY-AT-CUT
: > "$OUT/autocover.log"
fails=0
ck() { if [ "$2" = 0 ]; then echo "  PASS $1"; else echo "  FAIL $1"; fails=$((fails+1)); fi; }
run_case() {   # name PR head base expect(changed|same)
  local n=$1 p=$2 h=$3 b=$4 want=$5 o nw rc1 rc2 i bad=0 tx=0 st body
  echo "== case $n: #$p ${h:0:8} base ${b:0:12} (expect $want)"
  python3 -I "$OLD" "$p" "$h" "$b" > "$OUT/$n.old" 2> "$OUT/$n.old.err"; rc1=$?
  python3 -I "$ST/named-cover.py.nextest-v1" "$p" "$h" "$b" > "$OUT/$n.new" 2> "$OUT/$n.new.err"; rc2=$?
  echo "  rc old=$rc1 new=$rc2"; ck "same exit code" $([ $rc1 = $rc2 ] && echo 0 || echo 1)
  if cmp -s "$OUT/$n.old" "$OUT/$n.new"; then o=same; else o=changed; fi
  ck "output $o" $([ $o = "$want" ] && echo 0 || echo 1)
  diff <(grep -v '^T:sample_project-api-named|' "$OUT/$n.old") <(grep -v '^T:sample_project-api-named|' "$OUT/$n.new") > /dev/null
  ck "every step but T:sample_project-api-named byte-identical" $?
  echo "  --- old:"; sed 's/^/    /' "$OUT/$n.old"; echo "  --- new:"; sed 's/^/    /' "$OUT/$n.new"
  mapfile -t st < "$OUT/$n.new"
  for i in "${!st[@]}"; do
    [[ "${st[$i]}" =~ ^T:[^|]+\| ]] || { echo "  not a step line: ${st[$i]:0:60}"; bad=1; continue; }
    body=${st[$i]#*|}; body=${body//@TL@/scripts/test-lane.sh}
    bash -n <<< "$body" 2> "$OUT/$n.bashn.$i" || { echo "  bash -n failed on line $((i+1)): $(head -c 200 "$OUT/$n.bashn.$i")"; bad=1; }
  done
  ck "${#st[@]} line(s), each one T: step, bash -n clean" $bad
  # the placement-time fold translator must pass a nextest step through unchanged (it has no --test <x>)
  for i in "${!st[@]}"; do
    case "${st[$i]}" in *nextest-lanes.sh*) ;; *) continue;; esac
    ( source "$RR/fold-translate.sh"; l6_fold_tx "$h" "${st[$i]}" 2>/dev/null || exit 3; [ "$L6_FTX_STEP" = "${st[$i]}" ] ) || tx=1
  done
  ck "fold translator leaves each nextest step unchanged" $tx
}
run_case prefold-int 16487 ceeb1c1dcf83ea6b475a27ad494c88aeca7cfa47 origin/integration/ExampleOrg-agents changed
run_case fold-main   16460 94e6fdd731bf5c4280817cba9ed70d5281f2cceb origin/main changed
run_case nonapi      0     e1382f422d8de639d1885c2a830292aea8384775 e1382f422d8de639d1885c2a830292aea8384775^ same
# fallback: an unreadable fold translator must give the old cargo step byte-for-byte (fail back, never a broken step)
echo "== case fallback: #86460 with L6_FOLD_TX_SH=/nonexistent"
L6_FOLD_TX_SH=/nonexistent python3 -I "$ST/named-cover.py.nextest-v1" 16460 94e6fdd731bf5c4280817cba9ed70d5281f2cceb origin/main > "$OUT/fallback.new" 2>/dev/null
cmp -s "$OUT/fold-main.old" "$OUT/fallback.new"; ck "fallback output = live output" $?
grep -q NEXTEST-FALLBACK "$OUT/autocover.log"; ck "NEXTEST-FALLBACK logged" $?
echo "FIXTURE fails=$fails"; [ $fails = 0 ]
