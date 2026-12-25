#!/bin/bash
# test-slotpick-lock-reread.sh <slotpick.sh>: lane 6's test-slotpick-dead-holder.sh (22 Dec) with the missed-entry cases added. It runs the
# script's real slot-reading command HERE against temp lock files (HOME is a temp folder): no build machine, no real queue.
# (a) a dead holder reads as free; (b) a live 300-min holder is skipped; (c) a live 5-min holder reads as busy;
# (d) a live holder whose entry the first look misses still reads as busy (the live file fails this); (e) the same with two misses.
set -u
D=$(cd "$(dirname "$0")" && pwd); SP=${1:?slotpick.sh}
T=$(mktemp -d); mkdir -p "$T/locks"; trap 'kill $(jobs -p) 2>/dev/null; rm -rf "$T"' EXIT
SLOT=zz; F=$T/locks/BUILD-VM-IN-USE-ZZ.lock; SM=45; fails=0
build_rcmd() { local line; line=$(grep -m1 '^  rcmd="for x in \${mine\[\*\]}; do f=~/locks/' "$1") || { echo "NO-RCMD-LINE in $1"; exit 3; }
  local mine=("$SLOT"); eval "${line# }"; printf '%s' "$rcmd"; }
holder() { local ts; ts=$(date -u -d "-$1 min" +%FT%TZ); printf 'HOLDER {"id":"test-row","since_utc":"%s"}\n' "$ts" > "$F"; }
read_slot() { HOME=$T bash -c "$1" 2>/dev/null | awk -v s="$SLOT" '$1 == s {print $2, $4; exit}'; }
check() { local name=$1 rc=$2 want_free=$3 want_skip=$4 out c a skip=0
  out=$(read_slot "$rc"); c=${out% *}; a=${out#* }
  [ "${a:--1}" -gt "$SM" ] 2>/dev/null && skip=1
  local ok=1
  if [ "$want_free" = 1 ]; then [ "$a" = -1 ] && [ "$c" = 0 ] || ok=0; else [ "$a" != -1 ] || ok=0; fi
  [ "$skip" = "$want_skip" ] || ok=0
  if [ $ok = 1 ]; then echo "PASS $name: count=$c age=$a skipped=$skip"; else echo "FAIL $name: count=$c age=$a skipped=$skip (want free=$want_free skip=$want_skip)"; fails=$((fails+1)); fi; }
NEW=$(build_rcmd "$SP")
# an awk that misses the first $T/miss looks at /proc/locks, as the kernel's list does when it changes between two reads
mkdir "$T/bin"; cat > "$T/bin/awk" <<EOF
#!/bin/bash
n=\$(cat $T/miss 2>/dev/null || echo 0)
case "\$*" in */proc/locks) if [ "\$n" -gt 0 ]; then echo \$((n - 1)) > $T/miss; exit 1; fi;; esac
exec $(command -v awk) "\$@"
EOF
chmod +x "$T/bin/awk"
holder 300; check "(a) 300-min holder, no live lock" "$NEW" 1 0
live() { holder "$2"; flock "$F" sleep 60 & sleep 0.5; echo "$3" > "$T/miss"; PATH=$T/bin:$PATH check "$1" "$NEW" 0 "$4"; kill %% 2>/dev/null; wait 2>/dev/null; }
live "(b) 300-min holder, live" 300 0 1; live "(c) 5-min holder, live" 5 0 0
live "(d) 5-min holder, live, the first look misses it" 5 1 0; live "(e) 5-min holder, live, two looks miss it" 5 2 0
[ $fails = 0 ] && echo ALL-PASS || echo "FAILS=$fails"; exit $fails
