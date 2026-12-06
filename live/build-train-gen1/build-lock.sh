#!/usr/bin/env bash
# build-lock.sh — take the fleet cargo lock, but let a queued build train go first (issue #8078); up to TWO lane
# builds at once when memory allows (OD-07, adversary panel wf_dddbf00c-7fb C1).
#
# INSTALLED COPY, changed 2026-10-27 by the train owner (L6-query) on the XO's order (panel wf_393c0fda-17a M4): the
# DEFAULT is now ONE build at a time, per the operator's ruling merged on main as #80757. Two slots are opt-in only:
# BUILD_LOCK_SLOTS=2, and a lane sets it only with the XO's GO. The FIFO ticket queue and the critical class are
# unchanged. (This file is #80465's version, not yet merged; only the default changed.)
#
# In plain English: the dev box used to run one cargo build at a time, so lanes spent almost half their time queued.
# Now a second build may run beside the first, but only while the box has plenty of free memory (MemAvailable at
# least 8 GB when it starts) and no build train is waiting. A job in that second slot re-checks memory between its
# steps and gives the slot back if free memory drops under 6 GB (the box once OOM-killed the controller from parallel
# builds; memory is the hazard, not load). The build train and the XO's G-0 jobs take the lock with a bare `flock`,
# exactly as before: they still get the whole box, because they wait until BOTH slots are empty, and no new lane
# build starts while one of them is waiting.
# Use this instead of a bare `flock /tmp/nostromo-cargo.lock <cmd>`:
#
#   scripts/build-lock.sh env CARGO_BUILD_JOBS=2 nice -n 10 cargo test -p <crate> --test <name>
#
# Waiting lanes go in arrival order (lock fairness, 2026-10-13): each waiter takes a ticket in <lock>.queue/ and only
# the oldest live ticket tries for a slot; `BUILD_LOCK_PRIORITY=critical` jumps ahead of normal jobs, and a normal job
# that has waited BUILD_LOCK_PROMOTE_SECS (1800) counts as critical from that moment (behind criticals already
# waiting), so none is starved. A crashed waiter's ticket is
# skipped. The build train still goes first, exactly as before. See the "ticket queue" block below.
#
# How it works. A job holds the lock file SHARED on fd 9 (the documented fd) and on a second, separately opened fd 8,
# plus ONE of two slot files, `<lock>.slot1` (fd 6) or `<lock>.slot2` (fd 7), exclusively; so at most two jobs run. A
# bare exclusive `flock <lock>` (train, XO) waits until every shared holder is gone, and while it waits no job takes the
# lock shared ANEW (a job checks /proc/locks for a blocked WRITE waiter before it takes a slot and again before the lock),
# so it is never starved. A job that was already blocked in its own shared take when the waiter arrived can still win
# the kernel's wake-up race and run first (at most two such jobs; only a train, through its pending mark, makes a
# blocked job hand the lock straight back). Slot 1 has no memory gate (it is today's single build). Slot 2 is taken only
# when MemAvailable >= BUILD_LOCK_SLOT2_MIN_GB (8) AND no train is pending; before each `--each` step and on each
# `--yield`, a slot-2 job whose MemAvailable is below BUILD_LOCK_SLOT2_KEEP_GB (6) gives slot 2 back and queues again (a
# single command is checked only when it starts: a running cargo cannot be paused). Unreadable memory = slot 2 refused
# (fail closed). BUILD_LOCK_SLOTS=1 (the installed default since 2026-10-27) keeps slot 2 off; BUILD_LOCK_SLOTS=2 opts in
# (XO GO only); any value above 2 means 2.
# BUILD_LOCK_MEMINFO (default /proc/meminfo) is a test seam. The command runs with CARGO_BUILD_JOBS=2 unless it was
# already set (two slots are sized for two -j2 builds).
# Why fd 8 too: a non-blocking `flock -n 9` on a SHARED hold, while the other slot also holds the lock, fails AND drops
# fd 9's lock (flock(2): conversion is not atomic; measured 2026-09-27). The fd-8 hold keeps the job protected even
# then. Detect an inherited hold WITHOUT a flock call: fd 9 resolves to the lock file and /proc/self/fdinfo/9 shows a
# `lock:` FLOCK line (the lock of that exact open file; READ = a two-slot hold, WRITE = an older build-lock.sh's
# exclusive hold). /proc/locks cannot prove it: it records the pid of the flock(1) child that took the lock, which has
# exited. The wrapper exports NOSTROMO_BUILD_LOCK_HOLDER_PID (its pid) and NOSTROMO_BUILD_LOCK_SLOT (1 or 2) to the
# command, for information only. Each flock(1) child gets only the fd it locks, so a wrapper killed while it waits frees
# its slot at once.
#
# Several jobs under ONE hold (panel6c77:C0): a single `bash -c "job1; job2"` never lets anyone in between: not a
# train, and not another lane (tick0810_crit part 2: a 14-item chain held the lock ~2 h while five lanes waited).
# Use `--each`, which yields between jobs, or call `--yield` between jobs yourself:
#
#   scripts/build-lock.sh --each 'bash job1.sh' 'bash job2.sh'
#   scripts/build-lock.sh bash -c 'bash job1.sh; scripts/build-lock.sh --yield; bash job2.sh'
#
# `--yield` (inside a held job only): if a train or another job is waiting (or this job is in slot 2 and memory fell
# under the keep level), release the hold, let the other run, then queue for the lock again (a train still goes first);
# otherwise keep the hold and return at once. Inside a hold an OLDER build-lock.sh took (fd 9 exclusive: a chain that was
# already running when this version was installed) it yields the way the older version did, on fd 9 alone. If the job
# has reused fds 6-8 for its own files it cannot yield safely, so it says so and keeps the hold.
# A multi-step job MUST use --each or call --yield between its steps (tick1521:g0-train-queued-44min: a single 55-minute
# hold kept the G-0 train waiting). While a train is pending, a hold that goes 20 min without a step boundary is warned
# about every 10 min on stderr and in /var/tmp/build-train/hold-warnings.log (never killed). Knobs:
# BUILD_LOCK_HOLD_WARN_SECS, BUILD_LOCK_HOLD_WARN_EVERY, BUILD_LOCK_HOLD_WARN_LOG, BUILD_LOCK_WATCH_SECS.
# `--each`: run each argument with `bash -c`, in order, yielding between them; every job runs; the exit status is
# the first non-zero one (0 if all succeed).
#
# A train is waiting while $BUILD_TRAIN_PENDING holds "<pid> <train-id>" and /proc/<pid> exists. A stale
# file (the train's process is gone) is ignored, never deleted. Nesting: `build-lock.sh <cmd>` started inside a held
# job (fd 9 is the lock file and fd 9, or the fd-8 anchor, carries the hold, proven from fdinfo; an older version's hold
# counts too) runs the command directly and takes no slot, so it can never wait on its own parent. A bare `flock <lock>`
# inside a job still deadlocks, and so does an OLDER build-lock.sh or check-vector-security-suites.sh run inside a
# two-slot hold (both take the lock exclusively on top of this job's shared hold): the hold watchdog names such a waiter
# (NESTED LOCK WAIT, on stderr and in the warn log) but cannot free it. Take the hold and every --yield with the same copy.
#
# Released when the command ends (tick0810_crit:cargo-lock-held-by-orphan-daemons). A process the command leaves
# running (a test daemon, say) inherits fds 6-9, the SAME open files as the wrapper's, so without an explicit unlock that
# process keeps the lock after the job is gone (17 h on 2026-09-25). So the wrapper does not exec the command: it runs
# it as a child, waits, and then unlocks; an unlock through any copy of an open file frees the lock for all of them.
# TERM and HUP to the wrapper are passed to the command, and INT is passed as TERM (a background child starts with
# SIGINT ignored). One case it cannot cover: `kill -9` of the wrapper skips the unlock, so the job's processes keep the
# lock until they exit.
# Exit: the command's own exit status · 64 no command (or --yield outside a job) · 1 a lock file could not be opened, a
# lock fd is not the expected file, or flock failed with an error.
set -u
LOCK=${NOSTROMO_CARGO_LOCK:-/tmp/nostromo-cargo.lock}
SLOT1="$LOCK.slot1"
SLOT2="$LOCK.slot2"
PENDING=${BUILD_TRAIN_PENDING:-/var/tmp/build-train/pending}
POLL=${BUILD_LOCK_POLL_SECS:-5}
MEMINFO=${BUILD_LOCK_MEMINFO:-/proc/meminfo}
[ $# -gt 0 ] || { echo "usage: build-lock.sh <command> [args...] | --each '<cmd>'... | --yield" >&2; exit 64; }

num_or() { case ${1:-} in ''|*[!0-9]*) echo "$2" ;; *) echo "$1" ;; esac; }
SLOTS=$(num_or "${BUILD_LOCK_SLOTS:-}" 1)   # installed default ONE slot (operator ruling #80757; XO 2026-10-27)
MIN_GB=$(num_or "${BUILD_LOCK_SLOT2_MIN_GB:-}" 8)
KEEP_GB=$(num_or "${BUILD_LOCK_SLOT2_KEEP_GB:-}" 6)
PROMOTE=$(num_or "${BUILD_LOCK_PROMOTE_SECS:-}" 1800)
QPOLL=${BUILD_LOCK_QUEUE_POLL_SECS:-1}
STALE=$(num_or "${BUILD_LOCK_TICKET_STALE_SECS:-}" 120)
case $QPOLL in ''|*[!0-9.]*) QPOLL=1 ;; esac
CLASS=1
[ "${BUILD_LOCK_PRIORITY:-}" = critical ] && CLASS=0

train_pending() {  # true while the pending file names a live process
  local pid="" _
  [ -r "$PENDING" ] || return 1
  read -r pid _ < "$PENDING" 2>/dev/null   # rc 1 on a last line without "\n", but pid is still set
  case $pid in ''|*[!0-9]*) return 1 ;; esac   # digits only: never /proc/self or a path
  [ -d "/proc/$pid" ]
}

# MemAvailable in kB, or rc 1 when it cannot be read (then slot 2 is refused: fail closed).
mem_kb() {
  local kb
  kb=$(awk '$1 == "MemAvailable:" { print $2; exit }' "$MEMINFO" 2>/dev/null)
  case $kb in ''|*[!0-9]*) return 1 ;; esac
  echo "$kb"
}
mem_at_least_gb() { local kb; kb=$(mem_kb) || return 1; [ "$kb" -ge $(($1 * 1048576)) ]; }
mem_text() { local kb; kb=$(mem_kb) || { echo "unreadable"; return; }; echo "$((kb / 1048576)).$(((kb % 1048576) * 10 / 1048576)) GB"; }

# <pid> has <file> open. A process whose fd table cannot be read (another user's) counts as having it: only a
# readable table with no fd on <file> disproves it.
has_open() {
  local f
  { [ -r "/proc/$1/fd" ] && [ -x "/proc/$1/fd" ]; } || return 0
  for f in /proc/"$1"/fd/*; do [ "$(readlink -f "$f" 2>/dev/null)" = "$2" ] && return 0; done
  return 1
}
# Pids BLOCKED in the kernel on <file>: "->" lines in /proc/locks on its inode (with <mode> WRITE, only exclusive
# waiters: a bare `flock`, the train, an XO job). A line whose waiter provably has no fd on <file> is an inode collision
# on another filesystem and is dropped (the device field cannot be trusted for this: on a btrfs subvolume `stat`
# reports a different device number than /proc/locks prints).
blocked_pids() {
  local ino real pid
  ino=$(stat -c %i "$1" 2>/dev/null) || return 1
  real=$(readlink -f "$1")
  while read -r pid; do
    has_open "$pid" "$real" && echo "$pid"
  done < <(awk -v m="${2:-}" -v k=":${ino}\$" '$2 == "->" && (m == "" || $5 == m) && $7 ~ k { print $6 }' /proc/locks 2>/dev/null)
  return 0
}
blocked_on() { [ -n "$(blocked_pids "$@")" ]; }
exclusive_waiter() { blocked_on "$LOCK" WRITE; }

# --- The ticket queue (lock fairness, XO 2026-10-13; adversary panel wf_a626fdb1-0d8) ---------------------------------
# Without it every waiter re-polls the slots and whoever polls at the release wins (jchainL waited 91 min for one step
# while 11 waiters raced). A waiter now writes an empty ticket <class>.<enqueue_ns>.<pid>.<starttime> into $LOCK.queue/
# and only the HEAD of the live queue tries for a slot: class 0 (BUILD_LOCK_PRIORITY=critical) before class 1, then
# arrival order. A class-1 ticket older than BUILD_LOCK_PROMOTE_SECS (1800) counts as class 0, so a normal job is never
# starved. A ticket is live while /proc/<pid>/stat exists with the same start time (field 22): a crashed or `kill -9`ed
# waiter's ticket, or one whose pid was reused, is skipped (and removed when this user may). The lock files, fds and the
# shared/exclusive protocol are unchanged, so a job under an older copy is still respected (it competes at the flock
# level, as before). If the queue cannot be used at all (no dir, not writable, unreadable /proc), the waiter falls back
# to the old race: the queue may order jobs, it never stops one (CLAUDE.md §34).
QUEUE="$LOCK.queue"
TICKET=""
proc_start() {  # proc_start <pid>: its start time (stat field 22; read after the last ')' so a comm with spaces is safe)
  local s
  s=$(cat "/proc/$1/stat" 2>/dev/null) || return 1
  s=${s##*) }
  # shellcheck disable=SC2086  # split the remaining stat fields on purpose
  set -- $s
  [ -n "${20:-}" ] || return 1
  echo "${20}"
}
enqueue() {
  [ -n "$TICKET" ] && [ -e "$TICKET" ] && return 0
  TICKET=""
  if [ ! -d "$QUEUE" ]; then mkdir "$QUEUE" 2>/dev/null && chmod 1777 "$QUEUE" 2>/dev/null; fi
  { [ -d "$QUEUE" ] && [ -w "$QUEUE" ]; } || return 0
  local st
  st=$(proc_start "$$") || return 0
  TICKET="$QUEUE/$CLASS.$(date +%s%N).$$.$st"
  : > "$TICKET" 2>/dev/null || TICKET=""
  return 0
}
dequeue() { [ -n "$TICKET" ] && rm -f "$TICKET" 2>/dev/null; TICKET=""; return 0; }
# A waiter touches its ticket on every pass of every wait loop; a ticket untouched for BUILD_LOCK_TICKET_STALE_SECS
# (120) is skipped like a dead one, so a waiter that is alive but stuck (stopped, hung) cannot block the queue.
heartbeat() { [ -n "$TICKET" ] && touch "$TICKET" 2>/dev/null; return 0; }
queue_head() {  # the basename of the first live ticket, by (effective class, enqueue time, pid); nothing if none
  local now f b c ns pid st eff key best="" bestkey=""
  now=$(date +%s%N)
  for f in "$QUEUE"/*.*.*.*; do
    [ -e "$f" ] || continue
    b=${f##*/}
    IFS=. read -r c ns pid st <<< "$b"
    case "$c" in 0|1) ;; *) continue ;; esac
    case "$ns$pid$st" in ''|*[!0-9]*) continue ;; esac
    if [ "$(proc_start "$pid")" != "$st" ]; then rm -f "$f" 2>/dev/null; continue; fi
    [ $(( $(date +%s) - $(stat -c %Y "$f" 2>/dev/null || echo 0) )) -lt "$STALE" ] || continue
    eff=$c
    # A promoted normal ranks from the moment it became critical (enqueue + PROMOTE), so a critical that was already
    # waiting stays ahead of it; starvation is still bounded by PROMOTE plus the criticals queued before it.
    if [ "$c" -eq 1 ] && [ $(( (now - ns) / 1000000000 )) -ge "$PROMOTE" ]; then eff=0 ns=$(( ns + PROMOTE * 1000000000 )); fi
    key=$(printf '%d.%020d.%010d' "$eff" "$ns" "$pid")
    if [ -z "$bestkey" ] || [[ "$key" < "$bestkey" ]]; then bestkey=$key best=$b; fi
  done
  echo "$best"
}
my_turn() {  # no usable ticket (the queue is unavailable) = the old race; else: is this ticket the head?
  [ -n "$TICKET" ] || return 0
  [ "$(queue_head)" = "${TICKET##*/}" ]
}
queue_waiting_other() { local h; h=$(queue_head); [ -n "$h" ] && [ "$h" != "${TICKET##*/}" ]; }
# Another job is queued for the lock or a slot (tick0810_crit part 2): bare-flock lanes and build-lock.sh lanes alike,
# and a lane waiting in the ticket queue (it sleeps between its turns, off the kernel queue).
lane_waiting() { blocked_on "$LOCK" || blocked_on "$SLOT1" || blocked_on "$SLOT2" || queue_waiting_other; }
lock_held_by_other() { local ino; ino=$(stat -c %i "$LOCK" 2>/dev/null) && grep -qE "^[0-9]+: FLOCK .*:${ino} " /proc/locks; }
# The mode (READ or WRITE) of the flock lock that fd <n> of THIS process carries (its own open file's lock, from
# fdinfo; no flock call), or nothing. READ = a two-slot hold; WRITE = an exclusive hold (an older build-lock.sh).
fd_lock_mode() { sed -n 's/^lock:.*FLOCK  *ADVISORY  *\([A-Z][A-Z]*\) .*/\1/p' "/proc/$BASHPID/fdinfo/$1" 2>/dev/null | head -1; }
fd_locked() { [ -n "$(fd_lock_mode "$1")" ]; }
fd_is() { [ "$(readlink -f "/proc/$BASHPID/fd/$1" 2>/dev/null)" = "$(readlink -f "$2")" ]; }
# fds 6-9 are this generation's: slot 1, slot 2, the lock, the lock (a job may reuse 6-8 for its own files).
fds_ok() { fd_is 6 "$SLOT1" && fd_is 7 "$SLOT2" && fd_is 8 "$LOCK" && fd_is 9 "$LOCK"; }
held_slot() { if fd_locked 6; then echo 1; elif fd_locked 7; then echo 2; else echo 0; fi; }
release_all() { flock -u 9 2>/dev/null; flock -u 8 2>/dev/null; flock -u 7 2>/dev/null; flock -u 6 2>/dev/null; return 0; }
# An ancestor of <pid> is this wrapper (the /proc PPid chain, bounded).
is_descendant() {
  local p=$1 n=0 key val rest
  while [ -n "$p" ] && [ "$p" -gt 1 ] && [ "$n" -lt 64 ]; do
    [ "$p" = "$$" ] && return 0
    val=""
    while read -r key val rest; do [ "$key" = "PPid:" ] && break; val=""; done < "/proc/$p/status" 2>/dev/null
    p=$val n=$((n + 1))
  done
  return 1
}

# Take a slot and the lock (shared, fds 9 + 8). Waits while a train is pending or an exclusive locker waits.
# Each flock(1) child is given only the fd it locks, so a wrapper killed while waiting frees its slot at once. flock
# exits 1 on a conflict or a -w timeout; any other status (65 = bad fd) is an error, never a reason to loop.
acquire() {
  local said_t="" said_x="" slot rc
  fds_ok || { echo "build-lock: fds 6-9 are not $SLOT1, $SLOT2 and $LOCK; cannot take the lock" >&2; return 1; }
  while :; do
    enqueue   # on ARRIVAL, before the train / exclusive waits, so arrival order survives them
    while train_pending; do
      [ -n "$said_t" ] || { echo "build-lock: a build train is waiting ($(cat "$PENDING" 2>/dev/null)); letting it go first" >&2; said_t=1; }
      heartbeat; sleep "$POLL"
    done
    while exclusive_waiter; do
      [ -n "$said_x" ] || { echo "build-lock: a job that takes the lock directly (a train or an XO job) is waiting; letting it go first" >&2; said_x=1; }
      heartbeat; sleep "$POLL"
    done
    heartbeat
    if ! my_turn; then sleep "$QPOLL"; continue; fi   # only the head of the ticket queue tries for a slot
    slot=""
    flock -n 6 7<&- 8<&- 9<&-; rc=$?
    [ "$rc" -eq 0 ] && slot=1
    if [ -z "$slot" ] && [ "$rc" -eq 1 ] && [ "$SLOTS" -ge 2 ] && ! train_pending && mem_at_least_gb "$MIN_GB"; then
      flock -n 7 6<&- 8<&- 9<&-; rc=$?
      [ "$rc" -eq 0 ] && slot=2
    fi
    if [ -z "$slot" ] && [ "$rc" -eq 1 ]; then
      flock -w "$POLL" 6 7<&- 8<&- 9<&-; rc=$?   # queue for slot 1 (visible in /proc/locks), then re-check the gates
      [ "$rc" -eq 0 ] && slot=1
    fi
    [ "$rc" -le 1 ] || { echo "build-lock: flock failed (exit $rc) taking a slot" >&2; release_all; dequeue; return 1; }
    [ -n "$slot" ] || continue
    if train_pending || exclusive_waiter; then release_all; continue; fi   # it queued while we took the slot
    # A higher-priority ticket became the head while this one was blocked in `flock -w` (the kernel woke it straight
    # into the slot): hand the slot back so the head takes it.
    if ! my_turn; then release_all; continue; fi
    flock -s 9 6<&- 7<&- 8<&- || { release_all; dequeue; return 1; }
    flock -s 8 6<&- 7<&- 9<&- || { release_all; dequeue; return 1; }
    if train_pending; then release_all; continue; fi   # a train queued while we were blocked: hand the lock straight back
    [ "$slot" = 2 ] && echo "build-lock: slot 2 (MemAvailable $(mem_text) >= ${MIN_GB} GB, no train pending)" >&2
    dequeue   # holding: the next ticket becomes the head
    NOSTROMO_BUILD_LOCK_SLOT=$slot
    export NOSTROMO_BUILD_LOCK_SLOT
    return 0
  done
}

# Between two jobs of one hold: give the hold to a waiting train or job (or give slot 2 back when memory is low),
# then take it back. With nobody waiting and memory fine, keep the hold.
yield_between() {
  if [ "$(held_slot)" = 2 ] && ! mem_at_least_gb "$KEEP_GB"; then
    echo "build-lock: slot 2: MemAvailable $(mem_text) < ${KEEP_GB} GB; giving slot 2 back and queueing again" >&2
    release_all
    acquire; return
  fi
  if train_pending; then
    echo "build-lock: a build train is waiting ($(cat "$PENDING" 2>/dev/null)); yielding between jobs" >&2
    release_all
    acquire; return
  fi
  lane_waiting || return 0
  echo "build-lock: another job is waiting for the lock; yielding between jobs" >&2
  release_all
  # Let a woken waiter take it, rather than re-taking at once; give up waiting after BUILD_LOCK_HANDOFF_SECS.
  local wait_s=${BUILD_LOCK_HANDOFF_SECS:-5}
  case $wait_s in ''|*[!0-9]*) wait_s=5 ;; esac   # whole seconds only: bash arithmetic has no fractions
  local deadline=$((SECONDS + wait_s))
  until ! lane_waiting || [ "$SECONDS" -ge "$deadline" ]; do sleep 0.05; done
  acquire
}

# --yield inside a hold taken by an OLDER build-lock.sh (fd 9 held EXCLUSIVELY, no slot fds): yield the way that
# version did, on fd 9 alone. This is the install moment: a chain already running under the old wrapper calls the newly
# installed one for its --yield.
legacy_yield() {
  if train_pending; then
    echo "build-lock: a build train is waiting ($(cat "$PENDING" 2>/dev/null)); yielding between jobs (an older exclusive hold)" >&2
    flock -u 9
  elif blocked_on "$LOCK"; then
    echo "build-lock: another job is waiting for the lock; yielding between jobs (an older exclusive hold)" >&2
    flock -u 9
    local wait_s=${BUILD_LOCK_HANDOFF_SECS:-5}
    case $wait_s in ''|*[!0-9]*) wait_s=5 ;; esac
    local deadline=$((SECONDS + wait_s))
    until lock_held_by_other || [ "$SECONDS" -ge "$deadline" ]; do sleep 0.05; done
  else
    return 0
  fi
  local rc
  while :; do
    while train_pending; do sleep "$POLL"; done
    flock 9 6<&- 7<&- 8<&-; rc=$?
    [ "$rc" -eq 0 ] || { echo "build-lock: flock failed (exit $rc) retaking the lock" >&2; return 1; }
    train_pending || return 0
    flock -u 9   # a train queued while we were blocked: hand the lock straight back
  done
}

# The hold this process inherited: fd 9 is the lock file and carries a lock (fdinfo), or the fd-8 anchor does (a probe
# such as `flock -n 9` drops fd 9's shared lock, and a job may close fd 9; the anchor still holds). The lock of that
# exact inherited open file is the proof, so no marker is needed: this also covers a hold taken by an older
# build-lock.sh (fd 9 only, no marker).
inherited_hold() {
  { fd_is 9 "$LOCK" && fd_locked 9; } || { fd_is 8 "$LOCK" && fd_locked 8; }
}

# --yield runs BEFORE any fd is (re)opened below: it must act on the fds the job INHERITED (the chain's own hold).
# Opening the files again would give new open file descriptions, so `flock -u` would release nothing and the retake
# would then block on the chain's own lock forever. Which way to yield is decided by the MODE of the inherited lock, not by
# which fds are open (a job may reuse fds 6-8 for its own files).
if [ "$1" = --yield ]; then
  fd_is 9 "$LOCK" || { echo "build-lock: --yield must run inside a build-lock.sh job (fd 9 is not $LOCK)" >&2; exit 64; }
  # Every --yield call is a step boundary for the holder's hold watchdog (tick1521), whether or not it yields.
  [ -n "${BUILD_LOCK_YIELD_STAMP:-}" ] && touch "$BUILD_LOCK_YIELD_STAMP" 2>/dev/null
  case $(fd_lock_mode 9) in
    WRITE) legacy_yield; exit $? ;;
  esac
  if ! fds_ok || ! { fd_locked 9 || fd_locked 8; }; then
    echo "build-lock: --yield: this job's fds 6-9 are not a build-lock hold (reused, or no lock); not yielding, nothing released" >&2
    exit 0
  fi
  yield_between; exit $?
fi
each=""
if [ "$1" = --each ]; then
  shift; each=1
  [ $# -gt 0 ] || { echo "usage: build-lock.sh --each '<cmd>' ['<cmd>']..." >&2; exit 64; }
fi

# Every build at -j2 (the OD-07 ruling sizes two slots for two -j2 builds), nested or not: a value the caller set is kept.
: "${CARGO_BUILD_JOBS:=2}"
export CARGO_BUILD_JOBS

# Nested inside a held job: run under the parent's hold, take no slot (a slot wait could be on our own parent).
if inherited_hold; then
  echo "build-lock: already inside a build-lock hold (holder pid ${NOSTROMO_BUILD_LOCK_HOLDER_PID:-? (an older build-lock.sh)}, slot ${NOSTROMO_BUILD_LOCK_SLOT:-?}); running without taking another slot" >&2
  if [ -n "$each" ]; then
    first=0
    for job in "$@"; do bash -c "$job"; rc=$?; [ "$first" -ne 0 ] || first=$rc; done
    exit "$first"
  fi
  "$@"; exit $?
fi

# Open WITHOUT O_CREAT: with fs.protected_regular=2 on sticky /tmp, an O_CREAT open of a lock file owned
# by another user fails with EACCES (that is what flock(1) does). Create each only if it is missing.
for f in "$LOCK" "$SLOT1" "$SLOT2"; do [ -e "$f" ] || : >> "$f"; done
exec 9<"$LOCK" || { echo "build-lock: cannot open $LOCK" >&2; exit 1; }
exec 8<"$LOCK" || { echo "build-lock: cannot open $LOCK" >&2; exit 1; }
exec 6<"$SLOT1" || { echo "build-lock: cannot open $SLOT1" >&2; exit 1; }
exec 7<"$SLOT2" || { echo "build-lock: cannot open $SLOT2" >&2; exit 1; }
# A waiter that is stopped while queued removes its ticket (a kill -9 cannot; the liveness check then skips it).
trap 'dequeue' EXIT
trap 'dequeue; exit 143' TERM
trap 'dequeue; exit 129' HUP
trap 'dequeue; exit 130' INT
acquire || exit 1
NOSTROMO_BUILD_LOCK_HOLDER_PID=$$
export NOSTROMO_BUILD_LOCK_HOLDER_PID
# --- Hold watchdog (tick1521:g0-train-queued-44min) -------------------------------------------------------------
# While a build train is pending, a job that has gone BUILD_LOCK_HOLD_WARN_SECS (default 1200) without a step
# boundary (taking the lock, an --each item starting, or a --yield call) gets one warning per
# BUILD_LOCK_HOLD_WARN_EVERY (default 600) seconds, on stderr and in BUILD_LOCK_HOLD_WARN_LOG. It is never paused or
# killed: the warning only makes the wait visible to the job's owner and the XO.
WARN_AFTER=$(num_or "${BUILD_LOCK_HOLD_WARN_SECS:-}" 1200)
WARN_EVERY=$(num_or "${BUILD_LOCK_HOLD_WARN_EVERY:-}" 600)
WARN_LOG=${BUILD_LOCK_HOLD_WARN_LOG:-/var/tmp/build-train/hold-warnings.log}
WATCH=${BUILD_LOCK_WATCH_SECS:-30}
case $WATCH in ''|*[!0-9.]*) WATCH=30 ;; esac
STAMP=$(mktemp "${TMPDIR:-/tmp}/build-lock-stamp.XXXXXX" 2>/dev/null) || STAMP=""
trap '[ -n "$STAMP" ] && rm -f "$STAMP"; dequeue' EXIT
export BUILD_LOCK_YIELD_STAMP="$STAMP"
boundary_now() { [ -n "$STAMP" ] && touch "$STAMP" 2>/dev/null; last_boundary=$(date +%s); }
hold_check() {  # hold_check <command text>
  train_pending || return 0
  local now since st
  now=$(date +%s)
  st=$( [ -n "$STAMP" ] && stat -c %Y "$STAMP" 2>/dev/null ) || st=0
  [ "${st:-0}" -gt "$last_boundary" ] && last_boundary=$st
  since=$((now - last_boundary))
  [ "$since" -gt "$WARN_AFTER" ] || return 0
  [ $((now - last_warn)) -ge "$WARN_EVERY" ] || return 0
  last_warn=$now
  local msg
  msg="build-lock: HOLD WARNING $(date -Is) holder pid=$$ job pid=$child held ${since}s without a step boundary while a build train waits ($(cat "$PENDING" 2>/dev/null)); command: $1. Split the job with --each, or call build-lock.sh --yield between steps."
  echo "$msg" >&2
  echo "$msg" >> "$WARN_LOG" 2>/dev/null
  return 0
}
last_warn=0
# A process INSIDE this job waiting for the lock EXCLUSIVELY waits on this job's own shared hold, so it can never get it:
# a bare `flock` nested in the job, or an older build-lock.sh (its --yield, or a nested run) or an older
# check-vector-security-suites.sh under a two-slot hold. Named once per waiter, on stderr and in the warn log; never killed.
nested_named=" "
nested_check() {
  local pid msg
  for pid in $(blocked_pids "$LOCK" WRITE); do
    case $nested_named in *" $pid "*) continue ;; esac
    is_descendant "$pid" || continue
    nested_named="$nested_named$pid "
    msg="build-lock: NESTED LOCK WAIT $(date -Is) holder pid=$$: pid $pid ($(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null | cut -c1-160)) inside this job is waiting for the cargo lock exclusively, on this job's own hold, and can never get it. Stop the job; run its --yield and nested steps with the same build-lock.sh that took the hold."
    echo "$msg" >&2
    echo "$msg" >> "$WARN_LOG" 2>/dev/null
  done
  return 0
}
# A stop signal ends the whole job (L6 report, 2026-10-13: Ctrl-C on a queued --each job was ignored between steps).
# With a step running, the signal is forwarded to it (INT as TERM: an async child may ignore INT) and no later step
# starts; with no step running (waiting between --each steps), the job leaves the queue and exits at once.
stop_code=""
# shellcheck disable=SC2329  # stop runs from the traps
stop() {  # stop <signal to forward> <exit code>
  stop_code=$2
  if [ -n "${child:-}" ]; then kill -"$1" "$child" 2>/dev/null; return 0; fi
  dequeue; exit "$2"
}
trap 'stop TERM 143' TERM
trap 'stop HUP 129' HUP
trap 'stop TERM 130' INT
# run_watched <command text> <command…>: run the command as a child (not exec, so the unlock after it runs; `<&0` keeps
# stdin, which bash would otherwise point at /dev/null for a background job), check the hold every $WATCH seconds, and
# return the command's real exit status. On a bash without `wait -n <pid>` (< 5.1) it waits plainly (no watchdog).
run_watched() {
  local text=$1 sp r; shift
  "$@" <&0 &
  child=$!
  if [ "${BASH_VERSINFO[0]}" -gt 5 ] || { [ "${BASH_VERSINFO[0]}" -eq 5 ] && [ "${BASH_VERSINFO[1]}" -ge 1 ]; }; then
    while kill -0 "$child" 2>/dev/null; do
      sleep "$WATCH" 6<&- 7<&- 8<&- 9<&- & sp=$!   # the timer does not need (or keep) the lock
      wait -n "$child" "$sp" 2>/dev/null
      kill "$sp" 2>/dev/null; wait "$sp" 2>/dev/null
      kill -0 "$child" 2>/dev/null && { hold_check "$text"; nested_check; }
    done
  else
    # A trapped signal ends `wait` early while the command may still be running, so wait until it is gone.
    while kill -0 "$child" 2>/dev/null; do wait "$child"; done
  fi
  # The final `wait` returns the real exit status (bash keeps the status of a background job it has already reaped).
  wait "$child"; r=$?
  child=""
  return "$r"
}

boundary_now
if [ -n "$each" ]; then
  n=$# i=0 first=0
  for job in "$@"; do
    i=$((i + 1))
    [ "$i" -eq 1 ] || yield_between || exit 1
    boundary_now
    run_watched "$job" bash -c "$job"; rc=$?
    echo "build-lock: job $i/$n exited $rc" >&2
    if [ -n "$stop_code" ]; then release_all; exit "$stop_code"; fi   # stopped: no later step runs
    [ "$first" -ne 0 ] || first=$rc
  done
  release_all   # a daemon a job left behind shares these open files; free the lock for it too
  exit "$first"
fi

run_watched "$*" "$@"; rc=$?
release_all   # a daemon the command left behind shares these open files; free the lock for it too
exit "${stop_code:-$rc}"
