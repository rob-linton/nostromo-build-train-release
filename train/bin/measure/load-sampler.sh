#!/bin/bash
# load-sampler.sh [hours]: read-only. Every 30 s reads each build host's load, CPU pressure (the kernel's /proc/pressure/cpu)
# and how many of the picker's own host-read processes are running (ls, vmstat, ssh sessions). When the 1-minute load is
# over the host's 96 cores (first version; now in every sample) it also records the runnable or blocked threads BY PROGRAM NAME and, for threads whose process
# runs INSIDE a slot's work folder (its cwd; never its command line: the picker's host read names every slot folder on
# its command line), by slot. Threads of processes running under ~/offload (lane 9's offload route: jobs no slot
# holds) are counted under the heading OFFLOAD. Since 08:07Z on 7 Dec every sample carries these counts, not only the
# overloaded ones (the XO's and observer's question: the offload route's share of the load). Appends to ~/train-v3/load-spikes.log. Changes nothing on the hosts.
# 8 Dec 2026 (the observer, after worker_a read 134 with offload work running): each sample also carries NICE n19=<runnable or
# blocked threads at nice 19, the offload route's priority> other=<the rest>, so a peak can be split into work that gives
# way to slot rows and work that does not.
# 8 Dec 2026: each sample also carries CPU busy=<share of the host's CPU time not idle over one second, from /proc/stat>
# nice=<the share spent on niced work> iowait=<the share waiting on disk>, because the load figure runs about 1.6 times the
# cores the slot rows really use (load_vs_cores.py).
# 7 Dec 2026: the first version grouped by command line too and counted the picker's own `ls` of each slot's build folder
# as that slot's row being busy; this session named rows from it and had to correct the record.
# 9 Dec 2026: `load-sampler.sh forever` has no end, for the unit train-load-sampler.service. The charge watch reads these
# lines for its bars; until now the sampler was a 12-hour task of one session and stopped when its timer or the session
# ended (it did on 8 Dec 12:51Z). One sampler at a time: a second one finds the lock held, says so and exits 75, so the
# unit can be enabled while a hand-started one is still running and takes over when that one ends.
# 10 Dec 2026 (the observer: measurement only, to size a later pacing decision on memory): the same ssh call a pass also
# runs train/host/memscan.py on the host (shipped in the command with rowscan.py, whose row trees it reuses; read-only
# there, nothing is left on the host) and the sampler writes what it prints to ~/train-v3/mem-samples.log, its own file,
# one key=value line per host per pass and one per row:
#   <UTC> <host> HOST <memscan's MEMH fields> oom_new=<oom_kill since the last pass> memwait_new=<new MEM-WAIT lines in
#                rows seen last pass, plus all of a new row's> pass_s=<the whole ssh call, load part included>
#   <UTC> <host> ROW <memscan's MEMR fields> peak_anon_kb=<highest cg_anon_kb this sampler has seen for the row> (or
#                peak_pss_kb, of pss_kb, for a row without a cgroup of its own) peak_from=<when it first saw the row>
#                (cg_peak_kb, the kernel's own peak of the row's cgroup, counts page cache as well; these peaks do not)
# oom_new and memwait_new are ? on the first pass of a sampler (nothing to compare with); the peaks start again when the
# sampler restarts. The memscan part runs after the load part and its lines are not the load lines' kinds, so
# load-spikes.log keeps its lines byte for byte; if the memscan part fails or runs out of time, only mem-samples.log misses
# the pass. Nothing reads mem-samples.log yet: no decision anywhere changes.
# 11 Dec 2026 (the observer's load-cache ruling: a picker call spent a median 5.7 s reading the hosts over ssh): with
# LOAD_SAMPLER_PICKREAD_EVERY=<s> set (unset, empty or 0 = off: the sampler is exactly as before), the sampler also runs the
# slot picker's own host read (rr/slotpick.sh's rcmd, the same as train/sched/pick.py RCMD) for every slot of each host, in
# a loop of its own per host (both hosts at once, <s> s after each read ends; no lock is held by those loops), and writes
# each answer atomically (a temporary file, then mv in the same folder) to <LOAD_SAMPLER_PICKREAD_DIR, default the load
# log's folder>/picker-read-<host>.latest:
#   SAMPLE v=1 host=<host> t=<epoch taken just BEFORE the ssh call: the data is at least that new>
#   SLOT <slot> <HOLDER+WAITING lines in its lock file> <deps entries> <the HOLDER's since_utc as an epoch, or ->
#   <the read's other lines exactly as the picker's read prints them: HOSTLOAD (or ~/.slotpick-hostload), TLCOUNT,
#    SLOTPICK-READ-OK>
# The one change to the command: the holder's since_utc is printed as an epoch, not as an age in minutes, so the picker
# computes the age at its own decision time. A read that does not end with SLOTPICK-READ-OK, or prints no SLOT line,
# writes nothing (the last good file stays and ages out at the picker, which refuses a file over 30 s old). Slot lists:
# LOAD_SAMPLER_SLOTS_worker_a and _worker_b (default: the picker's host_of lists; a slot missing here makes the picker read
# that host live). Nothing reads these files until rr/SLOTPICK-SAMPLE is on for the picker. The load and memory logs and
# their lines are unchanged.
# LOAD_SAMPLER_OUT, _BH, _LOCK and _EVERY replace the log, the host helper, the lock file and the pause, for tests;
# LOAD_SAMPLER_MEMOUT the memory log (default: mem-samples.log beside the load log).
H=${1:-3}; OUT=${LOAD_SAMPLER_OUT:-$HOME/train-v3/load-spikes.log}; BH=${LOAD_SAMPLER_BH:-/var/tmp/lane-fleet/bh.sh}; EVERY=${LOAD_SAMPLER_EVERY:-30}
case $H in forever) end=$(( $(date +%s) + 315360000 ));; *) end=$(( $(date +%s) + ${H%.*} * 3600 ));; esac
exec 9> "${LOAD_SAMPLER_LOCK:-$HOME/train-v3/load-sampler.lock}"
flock -n 9 || { echo "load sampler: another one holds the lock; not starting a second ($(date -u +%TZ))"; exit 75; }
R='l=$(cut -d" " -f1-3 /proc/loadavg); p=$(sed -n "s/^some avg10=\([0-9.]*\) avg60=\([0-9.]*\).*/\1 \2/p" /proc/pressure/cpu 2>/dev/null); echo "LOAD $l PSI ${p:-? ?} READS ls=$(pgrep -c -x ls) vmstat=$(pgrep -c -x vmstat) ssh=$(pgrep -c -f "sshd: builder@notty")"; if true; then ps -eLo stat=,comm= | awk "\$1 ~ /^[RD]/ {c[\$2]++} END {for (k in c) if (c[k] >= 3) printf \"%s=%d \", k, c[k]; print \"\"}" | sed "s/^/PROG /"; ps -eLo stat=,pid= | awk "\$1 ~ /^[RD]/ {print \$2}" | sort | uniq -c | while read n p; do w=$(readlink /proc/$p/cwd 2>/dev/null); c=$(echo "$w" | grep -o "review_lane-[a-z0-9]*" | head -n 1); case "$w" in */offload/*) c=review_lane-OFFLOAD;; esac; [ -n "$c" ] && echo "$n ${c#review_lane-}"; done | awk "{s[\$2] += \$1} END {for (k in s) if (s[k] >= 3) printf \"%s=%d \", k, s[k]; print \"\"}" | sed "s/^/SLOTCWD /"; ps -eLo ni=,stat= | awk "\$2 ~ /^[RD]/ {if (\$1 == 19) a++; else b++} END {printf \"NICE n19=%d other=%d\\n\", a+0, b+0}"; c1=$(head -n 1 /proc/stat); sleep 1; c2=$(head -n 1 /proc/stat); echo "$c1 $c2" | awk "{u = (\$13 + \$15) - (\$2 + \$4); n = (\$14) - (\$3); i = (\$16 + \$17) - (\$5 + \$6); t = u + n + i + (\$18 + \$19 + \$20) - (\$7 + \$8 + \$9); if (t > 0) printf \"CPU busy=%.0f%% nice=%.0f%% iowait=%.0f%%\\n\", 100 * (t - i) / t, 100 * n / t, 100 * (\$17 - \$6) / t}"; fi'
MEMOUT=${LOAD_SAMPLER_MEMOUT:-$(dirname "$OUT")/mem-samples.log}
MS=$(cd "$(dirname "$0")/../../host" 2>/dev/null && pwd)/memscan.py
M=; if MP=$(python3 "$MS" --bundle 2>/dev/null) && [ -n "$MP" ]; then
  M="; : MEMSCAN; echo $(printf '%s\n' "$MP" | gzip -9 -n | base64 -w0) | base64 -d | gunzip | nice -n 10 timeout 10 python3 - 2>/dev/null"
else echo "load sampler: memscan.py --bundle failed; the memory log is not written ($(date -u +%TZ))"; fi
declare -A PEAK FROM MWP HSEEN OOMP
mem_lines() {   # <host> <stamp> <pass seconds> <the host's whole answer>: the mem-samples.log lines of one host's pass
  local h=$1 now=$2 pt=$3 l k tag pss pf mw d hl= rows= mwn=0 oomn='?' seen=" "
  while IFS= read -r l; do
    case "$l" in
      'MEMH '*) hl=${l#MEMH } ;;
      'MEMR '*) l=${l#MEMR }; [[ $l =~ (^| )tag=([^ ]+) ]] || continue; tag=${BASH_REMATCH[2]}; k="$h|$tag"; seen+="$k "
        pss=; pf=peak_anon_kb; if [[ $l =~ (^| )cg_anon_kb=([0-9]+) ]]; then pss=${BASH_REMATCH[2]}
        elif [[ $l =~ (^| )pss_kb=([0-9]+) ]]; then pss=${BASH_REMATCH[2]}; pf=peak_pss_kb; fi
        mw=0; [[ $l =~ (^| )memwait=([0-9]+) ]] && mw=${BASH_REMATCH[2]}
        [ -n "${FROM[$k]}" ] || FROM[$k]=$now
        [ -n "$pss" ] && { [ -z "${PEAK[$k]}" ] || [ "$pss" -gt "${PEAK[$k]}" ]; } && PEAK[$k]=$pss
        if [ -n "${MWP[$k]}" ] || [ -n "${HSEEN[$h]}" ]; then d=$(( mw - ${MWP[$k]:-0} )); [ $d -lt 0 ] && d=$mw; mwn=$(( mwn + d )); fi
        MWP[$k]=$mw
        rows+="$now $h ROW $l $pf=${PEAK[$k]:-?} peak_from=${FROM[$k]}"$'\n' ;;
    esac
  done <<< "$4"
  [ -n "$hl" ] || return 0
  [ -n "${HSEEN[$h]}" ] || mwn='?'
  if [[ $hl =~ (^| )oom_kill=([0-9]+) ]]; then
    [ -n "${OOMP[$h]}" ] && { oomn=$(( BASH_REMATCH[2] - OOMP[$h] )); [ $oomn -lt 0 ] && oomn=${BASH_REMATCH[2]}; }
    OOMP[$h]=${BASH_REMATCH[2]}
  fi
  HSEEN[$h]=1
  for k in "${!FROM[@]}"; do case "$k" in "$h|"*) case "$seen" in *" $k "*) ;; *) unset "PEAK[$k]" "FROM[$k]" "MWP[$k]";; esac;; esac; done
  printf '%s\n' "$now $h HOST $hl oom_new=$oomn memwait_new=$mwn pass_s=$pt"
  printf '%s' "$rows"
}
PRE=${LOAD_SAMPLER_PICKREAD_EVERY:-0}; PRD=${LOAD_SAMPLER_PICKREAD_DIR:-$(dirname "$OUT")}
PRS1=${LOAD_SAMPLER_SLOTS_worker_a:-h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e}
PRS2=${LOAD_SAMPLER_SLOTS_worker_b:-l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g 2h 2i 2j 2k 2l 2m 2n 2o 2p 2q 2r 2s 2t 2u 2v 2w 2x 2y 2z 4a 4b 4c 4d 4e 4f 4g 4h 4i 4j 4k 4l 4m 4n 4o 4p 4q 4r 4s 4t 4u}
# the hosts it reads: worker_b only since 15 Dec 2026 (the Captain terminated worker_a and deleted its disk; it was stopped since
# 12 Dec and every read of it timed out). LOAD_SAMPLER_HOSTS="worker_a worker_b" is the old pair (the tests' fixtures).
SHOSTS=${LOAD_SAMPLER_HOSTS:-worker_b}
# the picker's read, from its slot loop's end on, character for character (train/tests/test-load-sampler.sh checks it
# against pick.py RCMD)
PRT='if [ -r ~/.slotpick-hostload ]; then cat ~/.slotpick-hostload; else echo HOSTLOAD $(cut -d'"' '"' -f1 /proc/loadavg) $(nproc) $(vmstat 1 2 | tail -n 1 | awk '"'"'{print $16}'"'"') $(cut -d'"' '"' -f2 /proc/loadavg); fi; n=0; for f in $(find ~/review_lane/detached -maxdepth 1 -name '"'"'*.sh'"'"' -mmin -${TLWIN:-300} 2>/dev/null); do grep -q check-tests-lane $f || continue; grep -q DETACHED-END ${f%.sh}.log 2>/dev/null || n=$((n+1)); done; echo TLCOUNT $n; echo SLOTPICK-READ-OK'
pickread() {   # <host> <slots>: the picker's read of one host, every PRE s after the last one ended, until the end or the sampler is gone
  local h=$1 t a c="for x in $2; do f=~/locks/BUILD-VM-IN-USE-\${x^^}.lock; c=0; [ -e \$f ] && c=\$(grep -cE '^(HOLDER|WAITING)' \$f); s=-; h=\$(grep -m1 '^HOLDER' \$f 2>/dev/null | grep -o 'since_utc\":\"[^\"]*' | cut -d'\"' -f3); [ -n \"\$h\" ] && s=\$(date -d \"\$h\" +%s 2>/dev/null || date +%s); echo SLOT \$x \$c \$(ls ~/review_lane-\$x/remote-target-l6/debug/deps 2>/dev/null | wc -l) \$s; done; $PRT"
  while [ "$(date +%s)" -lt $end ] && kill -0 $$ 2>/dev/null; do
    t=$(date +%s); a=$(timeout 25 bash "$BH" $h run "$c" 2>/dev/null)
    if [ "${a##*$'\n'}" = SLOTPICK-READ-OK ] && [ "${a#SLOT }" != "$a" ]; then
      printf 'SAMPLE v=1 host=%s t=%s\n%s\n' "$h" "$t" "$a" > "$PRD/.picker-read-$h.tmp" && mv -f "$PRD/.picker-read-$h.tmp" "$PRD/picker-read-$h.latest"
    fi
    sleep "$PRE"
  done
}
PRP=; if [[ "$PRE" =~ ^[0-9]+$ ]] && [ "$PRE" -gt 0 ]; then
  for h in $SHOSTS; do s=$PRS2; [ $h = worker_a ] && s=$PRS1; pickread $h "$s" 9>&- & PRP="$PRP $!"; done
  trap 'kill $PRP 2>/dev/null' EXIT   # a normal end; on a kill the loops see the sampler gone (kill -0) and end themselves
fi
while [ "$(date +%s)" -lt $end ]; do
  for h in $SHOSTS; do
    t0=$(date +%s.%N)
    a=$(timeout 25 bash "$BH" $h run "$R$M" 9>&- 2>/dev/null)
    pt=$(awk "BEGIN {printf \"%.1f\", $(date +%s.%N) - $t0}")
    o=$(printf '%s\n' "$a" | grep -E '^(LOAD|PROG|SLOTCWD|NICE|CPU)' | tr '\n' ' ')
    now=$(date -u +%FT%TZ)
    [ -n "$o" ] && echo "$now $h $o" >> "$OUT"
    [ -n "$M" ] && case "$a" in *MEMH\ *) mem_lines "$h" "$now" "$pt" "$a" >> "$MEMOUT";; esac
  done
  sleep "$EVERY" 9>&-
done
echo "load sampler ended $(date -u +%TZ)"
