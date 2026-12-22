#!/bin/bash
# Fixture for cpu-weight.sh on a fake cgroup tree and /proc. Each check fails without the clause it names.
set -u
S=${1:-$(dirname "$0")/cpu-weight.sh}
T=$(mktemp -d); trap 'rm -rf "$T"; kill %1 2>/dev/null' EXIT
fail=0; pass=0
proc() { mkdir -p "$T/proc/$1"; echo "$2" > "$T/proc/$1/comm"; if [ -n "${3:-}" ]; then printf 'bash\0%s\0' "$3" > "$T/proc/$1/cmdline"; else printf '%s\0' "$2" > "$T/proc/$1/cmdline"; fi; }
mk() { local s=$1 w=$2; shift 2; mkdir -p "$T/cg/session-$s.scope"; echo "$w" > "$T/cg/session-$s.scope/cpu.weight"
  echo "some avg10=0.00 avg60=0.00 avg300=0.00 total=1000" > "$T/cg/session-$s.scope/cpu.pressure"; : > "$T/cg/session-$s.scope/cgroup.procs"
  for p in "$@"; do echo "${p%%:*}" >> "$T/cg/session-$s.scope/cgroup.procs"; done; }
R=/home/builduser/review_lane/detached
proc 101 bash "$R/l6aa-11111111-n.sh"; proc 102 cargo; proc 103 rustc;           mk 1 100 101 102 103   # row compiling
proc 201 bash "$R/l6bb-22222222-m.sh"; proc 202 cargo-nextest; proc 203 api_26;  mk 2 100 201 202 203   # row testing
proc 301 bash "/home/builduser/review_lane-t2/detached/l6cc-33333333-2.sh"; proc 302 cc1plus; mk 3 100 301 302   # row, C build script
proc 401 bash /home/builduser/rustov/run.sh; proc 402 rustc;                         mk 4 500 401 402       # NOT a row (merge check), preset 500
proc 501 bash "$R/l6dd-55555555-u.sh"; proc 502 cargo; proc 503 clippy-driver;   mk 5 100 501 502 503   # row, clippy
proc 601 bash "$R/l6crit18000-66666666-v.sh"; proc 602 rustc;                    mk 6 100 601 602       # crit row
proc 701 bash "$R/l6ee-77777777-w.sh"; proc 702 rustc-sem.sh; proc 703 rustc-sem.sh; mk 7 100 701 702 703 # row waiting on rustc-sem
proc 801 bash "$R/l6ff-88888888-x.sh"; proc 802 rustdoc;                          mk 8 100 801 802       # row, doc test build
export CW_CGROOT=$T/cg CW_PROCROOT=$T/proc CW_SWITCH=$T/CPU-WEIGHT CW_EXEMPT=$T/EXEMPT CW_LOG=$T/log CW_TSV=$T/tsv CW_STATE=$T/lowered CW_HOSTPSI=$T/hostpsi
echo "some avg10=12.50 avg60=10.00 avg300=9.00 total=5" > "$T/hostpsi"
w() { cat "$T/cg/session-$1.scope/cpu.weight"; }
ck() { if [ "$(w "$1")" = "$2" ]; then pass=$((pass + 1)); echo "ok   $3"; else echo "FAIL $3: scope $1 is $(w "$1"), want $2"; fail=1; fi; }
eq() { if [ "$1" = "$2" ]; then pass=$((pass + 1)); echo "ok   $3"; else echo "FAIL $3: got '$1' want '$2'"; fail=1; fi; }
once() { bash "$S" once; }

r=$(once); eq "$r" "7 5 0 0 off 2" "switch absent: rows counted, nothing written"
ck 4 500 "switch absent: a non-row scope keeps its 500 (never written)"; ck 1 100 "switch absent: compile row untouched"
echo 50 > "$T/CPU-WEIGHT"; r=$(once); eq "$(echo "$r" | cut -d' ' -f5)" off "switch on but exempt file missing: off (fail closed)"; ck 1 100 "no exempt file: rustc row untouched"
printf '# crit rows and cut builds\n^l6crit\n' > "$T/EXEMPT"
r=$(once); eq "$r" "7 5 4 0 50 2" "W=50: summary (rows compiling lowered restored W waiters)"
ck 1 50 "W=50: rustc row lowered"; ck 2 100 "W=50: testing row stays 100"; ck 3 50 "W=50: cc1plus row (t2 root) lowered"
ck 5 50 "W=50: clippy-driver row lowered (H1)"; ck 8 50 "W=50: rustdoc row lowered"; ck 6 100 "W=50: exempt crit row stays 100"
ck 4 500 "W=50: non-row scope with rustc never written (M1)"; ck 7 100 "W=50: row only waiting on rustc-sem stays 100"
eq "$(sort "$T/lowered" | wc -l)" 4 "state file holds the 4 lowered scopes"
echo cargo-nextest > "$T/proc/103/comm"; once >/dev/null; ck 1 100 "compile ended: lowered row restored"
echo rustc > "$T/proc/103/comm"; once >/dev/null; ck 1 50 "compile again: lowered again"
echo 77 > "$T/cg/session-1.scope/cpu.weight"; once >/dev/null; ck 1 50 "weight rewritten by someone else: repaired to W"
rm "$T/CPU-WEIGHT"; r=$(once); ck 1 100 "switch removed: lowered rows restored"; ck 5 100 "switch removed: clippy row restored"; ck 4 500 "switch removed: non-row scope still 500"
eq "$(wc -l < "$T/lowered")" 1 "switch removed: state file empty (one blank line)"
echo 100 > "$T/cg/session-2.scope/cpu.weight"; echo 300 > "$T/cg/session-2.scope/cpu.weight"; once >/dev/null; ck 2 300 "off: a row scope this script never lowered is not written (M1)"
echo 100 > "$T/cg/session-2.scope/cpu.weight"
for bad in 5 0 101 abc "" "50 alternate x" "50 sideways"; do echo "$bad" > "$T/CPU-WEIGHT"; once >/dev/null; ck 1 100 "bad switch '$bad' is off"; done
echo 050 > "$T/CPU-WEIGHT"; once >/dev/null; ck 1 50 "switch 050 read as decimal 50, not octal 40"
printf '# note\n70\n' > "$T/CPU-WEIGHT"; once >/dev/null; ck 1 70 "comment line skipped, W=70"
echo "50 alternate 1200" > "$T/CPU-WEIGHT"; CW_NOW=2400 once >/dev/null; ck 1 50 "alternate: even block on"
CW_NOW=3600 once >/dev/null; ck 1 100 "alternate: odd block off, row restored"
# restart: the state file carries what was lowered
echo 50 > "$T/CPU-WEIGHT"; once >/dev/null; ck 1 50 "lowered before a restart"
rm "$T/CPU-WEIGHT"; once >/dev/null; ck 1 100 "a new process reads the state file and restores"
# scope that disappears while lowered
echo 50 > "$T/CPU-WEIGHT"; once >/dev/null; rm -rf "$T/cg/session-8.scope"; once >/dev/null; eq "$(grep -c session-8 "$T/lowered")" 0 "ended scope dropped from the state file"
# a lowered row whose wrapper ends (the scope is no longer a row) is put back
echo 50 > "$T/CPU-WEIGHT"; once >/dev/null; ck 5 50 "clippy row lowered again"; echo bash > "$T/proc/501/comm"; printf 'bash\0/tmp/other.sh\0' > "$T/proc/501/cmdline"; once >/dev/null; ck 5 100 "row wrapper gone: the scope it lowered is restored"
# loop: logs a SWITCH line, a WARN with no rows, and a TSV line
rm -f "$T/log" "$T/tsv"; CW_STEP=1 timeout 4 bash "$S" loop; grep -q 'SWITCH start -> 50' "$T/log" && { pass=$((pass+1)); echo "ok   loop logs SWITCH start -> 50"; } || { echo "FAIL loop SWITCH line: $(cat "$T/log")"; fail=1; }
mkdir -p "$T/empty"; rm -f "$T/log"; CW_CGROOT=$T/empty CW_STEP=1 timeout 3 bash "$S" loop; grep -q 'WARN switch on' "$T/log" && { pass=$((pass+1)); echo "ok   loop WARNs when on with no row scope (M4)"; } || { echo "FAIL no WARN"; fail=1; }
echo "$pass checks passed"; exit $fail
