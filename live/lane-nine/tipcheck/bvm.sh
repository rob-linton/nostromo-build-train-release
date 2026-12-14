#!/bin/bash
# build-vm-queue.sh: the shared build VM's lock file and fair queue, run ON a build VM.
#
# In plain English: several fleets build on the same few build VMs. This program queues for one VM in its
# /tmp/BUILD-VM-IN-USE.lock (first come first served, with heartbeats), takes the VM when its turn comes, and
# leaves the file empty when it is done, so anyone can see who is building and who is waiting. Protocol:
# .claude/skills/BuildTrain/SharedBuildVMs.md. scripts/build_train.py ships this file's text over ssh
# (`bash -c "<text>" bvm <mode>`), so nothing is installed on the VM.
#
#   bvm hold    queue, wait, take the VM, print HELD, and hold it until stdin closes (a train's lock session)
#   bvm run     queue, wait, take the VM, run "$BVM_CMD" (stdin from /dev/null, no lock fd) and exit with its code
#               (remote-run)
#   bvm status  read-only: each lock FREE or HELD from /proc/locks (never taking one), the lock text, the VM clock,
#               nproc, PostgreSQL and Redis, warm targets and the remote-run clone
#
# Env: HH LN FL LA PU MI (the queue line: holder box, login, ship or fleet, lane, purpose, expected minutes);
# BVM_LOCK (the global lock, default /tmp/BUILD-VM-IN-USE.lock); BVM_LEGACY (the VM's legacy locks, space-separated,
# taken in that order after the global one); BVM_CMD (run); BVM_CLONE (status: the remote-run clone under $HOME);
# BVM_TICK (seconds between ticks, default 10; tests shorten it).
# While waiting, hold and run print "QUEUE <the lock text, lines joined by tabs>" every 60 s, "LEGACY <path>" when the
# global lock is ours but a legacy lock is still held by someone else, and once held "HELD" (on
# stdout for hold, the runner's channel; on stderr for run, whose stdout is the command's own).
# A line "leave" on stdin, or stdin closing, makes a waiter leave the queue. Exit 2 = bad usage.
set -u
mode=${1:-}
case $mode in
  hold | run | status) ;;
  *) echo "usage: bvm hold|run|status" >&2; exit 2 ;;
esac

if [ "$mode" = status ]; then
  L=${BVM_LOCK:-/tmp/BUILD-VM-IN-USE.lock}
  echo "NOW $(date -u +%FT%TZ)"; echo "NPROC $(nproc)"
  for f in "$L" ${BVM_LEGACY-}; do   # held = an entry for the file's device:inode in /proc/locks that is not a waiter
    if [ -e "$f" ]; then
      d=$(stat -c %d "$f")   # st_dev, decoded as the kernel prints it in /proc/locks (%t/%T are wrong in uutils stat)
      k=$(printf '%02x:%02x:%s' $(( (d >> 8) & 0xfff )) $(( (d & 0xff) | ((d >> 12) & 0xfff00) )) "$(stat -c %i "$f")")
      p=$(awk -v k="$k" '$2 != "->" && $6 == k { print $5; exit }' /proc/locks)
      if [ -n "$p" ]; then echo "LOCK HELD $p $f"; else echo "LOCK FREE 0 $f"; fi
    else
      echo "LOCK ABSENT 0 $f"
    fi
  done
  pg_isready -h localhost -q >/dev/null 2>&1 && echo "PG ok" || echo "PG down"
  [ "$(redis-cli PING 2>/dev/null)" = PONG ] && echo "REDIS ok" || echo "REDIS down"
  [ -d "$HOME/train-target/debug" ] && echo "WARM train"
  [ -d "$HOME/rerun-target/debug" ] && echo "WARM rerun"
  [ -d "$HOME/${BVM_CLONE:-sample_project}/.git" ] && echo "CLONE yes"
  t=$HOME/train-target; [ -d "$t" ] || t=$HOME
  echo "DISK $(df --output=pcent "$t" | tail -1 | tr -dc 0-9) $t"
  echo "FREE $(df --output=avail -B1 "$t" | tail -1 | tr -dc 0-9)"
  echo "TEXT"; cat "$L" 2>/dev/null
  exit 0
fi

# ---- BEGIN queue library: byte-identical to the by-hand procedure in SharedBuildVMs.md (test-build-vm-queue.sh) ----
L=${BVM_LOCK:-/tmp/BUILD-VM-IN-USE.lock}; E=$L.edit; ID=$HH-$$-$RANDOM; SI=$(date -u +%FT%TZ)
for f in $L $E; do [ -e $f ] || (umask 0; set -C; : >$f) 2>/dev/null; done   # the first user makes them 0666
exec 9<$L 8<$E    # read-only opens: no O_CREAT, so another login's file still opens
bvm_line() { printf 'WAITING {"id":"%s","holder_host":"%s","login":"%s","ship_or_fleet":"%s","lane":"%s","purpose":"%s","since_utc":"%s","pid":%s,"expected_minutes":%s,"heartbeat_utc":"%s","bumped":0,"last_bump_utc":"","head_free_since":""}' \
  "$ID" "$HH" "$LN" "$FL" "$LA" "$PU" "$SI" $$ "$MI" "$(date -u +%FT%TZ)"; }
bvm_put() {  # rewrite $L in place with $1, never emptying it first: if the write fails (a full disk), put the old text back
  local o n; o=$(cat $L; printf x); o=${o%x}
  if printf '%s' "$1" | dd of=$L conv=nocreat,notrunc status=none 2>/dev/null; then n=$(( $(printf '%s' "$1" | wc -c) ))
  else printf '%s' "$o" | dd of=$L conv=nocreat,notrunc status=none 2>/dev/null; n=$(( $(printf '%s' "$o" | wc -c) ))
    echo "QUEUE-WRITE failed (full disk?): the old queue text was kept" >&2; fi
  dd if=/dev/null of=$L conv=nocreat bs=1 seek=$n count=0 status=none 2>/dev/null; }
bvm_edit() {  # tick: queue or refresh, drop stale lines, bump an idle head, take the VM when first | leave: remove my line
  local c v free=0; flock 8; [ "$1" = tick ] && flock -n 9 && free=1
  c=$(now=$(date -u +%FT%TZ) old=$(date -u -d '-5 min' +%FT%TZ) new=$(bvm_line) id="\"id\":\"$ID\"" st=$1 free=$free awk '
    function g(l, k,  m) { if (!match(l, "\"" k "\": *(\"[^\"]*\"|[0-9]+)")) return ""; m = substr(l, RSTART, RLENGTH)
      sub(/^"[^"]*": *"?/, "", m); sub(/"$/, "", m); return m }
    function s(l, k, v) { if (match(l, "\"" k "\": *(\"[^\"]*\"|[0-9]+)")) return substr(l, 1, RSTART-1) "\"" k "\":" v substr(l, RSTART+RLENGTH)
      sub(/}$/, ",\"" k "\":" v "}", l); return l }
    BEGIN { q = "\"" }
    /^HOLDER / { if (!index($0, ENVIRON["id"]) && ENVIRON["free"] != "1") h = $0; next }    # under a free flock it is a crash leftover
    /^WAITING / { if (index($0, ENVIRON["id"])) { if (ENVIRON["st"] == "tick") { w[++n] = s($0, "heartbeat_utc", q ENVIRON["now"] q); me = n } }
                  else if (g($0, "heartbeat_utc") >= ENVIRON["old"]) w[++n] = $0; next }          # heartbeat 5 min old: dropped
    function r(l,  a) { a = g(l, "lane"); return a == "union" ? 0 : (a == "prio" ? 1 : (a == "guest" ? 3 : 2)) }   # union, prio, the rest, guest (Program C: last)
    END { if (ENVIRON["st"] == "tick" && !me) { k = n + 1; f = g(ENVIRON["new"], "ship_or_fleet"); t = r(ENVIRON["new"])   # a new waiter jumps only
        for (i = n; i >= 1; i--) { if (r(w[i]) <= t || g(w[i], "ship_or_fleet") != f) break; k = i }   # the lower-tier tail of its own fleet
        for (i = n; i >= k; i--) w[i + 1] = w[i]; w[k] = ENVIRON["new"]; n++; me = k }   # never an equal/higher tier or another fleet: FIFO within a tier
      if (ENVIRON["st"] == "tick" && ENVIRON["free"] == "1" && me != 1) {
        if (g(w[1], "head_free_since") == "") w[1] = s(w[1], "head_free_since", q ENVIRON["now"] q)
        else if (g(w[1], "head_free_since") < ENVIRON["old"]) {                       # the head left a free VM 5 min: back ONE place
          t = s(s(s(w[1], "bumped", g(w[1], "bumped") + 1), "last_bump_utc", q ENVIRON["now"] q), "head_free_since", q q)
          w[1] = s(w[2], "head_free_since", q ENVIRON["now"] q); w[2] = t; me = (me == 2) ? 1 : me } }
      if (ENVIRON["st"] == "tick" && ENVIRON["free"] == "1" && me == 1) {
        x = s(s(s(w[1], "head_free_since", q q), "since_utc", q ENVIRON["now"] q), "heartbeat_utc", q ENVIRON["now"] q)
        sub(/^WAITING /, "HOLDER ", x); print x; for (i = 2; i <= n; i++) print w[i]; print "#TAKE"; exit }
      if (h != "") print h
      for (i = 1; i <= n; i++) print (ENVIRON["st"] == "tick" && ENVIRON["free"] != "1" ? s(w[i], "head_free_since", q q) : w[i]); print "#WAIT" }' $L)
  v=${c##*$'\n'}; c=${c%"$v"}; case $v in '#TAKE'|'#WAIT') bvm_put "$c";; *) v=;; esac
  [ "$v" = "#TAKE" ] || { [ $free = 1 ] && flock -u 9; }; flock -u 8; [ "$v" = "#TAKE" ]; }
# ---- END queue library ----
trap 'bvm_edit leave' EXIT; trap 'exit 1' HUP TERM PIPE   # leaving removes this line before the kernel drops the locks
o=1; [ "$mode" = run ] && o=2
n=0
until bvm_edit tick; do
  [ $((n % 6)) = 0 ] && { printf 'QUEUE '; tr '\n' '\t' < "$L"; echo; } >&"$o"   # who is ahead, every 60 s
  n=$((n + 1))
  read -r -t "${BVM_TICK:-10}" line; rc=$?
  [ "$rc" = 1 ] && exit 0                 # stdin closed: the caller is gone or has moved to another VM
  [ "$rc" = 0 ] && [ "$line" = leave ] && exit 0
done
lfds=""                      # the legacy locks' fds, closed for the command below
for f in ${BVM_LEGACY-}; do   # the legacy locks, in order; the wait stays interruptible (stdin closed = leave)
  [ -e "$f" ] || continue
  exec {fd}<"$f"
  lfds="$lfds $fd"
  flock -n "$fd" && continue
  echo "LEGACY $f" >&"$o"        # we hold the global lock; another fleet or an older runner holds this one
  until flock -w "${BVM_TICK:-10}" "$fd"; do
    read -r -t 0.1 line; rc=$?
    [ "$rc" = 1 ] && exit 0
    [ "$rc" = 0 ] && [ "$line" = leave ] && exit 0
  done
done
echo HELD >&"$o"
if [ "$mode" = hold ]; then cat >/dev/null; exit 0; fi
# The command gets none of the lock fds (9, 8 and every legacy one): this process alone holds the VM's locks, so they
# drop when it exits, whatever the command leaves running. A flock belongs to the open file, so before this a child
# that outlived the command kept the VM locked (2026-10-29: a reparented flutter_tester held buildnode_a for 2 h).
shut="9<&- 8<&-"; for x in $lfds; do shut="$shut $x<&-"; done
eval "bash -c \"\$BVM_CMD\" </dev/null $shut"
exit $?
