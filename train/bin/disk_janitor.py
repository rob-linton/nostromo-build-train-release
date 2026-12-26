#!/usr/bin/env python3
"""disk_janitor.py: the one owner of a build host's disk (written 12 Dec 2026).

Why. Until 12 Dec 2026 the only host-wide cleaner was a hand-started shell loop on the fleet box
(/tmp/lane_six/l6-reclaim-loop.sh calling l6-reclaim-idle.sh on the host every 120 s). It died when the fleet box rebooted
at 11:24Z on 11 Dec and nothing restarted it; worker_b then lost about 2,760 GB of free space in 25 hours. Every other
cleaner is a row wiping its own cargo target at its own start when that one target is over its own cap. The operator:
"the build train thinks it is cleaning it up but only cleans up a percentage of it".

The reviewer's five principles, and where each is met here:

  1. "Delete by OWNERSHIP and LIVENESS, never by age alone. A directory is deletable only when no current launcher,
     slot script or service references its path, no process has it as cwd or CARGO_TARGET_DIR or in its cmdline, and
     no row is queued for it. The older families should fall out of that test, not out of a name list."
        gather_references() (the local grep), slot_idle() and the host scripts' scan_procs/hits; _judge() has no
        list of family names to delete.
  2. "Worktrees go through `git worktree remove --force` and `git worktree prune` on their parent clone, never rm."
        do_worktree and do_family in APPLY_SH. A directory git does not know as a worktree is left where it is.
  3. "ONE budget over the whole disk, not per target. Both targets per slot count, and so does everything else. When
     free space is under the floor, clean warm targets in least-recently-used order, idle slots only, until the floor
     is restored (a target of free space above the floor, so it does not flap). A per-row in-flight check stops a
     single row passing its share (a report line plus an exit status the launcher can read; rows are not killed)."
        budget_lines() and _judge() (the operator, 13 Dec 2026: "disk space should be under 50%": cleaning starts
        over 50% used and goes on to 45%, as shares of the size the host reads; least recently used first),
        do_target's own read of free space before every target, row_share_bytes() and ROW_CHECK_SH (--row-check).
  4. "One owner: a user service and timer in the build-train repo, a dry-run list first with a size per path, a log
     line per deletion (JSON lines, with path, bytes, reason, the liveness evidence and UTC time). It never touches a
     running row, a kept-* worktree, the release-cut worktree, or any path named in a HOLD file or in a protect list."
        train/units/train-disk-janitor.{service,timer}, --dry (the default), log_result(), protected_reason().
  5. "The test proves BOTH halves: a fixture tree with a live slot, an idle stale family, an orphan worktree and an
     in-use target; only the right ones go and the live one survives. Planted-fault cases too: with the liveness
     check disabled the test must FAIL."
        train/tests/test_disk_janitor.py and train/tests/disk-janitor-mutants.py.

What goes, by SCOPE, in the order of a pass (docs/DISK-JANITOR.md has the rule for each). Each scope is switched on
by itself (the reviewer's ruling, 13 Dec 2026); the shipped policy has only the first three on:
  reclaim    leftovers a cleaner renamed aside (*.reclaim-<stamp>)
  offload    dead offload keys (~/offload/<key>: 1,836 GB in 309 keys on 13 Dec 2026, which nothing removed)
  gatearm    dead check-arm worktrees (~/gatearm/wt-<PR>-par: 525 GB in 467 on 13 Dec 2026)
  worktrees  orphan row worktrees of idle slots
  owners     stale families and evidence folders: listed; one goes only when the allow file names it
  budget     warm targets of idle slots, only over the budget. It replaces l6-reclaim-loop
  tmp        dead entries of the host's /tmp and /var/tmp (207,087 entries in /tmp on 13 Dec 2026)
Kept worktrees (remote-wt/kept-*) are counted as their own family and never removed.

How it runs. On the fleet box, one pass per run (the timer starts it every 10 minutes):
  1. the temp-folder names live scripts use are read here (tmp_keep_names);
  2. one read-only inventory script goes to the host over the train's own ssh route (trainlib.ssh_host, which is
     rr/ssh-interim.sh) and prints JSON lines: free and total bytes, every top-level folder, every slot's lock (read
     twice, once each side of the /proc scan), the processes that name each folder, targets, worktrees, leftovers,
     offload keys, a count of each temp folder's dead entries, and sizes;
  3. the local grep (principle 1), the store's row list, the picker's ledger and the offload locks are read;
  4. plan(inventory, config, references) decides. It is a pure function;
  5. --apply sends a second script that holds only the planned actions. Each action is checked again on the host,
     immediately before it acts.

Modes: --dry (the default) prints the list and writes nothing, on the host or here. --apply acts, appends one JSON line
per action to <STATE>/disk-janitor.jsonl, writes <STATE>/disk-janitor.last and emits a janitor.pass event, on every
pass, including a pass that does nothing or is skipped. <STATE>/DISK-JANITOR-OFF present = an apply pass does nothing.

Policy is the DEFAULTS block below; <STATE>/disk-janitor.conf overrides it ("key = value" lines). Full text:
docs/DISK-JANITOR.md.

usage: disk_janitor.py [--dry | --apply] [--scope reclaim,offload,gatearm,worktrees,owners,budget,tmp | all] [--host H]
                       [--verbose] [--all-sizes] [--measure-budget S] [--json]
       disk_janitor.py --row-check SLOT [--host H]      exit 0 within its share, 3 over it, 4 not known
       disk_janitor.py --print-inventory-script | --print-row-check SLOT     the text that would be sent; sends nothing
"""
import argparse
import fcntl
import fnmatch
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import trainlib as T   # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GB = 1_000_000_000      # the store and the watchdog's DISK rule count 10^9 bytes (rowscan: f_bavail * f_frsize / 1e9)

# ---------------------------------------------------------------- policy (override: <STATE>/disk-janitor.conf)
SCOPES = ("reclaim", "offload", "gatearm", "worktrees", "owners", "budget", "tmp")      # the order of a pass
DEFAULTS = {
    "host_root": "/home/builduser",
    # The scopes that are ON. Each kind of deleting is one scope with its own list (the reviewer's ruling, 13 Dec 2026).
    # Shipped: only the three whose things are dead by construction. --scope on the command line overrides this.
    #   reclaim   leftovers a cleaner renamed aside (*.reclaim-<stamp>)
    #   offload   dead offload keys (~/offload/<key>)
    #   gatearm   dead check-arm worktrees (~/gatearm/wt-<PR>-par)
    #   worktrees orphan row worktrees of idle slots (review_lane-<slot>/remote-wt/<sha>-<time>)
    #   owners    stale families and evidence folders: LISTED; one goes only when the allow file names it
    #   budget    warm targets of idle slots, over 50% used. It REPLACES l6-reclaim-loop: enable it the day that loop stops
    #   tmp       dead entries of the host's /tmp and /var/tmp
    "scopes": "reclaim offload gatearm",
    # a slot is a top-level folder of this shape (group 1 = the slot name) WITH its lock file locks/BUILD-VM-IN-USE-<SLOT>.lock
    "slot_dir_re": r"^review_lane-([0-9a-z]{1,2})$",
    "slot_dir_fmt": "review_lane-{slot}",
    # ONE budget over the whole disk, as shares of the file system's size read from the host. The operator, 13 Dec
    # 2026: "disk space should be under 50%". Cleaning warm targets starts when more than start_used_pct is used and
    # goes on until restore_used_pct is used, so one pass does not undo the next.
    "start_used_pct": 50,
    "restore_used_pct": 45,
    # the load ceiling of the old script (observer, 8 Dec 2026): no du and no delete while load1 is at or over it...
    "load_max": 80,
    # ...except that once this share of the disk is used a delete goes ahead whatever the load (100 = never). 12 Dec
    # 2026: the old loop logged a load skip on 394 of its 931 worker_b passes. 85% used is about where the watchdog's
    # DISK alert opens by level (1,200 GB free of 7,935).
    "urgent_used_pct": 85,
    # Pacing (the reviewer, 13 Dec 2026). Load is not I/O: the first hand pass was skipped at load1 100.79 with the disk
    # at 73%. The scopes reclaim, offload and gatearm act at ANY load. What slows a pass is real I/O pressure: before
    # each action the host reads "some avg10" of io_pressure_file; over io_brake_avg10 it waits io_brake_sleep_s and
    # reads again; a brake that has not cleared in io_brake_max_s ends the pass. If that file cannot be read there is no
    # brake, and the load ceiling then holds for EVERY action of that pass (fail closed). The ceiling stays as it was
    # for the budget scope and for all measuring (du).
    "io_pressure_file": "/proc/pressure/io",
    "io_brake_avg10": 30,
    "io_brake_sleep_s": 60,
    "io_brake_max_s": 600,
    "scheduler_file": "",          # "" = /sys/block/<the disk under host_root>/queue/scheduler; a path here is for tests
    "row_limit_s": 21600,          # a row cannot run longer than this
    "worktree_grace_s": 600,       # an orphan worktree is older than the row limit plus this
    "stale_days": 7,               # a stale family has had no file activity for this long (read to depth 3)
    "min_target_gb": 1,            # a target measured smaller than this is not worth a cold build
    # a slot's guest target (GUEST_TARGET) goes only when nothing was written in it for this many hours, and then before every other
    # warm target (the observer, 25 Dec 2026: four of them, 183 GiB, had no write for 33 h). 0 = like any other target.
    "guest_idle_h": 0,
    # 1 = an idle slot's target first loses only OUR OWN crates (every row builds those again anyway) and keeps the outside crates; it goes
    # whole only when no unstripped one is left, or past urgent_used_pct. A296, 26 Dec 2026: 59 of a folder's 82 GB were ours. 0 = whole, as before.
    "strip_own": 0,
    "max_actions": 200,            # actions in one pass, at most (the pass also stops starting them at apply_budget_s)
    # offload keys (~/offload/<key>/{wt,target,tmp,out}, written by the product repo's scripts/buildtrain/offload/
    # offload.sh): nothing removes them. A key no process names, untouched at its top level for offload_idle_h, goes on
    # every pass whatever the budget. offload.sh holds /tmp/offload-<key>.lock on the fleet box for a whole run.
    "offload_dir": "offload",
    "offload_idle_h": 24,
    "offload_lock_fmt": "/tmp/offload-{key}.lock",
    "offload_protect": "l3*",      # key names or prefixes ending in *: lane 3's keys stay until lane 3 answers (13 Dec 2026)
    # worktree folders: each entry a git worktree of ~/sample_project that one check arm made (wt-<PR>-par) and, since 9 Dec
    # 2026, removes only on a normal end. Dead after gatearm_idle_h untouched, with no process inside, no arm unit for
    # its PR active here (arm_units) and no armed-<PR>-* marker under arm_marker_s old in rr/guest-state.
    "containers": "gatearm",
    "gatearm_idle_h": 4,           # was 24 until 24 Dec 2026 (observer, 23:09 AEDT): 407 folders held 478 GiB, 331 of them over 4 h old
    "arm_units": "l6-guestarm-* l6-aa-* l6-arm-*",
    "arm_marker_s": 600,
    # folders with no reader in the code: always LISTED for their owner with a size; one goes only when the allow file names it
    # REUSE-HOLD (lane 6, live since 13:19Z on 12 Dec 2026): ~/review_lane/raw/reuse-hold/<main row tag>.hold keeps a slot's
    # target for the int whole suite to reuse. A live hold makes its slot "in use"; no hold lives past the cap.
    "reuse_hold_dir": "review_lane/raw/reuse-hold",
    "reuse_hold_cap_h": 12,
    "ask_owner": "rampg-evidence review_lane/raw review_lane/lab-deb review_lane/l1-lk review_lane/*.ec2b1-snapshot",
    # the host's temp folders: an entry the host user owns, not changed for tmp_idle_h, that no process has as cwd, as
    # an open file, as a bound socket or as a mount, goes on every pass, tmp_batch at most in one pass. /dev/shm never.
    "tmp_dirs": "/tmp /var/tmp",
    "tmp_idle_h": 24,
    "tmp_batch": 20000,
    "tmp_keep": "l6-rampg* l6-arm_worker-* l6cap* l6-rampg-fresh.* eic-* systemd-private-* ssh-*",
    "du_timeout_s": 120,           # one du, alone, at idle priority
    "find_timeout_s": 60,
    "measure_budget_s": 120,       # all the du of one inventory; what is not measured in time reads "size unknown"
    "inventory_timeout_s": 300,
    "apply_budget_s": 540,         # the host stops starting actions after this; a delete cut short goes first next pass
    "apply_timeout_s": 620,
    "store_stale_s": 600,          # the store's row list older than this is not trusted: no target or worktree goes
    "pick_recent_s": 600,          # a slot the launcher picked this recently has a row on its way (rr/slotpick-recent.txt)
    "release_protect_days": 30,    # a worktree at the commit of a release row launched this recently is never removed
    "row_share_gb": 0,             # one row's share of the disk for BOTH its targets; 0 = work it out (row_share_bytes)
    "other_reserve_gb": 500,       # clones, worktrees, logs and the rest, left out of the rows' shares
    "never_top": "locks review_lane train-v3 sample_project",     # top-level folders that are never a candidate
    "never_patterns": r"(^|/)kept- cut release",              # regexes on the path below the host root: never touched
    "other_cleaner_units": "l6-reclaim-loop.service",         # never two cleaners: an apply pass stands back from these
    "other_cleaner_re": "l6-reclaim-(loop|idle)|i2-idle-clean|diskpass",
}
SAFE_NAME = re.compile(r"^[A-Za-z0-9._@+=-]+$")
SAFE_PATH = re.compile(r"^/[A-Za-z0-9._@+=/-]+$")
ROW_WT = re.compile(r"^([0-9a-f]{40})-([0-9]{9,11})$")
RECLAIM = re.compile(r"\.reclaim-[0-9]{8}T[0-9]{6}Z$")
TARGET_PREFIX = "remote-target-"
GUEST_TARGET = "remote-target-guest"
ACTION_KIND = {"delete-leftover": "reclaim", "remove-offload": "offload", "remove-gatearm": "cwt", "remove-worktree": "worktree",
               "remove-family": "family", "clean-target": "target", "strip-target": "strip", "clean-tmp": "tmp"}
STRIP_SHARE = 0.6      # the part of a target planned as freed by a strip (measured 0.70 to 0.73 on three, 26 Dec 2026); the host reads free space again
ANY_LOAD = ("reclaim", "offload", "gatearm")      # these act at any load; the IO-BRAKE paces them
SCOPE_OF = {"delete-leftover": "reclaim", "remove-offload": "offload", "remove-gatearm": "gatearm", "remove-worktree": "worktrees",
            "remove-family": "owners", "needs-owner-confirmation": "owners", "clean-target": "budget", "strip-target": "budget", "clean-tmp": "tmp"}
GATEARM_PR = re.compile(r"^wt-(\d{4,6})(?:-par)?$")
NEVER_TMP = ("/", "/dev", "/dev/shm", "/proc", "/sys", "/run", "/home")


def state_path(name):
    return os.path.join(T.STATE, name)


def load_config(path=None, base=None):
    """DEFAULTS, then the "key = value" lines of <STATE>/disk-janitor.conf ('#' starts a comment). A key that is not in
    DEFAULTS, or a value of the wrong kind, is ignored and named in config["_ignored"]: a typing slip never loosens
    the policy by accident. -> dict."""
    cfg = dict(base or DEFAULTS)
    cfg["_ignored"] = []
    try:
        lines = open(path or state_path("disk-janitor.conf"), errors="replace").read().splitlines()
    except OSError:
        return cfg
    for line in lines:
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        k, sep, v = line.partition("=")
        k, v = k.strip(), v.strip()
        if not sep or k not in DEFAULTS:
            cfg["_ignored"].append(line)
            continue
        try:
            cfg[k] = type(DEFAULTS[k])(v) if not isinstance(DEFAULTS[k], str) else v
        except ValueError:
            cfg["_ignored"].append(line)
    return cfg


def scopes_on(cfg):
    """The enabled scopes, in the order of a pass. "all" = every scope. A word that is no scope is refused, not skipped."""
    words = (cfg.get("scopes") or "").replace(",", " ").split()
    if "all" in words:
        return list(SCOPES)
    bad = [w for w in words if w not in SCOPES]
    if bad:
        raise ValueError("not a scope: %s (the scopes are %s)" % (" ".join(bad), ", ".join(SCOPES)))
    return [x for x in SCOPES if x in words]


def load_list(path):
    """A protect or allow file: one path or pattern a line, '#' comments. Missing file = empty list."""
    try:
        lines = open(path, errors="replace").read().splitlines()
    except OSError:
        return []
    return [x for x in (line.split("#", 1)[0].strip() for line in lines) if x]


# ---------------------------------------------------------------- the host scripts (bash; the host root is a parameter)
# Shared by the three scripts. Nothing here writes. Every script is one function called on its last line with stdin
# closed, so a script cut short in transit runs nothing and no child can read the script's own text from stdin.
COMMON_SH = r'''#!/usr/bin/env bash
# Generated by build-train train/bin/disk_janitor.py. Not a file to edit on the host.
set -u
export LC_ALL=C TZ=UTC
ROOT=@@ROOT@@
LOCKS="$ROOT/locks"
SLOT_RE=@@SLOT_RE@@
LOADMAX=@@LOADMAX@@
CLEANER_RE=@@CLEANER_RE@@
OFFDIR=@@OFFDIR@@
CONTAINERS=@@CONTAINERS@@
CT_AGE=@@CT_AGE@@
SCOPES=@@SCOPES@@
HOLD_DIR="$ROOT/"@@HOLD_REL@@
HOLD_CAP=@@HOLD_CAP@@
H_STATE=dead; H_TARGET=""; H_TAG=""; H_WHY=""; RH=""
DU_T=@@DU_T@@
FIND_T=@@FIND_T@@
RECLAIM_RE='\.reclaim-[0-9]{8}T[0-9]{6}Z$'
ROWWT_RE='^[0-9a-f]{40}-[0-9]{9,11}$'
NAME_RE='^[A-Za-z0-9._@+=-]+$'
IDLE=(nice -n19); command -v ionice >/dev/null 2>&1 && IDLE=(ionice -c3 nice -n19)
TMP_DIRS=@@TMP_DIRS@@
TMP_ALT=@@TMP_ALT@@
TMP_MIN=@@TMP_MIN@@
TMP_CAP=@@TMP_CAP@@
TMP_KEEP_RE=@@TMP_KEEP_RE@@
TM=0; FM=0
declare -A PRUNE=()
J=""; N=null; FREE=""; TOTAL=""; LOAD1=""; LS=""; LL=""; LOCKF=""; GD=""; NEWEST=""; NHIT=0; HITS=""; CLEANERS=""; NSEEN=0; KN=""; INUSE=""
TMP_KEEP_NAMES=""
read -r -d '' TMP_KEEP_NAMES <<'JANITOR_KEEP_NAMES' || true
@@TMP_KEEP_NAMES@@
JANITOR_KEEP_NAMES
P_PID=(); P_KIND=(); P_TEXT=(); P_ALL=""; LAST_SCAN=-100000

jstr() {   # $1 -> J: the text made safe inside a JSON string (printable ASCII only)
  local s=$1
  s=${s//\\/\\\\}; s=${s//\"/\\\"}; s=${s//[!\ -~]/?}
  J=$s
}
num() { if [[ "${1:-}" =~ ^[0-9]+$ ]]; then N=$1; else N=null; fi; }
free_bytes() {   # -> FREE, TOTAL in bytes ("" when unreadable): what a non-root writer can still use, as df shows it
  local a b
  FREE=""; TOTAL=""
  { read -r _ || true; read -r a b || true; } < <(df -B1 --output=size,avail "$ROOT" 2>/dev/null)
  [[ "${a:-}" =~ ^[0-9]+$ ]] && TOTAL=$a
  [[ "${b:-}" =~ ^[0-9]+$ ]] && FREE=$b
}
load_now() { local l; read -r l _ < /proc/loadavg; LOAD1=$l; }
load_ok() { load_now; [ "${LOAD1%.*}" -lt "$LOADMAX" ]; }
lock_of() { LOCKF="$LOCKS/BUILD-VM-IN-USE-${1^^}.lock"; }
lock_state() {   # $1 lock file -> LS = missing | unreadable | idle | busy; LL = its first HOLDER or WAITING line
  local l
  LS=missing; LL=""
  [ -f "$1" ] || return 0
  LS=unreadable
  [ -r "$1" ] || return 0
  LS=idle
  while IFS= read -r l || [ -n "$l" ]; do
    case "$l" in HOLDER*|WAITING*) LS=busy; LL=${l:0:120}; return 0;; esac
  done < "$1"
}
hold_read() {   # $1 a REUSE-HOLD file -> H_STATE = live | dead | unreadable; H_TARGET, H_TAG, H_WHY
                # Lane 6's form (rr/lintcut/gates34-sched.sh g34_reusehold, installed 13:19Z on 12 Dec 2026), one line:
                #   target=<a slot's target> tag=<main row tag> written=<epoch> ttl=<s> cap=<written + 12 h>
                # Live as lane 6's own reclaim helper reads it: before the cap AND (the row's log has no DETACHED-END yet,
                # or its END + ttl is still ahead, or there is no row log and written + ttl is still ahead). The cap is
                # never taken as more than HOLD_CAP after "written". A file that cannot be read or does not parse is NOT
                # taken as "no hold" here: it holds EVERY slot (fail closed) until the file itself is HOLD_CAP old.
  local k line="" t="" tag="" w="" ttl="" cap="" now e lg m
  local -a parts=()
  H_STATE=dead; H_TARGET=""; H_TAG=""; H_WHY=""
  now=$(printf '%(%s)T' -1)
  m=$(stat -c %Y -- "$1" 2>/dev/null); [[ "$m" =~ ^[0-9]+$ ]] || m=$now
  if [ -r "$1" ]; then IFS= read -r line < "$1" || true; fi
  read -r -a parts <<< "$line" || true
  for k in ${parts[@]+"${parts[@]}"}; do
    case "$k" in target=*) t=${k#target=};; tag=*) tag=${k#tag=};; written=*) w=${k#written=};; ttl=*) ttl=${k#ttl=};; cap=*) cap=${k#cap=};; esac
  done
  if ! [[ "$w" =~ ^[0-9]+$ && "$ttl" =~ ^[0-9]+$ && "$cap" =~ ^[0-9]+$ && "$tag" =~ ^[A-Za-z0-9_-]+$ && "$t" == /* ]]; then
    if [ $((now - m)) -lt "$HOLD_CAP" ]; then H_STATE=unreadable; H_WHY="cannot be read or does not parse: every slot is held until the file is $((HOLD_CAP / 3600)) h old"
    else H_WHY="cannot be read or does not parse, and is over $((HOLD_CAP / 3600)) h old"; fi
    return 0
  fi
  H_TARGET=$t; H_TAG=$tag
  [ "$cap" -le $((w + HOLD_CAP)) ] || cap=$((w + HOLD_CAP))
  lg="$ROOT/review_lane/detached/$tag.log"
  if [ "$now" -ge "$cap" ]; then H_WHY="past its $((HOLD_CAP / 3600)) h cap"
  elif [ -f "$lg" ]; then
    e=$(tail -n 3 "$lg" 2>/dev/null | grep -aoE '^DETACHED-END rc=-?[0-9]+ utc=[0-9TZ:-]+' | tail -n 1 | sed 's/.*utc=//')
    if [ -z "$e" ]; then H_STATE=live; H_WHY="its row is running"
    else
      e=$(date -u -d "$e" +%s 2>/dev/null)
      if ! [[ "$e" =~ ^[0-9]+$ ]]; then H_STATE=live; H_WHY="its row's end time could not be read"
      elif [ "$now" -lt $((e + ttl)) ]; then H_STATE=live; H_WHY="its row ended, held $(( (e + ttl - now) / 60 )) min more"
      else H_WHY="expired: its row ended over $ttl s ago"; fi
    fi
  elif [ "$now" -lt $((w + ttl)) ]; then H_STATE=live; H_WHY="its row has not started, held $(( (w + ttl - now) / 60 )) min more"
  else H_WHY="expired: written over $ttl s ago and its row has no log"; fi
}
reuse_held() {   # $1 slot folder -> 0 when a live REUSE-HOLD names a target of this slot, or a hold cannot be read. Sets RH.
  local h
  RH=""
  [ -e "$HOLD_DIR" ] || return 1
  if [ ! -d "$HOLD_DIR" ] || [ ! -r "$HOLD_DIR" ] || [ ! -x "$HOLD_DIR" ]; then RH="REUSE-HOLD: the hold folder cannot be read"; return 0; fi
  for h in "$HOLD_DIR"/*.hold; do
    [ -e "$h" ] || continue
    hold_read "$h"
    case "$H_STATE" in
      unreadable) RH="REUSE-HOLD ${h##*/} $H_WHY"; return 0;;
      live) case "$H_TARGET" in "$1"/*) RH="REUSE-HOLD $H_TAG on ${H_TARGET##*/}: $H_WHY"; return 0;; esac;;
    esac
  done
  return 1
}
slot_lock() {   # $1 slot folder, $2 slot name -> LS and LL as lock_state, and busy too while a live REUSE-HOLD names the slot
  lock_of "$2"; lock_state "$LOCKF"
  [ "$LS" = idle ] || return 0
  if reuse_held "$1"; then LS=busy; LL=${RH:0:160}; fi
}
padd() { P_PID+=("$1"); P_KIND+=("$2"); P_TEXT+=("$3"); P_ALL+="$3"$'\n'; }
scan_procs() {   # every process that names a path under ROOT by its cwd, its command line or its CARGO_TARGET_DIR
                 # (and any command line that says "offload/": offload.sh's own ssh and rsync name a key as ~/offload/<key>).
                 # A cwd or a CARGO_TARGET_DIR that many processes share is kept once, with the first pid.
  local line pid w p c
  local -a args
  local -A seen=()
  P_PID=(); P_KIND=(); P_TEXT=(); P_ALL=""; CLEANERS=""; NSEEN=0; LAST_SCAN=$SECONDS
  while IFS= read -r line; do
    case "$line" in *" /proc/"*" -> "*) ;; *) continue;; esac
    line=${line#* /proc/}; pid=${line%%/*}; w=${line#* -> }
    [ "$pid" = "$$" ] && continue
    case "$w/" in "$ROOT"/*) [ -n "${seen[c$w]:-}" ] || { seen[c$w]=1; padd "$pid" cwd "$w"; };; esac
  done < <(ls -l /proc/[0-9]*/cwd 2>/dev/null)
  for p in /proc/[0-9]*; do
    pid=${p#/proc/}
    [ "$pid" = "$$" ] && continue
    args=()
    { mapfile -d '' -t args < "$p/cmdline"; } 2>/dev/null || continue
    [ "${#args[@]}" -gt 0 ] || continue
    NSEEN=$((NSEEN + 1))
    c="${args[*]}"
    case "$c" in *"$ROOT/"*|*"$OFFDIR/"*) padd "$pid" cmd "$c";; esac
    if [ -n "$CLEANER_RE" ] && [[ "$c" =~ $CLEANER_RE ]]; then CLEANERS+="$pid ${c:0:80}; "; fi
  done
  while IFS= read -r -d '' line; do
    pid=${line#/proc/}; pid=${pid%%/*}; w=${line#*:CARGO_TARGET_DIR=}
    [ "$pid" = "$$" ] && continue
    case "$w/" in "$ROOT"/*) [ -n "${seen[e$w]:-}" ] || { seen[e$w]=1; padd "$pid" env "$w"; };; esac
  done < <(grep -azH '^CARGO_TARGET_DIR=' /proc/[0-9]*/environ 2>/dev/null)
  # open files, each cut to its first two folders under ROOT and kept once (kind fd). They count for a family, an offload
  # key, a leftover and a worktree folder's entry; NOT for a slot, whose own lock and processes are its test.
  while IFS=$'\t' read -r pid w; do
    padd "$pid" fd "$w"
  done < <(ls -l /proc/[0-9]*/fd 2>/dev/null | awk -v root="$ROOT" -v self="$$" '
    /^\/proc\/[0-9]+\/fd:$/ { pid = $0; sub(/^\/proc\//, "", pid); sub(/\/fd:$/, "", pid); next }
    { i = index($0, " -> "); if (!i || pid == self) next
      t = substr($0, i + 4); if (index(t, root "/") != 1) next
      n = split(substr(t, length(root) + 2), a, "/"); r = root "/" a[1] (n > 1 ? "/" a[2] : "")
      if (!(r in s)) { s[r] = 1; print pid "\t" r } }')
}
scan_recent() { [ $((SECONDS - LAST_SCAN)) -lt "$1" ] || scan_procs; }   # a scan no older than $1 seconds
hits() {   # $1 path, $2 all|noself -> NHIT and HITS (the first three as JSON): the scanned processes that name the path
           # or anything under it. noself (a slot's test) leaves out this janitor's own delete of a .reclaim-<stamp>
           # folder, and open files.
  local i t
  NHIT=0; HITS=""
  case "$P_ALL" in *"$1"*) ;; *) return 0;; esac
  for i in "${!P_PID[@]}"; do
    t=${P_TEXT[$i]}
    case "$t" in *"$1"|*"$1"[!A-Za-z0-9._-]*) ;; *) continue;; esac
    if [ "$2" = noself ] && { [ "${P_KIND[$i]}" = fd ] || [[ "$t" == *"rm -rf --one-file-system -- "*".reclaim-"[0-9]* ]]; }; then continue; fi
    NHIT=$((NHIT + 1))
    if [ "$NHIT" -le 3 ]; then jstr "${t:0:160}"; HITS+="${HITS:+,}[${P_PID[$i]},\"${P_KIND[$i]}\",\"$J\"]"; fi
  done
}
gitdir_of() {   # $1 worktree -> GD: the admin folder its .git FILE names ("" when it has none)
  local l=""
  GD=""
  [ -f "$1/.git" ] && [ ! -L "$1/.git" ] && [ -r "$1/.git" ] || return 0
  IFS= read -r l < "$1/.git" || true
  case "$l" in "gitdir: "*) GD=${l#gitdir: };; esac
  case "$GD" in ""|/*) ;; *) GD="$1/$GD";; esac
}
key_newest() {   # $1 offload key folder -> KN: the newest time of the key folder and its four children ("" = unread)
  local m n
  KN=""
  while read -r m n; do
    [[ "$m" =~ ^[0-9]+$ ]] || continue
    if [ -z "$KN" ] || [ "$m" -gt "$KN" ]; then KN=$m; fi
  done < <(stat -c '%Y %n' -- "$1" "$1/wt" "$1/target" "$1/tmp" "$1/out" 2>/dev/null)
}
tmp_inuse() {   # -> one "<temp folder>/<entry>" a line: every entry a process has (or has something under) as its cwd or as
                # an open file, every entry holding a bound unix socket, every entry that is or holds a mount. One read of
                # /proc for the whole pass; nothing inside any entry is read.
  [ -n "$TMP_ALT" ] || return 0
  { ls -l /proc/[0-9]*/cwd /proc/[0-9]*/fd 2>/dev/null | sed -n 's/.* -> //p'
    awk '{ print $NF }' /proc/net/unix 2>/dev/null
    awk '{ print $2 }' /proc/mounts 2>/dev/null
  } | grep -oE "^($TMP_ALT)/[^/ ]+" | sort -u
}
tmp_candidates() {   # $1 temp folder, $2 list|summary: its entries this user owns that were last changed over TMP_MIN minutes
                     # ago, oldest first, less those in use (INUSE), those on the keep list and those a live script names.
                     # Only the folder itself is read (one lstat an entry): nothing inside an entry.
  find "$1" -mindepth 1 -maxdepth 1 -user "$(id -u)" -mmin "+$TMP_MIN" -printf '%T@ %y %f\n' 2>/dev/null | sort -n |
  awk -v dir="$1" -v keep="$TMP_KEEP_RE" -v mode="$2" -v cap="$TMP_CAP" '
    role == "inuse" { u[$0] = 1; next }
    role == "keep" { k[$0] = 1; next }
    { type = $2; name = substr($0, index($0, " ") + 1); name = substr(name, index(name, " ") + 1)
      if (type == "s" || type == "p" || (type == "f" && tolower(name) ~ /lock/)) { special++; next }      # a socket, a fifo, a lock file
      if (name !~ /^[A-Za-z0-9_@+=-][A-Za-z0-9._@+=-]*$/) { odd++; next }
      if ((dir "/" name) in u) { inuse++; next }
      if ((name in k) || name ~ keep) { kept++; next }
      n++
      if (mode == "list") { if (n <= cap) print name; next }
      if (n <= 10) old = old (n > 1 ? "," : "") "\"" name "\""
      fam = name; gsub(/[0-9]+/, "N", fam); sub(/\.[A-Za-z0-9_]+$/, ".*", fam); f[fam]++ }
    END { if (mode != "summary") exit
      for (i = 0; i < 12; i++) { best = ""; for (x in f) if (best == "" || f[x] > f[best]) best = x
        if (best == "") break
        fams = fams (i ? "," : "") "[\"" best "\"," f[best] "]"; delete f[best] }
      printf "{\"k\":\"tmp\",\"dir\":\"%s\",\"removable\":%d,\"in_use\":%d,\"kept_by_name\":%d,\"odd_names\":%d,\"special\":%d,\"cap\":%d,\"families\":[%s],\"oldest\":[%s]}\n", dir, n, inuse, kept, odd, special, cap, fams, old }
  ' role=inuse <(printf '%s\n' "$INUSE") role=keep <(printf '%s\n' "$TMP_KEEP_NAMES") role=cand -
}
target_times() {   # $1 cargo target -> TM (newest time of its top level), FM (newest time of its */.fingerprint and */deps folders)
  local m n
  TM=0; FM=0
  while read -r m n; do
    [[ "$m" =~ ^[0-9]+$ ]] || continue
    case "$n" in */.fingerprint|"$1"/*/deps) [ "$m" -gt "$FM" ] && FM=$m;; *) [ "$m" -gt "$TM" ] && TM=$m;; esac
  done < <(stat -c '%Y %n' -- "$1" "$1"/* "$1"/.[!.]* "$1"/*/.fingerprint "$1"/*/deps 2>/dev/null)
}
stripped() {   # $1 cargo target, FM read by target_times: 0 = do_strip has been here and nothing was built since
  local m
  [ -f "$1/.janitor-stripped" ] && m=$(stat -c %Y -- "$1/.janitor-stripped" 2>/dev/null) && [[ "$m" =~ ^[0-9]+$ ]] && [ "$m" -ge "$FM" ]
}
scope_on() { [[ " $SCOPES " == *" $1 "* ]]; }
newest() {   # $1 folder -> NEWEST: the newest modification time to depth 3 (epoch), "" when it was not all read
  NEWEST=$( { timeout "$FIND_T" "${IDLE[@]}" find "$1" -maxdepth 3 -printf '%T@\n' 2>/dev/null; echo "rc $?"; } |
            awk '$1 == "rc" { rc = $2; next } { v = int($1); if (v > m) m = v } END { if (rc == 0 && m > 0) print m }')
}
'''

INVENTORY_SH = r'''
WT_AGE=@@WT_AGE@@
STALE_S=@@STALE_S@@
MEASURE_S=@@MEASURE_S@@
FLOOR_FREE_PCT=@@FLOOR_FREE_PCT@@
OFF_AGE=@@OFF_AGE@@
SIZE_TARGETS=@@SIZE_TARGETS@@
SIZE_FAMILIES=@@SIZE_FAMILIES@@
SIZE_KEPT=@@SIZE_KEPT@@
TMP_SIZES=@@TMP_SIZES@@
ASK=@@ASK@@
MSTOP=""

tmp_top() {   # $1 temp folder, dry mode only: the dead entries of the next batch, measured (du, 200 names a call, idle
              # priority) for as long as the measuring budget lasts, and the 30 largest of those measured
  local left=$((MEASURE_S - (SECONDS - T0))) why=""
  [ "$left" -gt 5 ] || why="the measuring budget was used up"
  [ -n "$why" ] || load_ok || why="load1 $LOAD1 at or over the ceiling $LOADMAX"
  if [ -n "$why" ]; then
    printf '{"k":"tmptop","dir":"%s","measured":0,"bytes":0,"top":[],"note":"%s"}\n' "$1" "$why"; return
  fi
  tmp_candidates "$1" list | sed "s|^|$1/|" | timeout "$left" "${IDLE[@]}" xargs -d '\n' -r -n 200 du -sx -B1 -- 2>/dev/null | sort -rn |
    awk -v dir="$1" '{ n++; b += $1; if (n <= 30) { name = $2; sub(/.*\//, "", name); top = top (n > 1 ? "," : "") "[" $1 ",\"" name "\"]" } }
      END { printf "{\"k\":\"tmptop\",\"dir\":\"%s\",\"measured\":%d,\"bytes\":%.0f,\"top\":[%s],\"note\":\"\"}\n", dir, n, b, top }'
}
reclaim_record() {   # $1 a folder a cleaner renamed aside
  local sym=0 m
  [ -d "$1" ] || return 0
  [ -L "$1" ] && sym=1
  m=$(stat -c %Y -- "$1" 2>/dev/null); num "$m"; m=$N
  hits "$1" all
  jstr "$1"
  printf '{"k":"reclaim","path":"%s","mtime":%s,"symlink":%s,"nproc":%s,"procs":[%s]}\n' "$J" "$m" "$sym" "$NHIT" "$HITS"
  if [ "$sym" = 0 ] && [ "$NHIT" = 0 ]; then M_R+=("$1"); fi
}
measure() {   # $1 path: one du, alone, at idle priority, never past the load ceiling or the measuring budget
  local out rc b=null note=ok
  if [ -z "$MSTOP" ] && [ $((SECONDS - T0)) -ge "$MEASURE_S" ]; then MSTOP="measuring budget used up"; fi
  if [ -z "$MSTOP" ] && ! load_ok; then MSTOP="load1 $LOAD1 at or over the ceiling $LOADMAX"; fi
  if [ -n "$MSTOP" ]; then
    note=$MSTOP
  else
    out=$(timeout "$DU_T" "${IDLE[@]}" du -sx -B1 -- "$1" 2>/dev/null); rc=$?
    out=${out%%[!0-9]*}
    if [ "$rc" = 124 ]; then note="du passed ${DU_T} s"
    elif [ -n "$out" ]; then b=$out; [ "$rc" = 0 ] || note="du ended $rc (partial)"
    else note="du ended $rc"; fi
  fi
  jstr "$1"; local jp=$J; jstr "$note"
  printf '{"k":"size","path":"%s","bytes":%s,"note":"%s"}\n' "$jp" "$b" "$J"
}

main() {
  local T0=$SECONDS NOW d name slot t tn w wn m n tm fm idle isslot sym p sall l1 l2 jl line under=0 lm built kind rel pat
  local -a TOP=() M_R=() M_W=() M_T=() M_F=() M_O=() M_C=() M_K=()
  local -A LOCK1=() LOCK2=() LINE2=()
  NOW=$(printf '%(%s)T' -1)
  free_bytes; load_now
  if [ -n "$FREE" ] && [ -n "$TOTAL" ] && [ $((FREE * 100)) -lt $((TOTAL * FLOOR_FREE_PCT)) ]; then under=1; fi
  # the first read of every slot lock, then the process scan, then the second read (the old script's order)
  for d in "$ROOT"/*; do
    [ -d "$d" ] || continue
    name=${d##*/}; TOP+=("$name")
    if [[ "$name" =~ $SLOT_RE ]]; then slot_lock "$d" "${BASH_REMATCH[1]}"; LOCK1[$name]=$LS; fi
  done
  scan_procs
  for name in "${TOP[@]}"; do
    if [[ "$name" =~ $SLOT_RE ]]; then slot_lock "$ROOT/$name" "${BASH_REMATCH[1]}"; LOCK2[$name]=$LS; LINE2[$name]=$LL; fi
  done
  if [ -d "$HOLD_DIR" ] && [ -r "$HOLD_DIR" ] && [ -x "$HOLD_DIR" ]; then
    for t in "$HOLD_DIR"/*.hold; do
      [ -e "$t" ] || continue
      hold_read "$t"
      jstr "${t##*/}"; p=$J; jstr "$H_TARGET"; w=$J; jstr "$H_TAG"; tn=$J; jstr "$H_WHY"
      printf '{"k":"hold","file":"%s","state":"%s","target":"%s","tag":"%s","why":"%s"}\n' "$p" "$H_STATE" "$w" "$tn" "$J"
    done
  elif [ -e "$HOLD_DIR" ]; then
    printf '{"k":"hold","file":"(the folder)","state":"unreadable","target":"","tag":"","why":"the hold folder cannot be read: every slot is held"}\n'
  fi
  jstr "$ROOT"; p=$J; jstr "$CLEANERS"
  num "$FREE"; m=$N; num "$TOTAL"
  printf '{"k":"host","root":"%s","free":%s,"total":%s,"load1":"%s","load_max":%s,"now":%s,"procs_seen":%s,"cleaners":"%s"}\n' \
    "$p" "$m" "$N" "$LOAD1" "$LOADMAX" "$NOW" "$NSEEN" "$J"

  for name in "${TOP[@]}"; do
    d="$ROOT/$name"
    if ! [[ "$name" =~ $NAME_RE ]]; then jstr "$name"; printf '{"k":"odd","name":"%s"}\n' "$J"; continue; fi
    if [[ "$name" =~ $RECLAIM_RE ]]; then reclaim_record "$d"; continue; fi
    sym=0; [ -L "$d" ] && sym=1
    isslot=0; slot=null; l1=null; l2=null; jl=""; lm=null
    if [[ "$name" =~ $SLOT_RE ]]; then
      isslot=1; slot="\"${BASH_REMATCH[1]}\""; l1="\"${LOCK1[$name]:-missing}\""; l2="\"${LOCK2[$name]:-missing}\""
      jstr "${LINE2[$name]:-}"; jl=$J
      lock_of "${BASH_REMATCH[1]}"; m=$(stat -c %Y -- "$LOCKF" 2>/dev/null); num "$m"; lm=$N
    fi
    NEWEST=""      # the offload folder and a worktree folder are read entry by entry below: no walk of their hundreds of trees here
    if [ "$sym" = 0 ] && [ "$name" != "$OFFDIR" ] && [[ " $CONTAINERS " != *" $name "* ]]; then newest "$d"; fi
    num "$NEWEST"; n=$N
    hits "$d" all; sall=$NHIT
    [ "$isslot" = 0 ] || hits "$d" noself      # a slot's test leaves out open files; any other folder's counts them
    printf '{"k":"family","name":"%s","path":"%s","symlink":%s,"newest":%s,"nproc":%s,"procs":[%s],"slot":%s,"lock1":%s,"lock2":%s,"lock_line":"%s","lock_mtime":%s}\n' \
      "$name" "$d" "$sym" "$n" "$NHIT" "$HITS" "$slot" "$l1" "$l2" "$jl" "$lm"
    [ "$sym" = 0 ] || continue
    idle=0
    if [ "$isslot" = 1 ] && [ "${LOCK1[$name]:-}" = idle ] && [ "${LOCK2[$name]:-}" = idle ] && [ "$NHIT" = 0 ]; then idle=1; fi
    if [ "$isslot" = 0 ] || [ "${LOCK1[$name]:-missing}" = missing ]; then
      # not a slot with a lock: sized only when nothing names it and nothing in it changed for the stale period
      if scope_on owners && [ "$NHIT" = 0 ] && [ "$n" != null ] && [ $((NOW - n)) -ge "$STALE_S" ]; then
        if [ "$SIZE_FAMILIES" = all ] || [[ " $SIZE_FAMILIES " == *" $name "* ]]; then M_F+=("$d"); fi
      fi
    fi
    [ "$isslot" = 1 ] || continue
    for t in "$d"/*; do
      tn=${t##*/}
      [[ "$tn" =~ $NAME_RE ]] || continue
      if [[ "$tn" =~ $RECLAIM_RE ]]; then reclaim_record "$t"; continue; fi
      case "$tn" in remote-target-*) ;; *) continue;; esac
      [ -d "$t" ] || continue
      sym=0; [ -L "$t" ] && sym=1
      tm=0; fm=0; st=0
      if [ "$sym" = 0 ]; then target_times "$t"; tm=$TM; fm=$FM; stripped "$t" && st=1; fi
      printf '{"k":"target","dir":"%s","name":"%s","path":"%s","top_mtime":%s,"fp_mtime":%s,"symlink":%s,"stripped":%s}\n' \
        "$name" "$tn" "$t" "$tm" "$fm" "$sym" "$st"
      if [ "$idle" = 1 ] && [ "$sym" = 0 ] && scope_on budget; then
        if [ "$SIZE_TARGETS" = all ] || [ "$under" = 1 ]; then
          [ "$fm" -gt "$tm" ] && tm=$fm
          M_T+=("$tm $t")
        fi
      fi
    done
    if [ -d "$d/remote-wt" ] && [ ! -L "$d/remote-wt" ]; then
      built=0
      while read -r m w; do
        case "$w" in */kept-*.built) [[ "$m" =~ ^[0-9]+$ ]] && [ "$m" -gt "$built" ] && built=$m;; esac
        [ -d "$w" ] || continue
        wn=${w##*/}
        [[ "$wn" =~ $NAME_RE ]] && [[ "$m" =~ ^[0-9]+$ ]] || continue
        sym=0; [ -L "$w" ] && sym=1
        gitdir_of "$w"; jstr "$GD"; p=$J
        NHIT=0; HITS=""
        [ "$sall" = 0 ] || hits "$w" all
        printf '{"k":"worktree","dir":"%s","name":"%s","path":"%s","mtime":%s,"symlink":%s,"gitdir":"%s","nproc":%s,"procs":[%s]}\n' \
          "$name" "$wn" "$w" "$m" "$sym" "$p" "$NHIT" "$HITS"
        if [ "$idle" = 1 ] && [ "$sym" = 0 ] && [ "$NHIT" = 0 ] && [[ "$wn" =~ $ROWWT_RE ]] && [ $((NOW - m)) -gt "$WT_AGE" ]; then
          scope_on worktrees && M_W+=("$w")
        fi
        case "$wn" in kept-*) [ "$idle" = 1 ] && [ "$sym" = 0 ] && [ "$SIZE_KEPT" = 1 ] && M_K+=("$w");; esac
      done < <(stat -c '%Y %n' -- "$d"/remote-wt/* 2>/dev/null)
      printf '{"k":"slotuse","dir":"%s","built":%s}\n' "$name" "$built"
    fi
  done

  # offload keys: ~/offload/<key>/{wt,target,tmp,out}
  d="$ROOT/$OFFDIR"
  if [ -d "$d" ] && [ ! -L "$d" ]; then
    for t in "$d"/*; do
      [ -d "$t" ] || continue
      tn=${t##*/}
      [[ "$tn" =~ $NAME_RE ]] || continue
      if [[ "$tn" =~ $RECLAIM_RE ]]; then reclaim_record "$t"; continue; fi
      sym=0; [ -L "$t" ] && sym=1
      key_newest "$t"; num "$KN"; n=$N
      hits "$OFFDIR/$tn" all
      gitdir_of "$t/wt"; jstr "$GD"
      printf '{"k":"offload","key":"%s","path":"%s","symlink":%s,"newest":%s,"nproc":%s,"procs":[%s],"wt_gitdir":"%s"}\n' \
        "$tn" "$t" "$sym" "$n" "$NHIT" "$HITS" "$J"
      if scope_on offload && [ "$sym" = 0 ] && [ "$NHIT" = 0 ] && [ "$n" != null ] && [ $((NOW - n)) -gt "$OFF_AGE" ]; then M_O+=("$n $t"); fi
    done
  fi

  # worktree folders (~/gatearm): one git worktree of ~/sample_project a PR ever armed (wt-<PR>-par), and cargo targets
  for name in $CONTAINERS; do
    d="$ROOT/$name"
    [ -d "$d" ] && [ ! -L "$d" ] || continue
    while read -r m t; do
      tn=${t##*/}
      [[ "$tn" =~ $NAME_RE ]] && [[ "$m" =~ ^[0-9]+$ ]] && [ -d "$t" ] || continue
      if [[ "$tn" =~ $RECLAIM_RE ]]; then reclaim_record "$t"; continue; fi
      sym=0; [ -L "$t" ] && sym=1
      hits "$t" all
      tm=0; fm=0; p=""; kind=wt
      case "$tn" in
        target-*) kind=target; [ "$sym" = 1 ] || { target_times "$t"; tm=$TM; fm=$FM; };;
        *) gitdir_of "$t"; jstr "$GD"; p=$J;;
      esac
      printf '{"k":"centry","container":"%s","name":"%s","path":"%s","kind":"%s","mtime":%s,"symlink":%s,"gitdir":"%s","top_mtime":%s,"fp_mtime":%s,"nproc":%s,"procs":[%s]}\n' \
        "$name" "$tn" "$t" "$kind" "$m" "$sym" "$p" "$tm" "$fm" "$NHIT" "$HITS"
      [ "$sym" = 0 ] && [ "$NHIT" = 0 ] || continue
      if [ "$kind" = wt ]; then
        if scope_on gatearm && [ -n "$p" ] && [ $((NOW - m)) -gt "$CT_AGE" ]; then M_C+=("$m $t"); fi
      elif scope_on budget && { [ "$SIZE_TARGETS" = all ] || [ "$under" = 1 ]; }; then
        [ "$fm" -gt "$tm" ] && tm=$fm
        M_T+=("$tm $t")
      fi
    done < <(stat -c '%Y %n' -- "$d"/* 2>/dev/null)
  done

  # folders to ask their owner about (ask_owner in the policy): always listed with a size, never removed unasked
  for pat in $ASK; do
    for t in "$ROOT"/$pat; do
      [ -e "$t" ] || continue
      rel=${t#"$ROOT"/}
      [[ "$rel" =~ ^[A-Za-z0-9._@+=/-]+$ ]] || continue
      sym=0; [ -L "$t" ] && sym=1
      m=$(stat -c %Y -- "$t" 2>/dev/null); num "$m"; m=$N
      hits "$t" all
      printf '{"k":"evidence","name":"%s","path":"%s","mtime":%s,"symlink":%s,"nproc":%s,"procs":[%s]}\n' "$rel" "$t" "$m" "$sym" "$NHIT" "$HITS"
      if scope_on owners && [ "$sym" = 0 ] && [ "$NHIT" = 0 ]; then
        if [ "$SIZE_FAMILIES" = all ] || [[ " $SIZE_FAMILIES " == *" ${rel##*/} "* ]]; then M_F+=("$t"); fi
      fi
    done
  done

  # the temp folders: counts and the oldest names only. Nothing inside an entry is read, so no size is given.
  INUSE=$(tmp_inuse)
  for d in $TMP_DIRS; do
    [ -d "$d" ] && [ ! -L "$d" ] || continue
    tmp_candidates "$d" summary
  done

  # sizes, only for the scopes that are on, in the order of a pass: leftovers, offload keys oldest first, worktree-folder
  # entries oldest first, targets least recently used first, then orphan worktrees, families and kept worktrees
  for p in ${M_R[@]+"${M_R[@]}"}; do scope_on reclaim && measure "$p"; done
  if [ "${#M_O[@]}" -gt 0 ]; then
    while read -r m t; do measure "$t"; done < <(printf '%s\n' "${M_O[@]}" | sort -n)
  fi
  if [ "${#M_C[@]}" -gt 0 ]; then
    while read -r m t; do measure "$t"; done < <(printf '%s\n' "${M_C[@]}" | sort -n)
  fi
  if [ "${#M_T[@]}" -gt 0 ]; then
    while read -r m t; do measure "$t"; done < <(printf '%s\n' "${M_T[@]}" | sort -n)
  fi
  for p in ${M_W[@]+"${M_W[@]}"} ${M_F[@]+"${M_F[@]}"} ${M_K[@]+"${M_K[@]}"}; do measure "$p"; done
  if [ "$TMP_SIZES" = 1 ]; then      # dry mode, scope tmp: what the next batch holds, largest first
    for d in $TMP_DIRS; do
      [ -d "$d" ] && [ ! -L "$d" ] && tmp_top "$d"
    done
  fi
  jstr "$MSTOP"
  printf '{"k":"end","secs":%s,"measure_stopped":"%s"}\n' "$((SECONDS - T0))" "$J"
}
main </dev/null
exit 0
'''

APPLY_SH = r'''
GUEST_IDLE_S=@@GUEST_IDLE_S@@
RESTORE_FREE_PCT=@@RESTORE_FREE_PCT@@
URGENT_FREE_PCT=@@URGENT_FREE_PCT@@
OFF_AGE=@@OFF_AGE@@
TMP_RESERVE=@@TMP_RESERVE@@
STALE_S=@@STALE_S@@
APPLY_S=@@APPLY_S@@
NEVER_TOP=@@NEVER_TOP@@
PSI_FILE=@@PSI_FILE@@
BRAKE_AVG10=@@BRAKE_AVG10@@
BRAKE_SLEEP=@@BRAKE_SLEEP@@
BRAKE_MAX=@@BRAKE_MAX@@
SCHED_FILE=@@SCHED_FILE@@
RESULT=skipped; WHY=""; EV=""; TS=""; OVERRIDE=""; PSI=""; PSI_OK=1; BRAKES=0; BRAKED_S=0; END=0

refuse() { RESULT=refused; WHY=$1; }
io_avg10() {   # -> PSI: the "some avg10" of the I/O pressure file; 1 when the file or the number cannot be read
  local l
  PSI=""
  [ -r "$PSI_FILE" ] || return 1
  while IFS= read -r l || [ -n "$l" ]; do
    case "$l" in some\ *avg10=*) l=${l#*avg10=}; PSI=${l%% *}; break;; esac
  done < "$PSI_FILE"
  [[ "$PSI" =~ ^[0-9]+([.][0-9]+)?$ ]] || { PSI=""; return 1; }
}
psi_over() {   # is PSI over the brake line? (hundredths, whole-number arithmetic)
  local i=${PSI%.*} f=0
  [[ "$PSI" == *.* ]] && f=${PSI#*.}
  f=${f}00; f=${f:0:2}
  [ $((10#$i * 100 + 10#$f)) -gt $((BRAKE_AVG10 * 100)) ]
}
io_brake() {   # $1 the action's index. The IO-BRAKE: while I/O pressure is over the line, say so, sleep, read again.
               # 0 = go on. 1 = it has not cleared in BRAKE_MAX seconds (or the pass's time would run out): end the pass.
  local waited=0
  [ "$PSI_OK" = 1 ] || return 0
  while :; do
    if ! io_avg10; then
      PSI_OK=0
      printf '{"k":"note","note":"IO-BRAKE lost: %s can no longer be read; the load ceiling applies to every action from here"}\n' "$PSI_FILE"
      return 0
    fi
    psi_over || return 0
    if [ "$waited" -ge "$BRAKE_MAX" ] || [ $((END - SECONDS)) -lt "$BRAKE_SLEEP" ]; then return 1; fi
    BRAKES=$((BRAKES + 1))
    printf '{"k":"brake","avg10":%s,"index":%s,"line":%s,"waited":%s,"sleep":%s,"utc":"%s"}\n' "$PSI" "$1" "$BRAKE_AVG10" "$waited" "$BRAKE_SLEEP" "$(printf '%(%Y-%m-%dT%H:%M:%SZ)T' -1)"
    sleep "$BRAKE_SLEEP"
    waited=$((waited + (BRAKE_SLEEP > 0 ? BRAKE_SLEEP : 1))); BRAKED_S=$((BRAKED_S + BRAKE_SLEEP))
  done
}
gate_any() {   # for the scopes that act at any load (reclaim, offload, gatearm): the IO-BRAKE is their pacing. Only when
               # the pressure file cannot be read does the load ceiling hold for them too (fail closed).
  [ "$PSI_OK" = 1 ] && return 0
  load_ok
}
io_scheduler() {   # -> DEV, SCHED, IONICE_OK: the disk under ROOT and its active I/O scheduler (the bracketed word of
                   # /sys/block/<disk>/queue/scheduler). ionice -c3 slows a delete only under bfq (or the old cfq).
  local src name link f line
  DEV=unknown; SCHED=unknown; IONICE_OK=false
  f=$SCHED_FILE
  if [ -z "$f" ]; then
    src=$(df --output=source "$ROOT" 2>/dev/null | tail -n 1); name=${src##*/}
    [[ "$name" =~ ^[A-Za-z0-9._-]+$ ]] || return 0
    DEV=$name
    if [ -e "/sys/class/block/$name/partition" ]; then      # a partition (nvme0n1p1, sda1): its disk is the folder above
      link=$(readlink -f "/sys/class/block/$name" 2>/dev/null); link=${link%/*}; DEV=${link##*/}
    fi
    f="/sys/block/$DEV/queue/scheduler"
  else DEV=${f%/queue/scheduler}; DEV=${DEV##*/}; fi
  [[ "$DEV" =~ ^[A-Za-z0-9._-]+$ ]] || DEV=unknown
  [ -r "$f" ] && IFS= read -r line < "$f" || return 0
  case "$line" in *"["*"]"*) line=${line#*[}; SCHED=${line%%]*};; *) SCHED=${line:-unknown};; esac
  [[ "$SCHED" =~ ^[A-Za-z0-9._-]+$ ]] || SCHED=unknown
  case "$SCHED" in bfq|cfq) IONICE_OK=true;; esac
}
gate_load() {   # the load ceiling holds, except past the urgent line (urgent_used_pct of the disk used): there a delete goes
                # ahead whatever the load, and when the load IS at or over the ceiling the action's line says DISK-OVERRIDE
  local u
  if [ -n "$FREE" ] && [ -n "$TOTAL" ] && [ $((FREE * 100)) -lt $((TOTAL * URGENT_FREE_PCT)) ]; then
    load_now
    if [ "${LOAD1%.*}" -ge "$LOADMAX" ]; then
      u=$(( (TOTAL - FREE) * 1000 / TOTAL ))
      [[ "$LOAD1" =~ ^[0-9]+([.][0-9]+)?$ ]] || LOAD1=0
      OVERRIDE=",\"override\":\"DISK-OVERRIDE\",\"used_pct\":$((u / 10)).$((u % 10)),\"load1\":$LOAD1,\"ceiling\":$LOADMAX"
    fi
    return 0
  fi
  load_ok
}
safe() {   # $1 kind, $2 path
  if [ "$1" = tmp ]; then
    case "$2" in /|/dev|/dev/*|/proc|/proc/*|/sys|/sys/*|/run|/run/*|/home|/home/*) return 1;; esac
    [[ " $TMP_DIRS " == *" $2 "* ]]; return
  fi
  set -- "$2"
  case "$1" in "$ROOT"/*) ;; *) return 1;; esac
  case "$1" in *"/../"*|*"/.."|*"/./"*|*"//"*) return 1;; esac
  [[ "$1" =~ ^/[A-Za-z0-9._@+=/-]+$ ]]
}
slot_idle_now() {   # $1 slot folder, $2 slot name: the lock, the process scan, the lock again. 0 = idle. Sets WHY and EV.
  slot_lock "$1" "$2"
  if [ "$LS" != idle ]; then jstr "$LL"; WHY="the slot lock is $LS${LL:+: $LL}"; EV="\"lock\":\"$LS\",\"lock_line\":\"$J\""; return 1; fi
  scan_procs; hits "$1" noself
  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name the slot folder"; EV="\"lock\":\"idle\",\"procs\":[$HITS]"; return 1; fi
  slot_lock "$1" "$2"
  if [ "$LS" != idle ]; then jstr "$LL"; WHY="the slot lock turned $LS during the scan"; EV="\"lock\":\"idle,$LS\",\"lock_line\":\"$J\""; return 1; fi
  EV="\"lock\":\"idle,idle\",\"procs\":0"
  return 0
}
remove_tree() {   # $1 path, $2 seconds allowed: the delete, at idle priority
  local rc
  timeout "$2" "${IDLE[@]}" rm -rf --one-file-system -- "$1" 2>/dev/null; rc=$?
  if [ ! -e "$1" ]; then RESULT=deleted
  elif [ "$rc" = 124 ]; then RESULT=partial; WHY="the delete ran out of time; what is left goes first next pass"
  else RESULT=failed; WHY="rm ended $rc and the path is still there"; fi
}
rename_aside() { [ ! -e "$2" ] && mv -- "$1" "$2"; }

do_reclaim() {   # a folder a cleaner renamed aside and never finished deleting
  local p=$1 n=${1##*/} up=${1%/*}
  [[ "$n" =~ $RECLAIM_RE ]] || { refuse "not a cleaner's own .reclaim-<stamp> name"; return; }
  [ "$up" = "$ROOT" ] || [ "${up%/*}" = "$ROOT" ] || { refuse "not at the top of the host root, of a slot folder or of the offload folder"; return; }
  [ -d "$p" ] && [ ! -L "$p" ] || { WHY="gone, or not a real folder"; return; }
  gate_any || { WHY="I/O pressure cannot be read on this host, so the load ceiling holds: load1 $LOAD1 is at or over $LOADMAX"; return; }
  scan_recent 20; hits "$p" all      # nothing can start using a folder that was renamed aside: a scan of the last 20 s serves
  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name it (a delete may be running)"; EV="\"procs\":[$HITS]"; return; fi
  EV='"procs":0'
  remove_tree "$p" "$2"
}

do_target() {   # one warm cargo target of an idle slot: renamed aside (atomic), then deleted
  local p=$1 n=${1##*/} d=${1%/*} dn slot aside bl rc
  dn=${d##*/}
  if [ "${d%/*}" = "$ROOT" ] && [[ " $CONTAINERS " == *" $dn "* ]]; then      # a cargo target of a worktree folder: no slot, no slot lock
    case "$n" in target-*) ;; *) refuse "not a target-* folder of a worktree folder"; return;; esac
    [[ "$n" =~ $RECLAIM_RE ]] && { refuse "a leftover is not a target"; return; }
    [ -d "$p" ] && [ ! -L "$p" ] || { WHY="gone, or not a real folder"; return; }
    [ -n "$FREE" ] && [ -n "$TOTAL" ] || { WHY="free space could not be read"; return; }
    [ $((FREE * 100)) -lt $((TOTAL * RESTORE_FREE_PCT)) ] || { WHY="free space is back at the restore line: the budget needs no more"; return; }
    gate_load || { WHY="load1 $LOAD1 is at or over the ceiling $LOADMAX"; return; }
    scan_procs; hits "$p" all
    if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name it or hold a file open in it"; EV="\"procs\":[$HITS]"; return; fi
    EV='"procs":0'
    aside="$p.reclaim-$TS"
    rename_aside "$p" "$aside" || { RESULT=failed; WHY="the rename aside failed"; return; }
    remove_tree "$aside" "$2"
    return
  fi
  [ "${d%/*}" = "$ROOT" ] && [[ "$dn" =~ $SLOT_RE ]] || { refuse "not inside a slot folder"; return; }
  slot=${BASH_REMATCH[1]}
  case "$n" in remote-target-*) ;; *) refuse "not a remote-target-* folder"; return;; esac
  [[ "$n" =~ $RECLAIM_RE ]] && { refuse "a leftover is not a target"; return; }
  [ -d "$p" ] && [ ! -L "$p" ] || { WHY="gone, or not a real folder"; return; }
  [ -n "$FREE" ] && [ -n "$TOTAL" ] || { WHY="free space could not be read"; return; }
  [ $((FREE * 100)) -lt $((TOTAL * RESTORE_FREE_PCT)) ] || { WHY="free space is back at the restore line: the budget needs no more"; return; }
  gate_load || { WHY="load1 $LOAD1 is at or over the ceiling $LOADMAX"; return; }
  slot_idle_now "$d" "$slot" || return
  if [ "$n" = remote-target-guest ] && [ "$GUEST_IDLE_S" -gt 0 ]; then      # read again here: a row may have built in it since the plan
    target_times "$p"; [ "$FM" -gt "$TM" ] && TM=$FM
    [ "$TM" -gt 0 ] || { WHY="its last write could not be read"; return; }
    [ $(($(printf '%(%s)T' -1) - TM)) -ge "$GUEST_IDLE_S" ] || { WHY="written since the plan: a guest target goes only after $((GUEST_IDLE_S / 3600)) h with no write"; return; }
  fi
  aside="$p.reclaim-$TS"; bl="$p.buildlock"
  if [ -f "$bl" ] && [ -r "$bl" ]; then
    { if flock -n 9; then rename_aside "$p" "$aside"; rc=$?; else rc=75; fi; } 9<"$bl"
    if [ "$rc" = 75 ]; then WHY="its build lock is held ($bl)"; EV+=",\"buildlock\":\"held\""; return; fi
    EV+=",\"buildlock\":\"free\""
  else
    rename_aside "$p" "$aside"; rc=$?
    EV+=",\"buildlock\":\"none\""
  fi
  [ "$rc" = 0 ] || { RESULT=failed; WHY="the rename aside ended $rc"; return; }
  slot_lock "$d" "$slot"
  if [ "$LS" != idle ] && [ ! -e "$p" ] && mv -- "$aside" "$p"; then
    RESULT=restored; WHY="a row took the slot during the rename: the target was put back"; return
  fi
  remove_tree "$aside" "$2"
}

STRIP_PY=$(cat <<'PY'
# list <target>: the paths (below the target) that belong to OUR crates. move <target> <aside> <build lock>: those on stdin go aside.
# A unit is <name>-<hash>; ours when the first source in its deps/<unit>.d is not in cargo's registry or a git checkout. (cargo's own
# fingerprint files do not tell the two apart.) A unit without a .d file stays. Whatever is missing afterwards, cargo builds again.
import fcntl, os, re, sys, time
mode, t = sys.argv[1], sys.argv[2]
def profiles():
    for a in sorted(os.scandir(t), key=lambda e: e.name):
        if a.is_dir(follow_symlinks=False):
            for q in [a.path] + [b.path for b in os.scandir(a.path) if b.is_dir(follow_symlinks=False)]:
                if os.path.isdir(q + "/deps") and os.path.isdir(q + "/.fingerprint"):
                    yield q
P = list(profiles())
if mode == "list":
    own_n = third_n = 0; out = []
    for q in P:
        own = set(); names = os.listdir(q + "/deps")
        for n in names:
            if n.endswith(".d"):
                with open(q + "/deps/" + n, errors="replace") as f:
                    m = re.search(r"\S+\.rs(?=\s|$)", f.read(65536))
                if m and ("/registry/src/" in m[0] or "/git/checkouts/" in m[0]): third_n += 1
                elif m: own.add(n[:-2]); own_n += 1
        h = {u.rsplit("-", 1)[1] for u in own if re.search(r"-[0-9a-f]{16}$", u)}
        for n in names:
            b = n.split(".")[0]
            if b in own or (b.startswith("lib") and b[3:] in own): out.append(q + "/deps/" + n)
        out += [q + "/.fingerprint/" + n for n in os.listdir(q + "/.fingerprint") if n.rsplit("-", 1)[-1] in h]
        for d in ("examples", "incremental"):
            if os.path.isdir(q + "/" + d): out += [q + "/" + d + "/" + n for n in os.listdir(q + "/" + d)]
        out += [e.path for e in os.scandir(q) if e.is_file(follow_symlinks=False) and not e.name.startswith(".")]     # the finished programs, links into deps
    print("UNITS %d %d" % (own_n, third_n))
    for x in out:
        if "\n" not in x: print(x[len(t) + 1:])
else:
    aside, bl = sys.argv[3], sys.argv[4]; held = []; t0 = time.monotonic()
    for f in [bl] + [q + "/.cargo-lock" for q in P]:       # ours and cargo's own: a build that starts now waits the second this takes
        if os.path.isfile(f):
            held.append(open(f))
            try: fcntl.flock(held[-1], fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError: print("HELD " + f); sys.exit(75)
    dirs = [t] + P + [q + "/" + d for q in P for d in ("deps", ".fingerprint")]
    was = {d: os.stat(d) for d in dirs}
    os.mkdir(aside); n = 0
    for x in sys.stdin.read().split("\n"):
        if not x or x.startswith("/") or ".." in x.split("/"): continue
        try: os.rename(t + "/" + x, aside + "/%d" % n); n += 1
        except FileNotFoundError: pass
    m = t + "/.janitor-stripped"; open(m, "w").close()
    new = max([was[d].st_mtime_ns for d in was if d.endswith(("/deps", "/.fingerprint"))])
    os.utime(m, ns=(new, new))                             # a build after this is newer than the marker
    for d, s in was.items(): os.utime(d, ns=(s.st_atime_ns, s.st_mtime_ns))      # the target keeps its age in the plan's order
    print("MOVED %d %d" % (n, (time.monotonic() - t0) * 1000))
PY
)
do_strip() {   # A296: our own crates out of an idle slot's target; the outside crates, which are slow to build and never change, stay
  local p=$1 n=${1##*/} d=${1%/*} dn slot own list head out rc
  dn=${d##*/}
  [ "${d%/*}" = "$ROOT" ] && [[ "$dn" =~ $SLOT_RE ]] || { refuse "not inside a slot folder"; return; }
  slot=${BASH_REMATCH[1]}
  case "$n" in remote-target-guest) refuse "a guest target is not stripped"; return;; remote-target-*) ;; *) refuse "not a remote-target-* folder"; return;; esac
  [[ "$n" =~ $RECLAIM_RE ]] && { refuse "a leftover is not a target"; return; }
  [ -d "$p" ] && [ ! -L "$p" ] || { WHY="gone, or not a real folder"; return; }
  [ -n "$FREE" ] && [ -n "$TOTAL" ] || { WHY="free space could not be read"; return; }
  [ $((FREE * 100)) -lt $((TOTAL * RESTORE_FREE_PCT)) ] || { WHY="free space is back at the restore line: the budget needs no more"; return; }
  gate_load || { WHY="load1 $LOAD1 is at or over the ceiling $LOADMAX"; return; }
  slot_idle_now "$d" "$slot" || return
  list=$(timeout "$2" "${IDLE[@]}" python3 -I -c "$STRIP_PY" list "$p" 2>/dev/null) || { RESULT=failed; WHY="its units could not be read; nothing was moved"; return; }
  head=${list%%$'\n'*}; list=${list#"$head"}
  [[ "$head" =~ ^UNITS\ ([0-9]+)\ ([0-9]+)$ ]] || { RESULT=failed; WHY="its units could not be read; nothing was moved"; return; }
  EV+=",\"own_units\":${BASH_REMATCH[1]},\"kept_units\":${BASH_REMATCH[2]}"
  slot_lock "$d" "$slot"      # reading took some seconds: is the slot still free
  [ "$LS" = idle ] || { WHY="a row took the slot while its units were read; nothing was moved"; return; }
  own="$p.own.reclaim-$TS"
  out=$(printf '%s\n' "$list" | python3 -I -c "$STRIP_PY" move "$p" "$own" "$p.buildlock" 2>/dev/null); rc=$?
  if [ "$rc" = 75 ]; then WHY="a build holds its lock (${out#HELD })"; return; fi
  [[ "$out" =~ MOVED\ ([0-9]+)\ ([0-9]+)$ ]] && EV+=",\"moved\":${BASH_REMATCH[1]},\"locked_ms\":${BASH_REMATCH[2]}"
  [ "$rc" = 0 ] || { RESULT=failed; WHY="the move ended $rc; what is missing is built again"; }
  [ -d "$own" ] || return
  remove_tree "$own" "$2"
}

do_worktree() {   # an orphan row worktree: through git on its parent clone, never rm
  local p=$1 n=${1##*/} wd=${1%/*} d dn slot common out rc
  d=${wd%/*}; dn=${d##*/}
  [ "${wd##*/}" = remote-wt ] && [ "${d%/*}" = "$ROOT" ] && [[ "$dn" =~ $SLOT_RE ]] || { refuse "not an entry of a slot's remote-wt"; return; }
  slot=${BASH_REMATCH[1]}
  [[ "$n" =~ $ROWWT_RE ]] || { refuse "not a row worktree name (<sha40>-<unixtime>): kept-* and every other name stay"; return; }
  [ -d "$p" ] && [ ! -L "$p" ] || { WHY="gone, or not a real folder"; return; }
  load_ok || { WHY="load1 $LOAD1 is at or over the ceiling $LOADMAX"; return; }
  slot_idle_now "$d" "$slot" || return
  hits "$p" all
  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name the worktree"; EV="\"procs\":[$HITS]"; return; fi
  gitdir_of "$p"
  case "$GD" in */worktrees/*) ;; *) RESULT=failed; WHY="no .git file naming a parent clone: git does not know it as a worktree, so it is left for a hand look"; return;; esac
  common=${GD%/worktrees/*}
  [ -d "$common" ] || { RESULT=failed; WHY="its parent clone ($common) is gone: left for a hand look"; return; }
  out=$(timeout "$2" "${IDLE[@]}" git --git-dir="$common" worktree remove --force "$p" 2>&1 </dev/null); rc=$?
  PRUNE[$common]=1
  jstr "$common"; EV+=",\"clone\":\"$J\""
  if [ ! -e "$p" ]; then RESULT=removed
  else RESULT=failed; WHY="git worktree remove ended $rc: ${out:0:160}"; fi
}

do_family() {   # a stale top-level folder the allow file names: its worktrees through git, then renamed aside and deleted
  local p=$1 n=${1##*/} g wt common out fail="" NOW aside
  [ "${p%/*}" = "$ROOT" ] || { refuse "not a top-level folder of the host root"; return; }
  [[ " $NEVER_TOP " == *" $n "* ]] && { refuse "on the never list"; return; }
  [[ "$n" =~ $RECLAIM_RE ]] && { refuse "a leftover is not a family"; return; }
  [ -d "$p" ] && [ ! -L "$p" ] || { WHY="gone, or not a real folder"; return; }
  if [[ "$n" =~ $SLOT_RE ]]; then
    lock_of "${BASH_REMATCH[1]}"
    [ ! -e "$LOCKF" ] || { refuse "a slot with a lock file is never a stale family"; return; }
  fi
  load_ok || { WHY="load1 $LOAD1 is at or over the ceiling $LOADMAX"; return; }
  scan_procs; hits "$p" all
  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name it"; EV="\"procs\":[$HITS]"; return; fi
  NOW=$(printf '%(%s)T' -1); newest "$p"
  if [ -z "$NEWEST" ] || [ $((NOW - NEWEST)) -lt "$STALE_S" ]; then
    WHY="file activity since the plan, or its newest time could not be read"; EV="\"procs\":0,\"newest\":\"${NEWEST:-unread}\""; return
  fi
  EV="\"procs\":0,\"newest\":$NEWEST"
  while IFS= read -r g; do
    wt=${g%/.git}; gitdir_of "$wt"
    case "$GD" in */worktrees/*) ;; *) continue;; esac
    common=${GD%/worktrees/*}
    [ -d "$common" ] || continue
    out=$(timeout 120 "${IDLE[@]}" git --git-dir="$common" worktree remove --force "$wt" 2>&1 </dev/null) || fail="$wt: ${out:0:120}"
    PRUNE[$common]=1
  done < <(find "$p" -maxdepth 3 -name .git -type f 2>/dev/null)
  if [ -n "$fail" ]; then RESULT=failed; WHY="a worktree inside would not go through git ($fail): nothing else was removed"; return; fi
  aside="$p.reclaim-$TS"
  rename_aside "$p" "$aside" || { RESULT=failed; WHY="the rename aside failed"; return; }
  remove_tree "$aside" "$2"
}

do_offload() {   # a dead offload key: its wt through git when git knows it, then renamed aside and deleted
  local p=$1 n=${1##*/} up=${1%/*} NOW common out rc aside
  [ "$up" = "$ROOT/$OFFDIR" ] || { refuse "not a key folder of ~/$OFFDIR"; return; }
  [[ "$n" =~ $RECLAIM_RE ]] && { refuse "a leftover is not a key"; return; }
  [ -d "$p" ] && [ ! -L "$p" ] || { WHY="gone, or not a real folder"; return; }
  gate_any || { WHY="I/O pressure cannot be read on this host, so the load ceiling holds: load1 $LOAD1 is at or over $LOADMAX"; return; }
  scan_recent 20; hits "$OFFDIR/$n" all      # the pass holds this key's own lock on the fleet box: no new run of it can begin
  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name the key"; EV="\"procs\":[$HITS]"; return; fi
  NOW=$(printf '%(%s)T' -1); key_newest "$p"
  if [ -z "$KN" ] || [ $((NOW - KN)) -le "$OFF_AGE" ]; then
    WHY="the key was written since the plan, or its times could not be read"; EV="\"procs\":0,\"newest\":\"${KN:-unread}\""; return
  fi
  EV="\"procs\":0,\"newest\":$KN"
  gitdir_of "$p/wt"
  case "$GD" in
    */worktrees/*)
      common=${GD%/worktrees/*}
      if [ -d "$common" ]; then
        out=$(timeout 120 "${IDLE[@]}" git --git-dir="$common" worktree remove --force "$p/wt" 2>&1 </dev/null); rc=$?
        PRUNE[$common]=1
        jstr "$common"; EV+=",\"wt\":\"git worktree of $J\""
        if [ -e "$p/wt" ]; then RESULT=failed; WHY="git worktree remove of its wt ended $rc (${out:0:120}): the key is left whole"; return; fi
      else EV+=",\"wt\":\"its clone is gone\""; fi;;
    *) EV+=",\"wt\":\"not a git worktree\"";;
  esac
  aside="$p.reclaim-$TS"
  rename_aside "$p" "$aside" || { RESULT=failed; WHY="the rename aside failed"; return; }
  remove_tree "$aside" "$2"
}

do_cwt() {   # a dead entry of a worktree folder (~/gatearm/wt-<PR>-par): through git on its clone, never rm
  local p=$1 n=${1##*/} up=${1%/*} NOW m common out rc
  [ "${up%/*}" = "$ROOT" ] && [[ " $CONTAINERS " == *" ${up##*/} "* ]] || { refuse "not an entry of a worktree folder"; return; }
  case "$n" in target-*) refuse "a cargo target, not a worktree"; return;; esac
  [[ "$n" =~ $RECLAIM_RE ]] && { refuse "a leftover is not a worktree"; return; }
  [ -d "$p" ] && [ ! -L "$p" ] || { WHY="gone, or not a real folder"; return; }
  gate_any || { WHY="I/O pressure cannot be read on this host, so the load ceiling holds: load1 $LOAD1 is at or over $LOADMAX"; return; }
  scan_recent 5; hits "$p" all
  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) have it as cwd, name it or hold a file open in it"; EV="\"procs\":[$HITS]"; return; fi
  NOW=$(printf '%(%s)T' -1); m=$(stat -c %Y -- "$p" 2>/dev/null)
  if ! [[ "$m" =~ ^[0-9]+$ ]] || [ $((NOW - m)) -le "$CT_AGE" ]; then WHY="written since the plan, or its time could not be read"; EV="\"procs\":0"; return; fi
  EV="\"procs\":0,\"mtime\":$m"
  gitdir_of "$p"
  case "$GD" in */worktrees/*) ;; *) RESULT=failed; WHY="no .git file naming a clone: git does not know it as a worktree, so it is left for a hand look"; return;; esac
  common=${GD%/worktrees/*}
  [ -d "$common" ] || { RESULT=failed; WHY="its clone ($common) is gone: left for a hand look"; return; }
  out=$(timeout "$2" "${IDLE[@]}" git --git-dir="$common" worktree remove --force "$p" 2>&1 </dev/null); rc=$?
  PRUNE[$common]=1
  jstr "$common"; EV+=",\"clone\":\"$J\""
  if [ ! -e "$p" ]; then RESULT=removed
  else RESULT=failed; WHY="git worktree remove ended $rc: ${out:0:160}"; fi
}

do_tmp() {   # one batch of a temp folder's dead entries. The list is made again here, from a fresh read of /proc.
  local d=$1 list e n=0 gone=0 inuse
  [ -d "$d" ] && [ ! -L "$d" ] || { WHY="gone, or not a real folder"; return; }
  load_ok || { WHY="load1 $LOAD1 is at or over the ceiling $LOADMAX"; return; }
  INUSE=$(tmp_inuse)
  list=$(tmp_candidates "$d" list)
  inuse=0; [ -z "$INUSE" ] || inuse=$(printf '%s\n' "$INUSE" | grep -c "^$d/")
  EV="\"in_use_entries\":$inuse,\"older_than_min\":$TMP_MIN,\"cap\":$TMP_CAP"
  [ -n "$list" ] || { WHY="nothing to remove now"; EV+=",\"count\":0"; return; }
  printf '%s\n' "$list" | sed "s|^|$d/|" | timeout "$2" "${IDLE[@]}" xargs -d '\n' -r -n 200 rm -rf --one-file-system -- 2>/dev/null
  while IFS= read -r e; do
    n=$((n + 1))
    if [ ! -e "$d/$e" ] && [ ! -L "$d/$e" ]; then gone=$((gone + 1)); printf 'TMPGONE %s/%s\n' "$d" "$e"; fi
  done <<< "$list"
  EV+=",\"count\":$gone,\"listed\":$n"
  if [ "$gone" = "$n" ]; then RESULT=deleted
  elif [ "$gone" -gt 0 ]; then RESULT=partial; WHY="$gone of $n entries went in the time allowed; the rest next pass"
  else RESULT=failed; WHY="none of $n entries could be removed"; fi
}

main() {
  local kind path left fb jp jw n=0 late=0 idx=0 waiting=0 ended="" T0=$SECONDS
  END=$((SECONDS + APPLY_S))
  TS=$(printf '%(%Y%m%dT%H%M%SZ)T' -1)
  free_bytes; load_now; num "$FREE"
  io_scheduler
  if io_avg10; then jp=$PSI; else PSI_OK=0; jp=null; fi
  printf '{"k":"start","free":%s,"load1":"%s","stamp":"%s","device":"%s","scheduler":"%s","ionice_effective":%s,"io_avg10":%s,"io_brake":%s}\n' \
    "$N" "$LOAD1" "$TS" "$DEV" "$SCHED" "$IONICE_OK" "$jp" "$([ "$PSI_OK" = 1 ] && echo true || echo false)"
  if [ "$PSI_OK" != 1 ]; then
    jstr "$PSI_FILE"
    printf '{"k":"note","note":"IO-BRAKE not available: %s cannot be read; the load ceiling (%s) applies to every action of this pass"}\n' "$J" "$LOADMAX"
  fi
  while IFS=$'\t' read -r -u 3 kind path; do
    [ -n "$kind" ] || continue
    idx=$((idx + 1))
    if [ -n "$ended" ]; then waiting=$((waiting + 1)); continue; fi
    if ! io_brake "$idx"; then      # the brake did not clear: the pass ends here, cleanly; this action and the rest wait
      ended="IO-BRAKE"; waiting=$((waiting + 1))
      printf '{"k":"brake-end","avg10":%s,"index":%s,"brakes":%s,"braked_s":%s}\n' "${PSI:-null}" "$idx" "$BRAKES" "$BRAKED_S"
      continue
    fi
    RESULT=skipped; WHY=""; EV=""; OVERRIDE=""
    free_bytes; num "$FREE"; fb=$N
    left=$((END - SECONDS))
    [ "$kind" = tmp ] || left=$((left - TMP_RESERVE))     # the temp folders come last and keep their slice of the pass
    if [ "$left" -lt 20 ]; then late=$((late + 1)); continue; fi
    if ! safe "$kind" "$path"; then refuse "not a plain path under the host root, or not one of the temp folders"
    else
      case "$kind" in
        reclaim) do_reclaim "$path" "$left";;
        target) do_target "$path" "$left";;
        strip) do_strip "$path" "$left";;
        worktree) do_worktree "$path" "$left";;
        family) do_family "$path" "$left";;
        offload) do_offload "$path" "$left";;
        cwt) do_cwt "$path" "$left";;
        tmp) do_tmp "$path" "$left";;
        *) kind=unknown; refuse "unknown action";;
      esac
    fi
    free_bytes; num "$FREE"
    jstr "$path"; jp=$J; jstr "$WHY"; jw=$J
    printf '{"k":"act","kind":"%s","path":"%s","result":"%s","why":"%s","free_before":%s,"free_after":%s,"evidence":{%s},"utc":"%s"%s}\n' \
      "$kind" "$jp" "$RESULT" "$jw" "$fb" "$N" "$EV" "$(printf '%(%Y-%m-%dT%H:%M:%SZ)T' -1)" "$OVERRIDE"
    n=$((n + 1))
  done 3<<'JANITOR_ACTIONS'
@@ACTIONS@@
JANITOR_ACTIONS
  for path in "${!PRUNE[@]}"; do      # one `git worktree prune` a clone a pass, after every removal
    [ -d "$path" ] && timeout 120 git --git-dir="$path" worktree prune >/dev/null 2>&1 </dev/null
  done
  free_bytes; num "$FREE"
  printf '{"k":"end","acts":%s,"late":%s,"pruned":%s,"free":%s,"ended":"%s","waiting":%s,"io_brakes":%s,"io_braked_s":%s,"secs":%s}\n' \
    "$n" "$late" "${#PRUNE[@]}" "$N" "$ended" "$waiting" "$BRAKES" "$BRAKED_S" "$((SECONDS - T0))"
}
main </dev/null
exit 0
'''

ROW_CHECK_SH = r'''
SLOT=@@SLOT@@
DIR=@@DIR@@
SHARE=@@SHARE@@

main() {   # one row's use of the disk against its share: a report line and an exit status. It ends nothing.
  local d="$ROOT/$DIR" t out b total=0 parts="" v=OK why=""
  [ -d "$d" ] || { echo "JANITOR-ROW-SHARE slot=$SLOT verdict=UNKNOWN why=no-slot-folder"; exit 4; }
  for t in "$d"/remote-target-*; do
    [ -d "$t" ] && [ ! -L "$t" ] || continue
    [[ "${t##*/}" =~ $RECLAIM_RE ]] && continue
    out=$(timeout "$DU_T" "${IDLE[@]}" du -sx -B1 -- "$t" 2>/dev/null); b=${out%%[!0-9]*}
    if [ -z "$b" ]; then v=UNKNOWN; why=" why=du-not-finished:${t##*/}"; continue; fi
    total=$((total + b)); parts+=" ${t##*/}=$((b / 1000000000))GB"
  done
  if [ "$v" = OK ] && [ "$total" -gt "$SHARE" ]; then v=OVER; fi
  echo "JANITOR-ROW-SHARE slot=$SLOT used_gb=$((total / 1000000000)) share_gb=$((SHARE / 1000000000)) verdict=$v$why$parts"
  case "$v" in OK) exit 0;; OVER) exit 3;; *) exit 4;; esac
}
main </dev/null
exit 4
'''


def _fill(text, **kw):
    for k, v in kw.items():
        text = text.replace("@@" + k + "@@", v if isinstance(v, str) else str(int(v)))
    left = re.search(r"@@[A-Z_]+@@", text)
    if left:
        raise ValueError("unfilled script parameter " + left.group(0))
    return text


def tmp_dirs(cfg):
    """The temp folders of the config. /dev/shm, / and the like are refused outright, whatever the config says."""
    out = []
    for d in cfg["tmp_dirs"].split():
        d = d.rstrip("/")
        if not SAFE_PATH.match(d) or d in NEVER_TMP or any(d.startswith(x + "/") for x in NEVER_TMP if x != "/") or ".." in d.split("/"):
            raise ValueError("not a temp folder the janitor may clean: %r" % d)
        out.append(d)
    return out


def _glob_rx(pattern):
    """A keep-list pattern (l6-rampg*, eic-*) as an awk/ERE regex over a whole entry name. A literal dot or plus is
    written [.] or [+]: no backslash, which awk -v would read as an escape of its own."""
    return "^" + "".join(".*" if c == "*" else "." if c == "?" else ("[" + c + "]" if c in ".+" else c) for c in pattern) + "$"


def _abs(path):
    if not SAFE_PATH.match(path or "") or ".." in path.split("/"):
        raise ValueError("not a plain absolute path: %r" % path)
    return path


def _rel(path):
    """A path below the host root from the policy: plain names only, no "..", no leading "/"."""
    if not re.fullmatch(r"[A-Za-z0-9._@+=-]+(/[A-Za-z0-9._@+=-]+)*", path or "") or ".." in path.split("/"):
        raise ValueError("not a plain path below the host root: %r" % path)
    return path


def _common(cfg, keep_names=None):
    """keep_names: the temp-folder entry names a live script, a HOLD file or the protect file names (tmp_keep_names),
    or (names, prefixes). None, or the tmp scope off = the temp folders are not looked at by this script at all."""
    on = scopes_on(cfg)
    prefixes = ()
    if isinstance(keep_names, tuple):
        keep_names, prefixes = keep_names
    if "tmp" not in on:
        keep_names = None
    root = cfg["host_root"].rstrip("/")
    if not SAFE_PATH.match(root):
        raise ValueError("host_root is not a plain absolute path: %r" % root)
    if not SAFE_NAME.match(cfg["offload_dir"]):
        raise ValueError("offload_dir is not a plain name: %r" % cfg["offload_dir"])
    dirs = tmp_dirs(cfg) if keep_names is not None else []
    pats = [p for p in cfg["tmp_keep"].split() if re.fullmatch(r"[A-Za-z0-9._@+=*?-]+", p)]
    return _fill(COMMON_SH, ROOT=shlex.quote(root), SLOT_RE=shlex.quote(cfg["slot_dir_re"]), LOADMAX=cfg["load_max"],
                 CLEANER_RE=shlex.quote(cfg["other_cleaner_re"]), DU_T=cfg["du_timeout_s"], FIND_T=cfg["find_timeout_s"],
                 OFFDIR=shlex.quote(cfg["offload_dir"]), TMP_DIRS=shlex.quote(" ".join(dirs)),
                 TMP_ALT=shlex.quote("|".join(d.replace(".", "\\.").replace("+", "\\+") for d in dirs)),
                 TMP_MIN=cfg["tmp_idle_h"] * 60, TMP_CAP=cfg["tmp_batch"],
                 TMP_KEEP_RE=shlex.quote("|".join([_glob_rx(p) for p in pats] + [_glob_rx(p + "*") for p in sorted(prefixes) if SAFE_NAME.match(p)]) or "^$"),
                 CONTAINERS=shlex.quote(" ".join(c for c in cfg["containers"].split() if SAFE_NAME.match(c))),
                 CT_AGE=cfg["gatearm_idle_h"] * 3600, SCOPES=shlex.quote(" ".join(on)),
                 HOLD_REL=shlex.quote(_rel(cfg["reuse_hold_dir"])), HOLD_CAP=cfg["reuse_hold_cap_h"] * 3600,
                 TMP_KEEP_NAMES="\n".join(sorted(n for n in (keep_names or ()) if SAFE_NAME.match(n))))


def budget_lines(host, cfg):
    """The one budget, in bytes of FREE space, from the file system's size as the host read it. -> (floor: cleaning
    starts under it, restore: and goes on to here, urgent: under it the load ceiling no longer holds), or None."""
    total = (host or {}).get("total")
    if not isinstance(total, int) or total <= 0:
        return None
    return tuple(total * (100 - cfg[k]) // 100 for k in ("start_used_pct", "restore_used_pct", "urgent_used_pct"))


def inventory_script(cfg, all_sizes=False, size_families="all", keep_names=None):
    """The read-only inventory script (bash). all_sizes: measure every idle target even above the floor.
    size_families: "all", or the family names worth a du (an apply pass sizes only what the allow file names)."""
    fams = "all" if size_families == "all" else " ".join(n for n in size_families if SAFE_NAME.match(n))
    return _common(cfg, keep_names) + _fill(
        INVENTORY_SH, WT_AGE=cfg["row_limit_s"] + cfg["worktree_grace_s"], STALE_S=cfg["stale_days"] * 86400,
        MEASURE_S=cfg["measure_budget_s"], FLOOR_FREE_PCT=100 - cfg["start_used_pct"], OFF_AGE=cfg["offload_idle_h"] * 3600,
        SIZE_TARGETS=shlex.quote("all" if all_sizes else "floor"), SIZE_FAMILIES=shlex.quote(fams),
        SIZE_KEPT=1 if size_families == "all" and "owners" in scopes_on(cfg) else 0,
        TMP_SIZES=1 if size_families == "all" and "tmp" in scopes_on(cfg) and keep_names is not None else 0,
        ASK=shlex.quote(" ".join(a for a in cfg["ask_owner"].split() if re.fullmatch(r"[A-Za-z0-9._@+=*?/-]+", a) and ".." not in a and not a.startswith("/"))))


def apply_script(cfg, actions, keep_names=None):
    """The acting script (bash): only the planned actions, each checked again on the host before it acts. An action
    whose path is not a plain path under the host root (or, for a temp batch, not one of the temp folders) is left
    out here, and refused again on the host. Temp batches go last and keep a quarter of the pass's time."""
    root = cfg["host_root"].rstrip("/")
    lines, last = [], []
    for a in actions:
        kind, path = ACTION_KIND.get(a.get("action")), a.get("path") or ""
        if not (a.get("act") and kind and SAFE_PATH.match(path)):
            continue
        if kind == "tmp":
            if keep_names is not None and path in tmp_dirs(cfg):
                last.append(kind + "\t" + path)
        elif path.startswith(root + "/") and "/../" not in path + "/":
            lines.append(kind + "\t" + path)
    return _common(cfg, keep_names) + _fill(
        APPLY_SH, GUEST_IDLE_S=cfg["guest_idle_h"] * 3600, RESTORE_FREE_PCT=100 - cfg["restore_used_pct"], URGENT_FREE_PCT=100 - cfg["urgent_used_pct"],
        OFF_AGE=cfg["offload_idle_h"] * 3600, TMP_RESERVE=cfg["apply_budget_s"] // 4 if last and lines else 0,
        STALE_S=cfg["stale_days"] * 86400, APPLY_S=cfg["apply_budget_s"], NEVER_TOP=shlex.quote(cfg["never_top"]),
        PSI_FILE=shlex.quote(_abs(cfg["io_pressure_file"])), BRAKE_AVG10=cfg["io_brake_avg10"], BRAKE_SLEEP=cfg["io_brake_sleep_s"],
        BRAKE_MAX=cfg["io_brake_max_s"], SCHED_FILE=shlex.quote(_abs(cfg["scheduler_file"]) if cfg["scheduler_file"] else ""),
        ACTIONS="\n".join(lines + last))


def row_check_script(cfg, slot, share_bytes):
    """The per-row check (bash): the slot's targets, measured one at a time at idle priority, against the row's share.
    Prints one JANITOR-ROW-SHARE line; exit 0 within the share, 3 over it, 4 not known. This is the only du the janitor
    offers for a slot that is in use, and only a launcher that asks for it runs it."""
    if not re.fullmatch(r"[0-9a-z]{1,2}", slot or ""):
        raise ValueError("not a slot name: %r" % slot)
    return _common(cfg) + _fill(ROW_CHECK_SH, SLOT=shlex.quote(slot), DIR=shlex.quote(cfg["slot_dir_fmt"].format(slot=slot)),
                                SHARE=int(share_bytes))


# ---------------------------------------------------------------- reading what the host said
def parse_inventory(text):
    """The inventory script's JSON lines -> one dict. complete is True only when the host line and the end line both
    arrived and every line parsed: an inventory cut short decides nothing."""
    inv = {"complete": False, "host": None, "families": [], "slots": {}, "reclaim": [], "offload": [], "centries": [], "evidence": [],
           "tmp": [], "holds": [], "odd": [], "bad_lines": 0, "end": None}
    built = {}
    sizes, targets, worktrees = {}, [], []
    for line in (text or "").splitlines():
        if not line.startswith("{"):
            continue
        try:
            r = json.loads(line)
        except ValueError:
            inv["bad_lines"] += 1
            continue
        k = r.get("k")
        if k == "host":
            inv["host"] = r
        elif k == "family":
            inv["families"].append(r)
            if r.get("slot") is not None:
                inv["slots"][r["name"]] = dict(r, targets=[], worktrees=[])
        elif k == "target":
            targets.append(r)
        elif k == "worktree":
            worktrees.append(r)
        elif k == "reclaim":
            inv["reclaim"].append(r)
        elif k == "offload":
            inv["offload"].append(r)
        elif k == "centry":
            inv["centries"].append(r)
        elif k == "hold":
            inv["holds"].append(r)
        elif k == "evidence":
            inv["evidence"].append(r)
        elif k == "slotuse":
            built[r.get("dir")] = r.get("built")
        elif k == "tmptop":
            for t in inv["tmp"]:
                if t.get("dir") == r.get("dir"):
                    t.update(measured=r.get("measured"), measured_bytes=r.get("bytes"), top=r.get("top") or [], top_note=r.get("note") or "")
        elif k == "tmp":
            inv["tmp"].append(r)
        elif k == "size":
            sizes[r.get("path")] = r
        elif k == "odd":
            inv["odd"].append(r.get("name"))
        elif k == "end":
            inv["end"] = r
    for group, key in ((targets, "targets"), (worktrees, "worktrees")):
        for r in group:
            if r.get("dir") in inv["slots"]:
                inv["slots"][r["dir"]][key].append(r)
    for name, b in built.items():
        if name in inv["slots"]:
            inv["slots"][name]["built"] = b
    for r in targets + worktrees + inv["reclaim"] + inv["families"] + inv["offload"] + inv["centries"] + inv["evidence"]:
        s = sizes.get(r.get("path"))
        r["bytes"] = s.get("bytes") if s else None
        r["size_note"] = s.get("note") if s else "not measured"
    inv["complete"] = bool(inv["host"]) and inv["end"] is not None and inv["bad_lines"] == 0
    return inv


def parse_results(text):
    """The apply script's output -> (acts, start line, end line: None when it did not finish, [temp entries removed]).
    The start line also carries "brakes" (each IO-BRAKE wait) and "notes" (what the host said once)."""
    acts, start, end, gone, brakes, notes = [], None, None, [], [], []
    for line in (text or "").splitlines():
        if line.startswith("TMPGONE "):
            gone.append(line[8:])
        if not line.startswith("{"):
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("k") == "act":
            acts.append(r)
        elif r.get("k") == "start":
            start = r
        elif r.get("k") == "end":
            end = r
        elif r.get("k") in ("brake", "brake-end"):
            brakes.append(r)
        elif r.get("k") == "note":
            notes.append(r.get("note"))
    if start is not None:
        start["brakes"], start["notes"] = brakes, notes
    return acts, start, end, gone


# ---------------------------------------------------------------- principle 1: who still names a path (the local grep)
def reference_roots():
    """Where a launcher, slot script or service would name a host folder: lane 6's live scripts (never a *.bak* copy),
    /tmp/lane_six/*.sh, the user units, and this checkout (its code, and the recorder's copies of the lanes whose live
    folders are not read above). Prose (docs, *.md), tests and patches are not launchers and are not read."""
    units = os.path.expanduser("~/.config/systemd/user")
    roots = [
        {"name": "rr", "dir": T.RR, "globs": ("*.sh", "*.py"), "recursive": False},
        {"name": "lane_six", "dir": "/tmp/lane_six", "globs": ("*.sh",), "recursive": False},
        {"name": "lane-nine", "dir": T.STAGE89, "globs": ("*.sh", "*.py"), "recursive": False},
        {"name": "arm_worker", "dir": os.path.join(os.path.dirname(T.RR.rstrip("/")), "arm_worker"), "globs": ("*.sh", "*.py"), "recursive": False},
        {"name": "user-units", "dir": units, "globs": ("*.service", "*.timer", "*.conf"), "recursive": True},
    ]
    for sub in ("bin", "lib", "host", "sched", "services", "systemd", "units"):
        roots.append({"name": "checkout train/" + sub, "dir": os.path.join(REPO, "train", sub),
                      "globs": ("*.sh", "*.py", "*.service", "*.timer"), "recursive": True})
    live = os.path.join(REPO, "live")
    for sub in sorted(os.listdir(live)) if os.path.isdir(live) else []:
        if sub not in ("rr", "lane_six", "lane-nine", "arm_worker") and os.path.isdir(os.path.join(live, sub)):
            roots.append({"name": "checkout live/" + sub, "dir": os.path.join(live, sub),
                          "globs": ("*.sh", "*.py", "*.service", "*.timer"), "recursive": True, "optional": True})
    return roots


def _files(root):
    out = []
    if root.get("recursive"):
        for d, _, names in os.walk(root["dir"]):
            out += [os.path.join(d, n) for n in names if any(fnmatch.fnmatch(n, g) for g in root["globs"])]
    else:
        for g in root["globs"]:
            out += glob.glob(os.path.join(root["dir"], g))
    me = os.path.abspath(__file__)
    return sorted(f for f in out if ".bak" not in f[len(root["dir"]):] and os.path.isfile(f) and os.path.abspath(f) != me)


def _needle_rx(needle):
    # the name as a whole word of a path: not the tail or the head of a longer name, and not "<name>.reclaim-..."
    return re.compile(r"(?<![A-Za-z0-9_.-])" + re.escape(needle) + r"(?![A-Za-z0-9_-])(?!\.[A-Za-z0-9])")


def family_prefix(name):
    """nostromo-l3-b -> nostromo-l3- : the part a script would write before a variable. None when the name has no '-'."""
    i = name.rfind("-")
    return name[:i + 1] if i > 0 else None


WORD = re.compile(r"[A-Za-z0-9_.-]+")


def scan_text(files, needles, prefixes=()):
    """-> ({needle: [{"file", "line", "kind": "literal"}]} plus, for a prefix, kind "templated" under each needle that
    starts with it; [files that could not be read]). A literal hit is the name as a whole word of a path: not the tail
    or the head of a longer name, and not "<name>.reclaim-...". A templated hit is the prefix written as part of a path
    (a "/" before it) and followed at once by a variable, a glob or the end of a string (~/nostromo-l3-$x,
    $B/nostromo-l3-*, "/home/builduser/nostromo-l3-" + x): the script builds the name. A name built some other way is not
    seen, which is one reason a stale family is only ever listed until its owner names it in the allow file."""
    hits, unread = {}, []
    plain = {n for n in needles if "/" not in n}
    pathy = [n for n in needles if "/" in n]
    rx = {n: _needle_rx(n) for n in needles}
    prx = {p: re.compile(r"/" + re.escape(p) + r"[$*?\[{%'\"\\]") for p in prefixes}
    for f in files:
        try:
            text = open(f, errors="replace").read()
        except OSError:
            unread.append(f)
            continue
        words = {w.rstrip(".") for w in WORD.findall(text)} if plain else set()
        for n in sorted(plain & words) + [n for n in pathy if n in text]:
            if len(hits.get(n, ())) >= 3:
                continue
            m = rx[n].search(text)
            if m:
                hits.setdefault(n, []).append({"file": f, "line": text.count("\n", 0, m.start()) + 1, "kind": "literal"})
        for p, r in prx.items():
            if p not in text:
                continue
            m = r.search(text)
            if m:
                where = {"file": f, "line": text.count("\n", 0, m.start()) + 1, "kind": "templated"}
                for n in needles:
                    if n.startswith(p) and len(hits.get(n, ())) < 3:
                        hits.setdefault(n, []).append(where)
    return hits, unread


def hold_needles(path, root):
    """What a HOLD file would have to say to name this path: the path below the host root, any folder above it, or (for
    a long last name such as a worktree's <sha>-<time>) the last name alone."""
    rel = path[len(root.rstrip("/")) + 1:] if path.startswith(root.rstrip("/") + "/") else path
    parts = rel.split("/")
    out = ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
    if len(parts[-1]) >= 12:
        out.append(parts[-1])
    return out


def hold_files(rr=None):
    """The HOLD files in force: rr/HOLD-*, less the released, lifted and backup copies."""
    return sorted(f for f in glob.glob(os.path.join(rr or T.RR, "HOLD-*"))
                  if os.path.isfile(f) and not re.search(r"\.(released|lifted|bak)", os.path.basename(f)))


TMP_NAME = re.compile(r"(?<![A-Za-z0-9_.~-])(?:/var)?/tmp/([A-Za-z0-9._@+=-]+)(.?)")


def tmp_keep_names(cfg, roots=None, rr=None):
    """The temp-folder entries the train's own scripts use: never removed, however old. -> (names, prefixes, complete?).
    names: every /tmp/<name> and /var/tmp/<name> a live script, a HOLD file in force or the protect file names outright
    (/tmp/test-lanes, /var/tmp/build-train, /tmp/lane_six). prefixes: the fixed start of a name a script BUILDS
    (/tmp/l6-arm_worker-guest-$h, /tmp/l6-rampg-fresh.$$, mktemp /tmp/offload-pg.XXXXXX): every entry that starts with it
    is kept (the reviewer, 13 Dec 2026). A start under 3 letters says nothing and is left out. complete is False when a
    folder of the grep could not be read: then the temp folders are not cleaned at all this pass."""
    names, prefixes, complete = set(), set(), True
    files = list(hold_files(rr))
    for r in (reference_roots() if roots is None else roots):
        if not os.path.isdir(r["dir"]):
            complete = complete and bool(r.get("optional"))
            continue
        files += _files(r)
    files.append(state_path("disk-janitor-protect.txt"))
    for f in files:
        try:
            text = open(f, errors="replace").read()
        except OSError:
            if not f.endswith("disk-janitor-protect.txt"):
                complete = False
            continue
        if "/tmp/" not in text:
            continue
        for m in TMP_NAME.finditer(text):
            n = m.group(1)
            if m.group(2) in ("$", "{", "*", "?", "[", "%", "<") or n.endswith("XXXXXX"):
                n = n.rstrip("X")
                if len(n) >= 3:
                    prefixes.add(n)         # the script builds the name: its fixed start is kept
            elif n.rstrip("."):
                names.add(n.rstrip("."))
    return names, prefixes, complete


def arm_state(cfg, rr=None, now=None):
    """The check arms that are live, by PR. -> {"ok", "units": {pr: unit}, "unparsed": [unit], "markers": {pr: seconds old}}.
    units: `systemctl --user list-units` (read-only) for the arm unit patterns, every unit that is active or starting;
    its PR is the first number after the prefix (l6-aa-15954-2681169d.service). markers: rr/guest-state/armed-<PR>-*
    under arm_marker_s old. ok is False when the units could not be listed: then no arm worktree goes."""
    now = T.now() if now is None else now
    out = {"ok": False, "units": {}, "unparsed": [], "markers": {}}
    listed = list_arm_units(cfg)
    if listed is not None:
        out["ok"] = True
        for u in listed:
            m = re.match(r"^l6-[a-z]+-(\d{4,6})\b", u)
            if m:
                out["units"][int(m.group(1))] = u
            else:
                out["unparsed"].append(u)
    for f in glob.glob(os.path.join(rr or T.RR, "guest-state", "armed-*")):
        m = re.match(r"^armed-(\d{4,6})-", os.path.basename(f))
        try:
            age = now - int(os.stat(f).st_mtime)
        except OSError:
            continue
        if m and age <= cfg["arm_marker_s"]:
            out["markers"][int(m.group(1))] = min(age, out["markers"].get(int(m.group(1)), 10 ** 9))
    return out


def list_arm_units(cfg):
    """The arm units that are active or starting on this box, or None when systemd could not be asked. Read-only."""
    rc, text, _ = T.run(["systemctl", "--user", "list-units", "--all", "--no-legend", "--plain", "--no-pager"] + cfg["arm_units"].split(), timeout=30)
    if rc != 0:
        return None
    units = []
    for line in text.splitlines():
        c = line.split()
        if len(c) >= 4 and c[2] in ("active", "activating", "reloading", "deactivating"):
            units.append(c[0])
    return units


def offload_lock(key, cfg):
    return cfg["offload_lock_fmt"].format(key=key)


def offload_locked(keys, cfg):
    """The keys whose offload.sh run is active on this box: offload.sh holds an exclusive flock on
    /tmp/offload-<key>.lock from before its push until it exits. Read-only: a lock file is never made here."""
    busy = set()
    for k in keys:
        try:
            fd = os.open(offload_lock(k, cfg), os.O_RDONLY)
        except OSError:
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            busy.add(k)
        finally:
            os.close(fd)
    return busy


def hold_offload_locks(keys, cfg):
    """For an apply pass: TAKE each key's offload lock, as offload.sh itself would, and keep it until the pass is over,
    so a lane that starts an offload of that key meanwhile waits ("another offload run of <key> is active") instead
    of meeting a half-removed key. -> ({key: fd}, {keys whose lock is held by a run})."""
    held, busy = {}, set()
    for k in keys:
        try:
            fd = os.open(offload_lock(k, cfg), os.O_RDWR | os.O_CREAT, 0o644)
        except OSError:
            busy.add(k)         # cannot take part in the lock: the key is left alone
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            held[k] = fd
        except OSError:
            os.close(fd)
            busy.add(k)
    return held, busy


def candidate_paths(inventory):
    out = [f["path"] for f in inventory["families"]] + [r["path"] for r in inventory["reclaim"]] + [o["path"] for o in inventory.get("offload") or []]
    for s in inventory["slots"].values():
        out += [t["path"] for t in s["targets"]] + [w["path"] for w in s["worktrees"]]
    return out


def read_rows(conn, host, cfg, now=None):
    """The store's rows for this host. -> (ok?, note, live rows [{tag, slot, sha8, state}], release sha8s). ok is False
    when the store cannot be read or its last read of the host is older than store_stale_s: then nothing in a slot goes."""
    now = T.now() if now is None else now
    try:
        h = conn.execute("SELECT reachable, updated_at FROM hosts WHERE host=?", (host,)).fetchone()
        if h is None or not h[1] or now - int(h[1]) > cfg["store_stale_s"]:
            return False, "the store's last read of %s is %s" % (host, "missing" if h is None or not h[1] else "%d s old" % (now - int(h[1]))), [], []
        live = [dict(tag=r[0], slot=r[1], sha8=r[2], state=r[3]) for r in conn.execute(
            "SELECT tag, slot, sha8, state FROM rows WHERE host=? AND state IN ('queued','running')", (host,))]
        since = now - cfg["release_protect_days"] * 86400
        rel = sorted({r[0] for r in conn.execute(
            "SELECT sha8 FROM rows WHERE kind='release' AND sha8 IS NOT NULL AND COALESCE(launched_at, queued_at, started_at, updated_at, 0) > ?", (since,))})
        return True, "%d live row(s)" % len(live), live, rel
    except Exception as e:   # noqa: BLE001  (any failed read means: nothing in a slot goes this pass)
        return False, "the store could not be read (%s: %s)" % (type(e).__name__, e), [], []


def read_recent_picks(cfg, rr=None, now=None):
    """The picker's ledger, rr/slotpick-recent.txt ("<slot> <epoch>" a line; '#' lines are its notes). A slot picked in
    the last pick_recent_s has a row on its way that may not yet show in the slot's lock or in the store.
    -> (ok?, {slot: seconds since its newest pick}). ok is False when the ledger cannot be read: then no slot is idle."""
    now = T.now() if now is None else now
    try:
        lines = open(os.path.join(rr or T.RR, "slotpick-recent.txt"), errors="replace").read().splitlines()
    except OSError:
        return False, {}
    out = {}
    for line in lines:
        m = re.match(r"^([0-9a-z]{1,2}) (\d{9,11})\b", line)
        if m and 0 <= now - int(m.group(2)) <= cfg["pick_recent_s"]:
            out[m.group(1)] = min(out.get(m.group(1), 10 ** 9), now - int(m.group(2)))
        elif m and int(m.group(2)) > now:
            out[m.group(1)] = 0
    return True, out


def gather_references(inventory, cfg, host, conn, roots=None, rr=None, now=None):
    """Everything plan() needs that is not on the host: who names each top-level folder (principle 1), what the HOLD
    files name, the store's rows and the picker's recent picks. complete is False when any folder of the grep could not
    be read: then no family is called unreferenced."""
    root = cfg["host_root"].rstrip("/")
    names = [f["name"] for f in inventory["families"] if SAFE_NAME.match(f.get("name") or "")]
    prefixes = sorted({p for p in (family_prefix(n) for n in names) if p})
    # an offload key and an entry of a worktree folder are searched for by their own names (the reviewer's rule (ii):
    # "nothing names the key" in rr, the slot scripts or the lanes' launchers). Whole names only: every script builds them.
    names += [o["key"] for o in inventory.get("offload") or [] if SAFE_NAME.match(o.get("key") or "")]
    names += [e["name"] for e in inventory.get("centries") or [] if SAFE_NAME.match(e.get("name") or "")]
    names = sorted(set(names))
    refs = {"complete": True, "roots": [], "paths": {}, "hold": {}, "hold_files": [], "rows_ok": False, "rows_note": "",
            "rows": [], "release_sha8": [], "picks_ok": False, "picked": {}, "offload_locked": [],
            "arms": arm_state(cfg, rr, now) if inventory.get("centries") else {"ok": True, "units": {}, "unparsed": [], "markers": {}}}
    refs["picks_ok"], refs["picked"] = read_recent_picks(cfg, rr, now)
    refs["offload_locked"] = sorted(offload_locked([o["key"] for o in inventory.get("offload") or [] if SAFE_NAME.match(o.get("key") or "")], cfg))
    for r in (reference_roots() if roots is None else roots):
        entry = {"name": r["name"], "dir": r["dir"], "files": 0, "error": None}
        if not os.path.isdir(r["dir"]):
            entry["error"] = "missing"
            if not r.get("optional"):
                refs["complete"] = False
        else:
            files = _files(r)
            entry["files"] = len(files)
            hits, unread = scan_text(files, names, prefixes)
            if unread:
                entry["error"] = "%d file(s) unreadable" % len(unread)
                refs["complete"] = False
            for n, hs in hits.items():
                refs["paths"].setdefault(n, [])
                refs["paths"][n] += hs[:max(0, 3 - len(refs["paths"][n]))]
        refs["roots"].append(entry)
    hf = hold_files(rr)
    refs["hold_files"] = hf
    needles = sorted({n for p in candidate_paths(inventory) for n in hold_needles(p, root)})
    hits, unread = scan_text(hf, needles)
    refs["hold"] = {n: sorted({h["file"] for h in hs}) for n, hs in hits.items()}
    refs["hold_unread"] = unread
    if conn is not None:
        refs["rows_ok"], refs["rows_note"], refs["rows"], refs["release_sha8"] = read_rows(conn, host, cfg, now)
    else:
        refs["rows_note"] = "the store was not opened"
    return refs


# ---------------------------------------------------------------- the decision (pure)
def last_used(target):
    """When a target was last built into: the newer of its top level and of its */.fingerprint folders (cargo adds an
    entry there for every unit it builds). None when neither could be read."""
    v = max(int(target.get("top_mtime") or 0), int(target.get("fp_mtime") or 0))
    return v or None


def slot_last_used(slot):
    """When a slot last had a row: the newest of its lock file's time (the queue rewrites it at every start and end),
    its kept worktrees' .built marks (a row touches one at its end) and its targets' own times. None when none was read.
    The budget takes the longest-idle slot's targets first: wiping a target makes that slot's kept worktree rebuild
    every shape once, so the slot least likely to be picked next is the cheapest to cool."""
    v = max([int(slot.get("lock_mtime") or 0), int(slot.get("built") or 0)] + [last_used(t) or 0 for t in slot.get("targets") or []])
    return v or None


def kept_worktrees(inventory):
    """The standing kept-* worktrees (one a target a slot, since 13:41:55Z on 12 Dec 2026 on every slot), as their own
    family: never removed. -> {"count", "slots", "measured", "bytes"}. Only those of idle slots are measured, in dry mode."""
    ws = [w for s in inventory["slots"].values() for w in s["worktrees"] if (w.get("name") or "").startswith("kept-")]
    sized = [w["bytes"] for w in ws if w.get("bytes") is not None]
    return {"count": len(ws), "slots": len({w.get("dir") for w in ws}), "measured": len(sized), "bytes": sum(sized)}


def slot_idle(slot, references):
    """Is no row using, waiting for or on its way to this slot? -> (idle?, evidence, why not). All of: its lock file is
    there and shows no HOLDER or WAITING line on both reads; no process names the slot folder by cwd, command line or
    CARGO_TARGET_DIR; the store's row list is current and has no queued or running row on the slot; the picker's
    ledger is readable and has no pick of the slot in the last pick_recent_s. The first two are read on the host and
    read again there just before any action; the last two are known only on the fleet box, at plan time."""
    ev = {"lock": "%s,%s" % (slot.get("lock1"), slot.get("lock2")), "procs": slot.get("nproc")}
    if slot.get("lock1") != "idle" or slot.get("lock2") != "idle":
        return False, ev, "the slot lock reads %s on its two reads%s" % (ev["lock"], (": " + slot["lock_line"]) if slot.get("lock_line") else "")
    if slot.get("nproc") != 0:
        return False, ev, "%s process(es) name the slot folder" % slot.get("nproc")
    if not references.get("rows_ok"):
        return False, ev, "the store's row list is not usable: " + (references.get("rows_note") or "unread")
    rows = [r for r in references.get("rows") or [] if r.get("slot") == slot.get("slot")]
    ev["rows"] = len(rows)
    if rows:
        return False, ev, "row %s is %s on this slot" % (rows[0].get("tag"), rows[0].get("state"))
    if not references.get("picks_ok"):
        return False, ev, "the picker's ledger (rr/slotpick-recent.txt) could not be read"
    picked = (references.get("picked") or {}).get(slot.get("slot"))
    ev["picked_recently"] = picked is not None
    if picked is not None:
        return False, ev, "the launcher picked this slot %d s ago: a row is on its way" % picked
    return True, ev, ""


def _protect_match(pat, path, root):
    pat = pat.rstrip("/")
    if pat.startswith("~/"):
        pat = root + pat[1:]
    elif not pat.startswith("/"):
        pat = root + "/" + pat
    parts = path.split("/")
    above = ["/".join(parts[:i]) for i in range(2, len(parts) + 1)]      # the path and every folder above it
    return any(fnmatch.fnmatchcase(a, pat) for a in above) or pat.startswith(path + "/")


def protected_reason(path, config, references, listed=False):
    """Why this path is never touched, or None: the never list, a never pattern (kept-*, anything named for a cut or a
    release), the protect file, or a HOLD file that names it, a folder above it or (protect file only) one inside it.
    listed=True is for an ask_owner entry, which may sit inside a never-list folder (~/review_lane/lab-deb)."""
    root = config["host_root"].rstrip("/")
    rel = path[len(root) + 1:] if path.startswith(root + "/") else path
    if not SAFE_PATH.match(path) or not path.startswith(root + "/") or ".." in rel.split("/"):
        return "not a plain path under the host root"
    if rel.split("/")[0] in config["never_top"].split() and not (listed and "/" in rel):
        return "never list: " + rel.split("/")[0]
    for rx in config["never_patterns"].split():
        if re.search(rx, rel, re.I):
            return "never pattern " + rx
    for pat in config.get("protect") or []:
        if _protect_match(pat, path, root):
            return "the protect file names " + pat
    hold = references.get("hold") or {}
    for n in hold_needles(path, root):
        if n in hold:
            return "HOLD file %s names %s" % (os.path.basename(hold[n][0]), n)
    return None


def allowed(family, config):
    root = config["host_root"].rstrip("/")
    return any(a.rstrip("/") in (family["name"], family["path"], "~/" + family["name"]) or a.rstrip("/") == root + "/" + family["name"]
               for a in config.get("allow") or [])


def row_share_bytes(inventory, config):
    """One row's share of the disk for BOTH of its targets: the disk, less the free space the restore line keeps and
    the reserve for everything that is not a target, over the slots that have a lock. row_share_gb overrides it."""
    if config.get("row_share_gb"):
        return int(config["row_share_gb"]) * GB
    total = (inventory.get("host") or {}).get("total")
    slots = sum(1 for s in inventory["slots"].values() if s.get("lock1") != "missing") or 1
    if not total:
        return None
    restore = budget_lines(inventory["host"], config)[1]
    return max(0, int(total) - restore - config["other_reserve_gb"] * GB) // slots


def _judge(inventory, config, references):
    """-> (actions in the order they would run, kept [(path, why)]). Pure: no clock, no file, no host."""
    acts, kept = [], []
    if not inventory.get("complete") or not inventory.get("host"):
        return acts, [("(all)", "the inventory is not complete: nothing is decided")]
    host, root = inventory["host"], config["host_root"].rstrip("/")
    now, free = host.get("now"), host.get("free")
    if not isinstance(now, int):
        return acts, [("(all)", "the host's clock was not read: nothing is decided")]

    on, off = set(scopes_on(config)), {}

    def add(action, rec, reason, evidence, act=True, **more):
        scope = SCOPE_OF[action]
        if scope not in on:                 # a scope that is off plans nothing; how much it would have planned is said
            off[scope] = off.get(scope, 0) + 1
            return
        acts.append(dict({"action": action, "scope": scope, "act": act, "path": rec["path"], "bytes": rec.get("bytes"),
                          "size_note": rec.get("size_note"), "reason": reason, "evidence": evidence}, **more))

    def named(name):
        """The first place a live script names this exact name, or None."""
        hit = [r for r in (references.get("paths") or {}).get(name) or [] if r.get("kind") == "literal"]
        return ("%s:%s" % (hit[0]["file"], hit[0]["line"])) if hit else None

    # 1. leftovers a cleaner renamed aside and never finished deleting: first of all, whatever the free space
    for r in sorted(inventory["reclaim"], key=lambda r: r["path"]):
        why = protected_reason(r["path"], config, references)
        if not why and not RECLAIM.search(r["path"]):
            why = "not a cleaner's own .reclaim-<stamp> name"
        if not why and r.get("symlink"):
            why = "a symlink"
        if not why and r.get("nproc") != 0:
            why = "%s process(es) name it (a delete may be running)" % r.get("nproc")
        if why:
            kept.append((r["path"], why))
            continue
        add("delete-leftover", r, "renamed aside by a cleaner; its delete never finished",
            {"procs": 0, "owner": "the cleaner's own .reclaim-<stamp> name"})

    # 2. dead offload keys: every pass the scope is on, whatever the free space, oldest first
    off_age = config["offload_idle_h"] * 3600
    locked = set(references.get("offload_locked") or [])
    for o in sorted(inventory.get("offload") or [], key=lambda o: (o.get("newest") or 0, o["path"])):
        why = protected_reason(o["path"], config, references)
        if not why and o.get("symlink"):
            why = "a symlink"
        if not why and o.get("nproc") != 0:
            why = "%s process(es) name the key (cwd, command line or CARGO_TARGET_DIR)" % o.get("nproc")
        if not why and not isinstance(o.get("newest"), int):
            why = "the times of the key and its four folders could not be read"
        if not why and now - o["newest"] <= off_age:
            why = "written %d s ago (a key is dead after %d h untouched)" % (now - o["newest"], config["offload_idle_h"])
        if not why and o.get("key") in locked:
            why = "an offload run of this key holds its lock on the fleet box (%s)" % offload_lock(o["key"], config)
        if not why:      # an exact key, or a prefix ending in *, in the protect file or in offload_protect (lane 3's keys: l3*)
            pat = next((x for x in list(config.get("protect") or []) + config["offload_protect"].split()
                        if "/" not in x and fnmatch.fnmatchcase(o.get("key") or "", x)), None)
            if pat:
                why = "protected: the key matches %s (the protect file, or offload_protect in the policy)" % pat
        if not why and not references.get("complete"):
            why = "the grep for references was not complete: no key is called unnamed"
        if not why and named(o.get("key")):
            why = "named by a live script, %s" % named(o["key"])
        if why:
            kept.append((o["path"], why))
            continue
        add("remove-offload", o, "dead offload key: no process names it, no live script names it, nothing written at its top level for %d h "
            "(the limit is %d h), its offload lock is free" % ((now - o["newest"]) // 3600, config["offload_idle_h"]),
            {"procs": 0, "references": 0, "idle_h": (now - o["newest"]) // 3600, "offload_lock": "free",
             "wt": "git worktree" if "/worktrees/" in (o.get("wt_gitdir") or "") else "not a git worktree"})

    # 2b. dead check-arm worktrees (~/gatearm/wt-<PR>-par): every pass, whatever the free space, oldest first
    arms = references.get("arms") or {"ok": False}
    ct_age = config["gatearm_idle_h"] * 3600
    for e in sorted([e for e in inventory.get("centries") or [] if e.get("kind") == "wt"], key=lambda e: (e.get("mtime") or 0, e["path"])):
        why = protected_reason(e["path"], config, references)
        if not why and e.get("symlink"):
            why = "a symlink"
        if not why and e.get("nproc") != 0:
            why = "%s process(es) have it as cwd, name it or hold a file open in it" % e.get("nproc")
        if not why and "/worktrees/" not in (e.get("gitdir") or ""):
            why = "git does not know it as a worktree (no .git file naming a clone): never rm, left for a hand look"
        if not why and not isinstance(e.get("mtime"), int):
            why = "its time could not be read"
        if not why and now - e["mtime"] <= ct_age:
            why = "written %d s ago (an arm worktree is dead after %d h untouched)" % (now - e["mtime"], config["gatearm_idle_h"])
        if not why and not references.get("complete"):
            why = "the grep for references was not complete: nothing is called unnamed"
        if not why and named(e.get("name")):
            why = "named by a live script, %s" % named(e["name"])
        pr = GATEARM_PR.match(e.get("name") or "")
        pr = int(pr.group(1)) if pr else None
        if not why and not arms.get("ok"):
            why = "the arm units on the fleet box could not be listed: no arm worktree goes"
        if not why and arms.get("unparsed"):
            why = "an arm unit whose PR cannot be read from its name is active (%s): no arm worktree goes" % arms["unparsed"][0]
        if not why and pr is not None and pr in (arms.get("units") or {}):
            why = "an arm unit for PR %d is active on the fleet box (%s)" % (pr, arms["units"][pr])
        if not why and pr is not None and pr in (arms.get("markers") or {}):
            why = "PR %d was armed %d s ago (rr/guest-state/armed-%d-*)" % (pr, arms["markers"][pr], pr)
        if why:
            kept.append((e["path"], why))
            continue
        add("remove-gatearm", e, "dead arm worktree: untouched for %d h (the limit is %d h), no process inside, no arm unit and no fresh armed "
            "marker for %s, no live script names it" % ((now - e["mtime"]) // 3600, config["gatearm_idle_h"], ("PR %d" % pr) if pr else "it"),
            {"procs": 0, "references": 0, "idle_h": (now - e["mtime"]) // 3600, "pr": pr, "arm_unit": None, "armed_marker": None,
             "clone": e.get("gitdir") or ""})

    idle = {}
    for name, s in inventory["slots"].items():
        idle[name] = slot_idle(s, references)

    # 3. orphan row worktrees in idle slots
    limit = config["row_limit_s"] + config["worktree_grace_s"]
    rel_sha = set(references.get("release_sha8") or [])
    live_sha = {r.get("sha8") for r in references.get("rows") or []}
    for name in sorted(inventory["slots"]):
        s = inventory["slots"][name]
        ok, ev, whynot = idle[name]
        for w in sorted(s["worktrees"], key=lambda w: w["path"]):
            m = ROW_WT.match(w.get("name") or "")
            why = protected_reason(w["path"], config, references)
            if not why and not m:
                why = "not a row worktree name (<sha40>-<unixtime>): never removed"
            if not why and w.get("symlink"):
                why = "a symlink"
            age = None
            if not why:
                born = max(int(m.group(2)), int(w.get("mtime") or 0))
                age = now - born
                if age <= limit:
                    why = "%d s old: a row may still be using it (the row limit plus the grace is %d s)" % (age, limit)
            if not why and w.get("nproc") != 0:
                why = "%s process(es) have it as cwd or name it" % w.get("nproc")
            if not why and "/worktrees/" not in (w.get("gitdir") or ""):
                why = "git does not know it as a worktree (no .git file naming a parent clone): never rm, left for a hand look"
            if not why and m.group(1)[:8] in live_sha:
                why = "a queued or running row is at its commit " + m.group(1)[:8]
            if not why and m.group(1)[:8] in rel_sha:
                why = "a release row ran at its commit %s in the last %d days" % (m.group(1)[:8], config["release_protect_days"])
            if not why and not ok:
                why = "its slot is in use: " + whynot
            if why:
                kept.append((w["path"], why))
                continue
            add("remove-worktree", w, "orphan row worktree: %d s old (the row limit plus the grace is %d s), no process inside, "
                "no row at its commit, slot idle" % (age, limit), dict(ev, age_s=age, worktree_procs=0, clone=w.get("gitdir") or ""))

    # 4. stale families: listed for their owner; removed only when the allow file names them
    stale_s = config["stale_days"] * 86400
    for f in sorted(inventory["families"], key=lambda f: f["name"]):
        if f.get("slot") is not None and f.get("lock1") != "missing":
            continue                                        # a slot with a lock is cleaned by the budget, never as a family
        if f["name"] == config["offload_dir"]:
            continue                                        # cleaned key by key (above), never as a whole
        why = protected_reason(f["path"], config, references)
        if not why and f.get("symlink"):
            why = "a symlink"
        if not why and f.get("nproc") != 0:
            why = "%s process(es) name it" % f.get("nproc")
        if not why and not isinstance(f.get("newest"), int):
            why = "its newest file time could not be read"
        if not why and now - f["newest"] < stale_s:
            why = "file activity %d s ago (stale is %d days)" % (now - f["newest"], config["stale_days"])
        if not why and not references.get("complete"):
            why = "the grep for references was not complete: nothing is called unreferenced"
        ref = (references.get("paths") or {}).get(f["name"]) or []
        if not why and f["name"] in config["containers"].split():
            continue                                        # a worktree folder: cleaned entry by entry (above), never as a whole
        if not why and named(f["name"]):
            why = "referenced by %s" % named(f["name"])
        if why:
            kept.append((f["path"], why))
            continue
        ev = {"procs": 0, "references": 0, "idle_days": (now - f["newest"]) // 86400}
        reason = "stale family: no launcher, slot script or unit names it, no process names it, no file activity for %d days" % ev["idle_days"]
        if ref:     # no script names it, but one builds names of its shape (~/nostromo-l3-$x, /home/builduser/nostromo-*): the owner reads that line first
            ev["shape_named_at"] = "%s:%s" % (ref[0]["file"], ref[0]["line"])
            reason += "; CAVEAT: %s builds names of this shape, read that line before allowing it" % ev["shape_named_at"]
        if allowed(f, config):
            add("remove-family", f, reason + "; named in the allow file", ev)
        else:
            add("needs-owner-confirmation", f, reason + "; not removed until the allow file names it", ev, act=False)

    # 4b. folders with no reader in the code (ask_owner): always listed for their owner with a size. A top-level one
    #     that the family rule above already listed is not listed twice; one inside a never-list folder is only listed.
    said = {a["path"] for a in acts}
    for e in sorted(inventory.get("evidence") or [], key=lambda e: e["path"]):
        if e["path"] in said:
            continue
        why = protected_reason(e["path"], config, references, listed=True)
        if not why and e.get("symlink"):
            why = "a symlink"
        if why:
            kept.append((e["path"], why))
            continue
        busy = (" It is IN USE now: %s process(es) name it or hold a file open in it." % e.get("nproc")) if e.get("nproc") else ""
        add("needs-owner-confirmation", e, "no reader in the code (ask_owner in the policy): listed for its owner, removed by nobody "
            "until the owner does it or the allow file names a top-level folder." + busy,
            {"procs": e.get("nproc"), "idle_days": ((now - e["mtime"]) // 86400) if isinstance(e.get("mtime"), int) else None}, act=False)

    # 5. the ONE budget: with more than start_used_pct of the disk used, warm targets of idle slots go, least recently
    #    used first, until restore_used_pct is used. Everything planned above counts toward it first.
    lines = budget_lines(host, config)
    if not isinstance(free, int) or lines is None:
        kept.append(("(targets)", "free space or the disk's size could not be read: the budget decides nothing"))
    elif free >= lines[0]:
        kept.append(("(targets)", "%.1f%% of the disk is used, not over %d%%: no warm target goes" % (100 - free * 100 / host["total"], config["start_used_pct"])))
    else:
        floor, restore = lines[0], lines[1]
        used_pct = 100 - free * 100 / host["total"]
        projected = free + sum(a["bytes"] or 0 for a in acts if a["act"])
        cands = []
        for name, s in inventory["slots"].items():
            ok, ev, whynot = idle[name]
            for t in s["targets"]:
                why = protected_reason(t["path"], config, references)
                if not why and not (t.get("name") or "").startswith(TARGET_PREFIX):
                    why = "not a remote-target-* folder"
                if not why and t.get("symlink"):
                    why = "a symlink"
                if not why and not ok:
                    why = "its slot is in use: " + whynot
                if not why and t.get("bytes") is not None and t["bytes"] < config["min_target_gb"] * GB:
                    why = "only %.1f GB: not worth a cold build" % (t["bytes"] / GB)
                guest = t.get("name") == GUEST_TARGET and config["guest_idle_h"] > 0
                if not why and guest and last_used(t) is None:
                    why = "its last write could not be read"
                if not why and guest and now - last_used(t) < config["guest_idle_h"] * 3600:
                    why = "written %d s ago: a guest target goes only after %d h with no write" % (now - last_used(t), config["guest_idle_h"])
                if why:
                    kept.append((t["path"], why))
                else:
                    cands.append((0 if guest else 1, slot_last_used(s) or now, last_used(t) or now, -(t.get("bytes") or 0), t["path"], t, ev))
        for e in inventory.get("centries") or []:        # a cargo target in a worktree folder (~/gatearm/target-sampleci-embed)
            if e.get("kind") != "target":
                continue
            why = protected_reason(e["path"], config, references)
            if not why and e.get("symlink"):
                why = "a symlink"
            if not why and e.get("nproc") != 0:
                why = "%s process(es) name it or hold a file open in it" % e.get("nproc")
            if not why and e.get("bytes") is not None and e["bytes"] < config["min_target_gb"] * GB:
                why = "only %.1f GB: not worth a cold build" % (e["bytes"] / GB)
            if why:
                kept.append((e["path"], why))
            else:
                cands.append((1, last_used(e) or now, last_used(e) or now, -(e.get("bytes") or 0), e["path"], e, {"procs": 0}))
        strips = config["strip_own"] and used_pct < config["urgent_used_pct"]
        can = lambda t: bool(strips and t.get("dir") and t.get("name") != GUEST_TARGET and not t.get("stripped"))     # noqa: E731
        # an emptied one goes whole only after every other slot's target has given up our own crates
        for _, slot_used, used, _, _, t, ev in sorted(cands, key=lambda c: (c[0], bool(strips and c[5].get("stripped"))) + c[1:5]):
            if projected >= restore:
                kept.append((t["path"], "the budget is met before its turn (its slot was last used %d s ago)" % (now - slot_used)))
                continue
            if can(t):
                part = int((t.get("bytes") or 0) * STRIP_SHARE)
                add("strip-target", dict(t, bytes=part), "%.1f%% of the disk is used, over %d%%: our own crates go from this warm target, the outside crates stay; its "
                    "slot idle for %d s (the longest-idle slot first, until %d%% is used)" % (used_pct, config["start_used_pct"], now - slot_used, config["restore_used_pct"]),
                    dict(ev, last_used_s=now - used, slot_idle_s=now - slot_used, used_pct=round(used_pct, 1), target_bytes=t.get("bytes")))
                projected += part
                continue
            add("clean-target", t, "%.1f%% of the disk is used, over %d%%: warm target, its slot idle for %d s and itself last built into "
                "%d s ago (the longest-idle slot first, until %d%% is used)" % (used_pct, config["start_used_pct"], now - slot_used, now - used, config["restore_used_pct"]),
                dict(ev, last_used_s=now - used, slot_idle_s=now - slot_used, used_pct=round(used_pct, 1)))
            projected += t.get("bytes") or 0

    # 6. the temp folders: one batch a folder, every pass, whatever the free space. The host makes the list again itself.
    for t in sorted(inventory.get("tmp") or [], key=lambda t: t.get("dir") or ""):
        if t.get("dir") in tmp_dirs(config) and (t.get("removable") or 0) > 0:
            n = min(t["removable"], config["tmp_batch"])
            add("clean-tmp", {"path": t["dir"], "bytes": None, "size_note": "not measured: nothing inside an entry is read"},
                "%d of %d dead entr%s: owned by the host user, unchanged for over %d h, no process has one as cwd, open file, socket or mount, "
                "not a socket, a fifo or a lock file, none on the keep list or of a name a live script uses" % (
                    n, t["removable"], "y" if n == 1 else "ies", config["tmp_idle_h"]),
                {"removable": t["removable"], "in_use": t.get("in_use"), "kept_by_name": t.get("kept_by_name"),
                 "sockets_fifos_locks": t.get("special"), "oldest": (t.get("oldest") or [])[:5]}, count=n)

    # the cap of one pass. A temp batch is outside it: a backlog of hundreds of offload keys must not hold it off for hours
    doing = [a for a in acts if a["act"] and a["action"] != "clean-tmp"]
    for a in doing[config["max_actions"]:]:
        a["act"] = False
        a["action"] = "deferred"
        a["reason"] += "; over max_actions for one pass, next pass"
    for scope in SCOPES:
        if scope in off:
            kept.append(("(scope %s)" % scope, "is OFF: %d path(s) it would have listed are not planned (scopes in the policy, or --scope)" % off[scope]))
    return acts, kept


def plan(inventory, config, references):
    """The decision. Pure. -> the ordered list of actions, each {"action", "act", "path", "bytes", "reason", "evidence"}.
    Order: leftovers (*.reclaim-<stamp>) first of all, then dead offload keys oldest first, then orphan row worktrees,
    then stale families the allow file names, then, only with more than start_used_pct of the disk used, warm targets
    least recently used first until restore_used_pct is projected, then one batch of each temp folder.
    "needs-owner-confirmation" entries (act False) are stale families the allow file does not name: listed, never
    removed. A family a live script names outright is never listed and never removed, allowed or not; one whose
    name a script could only be BUILDING (a glob or a variable) is listed with that line as a caveat. inventory: parse_inventory(); config: load_config() plus "protect" and "allow" lists; references:
    gather_references()."""
    return _judge(inventory, config, references)[0]


# ---------------------------------------------------------------- printing, logging, the pass
def gb(n):
    return "   ?" if n is None else "%.1f" % (n / GB)


def gib(n):
    """Bytes as df -BG prints them: whole GiB (2^30 bytes), rounded up."""
    return "?" if not isinstance(n, int) else "%dG" % -(-n // (1 << 30))


SCOPE_TITLE = {
    "reclaim": "leftovers a cleaner renamed aside and never finished deleting",
    "offload": "dead offload keys (~/offload/<key>), oldest first",
    "gatearm": "dead check-arm worktrees (~/gatearm/wt-<PR>-par), oldest first, through git",
    "worktrees": "orphan row worktrees of idle slots, through git",
    "owners": "stale families the allow file names",
    "budget": "warm targets of idle slots, the longest-idle slot first",
    "tmp": "dead entries of the host's temp folders",
}


def dry_text(host, inventory, config, references, actions, kept, verbose=False):
    """The dry list: a header, then ONE list for each scope that is on, in the order of a pass."""
    h = inventory["host"]
    out = []
    slots = inventory["slots"]
    on = scopes_on(config)
    idle_n = sum(1 for s in slots.values() if slot_idle(s, references)[0])
    lines = budget_lines(h, config)
    used = "?" if lines is None or not isinstance(h.get("free"), int) else "%.1f" % (100 - h["free"] * 100 / h["total"])
    out.append("disk-janitor DRY %s %s: %s%% of the disk used (free %s GB of %s GB); load1 %s (ceiling %d)" % (
        host, T.iso(h.get("now")), used, gb(h.get("free")), gb(h.get("total")), h.get("load1"), config["load_max"]))
    out.append("  units: GB = 10^9 bytes, as the store and the watchdog count; df -BG shows GiB: %s of %s. The policy keys on the percentages." % (
        gib(h.get("free")), gib(h.get("total"))))
    out.append("  scopes ON, in the order of a pass: %s. OFF: %s" % (", ".join(on) or "none", ", ".join(x for x in SCOPES if x not in on) or "none"))
    out.append("  budget (scope budget): warm targets start to go over %d%% used (under %s GB free) and go on to %d%% (%s GB free)" % (
        config["start_used_pct"], gb(lines[0] if lines else None), config["restore_used_pct"], gb(lines[1] if lines else None)))
    out.append("  slots with a lock: %d (%d idle now); the store's rows: %s; picks in the last %d s: %s; reference grep: %s (%d files in %d folders)" % (
        sum(1 for s in slots.values() if s.get("lock1") != "missing"), idle_n,
        references.get("rows_note") if references.get("rows_ok") else "NOT USABLE, " + str(references.get("rows_note")),
        config["pick_recent_s"], (" ".join(sorted(references.get("picked") or {})) or "none") if references.get("picks_ok") else "LEDGER NOT READ",
        "complete" if references.get("complete") else "NOT COMPLETE",
        sum(r["files"] for r in references.get("roots") or []), len(references.get("roots") or [])))
    arms = references.get("arms") or {}
    if inventory.get("centries"):
        out.append("  check arms live on the fleet box: %s; armed in the last %d s: %s" % (
            ("PR " + " ".join(str(p) for p in sorted(arms.get("units") or {})) if arms.get("units") else "none") if arms.get("ok") else "UNITS NOT LISTED",
            config["arm_marker_s"], " ".join(str(p) for p in sorted(arms.get("markers") or {})) or "none"))
    for r in references.get("roots") or []:
        if r.get("error"):
            out.append("  reference folder %s (%s): %s" % (r["name"], r["dir"], r["error"]))
    for x in inventory.get("holds") or []:
        out.append("  REUSE-HOLD %s: %s%s (%s)" % (x.get("file"), {"live": "LIVE, its slot is in use", "unreadable": "NOT READABLE, every slot is in use", "dead": "dead, protects nothing"}.get(x.get("state"), x.get("state")),
                                             (" [" + x["target"][len(config["host_root"].rstrip("/")) + 1:] + "]") if x.get("target") else "", x.get("why")))
    if h.get("cleaners"):
        out.append("  ANOTHER CLEANER is running on the host: " + h["cleaners"])
    out.append("  the inventory took %s s on the host (%s processes read)" % ((inventory.get("end") or {}).get("secs"), h.get("procs_seen")))
    if (inventory.get("end") or {}).get("measure_stopped"):
        out.append("  sizes: measuring stopped early (%s); a size shown as ? was not measured" % inventory["end"]["measure_stopped"])
    doing = [a for a in actions if a["act"]]
    n = 0
    for scope in on:
        mine = [a for a in doing if a.get("scope") == scope]
        later = [a for a in actions if a.get("scope") == scope and a["action"] == "deferred"]
        known = sum(a["bytes"] or 0 for a in mine)
        out.append("")
        out.append("SCOPE %s: %s. WOULD ACT on %d path(s), %s GB measured, %d of unknown size%s" % (
            scope, SCOPE_TITLE[scope], len(mine), gb(known), sum(1 for a in mine if a["bytes"] is None),
            (", and %d more deferred to later passes (%s GB measured)" % (len(later), gb(sum(a["bytes"] or 0 for a in later)))) if later else ""))
        if scope == "tmp":      # the largest first (the reviewer, 13 Dec 2026)
            for t in inventory.get("tmp") or []:
                if "measured" not in t:
                    continue
                out.append("  TOP %d BY SIZE in %s, of the %d dead entr%s measured (%s GB together; one pass takes %d at most)%s:" % (
                    len(t.get("top") or []), t.get("dir"), t.get("measured") or 0, "y" if t.get("measured") == 1 else "ies", gb(t.get("measured_bytes") or 0),
                    config["tmp_batch"], (" [" + t["top_note"] + "]") if t.get("top_note") else ""))
                out += ["      %8s GB  %s/%s" % (gb(x[0]), t.get("dir"), x[1]) for x in t.get("top") or []]
        for a in mine:
            n += 1
            if a["action"] == "clean-tmp":
                out.append("  %3d %-16s %8d entries  %s" % (n, a["action"], a.get("count") or 0, a["path"]))
            else:
                out.append("  %3d %-16s %8s GB  %s" % (n, a["action"], gb(a["bytes"]), a["path"]))
            out.append("        why: %s" % a["reason"])
            out.append("        evidence: %s%s" % (json.dumps(a["evidence"], sort_keys=True),
                                                   "" if a["bytes"] is not None else "   (size: %s)" % a.get("size_note")))
        out += ["      (deferred) %8s GB  %s" % (gb(a["bytes"]), a["path"]) for a in later]
        if scope == "tmp":
            for t in inventory.get("tmp") or []:
                out.append("  TEMP FOLDER %s: %d dead entr%s (one pass takes %d at most); left alone: %d in use by a process, %d kept by name, "
                           "%d sockets, fifos and lock files, %d with odd names" % (
                               t.get("dir"), t.get("removable") or 0, "y" if t.get("removable") == 1 else "ies", config["tmp_batch"],
                               t.get("in_use") or 0, t.get("kept_by_name") or 0, t.get("special") or 0, t.get("odd_names") or 0))
                if t.get("families"):
                    out.append("    by name shape (N = digits): " + ", ".join("%s x%d" % (f[0], f[1]) for f in t["families"]))
                if t.get("oldest"):
                    out.append("    the oldest: " + ", ".join(t["oldest"]))
            if references.get("tmp_note"):
                out.append("  TEMP FOLDERS: " + references["tmp_note"])
        if scope == "owners":
            ask = [a for a in actions if a["action"] == "needs-owner-confirmation"]
            out.append("  NEEDS OWNER CONFIRMATION (%d), %s GB measured. None is removed until its name is in %s:" % (
                len(ask), gb(sum(a["bytes"] or 0 for a in ask)), state_path("disk-janitor-allow.txt")))
            for a in ask:
                out.append("      %8s GB  %s" % (gb(a["bytes"]), a["path"]))
                out.append("        why: %s%s" % (a["reason"], "" if a["bytes"] is not None else "   (size: %s)" % a.get("size_note")))
    known = sum(a["bytes"] or 0 for a in doing)
    out.append("")
    out.append("TOTAL over the scopes that are on: %d path(s), %s GB measured, %d of unknown size; free space after, if all go: about %s GB" % (
        len(doing), gb(known), sum(1 for a in doing if a["bytes"] is None),
        gb(h["free"] + known) if isinstance(h.get("free"), int) else "?"))
    out += ["  %s %s" % k for k in kept if k[0].startswith("(scope ")]
    kw = kept_worktrees(inventory)
    out.append("KEPT WORKTREES (their own family, never removed): %d on %d slot(s); %d measured, %s GB (only idle slots are measured, in dry mode)" % (
        kw["count"], kw["slots"], kw["measured"], gb(kw["bytes"])))
    share = row_share_bytes(inventory, config)
    over = []
    for name, s in sorted(slots.items()):
        sized = [t["bytes"] for t in s["targets"] if t.get("bytes") is not None]
        if share and sized and len(sized) == len(s["targets"]) and sum(sized) > share:
            over.append("  OVER-SHARE %s: its targets hold %s GB, a row's share is %s GB" % (name, gb(sum(sized)), gb(share)))
    out.append("ROW SHARE: %s GB for both targets of one slot (measured idle slots over it: %d)" % (gb(share), len(over)))
    out += over
    rest = [k for k in kept if not k[0].startswith("(scope ")]
    if verbose:
        out.append("")
        out.append("LEFT ALONE (%d), and why:" % len(rest))
        out += ["  %s: %s" % k for k in rest]
    else:
        out.append("LEFT ALONE: %d candidate(s); --verbose lists each with its reason." % len(rest))
    return "\n".join(out)


def other_cleaner_active(cfg):
    """Never two cleaners. -> the name of another cleaner that is running on this box, or None: a unit of
    other_cleaner_units that is active (a read-only `systemctl --user is-active`), or a process whose command line
    matches other_cleaner_re."""
    for u in cfg["other_cleaner_units"].split():
        rc, out, _ = T.run(["systemctl", "--user", "is-active", u], timeout=15)
        if out.strip() in ("active", "activating"):
            return "unit " + u
    rx = re.compile(cfg["other_cleaner_re"]) if cfg["other_cleaner_re"] else None
    me = os.getpid()
    for p in glob.glob("/proc/[0-9]*/cmdline") if rx else []:
        try:
            pid = int(p.split("/")[2])
            cmd = open(p, "rb").read().replace(b"\0", b" ").decode(errors="replace")
        except (OSError, ValueError):
            continue
        if pid != me and rx.search(cmd) and "disk_janitor" not in cmd:
            return "process %d (%s)" % (pid, cmd.strip()[:80])
    return None


def log_result(host, planned, result, path=None):
    """One JSON line per action taken or refused on the host: path, bytes, reason, the liveness evidence read by the
    plan and read again on the host, the result and the UTC time."""
    rec = {"ts": result.get("utc") or T.iso(), "host": host, "path": result.get("path"), "action": planned.get("action"),
           "bytes": planned.get("bytes"), "count": (result.get("evidence") or {}).get("count"),
           "reason": planned.get("reason"), "result": result.get("result"),
           "why": result.get("why") or "", "evidence": {"plan": planned.get("evidence"), "host": result.get("evidence")},
           "free_before": result.get("free_before"), "free_after": result.get("free_after")}
    if result.get("override"):      # the load ceiling was passed because the disk is past the urgent line: said on the line itself
        rec.update({k: result.get(k) for k in ("override", "used_pct", "load1", "ceiling")})
    with open(path or state_path("disk-janitor.jsonl"), "a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    return rec


def pass_line(host, fields, path=None):
    """A line of the pass itself in the JSON log (its start, each IO-BRAKE), beside the lines of its actions."""
    rec = dict({"ts": T.iso(), "host": host}, **{k: v for k, v in fields.items() if not (k == "ts" and v is None)})
    with open(path or state_path("disk-janitor.jsonl"), "a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    return rec


def summary(host, mode, rec, secs):
    """The one line a pass prints: free space before and after (GB of 10^9 bytes, and GiB as df -BG shows them), actions
    done by scope, bytes freed by the before/after difference, IO-BRAKEs and elapsed seconds."""
    by = rec.get("by_scope") or {}
    diff = rec.get("freed_by_difference")
    return ("disk-janitor %s %s: %s; free %s GB (%s) -> %s GB (%s); freed by the difference %s GB; actions %s; io_brakes %d (%d s braked); "
            "scheduler %s (ionice %s); elapsed %d s" % (
                mode, host, rec.get("result"), gb(rec.get("free_before")), gib(rec.get("free_before")), gb(rec.get("free_bytes")), gib(rec.get("free_bytes")),
                gb(diff) if isinstance(diff, int) else "?", ", ".join("%s %d" % (x, by[x]) for x in SCOPES if x in by) or "none",
                rec.get("io_brakes") or 0, rec.get("io_braked_s") or 0, rec.get("scheduler") or "?",
                {True: "effective", False: "NOT effective"}.get(rec.get("ionice_effective"), "?"), secs))


def write_last(hosts, path=None):
    """<STATE>/disk-janitor.last: the dead-man file. Written by EVERY apply pass, whatever it did: t (when), ok_t (the
    last pass that read a host and decided, or was skipped for a stated reason), and each host's free bytes and
    actions. A watchdog rule reads its age (train/patches/janitor-silent)."""
    path = path or state_path("disk-janitor.last")
    try:
        prev = json.load(open(path))
    except (OSError, ValueError):
        prev = {}
    now = T.now()
    good = all(h.get("ok") for h in hosts.values()) if hosts else False
    rec = {"ts": T.iso(now), "t": now, "ok_t": now if good else prev.get("ok_t"), "hosts": hosts}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    os.replace(tmp, path)
    return rec


def one_pass(host, cfg, mode, conn=None, runner=None, args=None, out=print, roots=None, rr=None):
    """One host, one pass. mode "dry" prints and writes nothing; "apply" acts. -> the pass record (for the dead-man file
    and the janitor.pass event). ok is True for a pass that decided, and for a skip with a stated reason."""
    runner = runner or T.ssh_host
    rec = {"mode": mode, "ok": False, "result": "", "free_bytes": None, "actions": 0, "bytes_freed": 0, "planned": 0, "overrides": 0,
           "io_brakes": 0, "io_braked_s": 0, "by_scope": {}, "free_before": None}
    verbose = bool(args and args.verbose)
    if mode == "apply" and os.path.exists(state_path("DISK-JANITOR-OFF")):
        rec.update(ok=True, result="off: %s is present" % state_path("DISK-JANITOR-OFF"))
        return rec
    if T.host_stopped(host):
        rec.update(ok=True, result="skipped: the host is stopped (HOST-STOPPED-%s)" % host)
        return rec
    cfg = dict(cfg)
    cfg["protect"] = load_list(state_path("disk-janitor-protect.txt"))
    cfg["allow"] = load_list(state_path("disk-janitor-allow.txt"))
    allow_names = [a.rstrip("/").split("/")[-1] for a in cfg["allow"]]
    # the temp-folder names a live script, a HOLD file or the protect file names: read first, they go into both scripts.
    # When that grep is not whole the temp folders are not looked at this pass.
    on = scopes_on(cfg)
    rec["scopes"] = " ".join(on)
    keep, keep_ok = None, True
    if "tmp" in on:
        names, prefixes, keep_ok = tmp_keep_names(cfg, roots, rr)
        for pat in cfg["protect"]:
            for d in tmp_dirs(cfg):
                if pat.startswith(d + "/") and SAFE_NAME.match(pat[len(d) + 1:].split("/")[0]):
                    names.add(pat[len(d) + 1:].split("/")[0])
        keep = (names, prefixes) if keep_ok else None
    script = inventory_script(cfg, all_sizes=bool(args and args.all_sizes), size_families="all" if mode == "dry" else allow_names, keep_names=keep)
    rc, text, err = runner(host, script, timeout=cfg["inventory_timeout_s"])
    inv = parse_inventory(text)
    if rc != 0 or not inv["complete"]:
        rec["result"] = "error: the inventory did not come back whole (rc %s, %d bad line(s)): %s" % (rc, inv["bad_lines"], (err or "").strip()[-160:])
        return rec
    h = inv["host"]
    rec["free_bytes"] = h.get("free")
    refs = gather_references(inv, cfg, host, conn, roots=roots, rr=rr)
    refs["tmp_note"] = "" if keep_ok else "NOT LOOKED AT: the grep for the names live scripts use was not complete"
    actions, kept = _judge(inv, cfg, refs)
    blind = []          # an input the slots are judged by is missing: the pass still runs, and is a FAILED pass on record
    if not refs["rows_ok"]:
        blind.append("the store's row list (%s)" % refs["rows_note"])
    if not refs["picks_ok"]:
        blind.append("the picker's ledger rr/slotpick-recent.txt")
    if not refs["complete"] or not keep_ok:
        blind.append("the reference grep (%s)" % ("; ".join("%s: %s" % (r["dir"], r["error"]) for r in refs["roots"] if r["error"]) or "a file could not be read"))
    if "gatearm" in on and inv.get("centries") and not (refs.get("arms") or {}).get("ok"):
        blind.append("the arm units on this box (systemctl --user list-units)")
    blind = ("; NOT READ, so nothing that depends on it went: " + ", ".join(blind)) if blind else ""
    doing = [a for a in actions if a["act"]]
    rec["planned"] = len(doing)
    rec["needs_owner"] = sum(1 for a in actions if a["action"] == "needs-owner-confirmation")
    if mode == "dry":
        if args and args.json:
            out(json.dumps({"host": host, "inventory": inv, "references": refs, "actions": actions,
                            "kept": [{"path": p, "why": w} for p, w in kept]}, sort_keys=True))
        else:
            out(dry_text(host, inv, cfg, refs, actions, kept, verbose))
        rec.update(ok=not blind, result="dry: %d would go%s" % (len(doing), blind))
        return rec
    if not doing:
        rec.update(ok=not blind, result="nothing to do" + blind)
        return rec
    # Never two cleaners OF THE SAME THING. The old loop cleans slot targets and nothing else, and the budget scope is
    # what replaces it: with budget on, a pass stands back while that loop runs. The other scopes do not meet it.
    other = None
    if "budget" in on:
        other = other_cleaner_active(cfg) or (("on the host: " + h["cleaners"]) if h.get("cleaners") else None)
    if other:
        rec["result"] = "error: another cleaner is running (%s) and the budget scope is on: never two cleaners, nothing was touched" % other
        return rec
    lines = budget_lines(h, cfg)
    urgent = isinstance(h.get("free"), int) and lines is not None and h["free"] < lines[2]
    try:
        over = float(h.get("load1")) >= cfg["load_max"]
    except (TypeError, ValueError):
        over = True
    # The whole pass is skipped for load only when nothing in it may act at any load: reclaim, offload and gatearm are
    # paced by the IO-BRAKE on the host, not by load (the reviewer, 13 Dec 2026).
    if over and not urgent and not any(a.get("scope") in ANY_LOAD for a in doing):
        rec.update(ok=not blind, result="skipped for load: load1 %s is at or over the ceiling %d (%d action(s) wait)%s" % (h.get("load1"), cfg["load_max"], len(doing), blind))
        return rec
    # offload keys: take each key's own lock (offload.sh's /tmp/offload-<key>.lock) for the length of the pass
    keys = {os.path.basename(a["path"]): a for a in doing if a["action"] == "remove-offload"}
    held, busy = hold_offload_locks(sorted(keys), cfg)
    try:
        for k in sorted(busy):
            log_result(host, keys[k], {"path": keys[k]["path"], "result": "skipped", "why": "an offload run took the key's lock (%s) after the plan" % offload_lock(k, cfg),
                                       "evidence": {"offload_lock": "held"}})
        doing = [a for a in doing if not (a["action"] == "remove-offload" and os.path.basename(a["path"]) in busy)]
        script = apply_script(cfg, doing, keep_names=keep)
        try:   # the exact text sent, kept for the reader of the log
            with open(state_path("disk-janitor-last-apply.sh"), "w") as f:
                f.write(script)
        except OSError:
            pass
        rc, text, err = runner(host, script, timeout=cfg["apply_timeout_s"])
    finally:
        for fd in held.values():
            os.close(fd)
    results, start, end, gone = parse_results(text)
    start = start or {}
    rec.update(scheduler=start.get("scheduler"), device=start.get("device"), ionice_effective=start.get("ionice_effective"),
               free_before=start.get("free"), io_brake=start.get("io_brake"))
    # the first line of the pass in the log: the I/O scheduler (ionice -c3 slows a delete only under bfq), then each brake
    pass_line(host, {"pass": "start", "scopes": rec.get("scopes"), "planned": len(doing), "device": start.get("device"), "scheduler": start.get("scheduler"),
                     "ionice_effective": start.get("ionice_effective"), "free_before": start.get("free"), "load1": start.get("load1"),
                     "io_avg10": start.get("io_avg10"), "io_brake_available": start.get("io_brake"), "notes": start.get("notes") or []})
    for b in start.get("brakes") or []:
        pass_line(host, {"event": "IO-BRAKE" if b.get("k") == "brake" else "IO-BRAKE-END", "avg10": b.get("avg10"), "action_index": b.get("index"),
                         "line": cfg["io_brake_avg10"], "waited": b.get("waited"), "ts": b.get("utc")})
    if gone:   # every temp entry removed, by name, beside the log (one line each would drown the log itself)
        with open(state_path("disk-janitor-tmp-removed.log"), "a") as f:
            f.write("".join("%s %s %s\n" % (T.iso(), host, g) for g in gone))
    by_path = {a["path"]: a for a in doing}
    for r in results:
        p = by_path.get(r.get("path"))
        if p is None:
            continue
        line = log_result(host, p, r)
        rec["overrides"] += 1 if r.get("override") else 0
        if r.get("result") in ("deleted", "removed", "partial"):
            rec["actions"] += 1
            rec["by_scope"][p.get("scope")] = rec["by_scope"].get(p.get("scope"), 0) + 1
        if r.get("result") in ("deleted", "removed"):
            rec["bytes_freed"] += p.get("bytes") or 0
        rec["tmp_removed"] = rec.get("tmp_removed", 0) + int(((r.get("evidence") or {}).get("count") or 0) if r.get("kind") == "tmp" else 0)
        try:
            T.emit(conn, "janitor.act", host, **{k: line[k] for k in ("path", "action", "bytes", "result", "why", "reason")})
        except Exception:   # noqa: BLE001  (the JSON line above is the record; the event is a copy)
            pass
        if verbose:
            out("%s %s %s %s" % (r.get("result"), p["action"], r.get("path"), r.get("why") or ""))
    if end is None:
        rec["result"] = "error: the apply script did not finish (rc %s; %d of %d action(s) reported): %s" % (rc, len(results), len(doing), (err or "").strip()[-160:])
        return rec
    rec["free_bytes"] = end.get("free", rec["free_bytes"])
    rec.update(io_brakes=end.get("io_brakes") or 0, io_braked_s=end.get("io_braked_s") or 0, waiting=end.get("waiting") or 0, host_secs=end.get("secs"))
    if isinstance(rec.get("free_before"), int) and isinstance(rec["free_bytes"], int):
        rec["freed_by_difference"] = rec["free_bytes"] - rec["free_before"]
    if end.get("ended") == "IO-BRAKE":      # a clean end: what was done is done, the rest waits for the next pass
        rec.update(ok=not blind, result="ended on IO-BRAKE: I/O pressure (some avg10) stayed over %d through %d brake(s), %d s of waiting in this pass "
                   "(a brake ends the pass after %d s, or when the pass's own %d s are up); %d of %d planned action(s) acted, %d wait%s" % (
                       cfg["io_brake_avg10"], rec["io_brakes"], rec["io_braked_s"], cfg["io_brake_max_s"], cfg["apply_budget_s"], rec["actions"], len(doing), rec["waiting"], blind))
        return rec
    late = (" (%d left for the next pass: the pass's time was up)" % end["late"]) if end.get("late") else ""
    ovr = (" (%d under DISK-OVERRIDE: load at or over the ceiling, disk past %d%% used)" % (rec["overrides"], cfg["urgent_used_pct"])) if rec["overrides"] else ""
    rec.update(ok=not blind, result="applied: %d of %d planned action(s) acted%s%s%s" % (rec["actions"], len(doing), ovr, late, blind))
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description="The build train's disk janitor. Dry by default.")
    ap.add_argument("--dry", action="store_true", help="list what would go, with sizes; write nothing (the default)")
    ap.add_argument("--apply", action="store_true", help="act on the plan (the service's mode)")
    ap.add_argument("--host", action="append", help="a build host (default: every host of trainlib.HOSTS that is not stopped)")
    ap.add_argument("--scope", help="the scopes to plan, comma-separated, or all (default: scopes in the policy). One of: " + ", ".join(SCOPES))
    ap.add_argument("--verbose", action="store_true", help="also list every candidate left alone, with its reason")
    ap.add_argument("--all-sizes", action="store_true", help="measure every idle slot's targets even above the floor")
    ap.add_argument("--max-actions", type=int, metavar="N", help="at most N actions this run (overrides max_actions in the policy)")
    ap.add_argument("--measure-budget", type=int, help="seconds of du the inventory may spend (default: measure_budget_s)")
    ap.add_argument("--json", action="store_true", help="dry mode: print the inventory, references and plan as one JSON object")
    ap.add_argument("--row-check", metavar="SLOT", help="one row's use against its share: exit 0 within, 3 over, 4 not known")
    ap.add_argument("--print-inventory-script", action="store_true", help="print the read-only host script and send nothing")
    ap.add_argument("--print-row-check", metavar="SLOT", help="print the row-check script for a launcher to run on the host")
    a = ap.parse_args(argv)
    if a.apply and a.dry:
        ap.error("--dry and --apply are not used together")
    cfg = load_config()
    for line in cfg["_ignored"]:
        print("disk-janitor: config line ignored: " + line, file=sys.stderr)
    if a.scope:
        cfg["scopes"] = a.scope.replace(",", " ")
    try:
        scopes_on(cfg)
    except ValueError as e:
        ap.error(str(e))
    if a.max_actions is not None:
        if a.max_actions < 1:
            ap.error("--max-actions takes a number from 1 up")
        cfg["max_actions"] = a.max_actions
    if a.measure_budget:
        cfg["measure_budget_s"] = a.measure_budget
        cfg["du_timeout_s"] = max(cfg["du_timeout_s"], a.measure_budget // 3)      # one 171 GB leftover takes more than 120 s
        cfg["inventory_timeout_s"] = max(cfg["inventory_timeout_s"], a.measure_budget + 120)
    hosts = a.host or list(T.HOSTS)
    if a.print_inventory_script:
        names, prefixes, whole = tmp_keep_names(cfg)
        print(inventory_script(cfg, all_sizes=a.all_sizes, keep_names=(names, prefixes) if whole else None))
        return 0
    if a.print_row_check or a.row_check:
        slot = a.print_row_check or a.row_check
        host = next((h for h in hosts if not T.host_stopped(h)), None)
        if a.print_row_check:
            share = cfg["row_share_gb"] * GB
            if not share:
                print("disk-janitor: --print-row-check needs row_share_gb in the config (the share is not read from a host here)", file=sys.stderr)
                return 2
            print(row_check_script(cfg, slot, share))
            return 0
        if host is None:
            print("JANITOR-ROW-SHARE slot=%s verdict=UNKNOWN why=no-host" % slot)
            return 4
        share = cfg["row_share_gb"] * GB
        if not share:
            rc, text, _ = T.ssh_host(host, inventory_script(dict(cfg, measure_budget_s=0)), timeout=cfg["inventory_timeout_s"])
            share = row_share_bytes(parse_inventory(text), cfg) if rc == 0 else None
        if not share:
            print("JANITOR-ROW-SHARE slot=%s verdict=UNKNOWN why=share-not-known" % slot)
            return 4
        rc, text, _ = T.ssh_host(host, row_check_script(cfg, slot, share), timeout=cfg["du_timeout_s"] * 2 + 60)
        line = next((x for x in text.splitlines() if x.startswith("JANITOR-ROW-SHARE ")), None)
        print(line or "JANITOR-ROW-SHARE slot=%s verdict=UNKNOWN why=no-answer rc=%s" % (slot, rc))
        return rc if line and rc in (0, 3, 4) else 4

    mode = "apply" if a.apply else "dry"
    conn, lock = None, None
    if mode == "apply":
        os.makedirs(T.STATE, exist_ok=True)
        lock = open(state_path("disk-janitor.lock"), "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("disk-janitor: another apply pass holds %s; this one does nothing" % state_path("disk-janitor.lock"), file=sys.stderr)
            return 0
        try:
            conn = T.db()
        except Exception as e:   # noqa: BLE001
            print("disk-janitor: the store could not be opened (%s: %s); nothing in a slot goes this pass" % (type(e).__name__, e), file=sys.stderr)
    else:
        try:
            conn = T.db(readonly=True)
        except Exception as e:   # noqa: BLE001
            print("disk-janitor: the store could not be opened read-only (%s: %s)" % (type(e).__name__, e), file=sys.stderr)
    recs, t0 = {}, time.time()
    for host in hosts:
        try:
            rec = one_pass(host, cfg, mode, conn=conn, args=a)
        except Exception as e:   # noqa: BLE001  (a pass that breaks still writes its dead-man line, as a failure)
            rec = {"mode": mode, "ok": False, "result": "error: %s: %s" % (type(e).__name__, e), "free_bytes": None, "actions": 0,
                   "bytes_freed": 0, "planned": 0, "overrides": 0, "io_brakes": 0, "io_braked_s": 0, "by_scope": {}, "free_before": None}
        recs[host] = rec
        if mode == "apply":
            print(summary(host, mode, rec, int(time.time() - t0)), flush=True)
        elif not rec["ok"] or rec["result"].startswith("skipped"):
            print("disk-janitor %s %s: %s%s" % (mode, host, rec["result"],
                                               "" if rec["free_bytes"] is None else "; free %s GB" % gb(rec["free_bytes"])), flush=True)
        if mode == "apply":
            try:
                T.emit(conn, "janitor.pass", host, mode=mode, ok=rec["ok"], result=rec["result"], actions=rec["actions"], overrides=rec.get("overrides", 0),
                       io_brakes=rec.get("io_brakes", 0), io_braked_s=rec.get("io_braked_s", 0), scheduler=rec.get("scheduler"),
                       ionice_effective=rec.get("ionice_effective"), by_scope=rec.get("by_scope") or {},
                       planned=rec["planned"], bytes_freed=rec["bytes_freed"], secs=int(time.time() - t0),
                       disk_free_gb=None if rec["free_bytes"] is None else round(rec["free_bytes"] / GB, 1))
                if conn is not None:
                    conn.commit()
            except Exception as e:   # noqa: BLE001
                print("disk-janitor: the janitor.pass event was not written (%s: %s)" % (type(e).__name__, e), file=sys.stderr)
    if mode == "apply":
        write_last(recs)
    return 0 if all(r["ok"] for r in recs.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
