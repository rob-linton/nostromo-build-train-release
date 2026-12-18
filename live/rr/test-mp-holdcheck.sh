#!/usr/bin/env bash
# test-mp-holdcheck.sh: fixture test for mp-holdcheck.sh and its call site in merge-pinned.sh (L6 18 Dec, XO order).
# Runs against a temp hold dir and a fake gh; touches nothing live. Prints PASS/FAIL per case; exit 0 only if all pass.
set -u
RRD=$(cd "$(dirname "$0")" && pwd); HC=${HC:-$RRD/mp-holdcheck.sh}; MP=${MP:-$RRD/merge-pinned.sh}
MI=${MI:-$RRD/merge-int.sh}; MI9=${MI9:-$RRD/merge-int-l9.sh}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/rr"
cat > "$T/gh" <<'EOF'
#!/usr/bin/env bash
[ -e "$FAKE_GH_FAIL" ] && exit 1
cat "$FAKE_GH_LABELS" 2>/dev/null; echo
EOF
chmod +x "$T/gh"
export MP_RR=$T/rr MP_GH=$T/gh FAKE_GH_FAIL=$T/ghfail FAKE_GH_LABELS=$T/labels
fails=0
ck() { local name=$1 want=$2 tgt=${3:-main} out rc; out=$(bash "$HC" 17546 "$tgt" 2>&1); rc=$?
  if [ "$rc" = "$want" ]; then echo "PASS $name (rc=$rc) ${out:0:90}"; else echo "FAIL $name: want rc=$want got rc=$rc: $out"; fails=$((fails+1)); fi; }
reset() { rm -f "$T"/rr/* "$T/ghfail"; : > "$T/labels"; }
reset; ck "no hold, no label" 0
reset; echo "train2,ready" > "$T/labels"; ck "unrelated labels" 0
# The #87546 case: the merge starts with no hold; the hold file appears while the premerge sim runs; the squash-time re-read refuses.
reset; ( sleep 1; echo "HOLD #87546 placed by L9" > "$T/rr/HOLD-17546.txt" ) & sim=$!
bash "$HC" 17546 >/dev/null 2>&1 && echo "PASS before the hold: rc=0 at sim start" || { echo "FAIL before the hold"; fails=$((fails+1)); }
wait $sim; ck "HOLD-<PR>.txt appears mid-sim -> REFUSE" 6
reset; echo x > "$T/rr/HOLD-17546.txt.released-20261218T104736Z"; ck "released hold file is not a hold" 0
reset; echo x > "$T/rr/HOLD-17545.txt"; ck "another PR's hold file" 0
reset; echo x > "$T/rr/HOLD-ALL"; ck "HOLD-ALL" 6
reset; echo x > "$T/rr/HOLD-MAIN"; ck "HOLD-MAIN" 6
reset; echo "train2,hold" > "$T/labels"; ck "label hold" 6
reset; echo "train-hold" > "$T/labels"; ck "label train-hold" 6
reset; echo "HOLD-for-L9" > "$T/labels"; ck "label HOLD (any case)" 6
reset; : > "$T/ghfail"; ck "labels unreadable -> fail closed" 6
out=$(bash "$HC" 17546x 2>&1); [ $? = 6 ] && echo "PASS bad PR number refused" || { echo "FAIL bad PR number"; fails=$((fails+1)); }
# Integration (observer 18 Dec: the same rule on main and integration).
reset; ck "int: no hold" 0 integration
reset; ( sleep 1; echo "HOLD #87546" > "$T/rr/HOLD-17546.txt" ) & sim=$!; wait $sim; ck "int: HOLD-<PR>.txt appears mid-sim -> REFUSE" 6 integration
reset; echo x > "$T/rr/HOLD-INTEGRATION"; ck "int: HOLD-INTEGRATION" 6 integration
reset; echo x > "$T/rr/HOLD-INTEGRATION"; ck "main: HOLD-INTEGRATION does not hold main" 0 main
reset; echo x > "$T/rr/HOLD-MAIN"; ck "int: HOLD-MAIN does not hold integration" 0 integration
reset; printf 'sync hold\nEXEMPT 17546\n' > "$T/rr/HOLD-INTEGRATION"; ck "int: EXEMPT line lets this PR through" 0 integration
reset; printf 'sync hold\nEXEMPT 175460\n' > "$T/rr/HOLD-INTEGRATION"; ck "int: EXEMPT for another PR does not" 6 integration
reset; printf 'EXEMPT 17546\n' > "$T/rr/HOLD-INTEGRATION"; echo x > "$T/rr/HOLD-17546.txt"; ck "int: EXEMPT does not lift the PR's own hold file" 6 integration
reset; echo "hold" > "$T/labels"; ck "int: hold label" 6 integration
out=$(bash "$HC" 17546 elsewhere 2>&1); [ $? = 6 ] && echo "PASS bad target refused" || { echo "FAIL bad target"; fails=$((fails+1)); }
for f in "$MI" "$MI9"; do
  hl=$(grep -n 'mp-holdcheck.sh' "$f" | grep -v '^ *[0-9]*: *#' | head -n 1 | cut -d: -f1); gl=$(grep -n 'out=$(gh pr merge' "$f" | head -n 1 | cut -d: -f1)
  if [ -n "$hl" ] && [ -n "$gl" ] && [ "$hl" -lt "$gl" ] && [ $((gl - hl)) -le 3 ] && sed -n "${hl},${gl}p" "$f" | grep -q 'integration' && sed -n "${hl},${gl}p" "$f" | grep -q 'exit 6'; then
    echo "PASS call site ${f##*/}: helper (integration) at line $hl, gh pr merge at $gl"
  else echo "FAIL call site ${f##*/}: helper=$hl merge=$gl"; fails=$((fails+1)); fi
  bash -n "$f" && echo "PASS ${f##*/} parses" || { echo "FAIL bash -n ${f##*/}"; fails=$((fails+1)); }
done
# Loop retry (observer YES 18 Dec 21:56): merge-pinned's hold STOP survives automerge.sh's "tail -n 3 | tr | cut -c1-240"
# after long rust-overlap lines; the installed case lines retry ONLY the unreadable STOP and still park a real hold.
L2=${L2:-$RRD/automerge-loop2.sh}; L9L=${L9L:-$RRD/automerge-loop-l9.sh}
cs=$(grep -n 'hcrc" = 0 ] ||' "$MP" | grep -v '^ *[0-9]*: *#' | head -n 1 | cut -d: -f2-)
sim() { local hc=$1; local PR=17602 HEAD=b60337c91e1cb7775fbbca6df1235525e8bb0070 hcrc=6 hcout=$1
  { printf 'RUST-OVERLAP %0200d\n' 0; printf 'RUST-OVERLAP %0200d\n' 1; eval "( $cs )" 2>/dev/null; } | tail -n 3 | tr '\n' ' ' | cut -c1-240; }
c2=$(grep -E '^\s*\*STOP\*"(mergeable UNKNOWN|unreadable at squash time)"\*\)' "$L2")
c9=$(grep -oE '\*STOP\*"(mergeable UNKNOWN|unreadable at squash time)"\*\) echo "[^"]*";;' "$L9L")
for lp in L2 L9; do [ $lp = L2 ] && arms=$c2 || arms=$c9
  [ "$(printf '%s\n' "$arms" | grep -c 'unreadable at squash time')" = 1 ] || { echo "FAIL $lp: retry arm missing or doubled"; fails=$((fails+1)); continue; }
  for kind in unreadable hold; do
    [ $kind = unreadable ] && hc="STOP hold re-read: labels of #87602 unreadable at squash time (fail closed)" || hc="STOP HOLD-17602.txt present at squash time: HOLD #87602 placed by L9"
    o="2026-12-18T11:00:00Z STOP #87602 merge step: $(sim "$hc")"; p=17602
    v=$(eval "case \"\$o\" in $(printf '%s\n' "$arms") *STOP*) echo PARKED;; esac")
    want=PARKED; [ $kind = unreadable ] && want=RETRY-NEXT-ROUND
    case "$v" in "$want"*) echo "PASS loop $lp: $kind -> ${v:0:60}";; *) echo "FAIL loop $lp: $kind -> '$v' (o=${o:0:200})"; fails=$((fails+1));; esac
  done
done
for f in "$L2" "$L9L"; do bash -n "$f" && echo "PASS ${f##*/} parses" || { echo "FAIL bash -n ${f##*/}"; fails=$((fails+1)); }; done
# Call site: merge-pinned.sh calls the helper, its STOP exits before the squash, and nothing slow (gh merge, fetch, overlap) sits
# between the call and the DRY line.
cl=$(grep -n 'mp-holdcheck.sh' "$MP" | grep -v '^ *[0-9]*:#' | head -n 1 | cut -d: -f1)
dl=$(grep -n 'DRY: all guards pass' "$MP" | cut -d: -f1)
ml=$(grep -n 'gh pr merge "\$PR" --squash' "$MP" | cut -d: -f1)
rl=$(grep -n 'rust-overlap.sh}' "$MP" | head -n 1 | cut -d: -f1)
if [ -n "$cl" ] && [ -n "$dl" ] && [ -n "$ml" ] && [ -n "$rl" ] && [ "$cl" -gt "$rl" ] && [ "$cl" -lt "$dl" ] && [ "$dl" -lt "$ml" ]; then
  echo "PASS call site: helper at line $cl, after rust-overlap ($rl), before DRY ($dl) and gh pr merge ($ml)"
else echo "FAIL call site: helper=$cl rust-overlap=$rl DRY=$dl merge=$ml"; fails=$((fails+1)); fi
sed -n "${cl},${dl}p" "$MP" | grep -qE 'exit 6' && echo "PASS call site exits 6 on a hold" || { echo "FAIL call site has no exit 6"; fails=$((fails+1)); }
bash -n "$MP" && echo "PASS merge-pinned.sh parses" || { echo "FAIL bash -n merge-pinned.sh"; fails=$((fails+1)); }
[ "$fails" = 0 ] && echo "ALL PASS" || echo "FAILS=$fails"
exit $([ "$fails" = 0 ] && echo 0 || echo 1)
