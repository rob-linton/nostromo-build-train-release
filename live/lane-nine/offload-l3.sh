#!/bin/bash
# offload-l3.sh (L9, S8.9 (d), XO GO 1 Dec): a drop-in for L3's /var/tmp/poc-l3-sweep-tools/run.sh that runs the gate
# list on a build host through offload.sh and produces the SAME files:
#   <tree>.gates.txt (one line per list row, in list order: "rc=N <script> <args>", "SKIP-CARGO <script>" or
#   "NODATA-CARGO rc=N <script> <args>"), <tree>.log.<script>.<args> per gate, <tree>.cargo-blocked.log (+ .ro.log).
#
#   bash offload-l3.sh <tree> <gatelist.tsv: script\targs\tmode\tcargo>
#
# - The host runs the same loop under the same cargo block: L3's nocargo shims (read-only cargo subcommands pass, a
#   build is refused, logged and reads NODATA-CARGO) and an equally empty CARGO_HOME, so results mean what they mean
#   locally. CARGO rows are skipped exactly as run.sh skips them.
# - Rows that need an authenticated gh (GH_LOCAL_RX) run LOCALLY (the hosts have no gh login), with EVERY cargo/rustc
#   call refused, read-only ones included: cargo never runs on the fleet box.
# - The remote loop always exits 0. If the offload fails (75 = could not run or refused, 255 = lost connection, or any
#   rc with a missing result line), this prints "OFFLOAD-FAILED rc=N" and runs the WHOLE list with L3's own run.sh,
#   so an offload failure never yields a green.
set -uo pipefail
tree=${1:?tree}; list=${2:?gatelist}
OFF=/var/tmp/lane-nine/offload.sh; L3T=/var/tmp/poc-l3-sweep-tools; L3RUN=$L3T/run.sh
GH_LOCAL_RX='check-required-contexts-are-produced'
TO=${L3_GATE_TIMEOUT:-300}; case $TO in ''|*[!0-9]*) echo "offload-l3: L3_GATE_TIMEOUT must be a number" >&2; exit 2;; esac
[ -d "$tree" ] && [ -f "$list" ] || { echo "offload-l3: no tree $tree or list $list" >&2; exit 2; }
out=$tree.gates.txt; BL=$tree.cargo-blocked.log
local_all() { echo "OFFLOAD-FAILED rc=$1 ($2 of $3 gate results came back): running the whole list LOCALLY with $L3RUN"
  echo "OFFLOAD-FAILED rc=$1: ran locally" >&2; bash "$L3RUN" "$tree" "$list"; exit $?; }

# the per-row loop, identical to run.sh except that each result line carries its list row number (for re-ordering)
# and the output prefix is $P. Runs in the tree. Needs P, TO, L3_CARGO_BLOCK_LOG and the shim PATH.
LOOP='nb=0
while IFS=$'"'"'\t'"'"' read -r i s a m c; do
  [ "$c" = CARGO ] && case $s in *gate-parity.py) ;; *) printf "%s\t%s\n" "$i" "SKIP-CARGO $s" >> "$P.gates.idx"; continue;; esac
  args=(); [ "$a" != - ] && read -ra args <<<"$a"
  case $s in *.py) cmd=(python3 "$s" "${args[@]}");; *) cmd=(bash "$s" "${args[@]}");; esac
  to=$TO; case $s in *full-surface-classification-lane.sh|*run-vector-ux-acceptance.sh|*test-ExampleOrg-io-feature-battery-redproof.sh|*test-run-ExampleOrg-io-battery.sh) [ "$TO" -gt 1200 ] || to=1200;; esac  # L6 3 Dec (XO MAJOR): these hit 300 s (rc 124) on real runs
  timeout "$to" "${cmd[@]}" </dev/null >"$P.log.$(basename "$s").$(printf %s "$a" | tr -c "A-Za-z0-9._-" _ | cut -c1-60)" 2>&1; rc=$?
  if grep -q . "$L3_CARGO_BLOCK_LOG" && [ "$(wc -l < "$L3_CARGO_BLOCK_LOG")" -gt "$nb" ]; then r="NODATA-CARGO rc=$rc $s $a"; else r="rc=$rc $s $a"; fi
  printf "%s\t%s\n" "$i" "$r" >> "$P.gates.idx"; nb=$(wc -l < "$L3_CARGO_BLOCK_LOG")
done'

# PARALLEL variant (XO 1 Dec, L6's parallel-arm rule): the SERIAL gates (L6's list: shared lane pool, build lock, live
# backend or fixed /tmp paths) run one at a time under L6's host-wide /tmp/l6-arm-serial-gates.lock in the normal
# TMPDIR; every other row runs up to $PAR at a time, each with its own TMPDIR and its own cargo-block log (NODATA-CARGO
# = that row's block log is non-empty, the same test as run.sh's per-row line count). Results are re-ordered by row.
PLOOP=$(cat <<'L9PLOOP'
SER="check-tests-lane.sh check-vector-security-suites.sh canary-sweep.sh governance-safety-battery.sh test-secrets-off-argv-s13y.sh check-consumer-workspaces-test.sh"
TAB=$'\t'; BASETMP=$TMPDIR
skip() { [ "$2" = CARGO ] && case $1 in *gate-parity.py) return 1;; *) return 0;; esac; return 1; }
row() { local i=$1 s=$2 a=$3 c=$4 priv=$5 blk rc r td= args cmd
  if skip "$s" "$c"; then printf '%s\t%s\n' "$i" "SKIP-CARGO $s" > "$P.res.$i"; return; fi
  blk=$P.blk.$i.log; : > "$blk"
  args=(); [ "$a" != - ] && read -ra args <<<"$a"
  case $s in *.py) cmd=(python3 "$s" "${args[@]}");; *) cmd=(bash "$s" "${args[@]}");; esac
  [ "$priv" = 1 ] && td=$(mktemp -d "$BASETMP/row.XXXX")
  to=$TO; case $s in *full-surface-classification-lane.sh|*run-vector-ux-acceptance.sh|*test-ExampleOrg-io-feature-battery-redproof.sh|*test-run-ExampleOrg-io-battery.sh) [ "$TO" -gt 1200 ] || to=1200;; esac  # L6 3 Dec (XO MAJOR): these hit 300 s (rc 124) on real runs
  TMPDIR=${td:-$BASETMP} L3_CARGO_BLOCK_LOG=$blk timeout "$to" "${cmd[@]}" </dev/null >"$P.log.$(basename "$s").$(printf %s "$a" | tr -c "A-Za-z0-9._-" _ | cut -c1-60)" 2>&1; rc=$?
  [ -n "$td" ] && rm -rf "$td"
  if grep -q . "$blk"; then r="NODATA-CARGO rc=$rc $s $a"; else r="rc=$rc $s $a"; fi
  printf '%s\t%s\n' "$i" "$r" > "$P.res.$i"; }
is_ser() { local k; for k in $SER; do case $1 in *"$k"*) return 0;; esac; done; return 1; }
ROWS=$(cat)
( while IFS=$TAB read -r i s a m c; do is_ser "$s" || continue
    if skip "$s" "$c"; then row "$i" "$s" "$a" "$c" 0; continue; fi
    exec 8>/tmp/l6-arm-serial-gates.lock; flock 8; row "$i" "$s" "$a" "$c" 0; exec 8>&-
  done <<<"$ROWS" ) &
( while IFS=$TAB read -r i s a m c; do is_ser "$s" && continue
    while [ "$(jobs -rp | wc -l)" -ge "$PAR" ]; do wait -n; done
    row "$i" "$s" "$a" "$c" 1 &
  done <<<"$ROWS"; wait )
wait
for i in $(cut -f1 <<<"$ROWS"); do
  [ -f "$P.res.$i" ] && cat "$P.res.$i" >> "$P.gates.idx"
  [ -f "$P.blk.$i.log" ] && cat "$P.blk.$i.log" >> "$L3_CARGO_BLOCK_LOG"
  [ -f "$P.blk.$i.ro.log" ] && cat "$P.blk.$i.ro.log" >> "${L3_CARGO_BLOCK_LOG%.log}.ro.log"
  rm -f "$P.res.$i" "$P.blk.$i.log" "$P.blk.$i.ro.log"; done
L9PLOOP
)
PAR=${OFFLOAD_L3_PAR:-4}; case $PAR in [1-8]) ;; *) echo "offload-l3: OFFLOAD_L3_PAR must be 1-8" >&2; exit 2;; esac
RLOOP=$LOOP; [ "$PAR" -gt 1 ] && RLOOP=$PLOOP

NUM=$(awk -F'\t' 'NF { print NR "\t" $0 }' "$list")
REM=$(awk -F'\t' -v rx="$GH_LOCAL_RX" '$2 !~ rx' <<<"$NUM"); LOC=$(awk -F'\t' -v rx="$GH_LOCAL_RX" '$2 ~ rx' <<<"$NUM")
: > "$out"; : > "$BL"; rm -f "$tree.gates.idx" "${BL%.log}.ro.log"
IDX=$(mktemp)

if [ -n "$REM" ]; then
  want=$(printf '%s\n' "$REM" | wc -l)
  SHIMS=$(tar -C "$L3T" -czf - nocargo cargohome | base64 -w0)
  # remote: unpack L3's shims under $TMPDIR, run the loop with output prefix $OFFLOAD_OUT/T, always exit 0
  RCMD=$(printf '%s\n' \
    'S=$TMPDIR/l3; mkdir -p "$S"; echo '"$SHIMS"' | base64 -d | tar -C "$S" -xzf - || exit 0' \
    'export PATH=$S/nocargo:$PATH CARGO=$S/nocargo/cargo RUSTC=$S/nocargo/rustc CARGO_HOME=$S/cargohome' \
    'export P=$OFFLOAD_OUT/T TO='"$TO"' PAR='"$PAR"' L3_CARGO_BLOCK_LOG=$OFFLOAD_OUT/T.cargo-blocked.log; : > "$L3_CARGO_BLOCK_LOG"' \
    "bash -c $(printf '%q' "$RLOOP") <<'L9GATES'" "$REM" 'L9GATES' 'exit 0')
  OUTF=$(mktemp); TMPO=$(mktemp -d)
  ( cd "$tree" && bash "$OFF" run --out "$TMPO" -- bash -c "$RCMD" ) > "$OUTF" </dev/null; orc=$?
  got=$(cut -f1 "$TMPO/T.gates.idx" 2>/dev/null | sort -u | wc -l)
  if [ "$orc" != 0 ] || [ "$got" != "$want" ]; then cat "$OUTF" >&2; rm -rf "$OUTF" "$TMPO" "$IDX"; local_all "$orc" "$got" "$want"; fi
  cat "$TMPO/T.gates.idx" >> "$IDX"; cat "$TMPO/T.cargo-blocked.log" >> "$BL"
  [ -s "$TMPO/T.cargo-blocked.ro.log" ] && cat "$TMPO/T.cargo-blocked.ro.log" >> "${BL%.log}.ro.log"
  for f in "$TMPO"/T.log.*; do [ -e "$f" ] && mv -f "$f" "$tree.log.${f##*/T.log.}"; done
  rm -rf "$OUTF" "$TMPO"
fi
if [ -n "$LOC" ]; then
  # on the fleet box every cargo/rustc call is refused, read-only ones included (XO: cargo never runs on node_c)
  LBL=$(mktemp); NC=$(mktemp -d)
  for b in cargo cargo-nextest rustc rustup; do printf '#!/bin/sh\necho "CARGO-BLOCKED $(basename "$0") $* (pwd=$PWD)" >> "$L3_CARGO_BLOCK_LOG"\necho "L3-SWEEP: $(basename "$0") refused (no cargo on the fleet box)" >&2\nexit 97\n' > "$NC/$b"; chmod +x "$NC/$b"; done
  ( cd "$tree" && PATH=$NC:$PATH CARGO=$NC/cargo RUSTC=$NC/rustc CARGO_HOME=$L3T/cargohome \
      P=$tree TO=$TO L3_CARGO_BLOCK_LOG=$LBL bash -c "$LOOP" <<<"$LOC" )
  cat "$tree.gates.idx" >> "$IDX"; rm -f "$tree.gates.idx"; cat "$LBL" >> "$BL"
  [ -s "${LBL%.log}.ro.log" ] && cat "${LBL%.log}.ro.log" >> "${BL%.log}.ro.log"; rm -rf "$LBL" "${LBL%.log}.ro.log" "$NC"
fi
sort -s -n -k1,1 "$IDX" | cut -f2- > "$out"; rm -f "$IDX"
exit 0
