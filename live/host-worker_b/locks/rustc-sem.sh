#!/bin/bash
# rustc-sem.sh: XO 3 Dec (Captain: cap concurrent Rust builds per build host). RUSTC_WRAPPER for every build slot: at most
# RUSTC_SEM_N (24 since the 22 Dec memory brake; 48 from 20 Dec; 32 until 2 Dec 14:23 AEDT, when worker_c sat at exactly 32 rustc, 62% busy, 92 GB free) rustc processes per HOST across all slots, and none starts while MemAvailable < RUSTC_SEM_MIN_GB (34).
# A token is a flock on one of N files, held by the exec'd rustc until it exits (a killed rustc frees it at once).
# Version probes (-vV, --print) skip the gate. Test binaries are not rustc: running tests is never held.
# L6 17 Dec (optimiser proposal, observer YES; build-2604 OOMs 14:32Z and 20:32Z killed KMIP, dbus and systemd --user):
#  (1) oom_score_adj 500 before exec, inherited by rustc, so the kernel picks a compile before a service;
#  (2) MIN_GB 24 -> 34. Brake (as ruled): slot-wait p90 > 10 min at two checks -> MIN back to 24 at once with
#      echo 24 > /home/builduser/locks/rustc-sem.min (read on every gate check; RUSTC_SEM_MIN_GB in the env still wins).
case " $* " in *" -vV "*|*" --version "*|*" --print"*) exec "$@";; esac
echo 500 > /proc/self/oom_score_adj 2>/dev/null
N=${RUSTC_SEM_N:-64}; D=/home/builduser/locks/rustc-sem; [ -d $D ] || mkdir -p $D 2>/dev/null
o=$((RANDOM % N)); said=
# L6 24 Dec 2026 (XO: #88810 and main's cures first): a slot named in rustc-sem.first (one id per line, 8 at most) takes no token, so its
# compiles do not draw lots with 100 waiters; the memory floor below still holds. Absent or empty file = as before. Undo: rm rustc-sem.first
FS=; [ -s /home/builduser/locks/rustc-sem.first ] && { FS=${CARGO_TARGET_DIR:-$PWD}; FS=${FS#*/review_lane-}; FS=${FS%%/*}; head -n 8 /home/builduser/locks/rustc-sem.first | grep -qxF -- "$FS" || FS=; }
while :; do
  MIN=${RUSTC_SEM_MIN_GB:-$([ -r /home/builduser/locks/rustc-sem.min ] && tr -dc 0-9 < /home/builduser/locks/rustc-sem.min)}; MIN=${MIN:-34}
  a=$(awk '/MemAvailable/{print int($2/1048576); exit}' /proc/meminfo)
  if [ "${a:-0}" -ge "$MIN" ]; then
    [ -n "$FS" ] && exec "$@"
    for k in $(seq 0 $((N-1))); do i=$(( (k+o) % N )); exec 9>>"$D/t$i"; flock -n 9 && exec "$@"; exec 9>&-; done
  elif [ -z "$said" ]; then echo "rustc-sem: MemAvailable ${a}G < ${MIN}G, holding this compile" >&2; said=1; fi
  sleep 0.$(( RANDOM % 5 + 2 ))
done
