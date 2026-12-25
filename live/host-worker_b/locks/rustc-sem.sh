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
# Optimiser, 26 Dec 2026: WAIT, DO NOT POLL. A waiter tried all N tokens with one flock process each, every half second: 100 waiters started 6,274
# processes a second, about 13 of the 96 processors. Now it looks once which tokens nobody holds (/proc/locks), tries those, and then sleeps in the
# kernel on one token for one to two seconds before it looks again. N, the memory floor, rustc-sem.first and the oom score are as they were.
B=${RUSTC_SEM_BASE:-/home/builduser/locks}; N=${RUSTC_SEM_N:-64}; D=$B/rustc-sem; [ -d $D ] || mkdir -p $D 2>/dev/null; said=
# L6 24 Dec 2026 (XO: #88810 and main's cures first): a slot named in rustc-sem.first (one id per line, 8 at most) takes no token, so its
# compiles do not draw lots with 100 waiters; the memory floor below still holds. Absent or empty file = as before. Undo: rm rustc-sem.first
FS=; [ -s $B/rustc-sem.first ] && { FS=${CARGO_TARGET_DIR:-$PWD}; FS=${FS#*/review_lane-}; FS=${FS%%/*}; head -n 8 $B/rustc-sem.first | grep -qxF -- "$FS" || FS=; }
room() {   # enough free memory for one more compile? says so once when not
  local k v x a=0; MIN=${RUSTC_SEM_MIN_GB:-$([ -r $B/rustc-sem.min ] && tr -dc 0-9 < $B/rustc-sem.min)}; MIN=${MIN:-34}
  while read -r k v x; do [ "$k" = MemAvailable: ] && { a=$((v / 1048576)); break; }; done < /proc/meminfo
  [ "$a" -ge "$MIN" ] && return 0
  [ -n "$said" ] || echo "rustc-sem: MemAvailable ${a}G < ${MIN}G, holding this compile" >&2; said=1; return 1; }
free() {   # the tokens nobody holds or waits on; a token file that is not there yet counts as free
  awk -v n="$N" -v d="$D" 'FILENAME == "/proc/locks" {for (i = 5; i <= NF; i++) if ($i ~ /^[0-9a-f]+:[0-9a-f]+:[0-9]+$/) {split($i, p, ":"); held[p[3]] = 1}; next}
    {t = $2; sub(/.*\/t/, "", t); there[t] = 1; if ($1 in held) h[t] = 1} END {for (i = 0; i < n; i++) if (!(i in h)) print i}' /proc/locks <(stat -c '%i %n' $D/t* 2>/dev/null); }
while :; do
  if room; then
    [ -n "$FS" ] && exec "$@"
    f=($(free)); m=${#f[@]}; o=$RANDOM
    for ((k = 0; k < m && k < 8; k++)); do exec 9>>"$D/t${f[$(( (k + o) % m ))]}"; flock -n 9 && exec "$@"; exec 9>&-; done
    exec 9>>"$D/t$((RANDOM % N))"; flock -w 1.$((RANDOM % 90 + 10)) 9 && room && exec "$@"; exec 9>&-
  else sleep 0.$(( RANDOM % 5 + 2 )); fi
done
