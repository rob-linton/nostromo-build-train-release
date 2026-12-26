#!/bin/bash
# arm-first-seq-noc.sh (ARM ONLY, no covers: L9 launches the cover sets, 5 Dec) <PR:head40> ...: one at a time per call; skip a moved head or the exact `hold` label.
# L6 6 Dec (XO GO 04:0xZ, per-host arm lock): an arm takes ONE host's lock (ARM_LOCKDIR/arm-<host>.lock, non-blocking) on the first
# host, worker_a then worker_b, that is not in rr/SLOTPICK-AVOID and has load5 < 90, so arms on different hosts run at the same time
# and two on one host never do. A busy or loaded host falls over to the other; when no host can be taken the arm waits (re-tries every
# ARM_SLEEP_S, a WAIT line every 10 min) and is never dropped. The lock fd is not passed to the arm (7>&-). What two hosts' arms still
# share is push-refs.sh's dev-box fetch lock (push-refs.sh:22-26), which serializes the fetch only. Units no longer need the outer
# `flock -o /tmp/lane_six/armfix/arm.lock`; units that still have it keep working (they take both locks). Once it holds a host lock
# the arm re-reads its head and runs nothing if the head moved while it waited. Order among ready arms is not set (XO).
set -u; cd /home/reviewer/src/sample_project6
LD=${ARM_LOCKDIR:-/tmp/lane_six/armfix}; AV=${ARM_AVOID:-/var/tmp/example-lane/rr/SLOTPICK-AVOID}; mkdir -p "$LD"   # -54 LOW 1
hostload() { if [ -n "${ARM_LOAD_CMD:-}" ]; then $ARM_LOAD_CMD "$1"; else timeout 40 bash /var/tmp/lane-fleet/bh.sh $( [ "$1" = worker_b ] && echo build-2604 || echo $1 ) run 'cut -d" " -f2 /proc/loadavg' 2>/dev/null | tail -n 1; fi; }
prinfo() { if [ -n "${ARM_GH_CMD:-}" ]; then $ARM_GH_CMD "$1"; else gh pr view $1 --json headRefOid,labels -q '.headRefOid+" ,"+([.labels[].name]|join(","))+","' 2>/dev/null; fi; }
runarm() { if [ -n "${ARM_RUN_CMD:-}" ]; then $ARM_RUN_CMD "$@"; else ( cd /var/tmp/example-lane/rr; echo "ARM$2-START $(date -u +%TZ)"; bash arm-par.sh "$1" "$2" "$3" 2>&1 | tail -n 4 | cut -c1-220; echo "ARM$2-END $(date -u +%TZ) NO-COVERS-BY-DESIGN" ); fi; }
for a in "$@"; do p=${a%%:*}; H=${a#*:}
  info=$(prinfo $p)
  case "$info" in "$H "*) ;; *) echo "FS-SKIP #$p head moved ($info)"; continue;; esac
  # L6 24 Dec (optimiser): the label skips only when there is no rr/HOLD-<PR>.txt; a hold with a file stops the merge, not the arm
  # A307, optimiser 26 Dec: ARM_HELD_OK=1 comes from autoarm.sh when a row ran at this head: the label then skips neither here nor after the wait
  [ -n "${ARM_HELD_OK:-}" ] || [ -e "${ARM_RR:-/var/tmp/example-lane/rr}/HOLD-$p.txt" ] || case "$info" in *",hold,"*) echo "FS-SKIP #$p hold"; continue;; esac
  # -54 review HIGH: two arms for the SAME change share arm_worker/run-<PR>-par.log and /tmp/lane_six/arm<PR>.out; a per-change lock (fd 6,
  # blocking) is held from here to the end, so a second arm for one change waits for the first and then its head re-check decides.
  exec 6>"$LD/arm-pr-$p.lock"; flock 6
  hit=; w=0; t0=$(date +%s)
  while :; do
    for h in worker_a worker_b; do grep -qx "$h" "$AV" 2>/dev/null && continue
      # L6 23 Dec (observer ruling via XO 08:0xZ): the arm load gate reads rr/LOAD-HOLD (120 since 22 Dec 23:49Z) in place of
      # the hard 90; fallback 90 if the file is missing or unreadable. ARM_PER_HOST and the brake are untouched.
      LH=$(awk 'NR==1 && $1+0>0 {print $1+0; exit}' /var/tmp/example-lane/rr/LOAD-HOLD 2>/dev/null); [ -n "$LH" ] || LH=90
      l=$(hostload $h); awk -v l="$l" -v lh="$LH" 'BEGIN{exit !(l+0>0 && l+0<lh+0)}' || continue
      # L6 9 Dec 23:0xZ (XO GO, Captain: do not throttle): up to ARM_PER_HOST (default 3) arms per host, one lock file each
      # (k=1 keeps the old name arm-<host>.lock). Safe side by side: each arm has its own worktree ~/gatearm/wt-<PR>-par and
      # /tmp/l6-<PR>-* files, cargo is stubbed (no target dir), and the executor's SERIAL gates and fixed-resource gates take
      # host-wide locks (l6-docsgate-exec-par.py:18-26 and :183).
      for k in $(seq 1 "${ARM_PER_HOST:-3}"); do lk=arm-$h; [ "$k" = 1 ] || lk=arm-$h-$k
        exec 7>"$LD/$lk.lock"; if flock -n 7; then hit=$h; break 2; fi; exec 7>&-; done
    done
    [ -n "$hit" ] && break
    w=$((w + ${ARM_SLEEP_S:-30})); [ $((w % 600)) -lt "${ARM_SLEEP_S:-30}" ] && echo "FS-WAIT #$p no host free or under ${LH:-90} for $(( $(date +%s) - t0 )) s $(date -u +%TZ)"
    sleep "${ARM_SLEEP_S:-30}"
  done
  # XO/observer 15:00 AEDT (a): the head is read again once the lock is held, as okhead does for rows; a moved head (or a new
  # `hold` label) releases the lock and runs nothing.
  # -54 review MED: an answer that is not "<40 hex> ,..." (gh error, rate limit) is re-read 3 times 20 s apart; still unreadable = run
  # (the head was right before the wait) with FS-UNREAD. Only a READ different head or a read hold label skips.
  for r in 1 2 3 4; do info=$(prinfo $p); [[ "$info" =~ ^[0-9a-f]{40}\ , ]] && break; [ $r -lt 4 ] && sleep "${ARM_REREAD_S:-20}"; done
  if [[ "$info" =~ ^[0-9a-f]{40}\ , ]]; then
    case "$info" in "$H "*) ;; *) exec 7>&- 6>&-; echo "FS-SKIP #$p head moved while waiting ($info); lock $lk released, nothing run"; continue;; esac
    [ -n "${ARM_HELD_OK:-}" ] || [ -e "${ARM_RR:-/var/tmp/example-lane/rr}/HOLD-$p.txt" ] || case "$info" in *",hold,"*) exec 7>&- 6>&-; echo "FS-SKIP #$p hold (after the wait); lock $lk released"; continue;; esac
  else echo "FS-UNREAD #$p head not readable after the wait (4 tries: ${info:0:60}); running at ${H:0:8}, as read before the wait"; fi
  echo "FS-ARM #$p ${H:0:8} on $hit load5=$l lock=$lk $(date -u +%TZ)"
  runarm $hit $p $H > ${ARM_OUTDIR:-/tmp/lane_six}/arm$p.out 2>&1 7>&- 6>&-
  echo "FS-DONE #$p $(grep -m1 SUMMARY ${ARM_OUTDIR:-/tmp/lane_six}/arm$p.out | cut -c1-90) $(date -u +%TZ)"
  exec 7>&- 6>&-
done; echo FS-END
