#!/bin/bash
# cpu-weight.sh: while a ROW compiles, its CPU share is cut to W% of a testing row's (the Captain, 23 Dec 2026 ~10:30 AEDT:
# "for the cpu hogs, have some way of throttling them (not all the way), just say by 50%"; "yes write it up and get it
# implemented"; "you already have root on interum2". Design: docs/CPU-WEIGHT-RULE.md; order: README.md beside this file).
#
# A row is a login scope /sys/fs/cgroup/user.slice/user-<uid>.slice/session-N.scope that holds a row wrapper (a process
# whose command line names .../review_lane*/detached/<tag>.sh). Rows never share a scope (mem-samples: 0 samples with
# cg_rows of 2 or more). Every STEP s, for each row scope: a compile process in it (rustc, clippy-driver, rustdoc, a
# C compiler or linker) and its tag not exempt -> cpu.weight W; otherwise a scope THIS SCRIPT lowered goes back to 100.
# Scopes that hold no row (the merge check's rust-overlap ssh, samplers, picker reads, cut work run by hand) are never
# written. A weight only matters while CPU is short; it never caps cores, holds a start, or touches slots, the load hold
# or rustc-sem.
#
# Switch: /home/builduser/locks/CPU-WEIGHT, first non-comment line "W" (10-100) or "W alternate S" (W in even S-second
# blocks of the epoch, off in odd ones: the trial's interleaving). Absent, bad, or the exempt file missing: OFF. Off,
# the script writes no cgroup file except to put back a scope it lowered. Exempt: /home/builduser/locks/CPU-WEIGHT-EXEMPT,
# one extended regex a line matched against the row tag (crit rows and cut builds: the observer, 23 Dec: never lowered).
# The exempt file must EXIST for the switch to act (fail closed: an empty file exempts nothing).
#
# Logs (root writes them in builder's folder; builder already has passwordless sudo, so this grants nothing new):
#   cpu-weight.log   changes only (switch, WARN) plus one line an hour
#   cpu-weight.tsv   one line a minute, on or off, for the trial: utc, state, row scopes, compiling, lowered,
#                    rustc-sem waiters, host cpu some avg10, delta cpu.pressure some usec of lowered-or-compiling rows,
#                    delta of the other rows (the protected side)
#   cpu-weight.sh once   one pass, prints "<rows> <compiling> <lowered-now> <restored-now> <W|off> <waiters>"
#   cpu-weight.sh loop   every STEP s (train-cpu-weight.service)
set -u
CG=${CW_CGROOT:-/sys/fs/cgroup/user.slice/user-1001.slice}
PROC=${CW_PROCROOT:-/proc}
SW=${CW_SWITCH:-/home/builduser/locks/CPU-WEIGHT}
EX=${CW_EXEMPT:-/home/builduser/locks/CPU-WEIGHT-EXEMPT}
LOG=${CW_LOG:-/home/builduser/locks/cpu-weight.log}
TSV=${CW_TSV:-/home/builduser/locks/cpu-weight.tsv}
ST=${CW_STATE:-/run/cpu-weight.lowered}
HP=${CW_HOSTPSI:-/proc/pressure/cpu}
STEP=${CW_STEP:-5}
COMPILE_RE='^(rustc|clippy-driver|rustdoc|cc1|cc1plus|clang|clang-[0-9]+|ld|ld\.lld|ld\.gold|mold)$'
declare -A LOWERED=() PSI_PREV=()
[ -r "$ST" ] && while read -r d; do [ -n "$d" ] && LOWERED[$d]=1; done < "$ST"

want_w() {   # the W in force now, or empty for off
  local w m s
  [ -e "$EX" ] || return 0
  read -r w m s < <(awk 'NF && $1 !~ /^#/ {print; exit}' "$SW" 2>/dev/null)
  [[ "${w:-}" =~ ^[0-9]{1,3}$ ]] || return 0
  w=$((10#$w)); [ "$w" -ge 10 ] && [ "$w" -le 100 ] || return 0
  if [ "${m:-}" = alternate ]; then
    [[ "${s:-}" =~ ^[0-9]{2,5}$ ]] || return 0
    [ $(( (${CW_NOW:-$EPOCHSECONDS} / 10#$s) % 2 )) -eq 0 ] || return 0
  elif [ -n "${m:-}" ]; then return 0; fi
  echo "$w"
}

declare -A EXRE=()
read_exempt() { EXRE=(); local l; [ -r "$EX" ] || return; while IFS= read -r l; do [[ -z "$l" || "$l" == \#* ]] || EXRE[$l]=1; done < "$EX"; }

scan() {   # $1 scope -> sets TAG (empty: not a row), COMP (1 if compiling), WAIT (rustc-sem waiters)
  local p c a; TAG=; COMP=; WAIT=0
  while read -r p; do
    [ -n "$p" ] || continue
    c=; read -r c 2>/dev/null < "$PROC/$p/comm" || continue
    if [[ "$c" =~ $COMPILE_RE ]]; then COMP=1
    elif [ "$c" = rustc-sem.sh ]; then WAIT=$((WAIT + 1))
    elif [ -z "$TAG" ] && [ "$c" = bash ]; then
      a=(); mapfile -d '' a 2>/dev/null < "$PROC/$p/cmdline" || continue
      [[ "${a[1]:-}" =~ /review_lane[a-z0-9-]*/detached/([^/]+)\.sh$ ]] && TAG=${BASH_REMATCH[1]}
    fi
  done < "$1/cgroup.procs"
}

exempt() { local r; for r in "${!EXRE[@]}"; do [[ "$1" =~ $r ]] && return 0; done; return 1; }

psi_some() { local l; l=; read -r l < "$1" 2>/dev/null; l=${l##*total=}; [[ "$l" =~ ^[0-9]+$ ]] && echo "$l" || echo 0; }

pass() {
  local w d n=0 k=0 lo=0 hi=0 wt=0 now psi
  w=$(want_w); read_exempt; LOW_PSI=0; PROT_PSI=0
  for d in "$CG"/session-*.scope; do
    [ -d "$d" ] || continue
    scan "$d"; wt=$((wt + WAIT))
    if [ -z "$TAG" ]; then
      [ -n "${LOWERED[$d]:-}" ] && { echo 100 > "$d/cpu.weight" 2>/dev/null; unset "LOWERED[$d]"; hi=$((hi + 1)); }
      continue
    fi
    n=$((n + 1)); [ -n "$COMP" ] && k=$((k + 1))
    psi=$(psi_some "$d/cpu.pressure"); now=$(( psi - ${PSI_PREV[$d]:-$psi} )); PSI_PREV[$d]=$psi
    if [ -n "$w" ] && [ -n "$COMP" ] && ! exempt "$TAG"; then
      if [ -z "${LOWERED[$d]:-}" ] || [ "$(cat "$d/cpu.weight" 2>/dev/null)" != "$w" ]; then
        echo "$w" > "$d/cpu.weight" 2>/dev/null && { LOWERED[$d]=1; lo=$((lo + 1)); }
      fi
    elif [ -n "${LOWERED[$d]:-}" ]; then
      echo 100 > "$d/cpu.weight" 2>/dev/null; unset "LOWERED[$d]"; hi=$((hi + 1))
    fi
    if [ -n "$COMP" ]; then LOW_PSI=$((LOW_PSI + now)); else PROT_PSI=$((PROT_PSI + now)); fi
  done
  for d in "${!LOWERED[@]}"; do [ -d "$d" ] || unset "LOWERED[$d]"; done   # a scope that ended
  printf '%s\n' "${!LOWERED[@]}" > "$ST" 2>/dev/null
  RES="$n $k $lo $hi ${w:-off} $wt"
}

z() { date -u +%Y-%m-%dT%H:%M:%SZ; }

case "${1:-}" in
  once) pass; echo "$RES" ;;
  loop)
    last=; lastmin=$(( EPOCHSECONDS / 60 )); lasthr=$(( EPOCHSECONDS / 3600 )); acc_lo=0; acc_pr=0
    echo "$(z) START pid $$ switch=$([ -e "$SW" ] && head -c 40 "$SW" | tr '\n' ' ' || echo absent) exempt=$([ -e "$EX" ] && echo present || echo absent)" >> "$LOG"
    while :; do
      pass; r=$RES; read -r n k lo hi w wt <<< "$r"
      acc_lo=$((acc_lo + ${LOW_PSI:-0})); acc_pr=$((acc_pr + ${PROT_PSI:-0}))
      if [ "$w" != "$last" ]; then echo "$(z) SWITCH ${last:-start} -> $w (rows compiling lowered restored W waiters: $r)" >> "$LOG"; last=$w; fi
      [ "$w" != off ] && [ "$n" = 0 ] && echo "$(z) WARN switch on ($w) and no row scope found under $CG" >> "$LOG"
      m=$(( EPOCHSECONDS / 60 ))
      if [ "$m" != "$lastmin" ]; then
        hs=; read -r hs < "$HP" 2>/dev/null; hs=${hs#*avg10=}; hs=${hs%% *}
        printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(z)" "$w" "$n" "$k" "${#LOWERED[@]}" "$wt" "${hs:-?}" "$acc_lo" "$acc_pr" >> "$TSV"
        acc_lo=0; acc_pr=0; lastmin=$m
      fi
      h=$(( EPOCHSECONDS / 3600 )); [ "$h" != "$lasthr" ] && { echo "$(z) HOUR $r" >> "$LOG"; lasthr=$h; }
      sleep "$STEP"
    done ;;
  *) echo "usage: cpu-weight.sh once|loop" >&2; exit 2 ;;
esac
