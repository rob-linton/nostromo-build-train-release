#!/bin/bash
# Fixture for cpu-weight.sh: a fake cgroup tree and /proc. Fails without the rule (a compiling scope must reach W, a
# testing scope must stay 100, the switch off must put every scope back to 100, a bad switch value is off).
set -u
S=${1:-$(dirname "$0")/cpu-weight.sh}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mk() { mkdir -p "$T/cg/session-$1.scope"; echo 100 > "$T/cg/session-$1.scope/cpu.weight"; : > "$T/cg/session-$1.scope/cgroup.procs"
  for p in "${@:2}"; do echo "${p%%:*}" >> "$T/cg/session-$1.scope/cgroup.procs"; mkdir -p "$T/proc/${p%%:*}"; echo "${p#*:}" > "$T/proc/${p%%:*}/comm"; done; }
mk 1 101:bash 102:cargo 103:rustc          # compiling
mk 2 201:bash 202:cargo-nextest 203:api_26 # testing
mk 3 301:bash 302:cc1plus                  # compiling (C build script)
mk 4                                       # empty
export CW_CGROOT=$T/cg CW_PROCROOT=$T/proc CW_SWITCH=$T/CPU-WEIGHT CW_LOG=$T/log
fail=0; w() { cat "$T/cg/session-$1.scope/cpu.weight"; }
ck() { [ "$(w "$1")" = "$2" ] && echo "ok   $3" || { echo "FAIL $3: scope $1 is $(w "$1"), want $2"; fail=1; }; }
r=$(bash "$S" once); ck 1 100 "switch absent: compile scope untouched"; [ "${r##* }" = off ] && echo "ok   absent reads off" || { echo "FAIL absent: $r"; fail=1; }
echo 50 > "$T/CPU-WEIGHT"; r=$(bash "$S" once)
ck 1 50 "W=50: rustc scope lowered"; ck 2 100 "W=50: test scope stays 100"; ck 3 50 "W=50: cc1plus scope lowered"; ck 4 100 "W=50: empty scope stays 100"
[ "$r" = "4 2 2 0 50" ] && echo "ok   pass summary $r" || { echo "FAIL summary '$r' want '4 2 2 0 50'"; fail=1; }
echo cargo-nextest > "$T/proc/103/comm"; bash "$S" once >/dev/null; ck 1 100 "compile ended: scope back to 100"
echo rustc > "$T/proc/103/comm"; bash "$S" once >/dev/null; ck 1 50 "compile again: lowered again"
rm "$T/CPU-WEIGHT"; bash "$S" once >/dev/null; ck 1 100 "switch removed: back to 100"; ck 3 100 "switch removed: cc1plus scope back to 100"
for bad in 5 0 101 abc ""; do echo "$bad" > "$T/CPU-WEIGHT"; bash "$S" once >/dev/null; ck 1 100 "bad switch '$bad' is off"; done
echo "# comment" > "$T/CPU-WEIGHT"; echo 70 >> "$T/CPU-WEIGHT"; bash "$S" once >/dev/null; ck 1 70 "comment line skipped, W=70"
exit $fail
