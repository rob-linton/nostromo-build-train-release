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
# LOAD_SAMPLER_OUT, _BH, _LOCK and _EVERY replace the log, the host helper, the lock file and the pause, for tests.
H=${1:-3}; OUT=${LOAD_SAMPLER_OUT:-$HOME/train-v3/load-spikes.log}; BH=${LOAD_SAMPLER_BH:-/var/tmp/lane-fleet/bh.sh}; EVERY=${LOAD_SAMPLER_EVERY:-30}
case $H in forever) end=$(( $(date +%s) + 315360000 ));; *) end=$(( $(date +%s) + ${H%.*} * 3600 ));; esac
exec 9> "${LOAD_SAMPLER_LOCK:-$HOME/train-v3/load-sampler.lock}"
flock -n 9 || { echo "load sampler: another one holds the lock; not starting a second ($(date -u +%TZ))"; exit 75; }
R='l=$(cut -d" " -f1-3 /proc/loadavg); p=$(sed -n "s/^some avg10=\([0-9.]*\) avg60=\([0-9.]*\).*/\1 \2/p" /proc/pressure/cpu 2>/dev/null); echo "LOAD $l PSI ${p:-? ?} READS ls=$(pgrep -c -x ls) vmstat=$(pgrep -c -x vmstat) ssh=$(pgrep -c -f "sshd: builder@notty")"; if true; then ps -eLo stat=,comm= | awk "\$1 ~ /^[RD]/ {c[\$2]++} END {for (k in c) if (c[k] >= 3) printf \"%s=%d \", k, c[k]; print \"\"}" | sed "s/^/PROG /"; ps -eLo stat=,pid= | awk "\$1 ~ /^[RD]/ {print \$2}" | sort | uniq -c | while read n p; do w=$(readlink /proc/$p/cwd 2>/dev/null); c=$(echo "$w" | grep -o "review_lane-[a-z0-9]*" | head -n 1); case "$w" in */offload/*) c=review_lane-OFFLOAD;; esac; [ -n "$c" ] && echo "$n ${c#review_lane-}"; done | awk "{s[\$2] += \$1} END {for (k in s) if (s[k] >= 3) printf \"%s=%d \", k, s[k]; print \"\"}" | sed "s/^/SLOTCWD /"; ps -eLo ni=,stat= | awk "\$2 ~ /^[RD]/ {if (\$1 == 19) a++; else b++} END {printf \"NICE n19=%d other=%d\\n\", a+0, b+0}"; c1=$(head -n 1 /proc/stat); sleep 1; c2=$(head -n 1 /proc/stat); echo "$c1 $c2" | awk "{u = (\$13 + \$15) - (\$2 + \$4); n = (\$14) - (\$3); i = (\$16 + \$17) - (\$5 + \$6); t = u + n + i + (\$18 + \$19 + \$20) - (\$7 + \$8 + \$9); if (t > 0) printf \"CPU busy=%.0f%% nice=%.0f%% iowait=%.0f%%\\n\", 100 * (t - i) / t, 100 * n / t, 100 * (\$17 - \$6) / t}"; fi'
while [ "$(date +%s)" -lt $end ]; do
  for h in worker_a worker_b; do
    o=$(timeout 25 bash "$BH" $h run "$R" 9>&- 2>/dev/null | grep -E '^(LOAD|PROG|SLOTCWD|NICE|CPU)' | tr '\n' ' ')
    [ -n "$o" ] && echo "$(date -u +%FT%TZ) $h $o" >> "$OUT"
  done
  sleep "$EVERY" 9>&-
done
echo "load sampler ended $(date -u +%TZ)"
