#!/bin/bash
# cpu-weight.sh: while a row compiles, its CPU share is cut to W% of a testing row's (the Captain, 23 Dec 2026 ~10:30 AEDT:
# "for the cpu hogs, have some way of throttling them (not all the way), just say by 50%"; "yes write it up and get it
# implemented"; design docs/CPU-WEIGHT-RULE.md in the build-train repo).
#
# Each row runs in its own login scope /sys/fs/cgroup/user.slice/user-1001.slice/session-N.scope, cpu.weight 100. Every
# STEP seconds this sets cpu.weight to W in each scope that has a compile process (rustc, a linker, cc1) and back to 100
# in every other. A weight only matters when CPU is short: with free CPU a compile still uses all it can. It never caps
# cores, never holds a start and never touches the slot count, the load hold or rustc-sem.
#
# Switch: /home/builduser/locks/CPU-WEIGHT, first number W (10-100). Absent or unreadable: every scope this script set is put
# back to 100 and nothing else is done. Undo: rm the switch file (back to 100 within STEP s); stop: systemctl stop
# train-cpu-weight.service. Runs as root (the scope files are root's). Log: /home/builduser/locks/cpu-weight.log, one line
# a minute while on, one line on every switch change.
#   cpu-weight.sh once   one pass (the test uses it with CW_CGROOT, CW_PROCROOT, CW_SWITCH, CW_LOG)
#   cpu-weight.sh loop   every STEP s (the unit)
set -u
CG=${CW_CGROOT:-/sys/fs/cgroup/user.slice/user-1001.slice}
PROC=${CW_PROCROOT:-/proc}
SW=${CW_SWITCH:-/home/builduser/locks/CPU-WEIGHT}
LOG=${CW_LOG:-/home/builduser/locks/cpu-weight.log}
STEP=${CW_STEP:-5}
COMPILE_RE='^(rustc|ld|ld\.lld|ld\.gold|mold|cc1|cc1plus|clang|clang-[0-9]+)$'

want_w() {   # the switch's W, or empty when off
  local w; w=$(awk 'NF && $1 !~ /^#/ {print $1; exit}' "$SW" 2>/dev/null)
  [[ "$w" =~ ^[0-9]+$ ]] && [ "$w" -ge 10 ] && [ "$w" -le 100 ] && echo "$w"
}

compiling() {   # $1 = a scope dir; true when one of its processes is a compile
  local p c
  while read -r p; do
    [ -n "$p" ] || continue
    c=$(cat "$PROC/$p/comm" 2>/dev/null) || continue
    [[ "$c" =~ $COMPILE_RE ]] && return 0
  done < "$1/cgroup.procs"
  return 1
}

pass() {   # one pass; prints "<scopes> <compiling> <set-to-W> <set-to-100> <W or off>"
  local w d cur new n=0 k=0 lo=0 hi=0
  w=$(want_w)
  for d in "$CG"/session-*.scope; do
    [ -d "$d" ] && [ -w "$d/cpu.weight" ] || continue
    n=$((n + 1))
    cur=$(cat "$d/cpu.weight" 2>/dev/null) || continue
    new=100
    if [ -n "$w" ] && compiling "$d"; then new=$w; k=$((k + 1)); fi
    if [ "$cur" != "$new" ]; then
      echo "$new" > "$d/cpu.weight" 2>/dev/null && { [ "$new" = 100 ] && hi=$((hi + 1)) || lo=$((lo + 1)); }
    fi
  done
  echo "$n $k $lo $hi ${w:-off}"
}

case "${1:-}" in
  once) pass ;;
  loop)
    last=; lastmin=0
    while :; do
      r=$(pass); w=${r##* }
      now=$(date -u +%FT%TZ); min=$(( $(date +%s) / 60 ))
      if [ "$w" != "$last" ]; then echo "$now SWITCH $last -> $w (scopes compiling lowered raised: $r)" >> "$LOG"; last=$w
      elif [ "$w" != off ] && [ "$min" != "$lastmin" ]; then echo "$now ON $r" >> "$LOG"; fi
      lastmin=$min
      sleep "$STEP"
    done ;;
  *) echo "usage: cpu-weight.sh once|loop" >&2; exit 2 ;;
esac
