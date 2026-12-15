#!/bin/bash
# rustc-sem.sh: XO 3 Dec (Captain: cap concurrent Rust builds per build host). RUSTC_WRAPPER for every build slot: at most
# RUSTC_SEM_N (48; 32 until 2 Dec 14:23 AEDT, when worker_c sat at exactly 32 rustc, 62% busy, 92 GB free) rustc processes per HOST across all slots, and none starts while MemAvailable < RUSTC_SEM_MIN_GB (24).
# A token is a flock on one of N files, held by the exec'd rustc until it exits (a killed rustc frees it at once).
# Version probes (-vV, --print) skip the gate. Test binaries are not rustc: running tests is never held.
case " $* " in *" -vV "*|*" --version "*|*" --print"*) exec "$@";; esac
N=${RUSTC_SEM_N:-24}; MIN=${RUSTC_SEM_MIN_GB:-24}; D=/home/builduser/locks/rustc-sem; [ -d $D ] || mkdir -p $D 2>/dev/null
o=$((RANDOM % N)); said=
while :; do
  a=$(awk '/MemAvailable/{print int($2/1048576); exit}' /proc/meminfo)
  if [ "${a:-0}" -ge "$MIN" ]; then
    for k in $(seq 0 $((N-1))); do i=$(( (k+o) % N )); exec 9>>"$D/t$i"; flock -n 9 && exec "$@"; exec 9>&-; done
  elif [ -z "$said" ]; then echo "rustc-sem: MemAvailable ${a}G < ${MIN}G, holding this compile" >&2; said=1; fi
  sleep 0.$(( RANDOM % 5 + 2 ))
done
