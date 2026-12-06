#!/bin/bash
# test-union-prune-loop-rechain.sh [loop-script] (L9 3 Dec, XO: after-cut copy with a test). One UPL_ONCE pass of the loop with
# stub chain / prune / status scripts that print the REAL line shapes (union-chain.sh:125 DEFER, union-prune.sh:57 PRUNE).
# The stub main chain launches members up to cap 6, counting the "stale" rows (the old trees' PENDING rows) as in flight;
# the stub prune cancels the stale rows. Default script: the after-cut copy .union-prune-loop.sh.rechain.
set -u; L=${1:-/var/tmp/lane-nine/.union-prune-loop.sh.rechain}; pass=0; fail=0
ok() { echo "PASS $*"; pass=$((pass + 1)); }; no() { echo "FAIL $*"; fail=$((fail + 1)); }
setup() {   # $1 stale rows, $2 extra cancels the prune reports (integration rows), $3 live rows the prune keeps, $4 main-2nd-run rc
  T=$(mktemp -d); mkdir -p "$T/u"; : > "$T/launched"; : > "$T/q"; : > "$T/qm"; echo 0 > "$T/mainruns"
  for i in $(seq 1 "$1"); do echo "stale$i"; done > "$T/stale"; for i in $(seq 1 "$3"); do echo "live$i"; done > "$T/live"
  cat > "$T/chain.sh" <<EOF
#!/bin/bash
T=$T; [ "\${UNION_CHAIN_BRANCH:-}" = main ] || { echo "CHAIN members=0 launched=0"; exit 0; }
r=\$(( \$(cat \$T/mainruns) + 1 )); echo \$r > \$T/mainruns; [ \$r -ge 2 ] && [ "$4" != 0 ] && { echo "chain BUSY"; exit $4; }
infl=\$(( \$(wc -l < \$T/stale) + \$(wc -l < \$T/live) + \$(wc -l < \$T/launched) )); n=0; k=0
for m in 15387 15413 15425 15412 15391 15437; do k=\$((k + 1)); grep -qx \$m \$T/launched && continue
  if [ \$((infl + n)) -ge 6 ]; then echo "02:17:14Z DEFER #\$m k=\$k chained tree 0000aaaa: main in-flight cap 6 (\$infl pending + \$n launched this run)"
  else echo \$m >> \$T/launched; n=\$((n + 1)); echo "02:17:14Z LAUNCH #\$m k=\$k chained tree x"; fi; done
echo "CHAIN members=6 launched=\$n"
EOF
  cat > "$T/prune.sh" <<EOF
#!/bin/bash
n=\$(wc -l < $T/stale); : > $T/stale; echo "PRUNE 2026-12-03T02:17:14Z queued-trees=22 stale-pending=30 cancelled=\$((n + $2)) restopped=0"
EOF
  printf '#!/bin/bash\necho NONE\n' > "$T/status.sh"
}
run() { UPL_ONCE=1 UPL_U=$T/u UPL_CHAIN=$T/chain.sh UPL_PRUNE=$T/prune.sh UPL_STATUS=$T/status.sh UPL_Q=$T/q UPL_QM=$T/qm \
  UPL_TIPS="aaaa bbbb" bash "$L" >/dev/null 2>&1; }
launched() { wc -l < "$T/launched"; }; runs() { cat "$T/mainruns"; }; marker() { [ -s "$T/u/.prune-loop.last" ] && echo set || echo unset; }
# 1. the 02:17Z case: 5 stale rows from the old trees -> all six launch in ONE pass (live script: 1)
setup 5 0 0 0; run; [ "$(launched)" = 6 ] && ok "stale-pending: all 6 launched in one pass" || no "stale-pending: launched $(launched) of 6 in one pass"
[ "$(runs)" = 2 ] && ok "stale-pending: main chain ran twice" || no "stale-pending: main chain ran $(runs) times (want 2)"
grep -q 'main re-chain' "$T/u/prune-loop.log" && ok "stale-pending: re-chain logged" || no "stale-pending: no re-chain line"
[ "$(marker)" = set ] && ok "stale-pending: marker advanced" || no "stale-pending: marker $(marker)"; rm -rf "$T"
# 2. no stale rows: one main run, all six launched, no re-chain
setup 0 0 0 0; run; [ "$(launched)" = 6 ] && [ "$(runs)" = 1 ] && ok "clean tip: 6 launched, 1 main run" || no "clean tip: launched $(launched), main runs $(runs)"
grep -q 'main re-chain' "$T/u/prune-loop.log" && no "clean tip: re-chain logged" || ok "clean tip: no re-chain"; rm -rf "$T"
# 3. the prune cancels (integration rows) but main never deferred: no re-chain
setup 0 3 0 0; run; [ "$(runs)" = 1 ] && ok "cancel without DEFER: 1 main run" || no "cancel without DEFER: main ran $(runs) times"; rm -rf "$T"
# 4. main deferred on LIVE rows the prune keeps (cancelled=0): no re-chain, the cap holds
setup 0 0 4 0; run; [ "$(runs)" = 1 ] && [ "$(launched)" = 2 ] && ok "real cap (cancelled=0): 1 main run, 2 launched" || no "real cap: main runs $(runs), launched $(launched)"; rm -rf "$T"
# 5. the second main run fails: the marker is NOT advanced (retried next pass)
setup 5 0 0 75; run; [ "$(runs)" = 2 ] && [ "$(marker)" = unset ] && ok "re-chain fails: marker not advanced" || no "re-chain fails: main runs $(runs), marker $(marker)"
grep -q 'chain run FAILED' "$T/u/prune-loop.log" && ok "re-chain fails: FAILED logged" || no "re-chain fails: no FAILED line"; rm -rf "$T"
echo "RESULT pass=$pass fail=$fail ($L)"; [ $fail = 0 ]
