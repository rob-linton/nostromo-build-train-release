#!/usr/bin/env python3
"""watchdog.py: the build train's watchdog (WP3). It ALERTS and NEVER ACTS on the train.

Every pass (60 s) it gathers facts read-only (process list, systemd unit state, the live queue/hold/log files, the v3
state store), runs each rule over them, and records what changed:

  raised   event watchdog.alert (trainlib.emit) and a line in <STATE>/ALERTS.jsonl, when a condition first holds
  held     repeated in <STATE>/STATUS.md while it holds
  cleared  event watchdog.clear with how long it stood, and a line in ALERTS.jsonl

Open alerts live in kv `watchdog.open`; "since when" trackers in kv `watchdog.since`. STATUS.md is rewritten every pass
(temp file, then rename) so the observer and the XO read one page instead of ten logs.

Layout: gather() -> facts dict; rule_*(facts) -> [Alert] (pure, so each has a fixture test); transition() works out
raised / cleared against the open set; record() writes. Rules read only `facts`.

usage: watchdog.py [--once] [--dry]      --dry prints the alerts and the status page and writes nothing
"""
import argparse
import calendar
import collections
import json
import math
import os
import re
import sqlite3
import subprocess
import sys
import time
import traceback
import urllib.parse

if __name__ == "__main__" and os.environ.get("NOSTROMO_BUILD_TRAIN_LIVE_OPT_IN") != "1":
    print("This command is part of the historical build system. "
          "Use sandbox/WALKTHROUGH.md for the offline example.", file=sys.stderr)
    raise SystemExit(78)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import trainlib as T   # noqa: E402
import envdeny as E    # noqa: E402
import schedstate as SS  # noqa: E402
import guests as GU     # noqa: E402   who is a guest; the guest arm's standard checks (one definition, shared with the page and the planner)
import tailer           # noqa: E402   line_stamp: a merge-log line's stamp, time-only or full UTC


def _env(name, default):
    return int(os.environ.get("TRAIN_WD_" + name, default))


# Thresholds (seconds unless named otherwise). Each can be overridden by TRAIN_WD_<NAME>.
POLL_S = _env("POLL_S", 60)
LOOP_DOWN_GRACE_S = _env("LOOP_DOWN_GRACE_S", 45)        # must be seen down on two polls: a unit restart gap is not a page
INT_RUNNER_ABSENT_S = _env("INT_RUNNER_ABSENT_S", 900)   # the integration runner exits on an empty queue by design
HEARTBEAT_STALE_S = _env("HEARTBEAT_STALE_S", 300)
SILENT_SIGNER_S = _env("SILENT_SIGNER_S", 2700)
SILENT_PRUNE_S = _env("SILENT_PRUNE_S", 1800)
SILENT_MERGE_S = _env("SILENT_MERGE_S", 1200)
HOLD_WARN_S = _env("HOLD_WARN_S", 3600)
QUEUE_STUCK_S = _env("QUEUE_STUCK_S", 7200)
STALE_HOLD_MAIN_WARN_S = _env("STALE_HOLD_MAIN_WARN_S", 3 * 86400)   # on main: a label older than this, by GitHub's own event, is a warning (the observer, 8 Dec)
STALE_HOLD_S = _env("STALE_HOLD_S", 1800)     # a hold label still on a change this long after its receipt at the same head
RECEIPTS = os.environ.get("TRAIN_RECEIPTS", "/var/tmp/example-lane/gated-ok")   # the signer's receipt: gated-ok/<head40>
ROWS_WAIT_N = _env("ROWS_WAIT_N", 5)
SCHED_STALL_WARN_S = _env("SCHED_STALL_WARN_S", 300)   # the v3 engine deciding and no row started: page here,
SCHED_STALL_TRIP_S = _env("SCHED_STALL_TRIP_S", 600)   # the guard sets the engine aside here (sched_guard.py)
SCHED_TRIPPED_SHOW_S = _env("SCHED_TRIPPED_SHOW_S", 86400)
ROWS_WAIT_S = _env("ROWS_WAIT_S", 900)
LOAD_FREE = _env("LOAD_FREE", 60)
PICKER_WAIT_N = _env("PICKER_WAIT_N", 10)        # this many launches in one class waiting at the picker ...
PICKER_WAIT_S = _env("PICKER_WAIT_S", 1800)      # ... with a median REAL wait (the waiting process's age) over this ...
PICKER_WAIT_HELD_S = _env("PICKER_WAIT_HELD_S", 900)   # ... beside a host under LOAD_FREE, for this long
HOST_EMPTY_S = _env("HOST_EMPTY_S", 1800)
HOST_STALE_S = _env("HOST_STALE_S", 300)
CAP_ROWS_N = _env("CAP_ROWS_N", 20)
CAP_ROWS_S = _env("CAP_ROWS_S", 1200)
CAP_P90_S = _env("CAP_P90_S", 1800)
CAP_WINDOW_S = _env("CAP_WINDOW_S", 3600)
CAP_MIN_SAMPLES = _env("CAP_MIN_SAMPLES", 5)             # a 90th percentile of one or two rows is not a signal
DRIFT_STALE_S = _env("DRIFT_STALE_S", 1800)
GH_MIN_REMAINING = _env("GH_MIN_REMAINING", 800)
GH_EVERY_S = _env("GH_EVERY_S", 300)
MEM_SAMPLES = os.path.expanduser(os.environ.get("TRAIN_WD_MEM_SAMPLES", "~/train-v3/mem-samples.log"))   # load-sampler.sh MEMOUT
BUILD_HOST_SH = os.environ.get("TRAIN_WD_BH", "/var/tmp/lane-fleet/bh.sh")   # the sampler's way to the build machine
MEM_ZERO_S = _env("MEM_ZERO_S", 600)
OPTIONAL_RESULTS = os.path.expanduser(os.environ.get("TRAIN_WD_OPTIONAL_RESULTS", "~/train-v3/optional-run/results.log"))     # optional_run.py: tags mo..
PAIRWATCH_RESULTS = os.path.expanduser(os.environ.get("TRAIN_WD_PAIRWATCH_RESULTS", "~/train-v3/pairwatch/results.log"))
PAIR_RED_SHOW_S = _env("PAIR_RED_SHOW_S", 12 * 3600)   # a pair-watch RED stays on the page this long          # effective free memory at 0 this long running: the slot trial's brake (observer 20 Dec)
SCHED_SECURITY_TAGS = ("l6dnsched",)   # scheduled security rows (the nightly cargo-deny + cargo-audit row, rr/lintcut/sched-deny-audit.sh)
SCHED_SECURITY_LOOK_S = _env("SCHED_SECURITY_LOOK_S", 36 * 3600)   # read the newest one ended in this window (it runs nightly)
GH_GQL_READS = _env("GH_GQL_READS", 6)          # reads of the GraphQL endpoint per quota check (two counters answer it)
FROZEN_ROW_S = _env("FROZEN_ROW_S", 2700)
# A row's log is written at its start and at each step's end, and many rows are ONE long step: measured on the store
# 3-6 Dec, 388 of 2,702 single-step rows ran over 45 min with a silent log and ended normally; the longest ran 162 min.
# So a row still in its first step gets this longer limit (set it to 2700 for one flat 45-min limit).
FROZEN_ROW_FIRST_STEP_S = _env("FROZEN_ROW_FIRST_STEP_S", 10800)
FROZEN_ROW_MAX = _env("FROZEN_ROW_MAX", 10)
# A row kind whose clean runs are longer than the flat limit (14 Dec 2026: the scheduled full-surface classification gate,
# one silent step of 188-210 min, alerted at 3 h on every fire) gets FROZEN_ROW_USUAL_X times its longest rc-0 run of the
# last FROZEN_ROW_USUAL_DAYS days. HUNG-ROW still watches its CPU, so a truly hung long row is still caught.
FROZEN_ROW_USUAL_X = float(os.environ.get("TRAIN_WD_FROZEN_ROW_USUAL_X", "1.25"))
FROZEN_ROW_USUAL_DAYS = _env("FROZEN_ROW_USUAL_DAYS", 14)
# HUNG-ROW reads CPU time, not the log: on 6 Dec row l4g62x15499-b8135bf7-4 sat for 15 min with its test binary at 57 s of
# CPU and every thread waiting, and its log age said nothing (a log is written only at a row's start and each step's end).
# A row is flat when its process tree's CPU time grew by less than HUNG_ROW_FLAT_S (CPU seconds) and never dropped by
# more than HUNG_ROW_DROP_S (a real drop means a process ended: activity; a smaller one is a helper that ended while the
# host was reading /proc and was counted twice in one sample).
HUNG_ROW_FLAT_S = _env("HUNG_ROW_FLAT_S", 20)
HUNG_ROW_WARN_S = _env("HUNG_ROW_WARN_S", 900)
HUNG_ROW_PAGE_S = _env("HUNG_ROW_PAGE_S", 1800)
HUNG_ROW_DROP_S = _env("HUNG_ROW_DROP_S", 1)
HUNG_ROW_MAX = _env("HUNG_ROW_MAX", 10)
DISK_MIN_GB = _env("DISK_MIN_GB", 300)
# The row guard on a build host stops rows at 90% of the disk used: about 800 GB free on the 7,935 GB disks of worker_a and
# worker_b (read by df on 8 Dec 2026). The alert has to come BEFORE that line, with the time left at the current rate.
DISK_GUARD_GB = _env("DISK_GUARD_GB", 800)
DISK_WARN_MIN, DISK_PAGE_MIN = _env("DISK_WARN_MIN", 180), _env("DISK_PAGE_MIN", 60)       # minutes to the guard's line
DISK_WARN_ABOVE_GB, DISK_PAGE_ABOVE_GB = _env("DISK_WARN_ABOVE_GB", 400), _env("DISK_PAGE_ABOVE_GB", 100)   # by level alone
DISK_FAST_WINDOW_S, DISK_FAST_FALL_GB = _env("DISK_FAST_WINDOW_S", 600), _env("DISK_FAST_FALL_GB", 150)    # a fast fall: this much lost in this long
HOLD_LABEL_S = _env("HOLD_LABEL_S", 7200)
# Check arms: an arm's own run takes minutes (3 to 5 on 6 Dec), so 15 min with units active and no arm starting or ending
# means they wait (on each other, or on a lock). On 6 Dec they waited 50 min (00:32Z to 01:23Z) and nothing said so.
ARM_STALL_WARN_S = _env("ARM_STALL_WARN_S", 900)
ARM_STALL_PAGE_S = _env("ARM_STALL_PAGE_S", 1800)
ROWENV_STALE_S = _env("ROWENV_STALE_S", 1800)            # a host's row-environment report older than this is not judged
ROWENV_MAX_NAMES = _env("ROWENV_MAX_NAMES", 10)
STOP_CODES = (2, 6, 7)

LANE_SIX = os.environ.get("TRAIN_LANE_SIX", "/tmp/lane_six")
AGENT_SOCK = os.environ.get("TRAIN_BUILD_AGENT_SOCK", "/run/user/1000/nostromo-build.agent")
Q_MAIN = os.path.join(T.RR, "automerge-queue.txt")
Q_INT = os.path.join(T.RR, "automerge-queue-int.txt")
QUEUES = (("main", Q_MAIN, "HOLD-MAIN"), ("integration", Q_INT, "HOLD-INTEGRATION"))
HOLD_NAMES = ("HOLD-ALL", "HOLD-MAIN", "HOLD-INTEGRATION")
# Hold files that stop NO queue: each defers one gate while it exists. Named by the same alert as the queue holds, kept
# out of f["holds"] because rules over that ask "are merges held?". (name, what it keeps from happening)
GATE_HOLD_WARN_S = _env("GATE_HOLD_WARN_S", 86400)   # the observer, 9 Dec: info while it is a dated, deliberate hold; warn when forgotten
GATE_HOLDS = (("TL-HOLD-INT", "autocover from launching the whole-suite test gate (check-tests-lane) for changes not based on main"),)
AMRUN_STOPPED = os.path.join(T.STAGE89, "AMRUN-STOPPED")
LOOP2_OUT = os.path.join(LANE_SIX, "automerge-loop2.out")
MERGE_LOG = os.path.join(T.RR, "automerge.log")
# 17 Dec 2026 (observer ruling, optimiser): rr/rust-overlap.sh, the narrow compile check before a main or integration merge.
RUSTOV_LOG = os.path.join(T.RR, "rust-overlap.log")
RUSTOV_OFF = os.path.join(T.RR, "RUST-OVERLAP-OFF")
PRUNE_MARKER = "/var/tmp/lane-nine/union/.prune-loop.last"
SILENT_LOGS = {   # loop -> (log, threshold): three periods of the loop, rounded up
    "signer": (os.path.join(T.STAGE89, "autosign-timer.log"), SILENT_SIGNER_S),
    "union-prune": (os.path.join(T.UNION, "prune-loop.log"), SILENT_PRUNE_S),
    "merge-main": (MERGE_LOG, SILENT_MERGE_S),
}
# 16 Dec 2026 (observer, 16:41Z): automerge.log grows only on a merge or a refusal; the loop's every round (GUARD OK, ROUND
# held=N) goes to its unit output. A loop with only held or waiting entries was called silent while it ran a round a minute.
# Liveness is the newer of the two files.
MERGE_MAIN_OUT = os.path.join(T.RR, "loop-logs", "train-merge-main.out")
SILENT_EXTRA = {"merge-main": (MERGE_MAIN_OUT,)}


def silent_log_mtimes():
    out = {}
    for loop, (path, _) in SILENT_LOGS.items():
        ms = [m for m in [mtime(path)] + [mtime(x) for x in SILENT_EXTRA.get(loop, ())] if m is not None]
        out[loop] = max(ms) if ms else None
    return out
ARM_WORKER = os.environ.get("TRAIN_ARM_WORKER", os.path.join(os.path.dirname(T.RR.rstrip("/")), "arm_worker"))
ARM_UNIT_GLOBS = ("l6-arm-*", "l6-armpar-*")
ARM_LOG = re.compile(r"^run-.+-par\.log$")              # an arm appends `ARM <PR> ...` at its start and `ARM-DONE` at its end
ARM_RES = re.compile(r"^l6-.+-res-.+-par\.json$")       # and writes its result file at the end
ROWENV_POLICY = os.environ.get("TRAIN_ROWENV_POLICY", os.path.join(T.STAGE89, "after-cut", "gatemap3", "policy", "deny.json"))
ALERTS_FILE = os.path.join(T.STATE, "ALERTS.jsonl")
STATUS_FILE = os.path.join(T.STATE, "STATUS.md")

_B = r"^(?:\S*/)?bash (?:\S+/)?"   # anchored at argv[0]: a shell or editor that merely names the script does not match
# name, plain name, what it does, command-line pattern, units that may run it, what a person reads when it is down
LOOPS = (
    ("merge-main", "main merge loop", "merges signed changes into main",
     _B + r"automerge-loop2\.sh(?: |$)", ("l6-automerge-loop2", "train-merge-main"), LOOP2_OUT),
    ("merge-int", "integration merge runner", "merges signed changes into the integration branch",
     _B + r"amrun\.sh(?: |$)", ("train-merge-int",), os.path.join(T.STAGE89, "amrun.log")),
    ("signer", "signer timer", "every 10 min signs changes that passed every check into a merge queue",
     _B + r"autosign-timer\.sh(?: |$)", ("train-signer",), os.path.join(T.STAGE89, "autosign-timer.log")),
    ("union-prune", "union prune loop", "keeps the merged-result checks in step with the branch tips",
     _B + r"union-prune-loop\.sh(?: |$)", ("train-union-prune",), os.path.join(T.UNION, "prune-loop.log")),
    ("autocover", "autocover loop", "launches the test rows a change still needs",
     _B + r"autocover-loop\.sh(?: |$)", ("l6-autocover", "train-autocover"), "journalctl --user -u train-autocover"),
    ("slot-mover", "slot mover", "moves waiting rows to empty build slots",
     r"^(?:\S*/)?python3?(?:\.\d+)? (?:\S+/)?slot-mover\.py(?: |$)", ("l6-slot-mover", "train-slot-mover"),
     os.path.join(LANE_SIX, "mover-exit.log") + " and journalctl --user -u l6-slot-mover"),
    ("guest-intake", "guest intake", "takes in changes from outside authors",
     r"^(?:\S*/)?bash (?:-c while .*guest-intake\.py|(?:\S+/)?guest-intake-loop\.sh(?: |$))",
     ("l6-guest-intake", "train-guest-intake"), os.path.join(T.RR, "guest-state", "intake.out")),
    ("rampg-avoid-sync", "rampg avoid sync", "copies each build host's 'database memory is tight' flag to the slot picker",
     _B + r"rampg-avoid-sync\.sh(?: |$)", ("train-rampg-avoid-sync",), os.path.join(T.RR, "rampg-avoid-sync.log")),
    ("build-agent", "build ssh agent", "holds the key every loop uses to reach the build hosts",
     r"^(?:\S*/)?ssh-agent (?:-D )?-a " + re.escape(AGENT_SOCK) + r"(?: |$)", ("train-build-agent",),
     f"SSH_AUTH_SOCK={AGENT_SOCK} ssh-add -l (0 = a key is loaded)"),
)
# Loops retired on purpose: never LOOP-DOWN. union-prune: the union pre-gate is skipped on both branches (UNION-SKIP,
# Captain's PR-hour cut 12 Dec 2026 08:03Z; rr/automerge.sh and automerge-l9.sh), so its prune loop has no work (XO 13 Dec 22:5xZ).
LOOPS_RETIRED = {"union-prune": "UNION-SKIP (Captain 12 Dec 2026)"}


def loop_retired(name):
    """Why a loop is retired (never LOOP-DOWN), or None. The code list above, or a flag file <STATE>/LOOP-RETIRED-<name>
    whose first line says why, who and when: the same pattern as lane 9's HOST-STOPPED-<host>. 15 Dec 2026 (observer): LOOP-DOWN
    slot-mover stood from 14 Dec on a loop stopped on purpose, because only a code edit could say so. Unit state is NOT the
    signal: loops here run as plain processes or transient l6-* units beside a disabled train-* unit (train-build-agent is
    disabled and active), so "disabled" or "not-found" would silence a live loop that died."""
    if name in LOOPS_RETIRED:
        return LOOPS_RETIRED[name]
    try:
        with open(os.path.join(T.STATE, "LOOP-RETIRED-" + name)) as fh:
            return fh.readline().strip() or "flag file"
    except OSError:
        return None
HEARTBEATS = (   # v3's own services: judged by the heartbeat they write, so a hung process counts as down
    ("train-evlog", "event recorder (evlog)", "records rows, changes and hosts into the state store", "evlog.heartbeat", True),
    ("train-reaper", "reaper", "stops rows whose commit was replaced", "reaper.heartbeat", False),   # optional until deployed
)
# The load sampler (unit train-load-sampler since 9 Dec 2026) writes a line a host every 30 s; the charge watch and the rule
# watches judge their bars from it. Timers the train depends on: a timer is not a process, so the loop table cannot see it.
SAMPLER_LOG = os.path.join(T.STATE, "load-spikes.log")
# The release class (XO order via the observer, 9 Dec 2026). rr/class-release.txt lists the release's changes (class 1 in
# the slot picker): "<number>" lines and "tag:<stem>" lines. The picker reads the number only from the FIRST "#digits" in
# a row's hint (else the first word of exactly 4-6 digits), and a stem only where a hint word STARTS with it (rr/slotpick.sh
# lines 142-161, lane 6's detail of 06:58Z). A release row whose hint does neither waits at class 5: 9 Dec, L4's MFA switch
# gate `l4abg #39` sat 55 minutes at class 5 and, re-placed as class 1, launched in 90 s.
CLASS_RELEASE = os.path.join(T.RR, "class-release.txt")
WAITERS_TSV = os.path.join(T.RR, "slotpick-waiters.tsv")
ANSWERS_LOG = os.path.join(T.RR, "slotpick-answers.log")
PICKED_GRACE_S = 300
NEXT_RELEASE = os.path.join(T.STATE, "NEXT-RELEASE")
RELEASE_WAIT_S = 600          # a release row waiting this long at a class other than 0 or 1 is warned
RELEASE_ALIVE_S = 300         # ... while its waiter still asks (last poll this recent)
SAMPLER_WARN_S, SAMPLER_PAGE_S = _env("SAMPLER_WARN_S", 180), _env("SAMPLER_PAGE_S", 600)
# unit, plain name, what it does, its period in seconds, who owns it
TIMERS = (
    ("train-autoarm.timer", "auto-arm timer", "starts lane 6's arm pass, which launches the arms a change still needs", 300, "Lane 6"),
    # L6 10 Dec 14:26Z (stay-in-line, XO order): one pass every 10 min re-places rows whose wall-clock wait expired
    # (rr/wait-expired/*.call and *.qx) at the change's current head, logging REPLACED/DROPPED/KEPT to rr/wait-expired.log.
    ("l6-wx-replace.timer", "wait-expired re-placer", "re-places the test rows whose wait for a slot expired", 600, "Lane 6"),
    # L6 10 Dec 15:37Z (XO minute): one pass every 10 min at :05 of /tmp/lane_six/old-giveup.sh, for rows that launchers started
    # BEFORE the stay-in-line change gave up on (the old 480-try pick and the outer 4 h timeout write no WAIT-EXPIRED record).
    ("l6-old-giveup.timer", "old give-up re-placer", "re-places the rows that pre-15:00Z launchers gave up on", 600, "Lane 6"),
    # L9 10 Dec 19:13Z (XO order): writes /var/tmp/lane-nine/live-signs.tsv every 2 min (oneshot l9-live-signs.service; it exits 2
    # without writing when gh lists under 50 open PRs, which TIMER-RUN-FAILED reports); LIVE-SIGNS-STALE watches the file itself.
    ("l9-live-signs.timer", "live-sign list writer", "writes the signer's live-sign list the skip-signed-head check reads", 120, "Lane 9"),
    # 24 Dec 2026 (the observer's question): the draft filler stood still from the reboot to 09:03Z, eight hours, and no alert said so. 400 = silent
    # for 20 min; a pass runs a minute after the last one ENDED and may itself take up to 15 min (TimeoutStartSec 900).
    ("train-autoone-filldrafts.timer", "draft filler", "puts drafts' test rows into free slots", 400, "the optimiser"),
    ("train-pairwatch.timer", "post-merge pair watch", "tests recent merges that changed the same files together", 300, "the optimiser"),
)
STOP_MEANING = {
    2: "exit 2: the merged tree differed from the tree that was checked (TREE-DIFF), or the script hit a STOP",
    6: "exit 6: the script stopped itself on a condition it will not retry",
    7: "exit 7: main has a commit the merge loop did not merge (FOREIGN-TIP)",
}
SEV_ORDER = {"page": 0, "warn": 1, "info": 2}

Alert = collections.namedtuple("Alert", "id severity message evidence")


# ---------------------------------------------------------------- small helpers

def pr_hold_facts(f):
    """Per-change hold files (rr/HOLD-<number>.txt), sorted by what actually keeps each change from merging. No merge or
    signing script reads these files (the first white paper's finding, re-checked 6 Dec): a change is held by a hold
    LABEL, a whole-queue hold file, or nothing. -> (by_label, nothing_holds, not_open)."""
    held = {h["pr"] for h in f.get("held_changes") or []}
    open_prs = f.get("open_prs")
    by_label, nothing, gone = [], [], []
    for p in f.get("pr_holds") or []:
        if p in held:
            by_label.append(p)
        elif open_prs is not None and p in open_prs:
            nothing.append(p)
        else:
            gone.append(p)
    return by_label, nothing, gone


# What rr/HOLD-<number>.txt stops, read from the live scripts on 18 Dec 2026 (the observer, after #87403: L9's file left after
# #87410 merged kept #87403's arm from being placed for 50 min): auto-arm skips the change (rr/autoarm/autoarm.sh "held by
# name"); the signer skips grading a change opened over 7 days ago that has one (HOLD-OLD, autosign-l9.py HOLD_SKIP_DAYS) and
# counts the file's change as a reason to grade again; the main merge loop reads it only to notice a label hold's change
# (merge-hold-skip.py). The merge scripts never refuse for it: only a hold label stops a signed change from merging.
HOLD_FILE_STOPS = ("A file rr/HOLD-<number>.txt STOPS the change's arm (auto-arm skips it, so a head that needs an arm sits "
                   "refused \"A: no arm result\" with nothing placed) and stops the signer grading a change opened over 7 days ago; "
                   "it does NOT stop signing or merging: only a hold label does.")


def pr_hold_line(f):
    by_label, nothing, gone = pr_hold_facts(f)
    n = len(f.get("pr_holds") or [])
    parts = []
    if by_label:
        parts.append("held by a hold label as well (the label is what holds): " + ", ".join("#%d" % p for p in by_label[:8]))
    if nothing:
        parts.append("OPEN WITH NO HOLD LABEL, so NOT held from signing or merging (its arm IS held): " + ", ".join("#%d" % p for p in nothing[:8]))
    if gone:
        parts.append("merged, closed or unknown to the recorder (the file is left over): " + ", ".join("#%d" % p for p in gone[:8]))
    return (f"per-change hold files: {n}. {HOLD_FILE_STOPS} " + "; ".join(parts))


def rule_inert_hold_file(f):
    """A per-change hold file on an open change that has no hold label: its arm is held, its signing and merging are not."""
    _, nothing, _ = pr_hold_facts(f)
    if not nothing:
        return []
    return [Alert("HOLD-FILE-HOLDS-NOTHING", "warn",
                  "Per-change hold file(s) exist for open change(s) that carry no hold label: "
                  + ", ".join("#%d" % p for p in nothing[:8])
                  + f". {HOLD_FILE_STOPS} So these changes get no arm while the file is there, and would merge if signed. "
                  "To hold one, put the hold label on it; to let one go ahead, remove the file.", {"prs": nothing[:8]})]


GATE_FAIL_MAX = 110       # characters of one failing line kept for the status page


def gate_fail_text(line):
    """Pure. One "FAIL ..." line of `v3ctl.py gate` -> what the status page keeps of it: the figure, its bar and what the
    bar means, which is the text up to the line's first ";" when that falls inside GATE_FAIL_MAX characters (the detail
    after it stays in `v3ctl.py gate`); otherwise the first GATE_FAIL_MAX characters. 8 Dec 2026: the page read
    "... want <= 40.5 (one host's hourly starts at the level in force); median of; rows running ...", the plain cut
    having landed inside the next clause."""
    t = line.strip()[4:].strip()
    i = t.find(";")
    return t[:i].rstrip() if 0 < i <= GATE_FAIL_MAX else t[:GATE_FAIL_MAX]


def gate_result(stdout, now, hours):
    """Pure. The output of `v3ctl.py gate` -> {"t", "hours", "met", "verdict", "fails", "passes"}, or None when it carries
    no verdict or no data yet."""
    lines = [l.strip() for l in stdout.splitlines()]
    verdict = [l for l in lines if l.startswith("GATE ")]
    if not verdict or "no data yet" in verdict[-1]:
        return None
    return {"t": int(now), "hours": hours, "met": verdict[-1].startswith("GATE MET"), "verdict": verdict[-1][:120],
            "fails": [gate_fail_text(l) for l in lines if l.startswith("FAIL")], "passes": sum(1 for l in lines if l.startswith("PASS"))}


def one_host_test(c, now, hours=24, every_s=600):
    """The measured rule for stopping a build host (v3ctl.py gate), run at most every every_s seconds and kept in the
    store: could ONE host have carried the last `hours` hours? -> {"t", "met", "fails": [...], "passes": n} or None."""
    try:
        prev = json.loads(T.kv_get(c, "watchdog.one_host_test", "null"))
    except ValueError:
        prev = None
    if prev and now - prev.get("t", 0) < every_s:
        return prev
    try:
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "v3ctl.py"), "gate", str(hours)],
                           capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired):
        return prev
    res = gate_result(r.stdout, now, hours)
    if res is None:
        return prev
    try:
        T.kv_set(c, "watchdog.one_host_test", json.dumps(res))
        c.commit()
    except Exception:   # noqa: BLE001  a read-only store (--dry): show the result, keep nothing
        pass
    return res


def one_host_line(g, now):
    if not g:
        return "- one-host test (could one build host have carried the load?): not measured yet"
    if g.get("met"):
        return (f"- one-host test, last {g['hours']} h: MET ({g['passes']} of {g['passes']} lines pass; measured {dur(now - g['t'])} ago). "
                "A host may be stopped by the runbook's steps, after the XO is told the minute.")
    return (f"- one-host test, last {g['hours']} h: NOT MET ({len(g['fails'])} of {len(g['fails']) + g['passes']} lines fail; measured {dur(now - g['t'])} ago): "
            + "; ".join(g["fails"][:4]) + ". Both build hosts are needed.")


# Each branch with the events whose CI runs are the FULL suite. 11 Dec 2026: a dispatch run on main (48701447891 at
# 050a399d, the fix-forward proof after #86234) was not read because only "schedule" was, so the page kept naming the
# older red run (73859083) for about 12 h, until the next scheduled run. Main's dispatch runs are the same workflow.
FULL_RUN_BRANCHES = (("main", ("schedule", "workflow_dispatch")), ("integration/ExampleOrg-agents", ("workflow_dispatch",)))
FULL_RUN_MISSING_S = _env("FULL_RUN_MISSING_S", 14 * 3600)


def _iso_epoch(s):
    try:
        return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return None


def full_runs(c, now, every_s=600):
    """GitHub's scheduled FULL test runs (the CI workflow: twice a day on main by schedule, and on the chat branch by
    dispatch). The operator, 6 Dec 2026: "the only full run on the train should be the pre-release cut"; these runs are
    the whole suite's regular cover, so the train must see them. Read at most every every_s seconds, kept in the store.
    -> {"t", "branches": {branch: [{"created", "status", "conclusion", "sha", "id"}, ...newest first]}} or the last
    good reading when GitHub cannot be read."""
    try:
        prev = json.loads(T.kv_get(c, "watchdog.full_runs", "null"))
    except ValueError:
        prev = None
    if prev and now - prev.get("t", 0) < every_s:
        return prev
    res = {"t": int(now), "branches": {}, "gone": {}}
    # 15 Dec 2026: the CI workflow is disabled on GitHub (disabled_manually). `gh run list --workflow CI` then fails ("could not
    # find any workflows named CI"), so this returned the reading of 12 Dec 02:23Z for 3 days and FULL-RUN-RED main and int
    # stood on runs that will never be followed. Read the workflow's state, list runs with --all (disabled workflows too).
    rc, out, _ = T.run(["gh", "api", f"repos/{T.REPO_SLUG}/actions/workflows?per_page=100", "--jq",
                        '.workflows[] | select(.name=="CI") | .state'], timeout=45)
    if rc != 0:
        return prev
    states = out.split()
    res["workflow"] = "active" if "active" in states else (states[0] if states else "absent")
    for branch, events in FULL_RUN_BRANCHES:
        rc, _, err = T.run(["gh", "api", f"repos/{T.REPO_SLUG}/branches/{urllib.parse.quote(branch, safe='')}", "--jq", ".name"],
                           timeout=45)
        if rc != 0 and "HTTP 404" in err:
            res["gone"][branch] = "the branch no longer exists on GitHub"
        if res["workflow"] == "absent":   # deleted workflow: no runs to list; keep the last ones for the page
            res["branches"][branch] = ((prev or {}).get("branches") or {}).get(branch) or []
            continue
        runs = []
        # gh filters one event per call; the runs of all of a branch's events are merged, newest first. Known trap (observer,
        # 11 Dec): gh's --branch filter is not fully reliable; if another branch's run ever slips in, add headBranch to
        # --json and filter on it here.
        for event in events:
            rc, out, _ = T.run(["gh", "run", "list", "-R", T.REPO_SLUG, "--all", "--workflow", "CI", "--branch", branch, "--event", event,
                                "--limit", "6", "--json", "status,conclusion,createdAt,headSha,databaseId"], timeout=45)
            if rc != 0:
                return prev
            try:
                runs += json.loads(out)
            except ValueError:
                return prev
        runs.sort(key=lambda r: _iso_epoch(r.get("createdAt")) or 0, reverse=True)
        res["branches"][branch] = [{"created": _iso_epoch(r.get("createdAt")), "status": r.get("status"), "conclusion": r.get("conclusion") or "",
                                    "sha": (r.get("headSha") or "")[:8], "id": r.get("databaseId")} for r in runs[:6]]
    try:
        T.kv_set(c, "watchdog.full_runs", json.dumps(res))
        c.commit()
    except Exception:   # noqa: BLE001  a read-only store (--dry)
        pass
    return res


def full_run_facts(fr, branch):
    """-> (newest run of any state, newest COMPLETED run) for a branch, or (None, None)."""
    runs = ((fr or {}).get("branches") or {}).get(branch) or []
    done = [r for r in runs if r.get("status") == "completed"]
    return (runs[0] if runs else None), (done[0] if done else None)


def full_run_gone(fr, branch):
    """-> why no full run is expected on this branch any more (the branch is deleted, or the CI workflow is not active on
    GitHub), or None. A reading taken before 15 Dec 2026 carries neither key: None, the rule as it was."""
    fr = fr or {}
    gone = (fr.get("gone") or {}).get(branch)
    if gone:
        return gone
    w = fr.get("workflow")
    return f"the CI workflow is {w} on GitHub" if w and w != "active" else None


def rule_full_runs(f):
    """The scheduled full runs on GitHub: page when the latest finished one on a branch is red (it must be read and
    fixed forward the same hour); warn when none has started for over 14 hours (two a day are expected)."""
    fr, now, out = f.get("full_runs"), f["now"], []
    if not fr:
        return out
    for branch, _ in FULL_RUN_BRANCHES:
        newest, done = full_run_facts(fr, branch)
        gone = full_run_gone(fr, branch)   # 15 Dec 2026: no full run is expected: neither red nor missing is news
        if done and done.get("conclusion") != "success" and not gone:
            out.append(Alert(f"FULL-RUN-RED {branch}", "page",
                             f"The latest finished full test run on GitHub for {branch} is {done.get('conclusion') or 'not green'} "
                             f"(commit {done.get('sha')}, started {clock(done['created']) if done.get('created') else '?'}; "
                             f"run {done.get('id')}). This is the whole suite's only regular run: someone must read it and fix forward now.",
                             {"branch": branch, "run": done.get("id"), "sha": done.get("sha")}))
        if not gone and (newest is None or not newest.get("created") or now - newest["created"] > FULL_RUN_MISSING_S):
            age = dur(now - newest["created"]) if newest and newest.get("created") else "no run on record"
            out.append(Alert(f"FULL-RUN-MISSING {branch}", "warn",
                             f"No full test run has started on GitHub for {branch} for {age} (two a day are expected, about 00:20 and 12:10 UTC). "
                             f"Check the schedule and the dispatch workflow.", {"branch": branch}))
    return out


def full_run_lines(f, now):
    fr = f.get("full_runs")
    L = ["", "## Full test runs on GitHub (twice a day; the whole suite's only regular run: the train itself runs it only before a release cut)"]
    if not fr:
        L.append("- not read yet (GitHub could not be reached)")
        return L
    since = f.get("merges_since") or {}
    for branch, _ in FULL_RUN_BRANCHES:
        newest, done = full_run_facts(fr, branch)
        if not newest:
            L.append(f"- {branch}: no run on record")
            continue
        line = f"- {branch}: "
        if done:
            line += (f"last finished run {'GREEN' if done.get('conclusion') == 'success' else 'RED (' + (done.get('conclusion') or '?') + ')'} "
                     f"at commit {done.get('sha')}, started {clock(done['created'])} ({dur(now - done['created'])} ago)")
            n = since.get(branch)
            if n is not None:
                line += f"; {n} change(s) merged into this branch since that run started"
        else:
            line += "no finished run on record"
        if newest.get("status") != "completed":
            line += f"; one is {newest.get('status')} now (started {dur(now - newest['created'])} ago)"
        gone = full_run_gone(fr, branch)
        if gone:
            line += f"; no full run is expected ({gone}), so a red one does not page"
        L.append(line)
    L.append(f"- read from GitHub {dur(now - fr.get('t', now))} ago")
    return L


_ASIDE = re.compile(r"^(PICK-[A-Z-]+|SCHED-V3-PLACE|SCHED-V3-HEAD)\.reverted-(\d{8}T\d{6}Z)$")
WHAT_INSTEAD = {"PICK-CHARGE-BY-KIND": "the flat charge of 10 a start applies", "PICK-GAP": "the default start gap of 120 s applies",
                "SCHED-V3-PLACE": "the load-aware host choice is off", "SCHED-V3-HEAD": "the asking-head rule is off"}


def pacing_aside(rr, now, changes=None):
    """Pacing files the PICKER set aside by its own rule in the last 24 hours and that nobody has put back.
    The picker renames the file to <name>.reverted-<UTC time> when a host passes the file's own revert bar; the time is
    read from that name (the file keeps its old modification time). -> [{"file", "name", "t", "said"}]: said = True when a
    line of rr/CHANGES.md names the set-aside file (a person has seen it and written what was decided).
    7 Dec 2026: PICK-CHARGE-BY-KIND set itself aside at 03:19:34Z and nobody noticed for 67 minutes; the status page
    showed the state and no rule alerted. Read-only."""
    out = []
    try:
        names = os.listdir(rr)
    except OSError:
        return out
    try:
        log = open(changes or os.path.join(rr, "CHANGES.md"), errors="replace").read()
    except OSError:
        log = ""
    newest = {}
    for n in names:
        m = _ASIDE.match(n)
        if not m:
            continue
        try:
            ts = calendar.timegm(time.strptime(m.group(2), "%Y%m%dT%H%M%SZ"))
        except ValueError:
            continue
        if ts > newest.get(m.group(1), (0, ""))[0]:
            newest[m.group(1)] = (ts, n)
    for base, (ts, n) in sorted(newest.items()):
        if now - ts > 86400 or ts > now + 300 or base in names:      # old, misdated, or the live file is back
            continue
        out.append({"file": base, "name": n, "t": ts, "said": n in log})
    return out


GAVEUP_KINDS = ("GAVEUP", "REPLACED", "RULED")


def gaveup_read(text, now, day=86400):
    """Pure. Lane 6's log of launchers that stopped asking the slot picker (rr/picker-gaveup.log, written from the
    scheduler's switch-on, 7 Dec 2026). One tab-separated line each: epoch, UTC time, GAVEUP|REPLACED|RULED, PR, head (40),
    tag, seconds waited, launcher. A GAVEUP is OPEN until a later REPLACED (the launch was put back in the queue) or RULED
    (someone decided it need not run) line names the same PR, head and tag. Lines that do not parse are counted, not
    guessed at. -> {"n": {kind: lines in the last 24 h}, "last_hour": give-ups in the last hour, "bad": n,
    "open": [{"t", "pr", "head", "tag", "waited_s", "launcher"}] oldest first, give-ups of the last 24 h only,
    "old_open": the same for give-ups OVER a day old that were never put back or ruled}. The warning names the last day's;
    the older ones stay counted on the status page so that none vanishes by ageing (observer, 7 Dec: a row nobody put
    back for a day is the worst case, not a closed one)."""
    n, bad, last_hour, opened = collections.Counter(), 0, 0, {}
    for ln in text.split("\n"):
        if not ln.strip():
            continue
        c = ln.split("\t")
        if len(c) < 6 or not c[0].isdigit() or c[2] not in GAVEUP_KINDS:
            bad += 1
            continue
        ts, kind, key = int(c[0]), c[2], (c[3], c[4], c[5])
        if kind == "GAVEUP":
            opened[key] = {"t": ts, "pr": c[3], "head": c[4], "tag": c[5],
                           "waited_s": int(c[6]) if len(c) > 6 and c[6].isdigit() else None, "launcher": c[7] if len(c) > 7 else ""}
            if now - ts <= 3600:
                last_hour += 1
        else:
            g = opened.get(key)
            if g and g["t"] <= ts:
                del opened[key]
        if now - ts <= day:
            n[kind] += 1
    return {"n": dict(n), "last_hour": last_hour, "bad": bad,
            "open": sorted((g for g in opened.values() if now - g["t"] <= day), key=lambda g: g["t"]),
            "old_open": sorted((g for g in opened.values() if now - g["t"] > day), key=lambda g: g["t"])}


def gaveup_facts(rr, now):
    """-> gaveup_read of rr/picker-gaveup.log, or None when the file does not exist (before lane 6 writes it). Read-only."""
    try:
        return gaveup_read(open(os.path.join(rr, "picker-gaveup.log"), errors="replace").read(), now)
    except OSError:
        return None


DROPS_WINDOW_S = _env("DROPS_WINDOW_S", 3 * 86400)   # launchers written in this window are read for dropped rows
DROPS_OWED_WARN_S = _env("DROPS_OWED_WARN_S", 6 * 3600)
PLACEMENT_OWED_GRACE_S = _env("PLACEMENT_OWED_GRACE_S", 900)   # an owed placement line waits this long for its re-place (16 Dec)   # a dropped row still owed this long after its launcher was written warns


def launcher_drops(now):
    """Rows a lane launcher gave up on after four hours without a slot ("SKIP #<PR> <tag>: no pick" in its .out file under
    /tmp/lane_six), read with train/bin/measure/skip_census.py (the observer's finding, 8 Dec 2026: about 105 such lines in
    live launchers and nothing read them; lane 6's rr/picker-gaveup.log, which the lines above read, was never written).
    -> skip_census.summary(...) plus "moved", or None when the census cannot be made. Read-only."""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "measure"))
        import skip_census as SC
        rows, moved = SC.collect(now - DROPS_WINDOW_S, now=now)
        s = SC.summary(rows)
        s["moved"] = moved
        return s
    except Exception:   # noqa: BLE001  (a census that cannot be made must not stop the status page)
        return None


MAIN_TARGETS = ("main", "integration/ExampleOrg-agents")


def stacks_from(prs):
    """Pure. prs: [(number, base branch, head branch)] of the open changes -> {bottom change: open changes stacked on it},
    a bottom being a change that targets main or integration and has at least one open change on its branch, directly or
    through others."""
    by_head = {h: (n, b) for n, b, h in prs}
    out = collections.Counter()
    for n, b, h in prs:
        if b in MAIN_TARGETS:
            continue
        seen, cur = {n}, b
        while cur in by_head and by_head[cur][0] not in seen:
            pn, pb = by_head[cur]
            seen.add(pn)
            if pb in MAIN_TARGETS:
                out[pn] += 1
                break
            cur = pb
    return dict(out)


def stack_bottoms(c, now, every_s=900):
    """Which open changes are the bottom of a stack, and how many open changes sit on each, from GitHub's list of open
    changes (their target and source branches). Read at most every 15 minutes and kept in kv `watchdog.stacks`.
    -> {change number (int): n} or None when GitHub has never been read."""
    try:
        prev = json.loads(T.kv_get(c, "watchdog.stacks", "null"))
    except (ValueError, sqlite3.Error):
        prev = None
    if prev and now - prev.get("t", 0) < every_s:
        return {int(k): v for k, v in prev["bottoms"].items()}
    rc, out, _ = T.run(["gh", "api", f"repos/{T.REPO_SLUG}/pulls?state=open&per_page=100", "--paginate", "--jq",
                        ".[] | [.number, .base.ref, .head.ref] | @tsv"], timeout=90)
    if rc != 0:
        return {int(k): v for k, v in prev["bottoms"].items()} if prev else None
    prs = []
    for ln in out.split("\n"):
        p_ = ln.split("\t")
        if len(p_) == 3 and p_[0].isdigit():
            prs.append((int(p_[0]), p_[1], p_[2]))
    res = stacks_from(prs)
    try:
        T.kv_set(c, "watchdog.stacks", json.dumps({"t": now, "bottoms": res}))
    except sqlite3.Error:
        pass
    return res


def drops_line(f):
    d = f["launcher_drops"]
    line = (f"- rows a launcher gave up on (it waited four hours for a slot, printed SKIP and moved on; nothing puts such a row "
            f"back): {d['distinct']} on {d['changes']} change(s) in launchers written in the last {dur(DROPS_WINDOW_S)}, "
            f"{d['alive']} of those launchers still alive")
    if d["owed"]:
        show = ", ".join(f"#{o['pr']} ({len(o['tags'])})" for o in d["owed"][:12])
        more = f" and {len(d['owed']) - 12} more" if len(d["owed"]) > 12 else ""
        line += (f"; **{d['owed_rows']} row(s) STILL OWED on {len(d['owed'])} open change(s)** (open at the same commit, the row "
                 f"never ran, not in the queue): {show}{more}. Detail: python3 train/bin/measure/skip_census.py")
    else:
        line += "; none still owed"
    return line


def hold_file_prs(rr):
    """rr/hold-int.txt -> the change numbers it holds, as strings, or None when it cannot be read. One change a line: the
    first field is the number, the rest is the reason; '#' starts a comment. (No program of the train parses this file;
    the lanes and the XO read it. 8 Dec: the dropped-rows warning named #84954 first, and line 74 of this file held it.)"""
    try:
        out = set()
        for ln in open(os.path.join(rr, "hold-int.txt"), errors="replace"):
            f0 = ln.split("#", 1)[0].split()
            if f0 and f0[0].isdigit():
                out.add(f0[0])
        return out
    except OSError:
        return None


def rule_rows_dropped_and_owed(f):
    """A row its launcher gave up on is still owed (the change is open at the same commit, the row never ran and is not in
    the queue) DROPS_OWED_WARN_S after the launcher was written, on a change that is not a draft, AND the change is one
    where that matters most (the observer's term, 8 Dec: a warning naming 58 changes all day is read once and ignored;
    the status line carries the full count):
      - the bottom of a stack: other open changes cannot merge before it; or
      - idle apart from the dropped row: it targets main or integration, is not held, and nothing else of it is running,
        placed or waiting, so the dropped row is the only thing that could still move it.
    Nothing in the train puts such a row back: a lane does."""
    d = f.get("launcher_drops")
    if not d and not f.get("placements"):
        return []
    stacks = f.get("stacks")
    held = {str(h["pr"]) for h in f.get("held_changes") or []}
    in_file = f.get("hold_file")                 # None: the file could not be read
    late, left_out = [], []
    for o in (d or {}).get("owed") or []:
        if o.get("draft") or f["now"] - o["first_t"] <= DROPS_OWED_WARN_S:
            continue
        if in_file and str(o["pr"]) in in_file:
            left_out.append(o["pr"])             # held on purpose by a line in rr/hold-int.txt: not a row to chase
            continue
        on_top = (stacks or {}).get(int(o["pr"]), 0) if str(o["pr"]).isdigit() else 0
        idle = o.get("base") in MAIN_TARGETS and not o.get("in_flight") and str(o["pr"]) not in held
        if on_top or idle:
            late.append(dict(o, on_top=on_top, idle=idle))
    # rows asked for and not launched, from rr/placements.log, on changes that do not page (rule_row_not_launched pages the
    # rest). A row the old reader above already counts (the same change, row name and head) is counted once, there.
    p = f.get("placements") or {}
    seen = {(str(o["pr"]), f"{t}-{o['head']}") for o in d["owed"] for t in o["tags"]} if d else set()
    # "nothing else of it is running or waiting": the store's queued and running rows here; a change waiting at the slot
    # picker never reaches this list (its lines are 'answered', placements.py judge (5); #86920's re-place waited there, 16 Dec)
    busy = {str(r.get("pr")) for r in f.get("rows") or [] if r.get("state") in ("running", "queued")}
    # a refusal gets PLACEMENT_OWED_GRACE_S for its lane to re-place it before it is counted (#86898's came 91 s later)
    pw = [dict(o, idle=o["pr"] not in busy and o["pr"] not in held) for o in _placement_rows(p, False)
          if (o["pr"], o["tag"]) not in seen and f["now"] - o["t"] > PLACEMENT_OWED_GRACE_S and not o.get("answered")]
    pold = [o for o in p.get("old") or [] if (o["pr"], o["tag"]) not in seen]
    ptxt = ""
    if pw or pold:
        byc = collections.OrderedDict()
        for o in sorted(pw, key=lambda o: (not o["idle"], o["t"])):
            byc.setdefault(o["pr"], []).append(o)
        wc = collections.Counter(o["why"] for o in pw)
        show = "; ".join(f"#{pr}" + (" (nothing else of it is running or waiting)" if rows_[0]["idle"] else "") + ": "
                         + " ".join(f"{o['tag']} ({o['why']})" for o in rows_[:4]) + (" ..." if len(rows_) > 4 else "")
                         for pr, rows_ in list(byc.items())[:8])
        ptxt = ((f" From rr/placements.log, asked for and NOT launched in the last 7 days, still owed: {len(pw)} row(s) on "
                 f"{len(byc)} open change(s) (no-pick {wc.get('no-pick', 0)}, refused {wc.get('refused', 0)}, error "
                 f"{wc.get('error', 0)}): {show}{f'; and {len(byc) - 8} more change(s)' if len(byc) > 8 else ''}." if pw else "")
                + (f" {len(pold)} owed row(s) older than 7 days are no longer paged and are counted here: "
                   f"{' '.join(o['tag'] for o in pold[:6])}{' ...' if len(pold) > 6 else ''}." if pold else "")
                + _bad_lines(p) + " All open lines: python3 train/bin/measure/placements.py")
    if not late:
        if not ptxt:
            return []
        return [Alert("ROWS-DROPPED-AND-OWED", "warn",
                      "Test runs that were asked for did not launch and nobody has put them back." + ptxt + " The lane that owns "
                      "each change relaunches its rows, or says they are not needed.",
                      {"rows": len(pw) + len(pold), "changes": sorted({o["pr"] for o in pw}), "bottoms": {}})]
    late.sort(key=lambda o: (-o["on_top"], o["first_t"]))
    rows = sum(len(o["tags"]) for o in late)
    why = lambda o: (f"{o['on_top']} open change(s) sit on it" if o["on_top"] else "nothing else of it is running or waiting")
    show = "; ".join(f"#{o['pr']} at {o['head']} ({why(o)}): {' '.join(o['tags'][:4])}" + (" ..." if len(o["tags"]) > 4 else "") for o in late[:8])
    more = f"; and {len(late) - 8} more change(s)" if len(late) > 8 else ""
    blind = "" if stacks is not None else " (GitHub's list of open changes was not read, so stack bottoms are not marked.)"
    hf = (" The train's hold file (rr/hold-int.txt) could not be read, so a change held only there may be named: check it "
          "before chasing one." if in_file is None else
          f" Left out because rr/hold-int.txt holds them on purpose: {', '.join('#' + str(x) for x in left_out[:10])}"
          f"{' and more' if len(left_out) > 10 else ''}." if left_out else "")
    return [Alert("ROWS-DROPPED-AND-OWED", "warn",
                  f"{rows} test run(s) on {len(late)} open change(s) were dropped by their launcher after waiting four hours for a "
                  f"slot, and nobody has put them back; the oldest launcher was written "
                  f"{dur(f['now'] - min(o['first_t'] for o in late))} ago. Named here are only the changes that are the bottom of a "
                  f"stack or have nothing else running or waiting; the status line has the full count ({d['owed_rows']} row(s) on "
                  f"{len(d['owed'])} change(s)). Each is still open at the same commit, so the run its lane asked for has not "
                  f"happened (whether the signer needs it is in the signer's reasons for that change): {show}{more}.{blind}{hf}{ptxt} The "
                  f"lane that owns each change re-places its rows, or says they are not needed. "
                  f"Full list: python3 train/bin/measure/skip_census.py",
                  {"rows": rows, "changes": [o["pr"] for o in late], "bottoms": {o["pr"]: o["on_top"] for o in late if o["on_top"]}})]


def placements_facts(now, stacks):
    """rr/placements.log (the one line every placement ends in; lane 6's launcher half, 8 Dec 2026), read with
    train/bin/measure/placements.py. -> its judge() result plus last_write and store_rows_24h, or {'unread': reason}.
    Never raises: a reader that cannot run is reported as the rule being blind."""
    try:
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "measure")
        if d not in sys.path:
            sys.path.insert(0, d)
        import placements as PL
        return PL.facts(now, rr=T.RR, bottoms=stacks)
    except Exception as e:   # noqa: BLE001
        return {"unread": f"the reader failed ({type(e).__name__}: {e})"}


def _placement_rows(p, page):
    return [o for o in (p or {}).get("open") or [] if bool(o["page"]) == page]


def _bad_lines(p):
    """Only lines written in the last day (placements.BAD_NEW_S): a writer producing bad lines now. Older ones, and RULED lines
    that name no XO or observer word and clock time (read, withdraw nothing), are counted by placements.py run by hand (16 Dec)."""
    return (f" {p['bad_new']} line(s) of rr/placements.log could not be read (written in the last day or undated; the first: "
            f"\"{(p.get('bad_new_first') or '')[:120]}\")." if (p or {}).get("bad_new") else "")


def placements_line(f):
    p = f.get("placements")
    if not p or "unread" in p:
        return ("- placements (rr/placements.log, one line for every row asked for): **not read** "
                f"({(p or {}).get('unread') or 'the reader did not run'}); the row-not-launched rule is blind")
    c = p["counts"]
    nd = f" ({', '.join('#' + x for x in p['notdue'][:8])}{' and more' if len(p['notdue']) > 8 else ''})" if p["notdue"] else ""
    line = (f"- placements in the last 2 h (rr/placements.log, one line for every row asked for): {c.get('LAUNCHED', 0)} launched; "
            f"not launched: no-pick {c.get('no-pick', 0)}, refused {c.get('refused', 0)}, error {c.get('error', 0)} (owed); "
            f"retry {c.get('retry', 0)} (the picker's own hold or wait answer: not owed for 30 min); "
            f"head-moved {c.get('head-moved', 0)}, not-due {c.get('not-due', 0)}{nd}, duplicate {c.get('duplicate', 0)}, "
            f"nothing-to-run {c.get('nothing-to-run', 0)}"
            )
    for o in (p.get("ruled") or [])[-3:]:      # each withdrawal of the last day, with what it withdrew (the observer, 8 Dec)
        took = " | ".join(o["withdrew"])[:260] or "no earlier line of that row and commit: it withdrew nothing"
        line += (f"; WITHDRAWN {dur(f['now'] - o['t'])} ago by a RULED line ({o['reason'][:140]}): {o['tag']} pr={o['pr']}, "
                 f"{len(o['withdrew'])} line(s): \"{took}\"")
    if len(p.get("ruled") or []) > 3:
        line += f"; and {len(p['ruled']) - 3} more withdrawal(s) in the last day (python3 train/bin/measure/placements.py)"
    n, old = len(p["open"]), len(p.get("old") or [])
    if n or old:
        pages = len(_placement_rows(p, True))
        line += (f"; **{n} row(s) not launched and still owed in the last 7 days** ({pages} of them a page)"
                 + (f", {old} more older than 7 days" if old else ""))
    else:
        line += "; none still owed"
    if p["bad"]:
        line += f"; {p['bad']} line(s) of rr/placements.log could not be read"
    return line


def waiting_stems(path=None):
    """Read only. The first word of each hint waiting at the slot picker (rr/slotpick-waiters.tsv): a row's name stem, such
    as l2ssoca. A row asked for again by its lane waits there, in no store table, until it is picked. -> a set, or None
    when the list cannot be read (then nothing is taken as waiting)."""
    try:
        out = set()
        for line in open(path or WAITERS_TSV, errors="replace"):
            w = line.split("\t", 1)[0].split("|", 1)[0].split()
            if w:
                out.add(w[0])
        return out
    except OSError:
        return None


def picked_stems(now, path=None, within=PICKED_GRACE_S, tail=2_000_000):
    """Read only. Stems the slot picker gave a slot (an answer that is a bare slot number, rr/slotpick-answers.log:
    "<epoch> <stem> ... <slot>") in the last `within` seconds. The picker drops a waiter from its list when it answers, and
    the launcher writes its LAUNCHED line to rr/placements.log some seconds later; in that gap the stem is in neither, so
    #84992's re-placed l2tl14992o paged "nobody has put them back" at 13:03:24Z, picked at 13:03:25Z, LAUNCHED 13:03:37Z,
    cleared 13:04:24Z (10 Dec 2026). A stem picked this recently is being launched: it counts as put back. -> a set
    (empty when the log cannot be read)."""
    out = set()
    try:
        with open(path or ANSWERS_LOG, "rb") as fh:
            fh.seek(0, 2); size = fh.tell(); fh.seek(max(0, size - tail))
            if size > tail:
                fh.readline()
            for raw in fh:
                w = raw.decode("utf-8", "replace").split()
                if len(w) >= 3 and w[0].isdigit() and w[-1].isdigit() and now - int(w[0]) <= within:
                    out.add(w[1])
    except OSError:
        pass
    return out


def rule_row_not_launched(f):
    """A row that was asked for was not launched and is still owed (rr/placements.log), on a change where that cannot
    wait for a half-hourly read: the release class, the bottom of a stack, a change named on an EXEMPT line, or a release
    row at a fixed commit. One page a change, listing its rows, with the launcher's first refusing line verbatim.
    The observer's ruling, 8 Dec 2026: the line stays a page until the row is launched, the head moves or the change
    closes, read back 7 days, its age shown (a 2-hour read would let an owed row clear its own page). For a release row at
    a fixed commit, head-moved and not-due page as well: such a row has no head that can move and is never "not due"
    (r38tools did not launch at 04:26:19Z on 8 Dec because its change word failed the head re-check).
    The watchdog only reads and pages: it relaunches nothing."""
    p = f.get("placements")
    waiting = f.get("waiting_stems") or set()
    by = collections.OrderedDict()
    for o in _placement_rows(p, True):
        by.setdefault(o["pr"] if o["pr"] != "-" else o["tag"], []).append(o)
    out = []
    for key, rows in by.items():
        first = min(rows, key=lambda o: o["t"])
        name = f"#{key}" if key.isdigit() else key
        what = "; ".join(f"{o['tag']} ({o['why']}" + (f", written as \"{o['said']}\", a word outside the seven, so treated as error" if o["said"] != o["why"] else "")
                         + (f", {o['n']} attempts" if o["n"] > 1 else "") + f", first {dur(f['now'] - o['t'])} ago)" for o in rows)
        fixed = first["pr"] == "-"
        still = ("It is a release row at a fixed commit: no change closes it and its head cannot move, so it stays owed until it "
                 "is launched." if fixed else f"The change is still open at commit {first['head']}.")
        do = ("for \"refused\", read the line first: the command did not reach the host" if any(o["why"] == "refused" for o in rows)
              else "read the line first")
        # The observer, 9 Dec 2026: five l2ssoc* pages at 09:13-09:18Z were lane 6 stopping its own launches to point them at
        # lane 2's new commits; each row was already asked for again and waiting at the picker. A row whose name stem waits
        # there has been put back: a warning that says so, not a page. A stem with nothing waiting stays a page.
        back = [o for o in rows if o["tag"].rsplit("-", 1)[0] in waiting]
        if back and len(back) == len(rows):
            out.append(Alert(f"ROW-NOT-LAUNCHED {name}", "warn",
                             f"{len(rows)} test run(s) on {name} ({first['cls']}) did not launch ({what}), and each has been asked "
                             f"for again: its name ({', '.join(sorted({o['tag'].rsplit('-', 1)[0] for o in back}))}) is waiting at "
                             f"the slot picker (rr/slotpick-waiters.tsv). Nothing to do unless it stops waiting without starting; "
                             f"it clears when the row starts. The first launcher line was: \"{first['text'][:200]}\".",
                             {"rows": [o["tag"] for o in rows], "words": sorted({o["why"] for o in rows}), "since": first["t"],
                              "waiting": True}))
            continue
        out.append(Alert(f"ROW-NOT-LAUNCHED {name}", "page",
                         f"{len(rows)} test run(s) asked for on {name} ({first['cls']}) did NOT launch and nobody has put them back: "
                         f"{what}. The launcher said: \"{first['text'][:300]}\". {still} No later launch of the same row is in "
                         f"rr/placements.log and the event store shows none placed or started since. Nothing in the train relaunches "
                         f"it: the lane that owns {name} relaunches the row ({do}), or says it is not needed.{_bad_lines(p)} "
                         f"All open lines: python3 train/bin/measure/placements.py",
                         {"rows": [o["tag"] for o in rows], "words": sorted({o["why"] for o in rows}), "since": first["t"]}))
    return out


def rule_row_launched_repeatedly(f):
    """The same row (name and commit) was LAUNCHED three or more times inside an hour (rr/placements.log): a launcher is
    relaunching a row that did launch. A warning at three, a page at six. 8 Dec 2026: lane 9's union launcher read the new
    placement line as a failed launch and launched one union 7 times in 25 minutes; 19 copies ran and took 16 of 18
    starts from the release window's rows before anyone read the store. A re-run after a red is one or two launches."""
    out = []
    for o in (f.get("placements") or {}).get("repeats") or []:
        sev = "page" if o["page"] else "warn"
        out.append(Alert(f"ROW-LAUNCHED-REPEATEDLY {o['tag']}", sev,
                         f"Row {o['tag']} was LAUNCHED {o['n']} times in the last hour (first {dur(f['now'] - o['first'])} ago, last "
                         f"{dur(f['now'] - o['last'])} ago), by rr/placements.log. A re-run after a red is one or two launches; this "
                         f"many means a launcher is launching again a row that did launch, and each copy takes a start and a slot. "
                         f"Find what launches it (its launcher's own log), stop that, then stop the surplus copies. The watchdog "
                         f"only reads. All lines: python3 train/bin/measure/placements.py",
                         {"n": o["n"], "first": o["first"], "last": o["last"]}))
    return out


def rule_placements_unread(f):
    """rr/placements.log cannot be read, or nothing has written to it for a day while rows were being started: the
    row-not-launched rule is blind. A warning, never a page on a guess, and never silence."""
    p = f.get("placements")
    if p is None or "unread" in p:
        why = (p or {}).get("unread") or "the reader did not run"
        return [Alert("PLACEMENTS-UNREAD", "warn",
                      f"rr/placements.log could not be read ({why}), so the watchdog is blind to rows that were asked for and not "
                      f"launched: ROW-NOT-LAUNCHED cannot fire. Lane 6's launchers write the file; check it exists and is readable.", {})]
    wf = p.get("write_fails")
    if wf and wf.get("recent"):
        return [Alert("PLACEMENTS-UNREAD", "warn",
                      f"{wf['n']} placement line(s) could not be written to rr/placements.log (rr/placements.log.fail, last written "
                      f"{dur(f['now'] - wf['last_t'])} ago; the last: \"{wf['last'][:160]}\"). The launches went on, but the log does "
                      f"not hold them, so a row among them that was not launched is invisible to ROW-NOT-LAUNCHED. Lane 6 reads the "
                      f".fail file and the disk; the warning stands for a day after the file's last write.", {"n": wf["n"]})]
    idle = f["now"] - (p.get("last_write") or f["now"])
    if idle > 86400 and (p.get("store_rows_24h") or 0) > 0:
        return [Alert("PLACEMENTS-UNREAD", "warn",
                      f"Nothing has been written to rr/placements.log for {dur(idle)}, yet {p['store_rows_24h']} row(s) were placed or "
                      f"started in the last 24 hours: the launchers are not writing their placement lines, so the watchdog is blind "
                      f"to rows that were asked for and not launched. Lane 6 checks rr/placed.sh and detached-rr.py.", {"idle_s": int(idle)})]
    return []


def gaveup_line(f):
    g = f["gaveup"]
    n = g["n"]
    line = (f"- launchers that stopped asking the slot picker (lane 6's log rr/picker-gaveup.log), last 24 hours: "
            f"{n.get('GAVEUP', 0)} gave up ({g['last_hour']} in the last hour), {n.get('REPLACED', 0)} put back in the queue, "
            f"{n.get('RULED', 0)} ruled not needed")
    if g["open"]:
        o = g["open"][0]
        line += (f"; **{len(g['open'])} still open** (given up, not put back, not ruled): oldest #{o['pr']} {o['tag']} "
                 f"{dur(f['now'] - o['t'])} ago")
    else:
        line += "; none open"
    old = g.get("old_open") or []
    if old:
        o = old[0]
        line += (f"; **{len(old)} OLDER THAN A DAY never put back or ruled** (no longer in the warning; lane 6 or the XO "
                 f"closes each with a REPLACED or RULED line): oldest #{o['pr']} {o['tag']} {dur(f['now'] - o['t'])} ago")
    if g["bad"]:
        line += f"; {g['bad']} line(s) in the log could not be read"
    return line


def rule_pacing_aside(f):
    out = []
    for a in f.get("pacing_aside") or []:
        instead = WHAT_INSTEAD.get(a["file"], "the picker's built-in default applies")
        loads = ", ".join(f"{h['host']} at 5-minute load {h['load5']:g}" for h in f["hosts"] if h.get("load5") is not None)
        if a["said"]:
            out.append(Alert(f"PACING-FILE-SET-ASIDE {a['file']}", "info",
                             f"The slot picker set its own pacing file rr/{a['file']} aside at {clock(a['t'])} ({dur(f['now'] - a['t'])} ago) "
                             f"and it has not been put back; {instead}. rr/CHANGES.md has a line naming it, so the decision is "
                             f"written there. Shown for 24 hours or until the file is back.",
                             {"file": a["file"], "set_aside": a["name"], "t": a["t"], "said": True}))
            continue
        out.append(Alert(f"PACING-FILE-SET-ASIDE {a['file']}", "warn",
                         f"The slot picker set its own pacing file rr/{a['file']} aside at {clock(a['t'])} ({dur(f['now'] - a['t'])} ago): "
                         f"a build host's 5-minute load passed the file's own revert bar. Since then {instead}, which changes how "
                         f"many rows start. Nobody has written what was decided: no line of rr/CHANGES.md names "
                         f"{a['name']}. Now: {loads or 'host loads not known'}. For the build-train session: read the picker's "
                         f"REVERT line for that second, decide whether it stays off or goes back at the XO's minute "
                         f"(cp rr/{a['name']} rr/{a['file']}), and write the CHANGES line; this warning stays until then.",
                         {"file": a["file"], "set_aside": a["name"], "t": a["t"], "said": False}))
    return out


def pacing_facts(rr, now):
    """One line: the pacing settings the picker reads right now, and any it set aside in the last 24 hours. Each setting
    is a file beside the picker; absent means the picker's built-in default. Read-only."""
    def first(name, n=60):
        try:
            for line in open(os.path.join(rr, name), errors="replace"):
                line = line.split("#", 1)[0].strip()
                if line:
                    return line[:n]
        except OSError:
            return None
        return ""
    parts = [f"load hold {first('LOAD-HOLD') or '90 (default)'}"]
    parts.append("charge by row kind ON" if first("PICK-CHARGE-BY-KIND") is not None else "charge by row kind off (flat 10)")
    g = first("PICK-GAP")
    parts.append(f"start gap file ON ({g})" if g is not None else "start gap 120 s (default; no gap file)")
    lw = first("PICK-LOAD-WEIGHT")
    if lw is not None:
        parts.append(f"load weight {lw}")
    tl = first("TL-CAP")
    if tl is not None:
        parts.append(f"full test-suite rows per host capped at {tl}")
    try:
        place = open(os.path.join(rr, "SCHED-V3-PLACE"), errors="replace").read()
        mode = "on" if any(l.split("#", 1)[0].split()[:2] == ["mode", "on"] for l in place.splitlines()) else "observe"
        parts.append(f"load-aware host choice file present, mode {mode}")
    except OSError:
        pass
    try:
        floor = open(os.path.join(rr, "SCHED-V3-FLOOR"), errors="replace").read()
        mode = "on" if any(l.split("#", 1)[0].split()[:2] == ["mode", "on"] for l in floor.splitlines()) else "observe"
        parts.append("class floor ON (one start in three goes to the oldest row waiting over two hours, never ahead of a release row)"
                     if mode == "on" else "class floor file present, mode observe (it only records)")
    except OSError:
        pass
    aside = []
    try:
        for name in sorted(os.listdir(rr)):
            if ".reverted-" in name or ".tripped-" in name:
                try:
                    age = now - os.path.getmtime(os.path.join(rr, name))
                    ct = now - os.stat(os.path.join(rr, name)).st_ctime
                except OSError:
                    continue
                if min(age, ct) < 86400:
                    aside.append(name)
    except OSError:
        pass
    return "; ".join(parts) + (". Set aside in the last 24 h: " + ", ".join(aside[-6:]) if aside else "")


def launchers_waiting(kv, now, fresh_s=300):
    """Launcher units waiting at the picker, from the event recorder's last admission sample; None when it is not known
    or the sample is over fresh_s old (a stale count must not make the stall rule fire or stay silent on old news)."""
    lw, lt = kv.get("admission.launchers_waiting"), kv.get("admission.last_t")
    if not isinstance(lw, (int, float)) or not isinstance(lt, (int, float)) or now - lt > fresh_s:
        return None
    return int(lw)


def picker_waiting(kv, now, fresh_s=300):
    """Rows waiting at the picker (its own waiter list, each seen in the last 3 minutes), from the event recorder's last
    admission sample: the count the SCHED-V3-STALL rule uses. None when not known or over fresh_s old."""
    pw, lt = kv.get("admission.picker_waiting"), kv.get("admission.last_t")
    if not isinstance(pw, (int, float)) or not isinstance(lt, (int, float)) or now - lt > fresh_s:
        return None
    return int(pw)


WC_SWITCH = os.environ.get("TRAIN_WHOLECRATE_SWITCH", os.path.join(T.RR, "WHOLECRATE-WHEN-READY"))
WC_READY = os.environ.get("WHOLECRATE_READY", "/var/tmp/lane-nine/wholecrate-ready.json")
WC_READY_MAX_S = _env("WHOLECRATE_READY_MAX_S", 3600)      # the same limit rr/wholecrate-due.py uses


def wholecrate_facts(now, switch=None, ready=None):
    """Option B phase 1 (docs/TEST-SCOPE-B.md): the switch and the signer's per-round ready list. Read-only.
    -> {"switch": None | "record" | "on" | other text, "list": None (no file) | "unreadable" | {"age_s", "ready", "judged", "complete"}}"""
    out = {"switch": None, "list": None}
    try:
        out["switch"] = (open(switch or WC_SWITCH).readline().split() or [""])[0]
    except OSError:
        pass
    try:
        d = json.load(open(ready or WC_READY))
        out["list"] = {"age_s": int(now - d["t"]), "ready": len(d["ready"]), "judged": len(d["judged"]), "complete": bool(d.get("complete"))}
    except OSError:
        pass
    except (ValueError, KeyError, TypeError):
        out["list"] = "unreadable"
    return out


def wholecrate_line(f):
    w = f.get("wholecrate") or {}
    sw, L = w.get("switch"), w.get("list")
    said = {None: "off (no switch file: today's behaviour, the whole-crate run launches beside the others)",
            "record": "RECORD (today's behaviour, and every commit's due answer is recorded)",
            "on": "ON (a commit's whole-crate run waits until the signer would sign it but for that run)"}.get(sw, f"switch file says {sw!r}: read as off")
    # L6 12 Dec (XO panel MINOR 3): the Captain's 12 Dec order "no whole-crate run per change" is a code rule in rr/queue-X-gaterow.sh
    # (CAPTAIN-NO-WHOLECRATE drops every per-change check-tests-lane gate; only crall/crsched keep +--all), not a switch file, so the
    # line reads that rule first; the WHOLECRATE-WHEN-READY switch only matters when the rule is gone.
    try:
        cap = "no whole-crate run per change (Captain 12 Dec)" in open(os.path.join(T.RR, "queue-X-gaterow.sh"), errors="replace").read()
    except OSError:
        cap = None
    if cap:
        said = ("OFF by the Captain's order (12 Dec): rr/queue-X-gaterow.sh drops every per-change whole-crate gate (CAPTAIN-NO-WHOLECRATE); "
                f"only the release pre-cut and scheduled main rows run it (switch file {sw!r} is moot)")
    elif cap is None:
        said = "UNKNOWN: rr/queue-X-gaterow.sh cannot be read, so the Captain's no-whole-crate rule cannot be checked; " + said
    if L is None:
        lst = "the signer's ready list is not there"
    elif L == "unreadable":
        lst = "the signer's ready list cannot be read"
    else:
        lst = (f"the signer's ready list was written {dur(L['age_s'])} ago: {L['ready']} commit(s) wait only for the whole-crate run, "
               f"{L['judged']} judged" + ("" if L["complete"] else "; that round did NOT finish"))
    return f"- one whole-crate test run per change (option B): {said}; {lst}. Detail: python3 train/bin/v3ctl.py wholecrate"


def rule_wholecrate_list(f):
    """With the switch at record or on, rr/wholecrate-due.py answers from the signer's per-round list; when the list is
    missing, unreadable or over an hour old every answer is a failed look, and once ON three failed looks launch the run
    as today: the saving is silently off."""
    w = f.get("wholecrate") or {}
    sw, L = w.get("switch"), w.get("list")
    if sw not in ("record", "on"):
        return []
    if isinstance(L, dict) and L["age_s"] <= WC_READY_MAX_S:
        return []
    what = "is not there" if L is None else ("cannot be read" if L == "unreadable" else f"is {dur(L['age_s'])} old")
    return [Alert("WHOLECRATE-LIST-STALE", "warn",
                  f"The signer's list of commits waiting only for their whole-crate test run {what} (it is rewritten at the end of every "
                  f"signer round, about every 10 minutes; the limit is {dur(WC_READY_MAX_S)}). The switch is {sw}: every question about "
                  f"a commit is now a failed look" + ("; after three in a row each held commit launches its whole-crate run as before "
                  f"the change, so the saving is off until the list is fresh" if sw == "on" else " (record only: nothing is launched differently)")
                  + f". Look at the signer timer (the list is written by /var/tmp/lane-nine/autosign-l9.py, lane 9). File: {WC_READY}.",
                  {"switch": sw, "list": L, "limit_s": WC_READY_MAX_S})]


def admission_line(f, now):
    """Launches waiting at the slot picker: work that has no row on any host yet, so the rows line below cannot show it."""
    ad, lw = f.get("admission") or {}, f.get("launchers_waiting")
    op = ad.get("ordered_picker") or {}
    if lw is None and not op:
        return "- launches waiting at the slot picker (before any row exists on a host): not known (no admission sample yet)"
    parts = []
    if lw is not None:
        parts.append(f"{lw} launcher unit(s)")
    if op:
        cls = ", ".join(f"class {k}: {v}" for k, v in sorted((op.get("by_class") or {}).items()))
        parts.append(f"the picker's own waiter list has {op.get('waiters', 0)}" + (f" ({cls})" if cls else "")
                     + f", longest wait {dur(op.get('longest_s') or 0)}; full test-suite rows among them {op.get('tl_waiting', 0)}")
    real = (op.get("real") or {}).get("by_class") or {}
    if real:
        lost = sum(v.get("lost_place") or 0 for v in real.values())
        bits = [f"class {k}: listed {dur(v['listed_median_s'])}, real {dur(v['real_median_s'])}" for k, v in sorted(real.items())
                if v.get("listed_median_s") is not None and v.get("real_median_s") is not None]
        parts.append("median wait by class, the picker's listed figure against the waiting process's real age: " + "; ".join(bits)
                     + f". {lost} waiter(s) have LOST THEIR PLACE at least once (process over 2 min older than the listed wait)")
    age = f"; sampled {dur(max(0, now - ad['t']))} ago" if isinstance(ad.get("t"), (int, float)) else ""
    return "- launches waiting at the slot picker (before any row exists on a host): " + "; ".join(parts) + age


def dur(s):
    s = max(0, int(s))
    if s < 90:
        return f"{s} s"
    if s < 5400:
        return f"{s // 60} min"
    if s < 2 * 86400:
        return f"{s // 3600} h {s % 3600 // 60:02d} min"
    return f"{s // 86400} d {s % 86400 // 3600} h"


def _local(t):
    try:
        from zoneinfo import ZoneInfo
        import datetime
        return datetime.datetime.fromtimestamp(t, ZoneInfo("Australia/Sydney"))
    except Exception:   # noqa: BLE001  (no tz database: fall back to the box's own zone)
        import datetime
        return datetime.datetime.fromtimestamp(t).astimezone()


def clock(t):
    d = _local(t)
    return d.strftime("%H:%M ") + (d.tzname() or "")


def stamp(t):
    d = _local(t)
    return d.strftime("%a %-d %b %Y %H:%M:%S ") + (d.tzname() or "") + time.strftime(" (%H:%M:%S UTC)", time.gmtime(t))


def one_line(s, n):
    return " ".join((s or "").split())[:n]


def short(s, n):
    """one_line, cut at a word with '...' when it does not fit (for the status page's history lines)."""
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " ..."


def file_info(path, n):
    """-> {"mtime", "head"} or None when the file is absent. Never raises."""
    try:
        st = os.stat(path)
        with open(path, "rb") as f:
            head = f.read(n * 4).decode("utf-8", "replace")
        return {"mtime": int(st.st_mtime), "head": one_line(head, n)}
    except OSError:
        return None


def mtime(path):
    try:
        return int(os.stat(path).st_mtime)
    except OSError:
        return None


def tail_lines(path, nbytes=65536):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - nbytes))
            return f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []


def read_queue(path):
    """Merge queue lines `<PR> <head40> <target>`; blank and # lines are not entries. -> [{"pr","head","target"}]"""
    out = []
    try:
        with open(path) as f:
            for line in f:
                p = line.split()
                if not p or not p[0].isdigit():
                    continue
                out.append({"pr": int(p[0]), "head": p[1] if len(p) > 1 else "", "target": p[2] if len(p) > 2 else ""})
    except OSError:
        pass
    return out


def merge_line(line):
    """`00:28:23Z AUTOMERGED #85794 cbb9dfac -> main 0cc316bb... (tree = sim ...)` as a short plain line. The full-stamp form
    `2026-12-10T00:28:23Z AUTOMERGED ...` (rr/automerge.sh from 10 Dec) gives the same line."""
    m = re.search(r"(\S+) AUTOMERGED #(\d+) (\w+) -> (\S+) ([0-9a-f]{8})", line)
    if not m:
        return one_line(line, 110)
    # the log's time is UTC; the operator reads local time, so print both (the fleet box runs on AEDT, UTC+11)
    when = m.group(1)
    st = tailer.line_stamp(when + " ")
    if st is not None:
        sod = int(st) % 86400
        h, mi = sod // 3600, sod % 3600 // 60
        when = f"{(h + 11) % 24:02d}:{mi:02d} AEDT ({h:02d}:{mi:02d}Z)"
    return f"{when} change #{m.group(2)} (commit {m.group(3)[:8]}) merged into {m.group(4)} as {m.group(5)}"


def percentile(vals, pct):
    """Nearest-rank percentile; None for an empty list."""
    if not vals:
        return None
    s = sorted(vals)
    return s[max(0, math.ceil(pct / 100.0 * len(s)) - 1)]


def reachable(h, now):
    return h.get("reachable") == 1 and now - (h.get("updated_at") or 0) <= HOST_STALE_S


# ---------------------------------------------------------------- probes (the only code that touches the live box)

def proc_start(pid, btime, hz):
    try:
        with open(f"/proc/{pid}/stat") as f:
            return btime + int(f.read().rsplit(")", 1)[1].split()[19]) // hz
    except (OSError, ValueError, IndexError):
        return None


def _btime():
    try:
        with open("/proc/stat") as f:
            return next(int(line.split()[1]) for line in f if line.startswith("btime"))
    except (OSError, StopIteration, ValueError):
        return 0


def scan_procs():
    """Processes whose command line matches a loop pattern. -> [{"pid","cmd","start","cwd"}]. Reads /proc only.
    /proc rather than `pgrep -f`: one scan for all loops, argv[0]-anchored patterns, and the start time comes with it."""
    rxs = [re.compile(l[3]) for l in LOOPS]
    btime, hz, me, out = _btime(), os.sysconf("SC_CLK_TCK"), os.getpid(), []
    for d in os.listdir("/proc"):
        if not d.isdigit() or int(d) == me:
            continue
        try:
            with open(f"/proc/{d}/cmdline", "rb") as f:
                raw = f.read()
        except OSError:
            continue
        cmd = raw.rstrip(b"\0").replace(b"\0", b" ").decode("utf-8", "replace")
        if not cmd or not any(rx.search(cmd) for rx in rxs):
            continue
        try:
            cwd = os.readlink(f"/proc/{d}/cwd")
        except OSError:
            cwd = None
        out.append({"pid": int(d), "cmd": cmd, "start": proc_start(d, btime, hz), "cwd": cwd})
    return out


def timer_states():
    """One read-only `systemctl --user show` for the timers in TIMERS. -> {unit: {load, active, last (epoch or None)}};
    {} when systemctl could not be read (the rule then says nothing)."""
    rc, out, _ = T.run(["systemctl", "--user", "show", "--no-pager", "--timestamp=unix", "-p",
                        "Id,LoadState,ActiveState,LastTriggerUSec,Result,ExecMainStatus"]
                       + [t[0] for t in TIMERS] + [timer_service(t[0]) for t in TIMERS], timeout=30)
    res = {}
    if rc != 0:
        return res
    for block in out.split("\n\n"):
        d = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        if "Id" not in d:
            continue
        m = re.match(r"^@(\d+)$", (d.get("LastTriggerUSec") or "").strip())
        res[d["Id"]] = {"load": d.get("LoadState"), "active": d.get("ActiveState"), "last": int(m.group(1)) if m else None}
        if d["Id"].endswith(".service"):   # the unit the timer starts: how its last run ended
            res[d["Id"]].update(result=d.get("Result"), status=d.get("ExecMainStatus"))
    return res


def timer_service(unit):
    """Pure. The service a timer starts (systemd's default: the same name, .service)."""
    return unit[:-len(".timer")] + ".service" if unit.endswith(".timer") else unit


def unit_states():
    """One read-only `systemctl --user show` for every unit a loop may run under. -> {unit: {...}}"""
    names = [u for l in LOOPS for u in l[4]] + [h[0] for h in HEARTBEATS] + ["train-watchdog", "train-drift.timer", "train-sched-guard"]
    args = [n if "." in n else n + ".service" for n in names]
    rc, out, _ = T.run(["systemctl", "--user", "show", "--no-pager", "-p",
                        "Id,LoadState,ActiveState,SubState,Result,ExecMainCode,ExecMainStatus,MainPID"] + args, timeout=30)
    res = {}
    if rc != 0:
        return res
    btime, hz = _btime(), os.sysconf("SC_CLK_TCK")
    for block in out.split("\n\n"):
        d = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        if "Id" not in d:
            continue
        name = d["Id"][:-len(".service")] if d["Id"].endswith(".service") else d["Id"]
        pid = int(d.get("MainPID") or 0)
        res[name] = {"load": d.get("LoadState"), "active": d.get("ActiveState"), "sub": d.get("SubState"),
                     "result": d.get("Result"), "code": int(d.get("ExecMainCode") or 0),
                     "status": int(d.get("ExecMainStatus") or 0), "pid": pid,
                     "start": proc_start(pid, btime, hz) if pid else None}
    return res


def arm_units():
    """Active check-arm units (transient systemd user units), read-only: one list-units, one show.
    -> [{"unit", "since"}] (since = epoch it became active; None when not readable), or None when systemd did not answer."""
    rc, out, _ = T.run(["systemctl", "--user", "list-units", "--state=active", "--no-legend", "--plain"] + list(ARM_UNIT_GLOBS),
                       timeout=30)
    if rc != 0:
        return None
    names = [w[0] for w in (line.split() for line in out.splitlines()) if w and w[0].startswith(("l6-arm-", "l6-armpar-"))]
    if not names:
        return []
    rc, out, _ = T.run(["systemctl", "--user", "show", "--no-pager", "--timestamp=unix", "-p",
                        "Id,ActiveState,SubState,ActiveEnterTimestamp,MainPID"] + names, timeout=30)
    since = {}
    for block in (out.split("\n\n") if rc == 0 else []):
        d = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        m = re.match(r"@(\d+)", d.get("ActiveEnterTimestamp") or "")
        if "Id" in d:
            since[d["Id"]] = (d.get("ActiveState"), int(m.group(1)) if m else None, int(d.get("MainPID") or 0), d.get("SubState"))
    kids = proc_children()
    return arm_units_from(names, since, kids)


def arm_units_from(names, shown, kids):
    """Pure. names: the active arm units; shown: {unit: (ActiveState, since, MainPID, SubState)} from `systemctl show`.
    A unit that ended between the two reads is no longer waiting. Nor is one that is "active (exited)": started with
    remain-after-exit, its process has FINISHED and only the unit lingers (8 Dec: l6-arm-15346a ended in 64 s at 13:51:59Z
    and was reported as "waiting at the arm lock" for five and a half hours, raising ARM-STALL three times)."""
    out = []
    for n in names:
        st = shown.get(n, ("active", None, 0, None))
        if st[0] != "active" or (len(st) > 3 and st[3] == "exited"):
            continue
        out.append({"unit": n, "since": st[1], "stage": arm_stage(st[2], kids)})
    return out


def proc_cmdline(pid):
    try:
        return open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode("utf-8", "replace")
    except OSError:
        return ""


def proc_children():
    """{pid: [(child pid, command name)]} from one pass over /proc (read-only). Empty on any failure."""
    kids = {}
    try:
        for e in os.scandir("/proc"):
            if not e.name.isdigit():
                continue
            try:
                st = open(f"/proc/{e.name}/stat").read()
            except OSError:
                continue
            r = st.rfind(")")
            comm, rest = st[st.find("(") + 1:r], st[r + 2:].split()
            kids.setdefault(int(rest[1]), []).append((int(e.name), comm))
    except OSError:
        pass
    return kids


def arm_stage(pid, kids, cmdline=proc_cmdline):
    """Where an arm unit is (observer, 6 Dec: an arm first waits for its change's rows launcher, and only then asks for the
    arm lock): 'rows' = still waiting for its rows (no flock under it); 'lock' = waiting at the arm lock (a flock with no
    child); 'running' = it holds the lock and its checks run (a flock with a child). Unknown pid = 'lock' (counted as
    ready, so a unit this cannot read still alerts)."""
    if not pid or not kids:
        return "lock"
    stage, todo, seen = "rows", [pid], set()
    while todo:
        q = todo.pop()
        if q in seen:
            continue
        seen.add(q)
        for cpid, comm in kids.get(q, ()):
            if comm == "flock":
                if kids.get(cpid):
                    return "running"
                stage = "lock"
            elif comm in ("bash", "sh"):
                # units without the outer flock (lane 6's per-host arm lock, 6 Dec): the arm script itself is the sign that
                # the rows wait is over; an arm-par.sh below it means it holds a host lock and its checks run
                cl = cmdline(cpid)
                if "arm-par.sh" in cl or "hostselchain" in cl:
                    return "running"
                if "arm-first-seq" in cl:
                    stage = "lock"
            todo.append(cpid)
    return stage


def arm_facts(units, arm_worker):
    """The `arms` fact: how many arm units are active and since when (units None = systemd did not answer), and the newest
    write among the arms' own files in `arm_worker`, which is the last time any arm started or ended."""
    last = log_t = newest_log = None
    try:
        for e in os.scandir(arm_worker):
            is_log = bool(ARM_LOG.match(e.name))
            if not is_log and not ARM_RES.match(e.name):
                continue
            try:
                m = int(e.stat().st_mtime)
            except OSError:
                continue
            if last is None or m > last:
                last = m
            if is_log and (log_t is None or m > log_t):
                log_t, newest_log = m, e.path
    except OSError:
        pass
    since = sorted(u["since"] for u in units or [] if u.get("since"))
    stages = [u.get("stage", "lock") for u in units or []]
    return {"units": None if units is None else len(units), "last_activity": last, "newest_log": newest_log,
            "oldest_unit_since": since[0] if since else None, "newest_unit_since": since[-1] if since else None,
            "running": stages.count("running"), "at_lock": stages.count("lock"), "for_rows": stages.count("rows")}


def agent_rc():
    """ssh-add -l against the build agent: 0 = answers with a key, 1 = answers with no key, 2 = no agent. Output unused."""
    rc, _, _ = T.run(["ssh-add", "-l"], timeout=15, env=dict(os.environ, SSH_AUTH_SOCK=AGENT_SOCK))
    return rc


def gh_quota(prev, now):
    """GitHub quota, at most every GH_EVERY_S. -> (record, fresh)

    core from `gh api rate_limit` (a free call). graphql from the GraphQL endpoint's own rateLimit query: on 20 Dec 2026
    the rate_limit page said graphql 3868 of 5000 in the same second the endpoint said 0 (used 5004, another window), the
    loops failed for ~40 min and this alert never fired (the Captain, 09:33 AEDT, via the observer). A GraphQL call refused
    for its rate limit counts as 0 left, so the alert fires; any other failure falls back to the rate_limit page's figure.
    The endpoint is answered by two counters at random: up to GH_GQL_READS reads, the lowest counter is kept."""
    if prev and now - prev.get("t", 0) < GH_EVERY_S:
        return prev, False
    rc, out, err = T.run(["gh", "api", "rate_limit"], timeout=30)
    try:
        r = json.loads(out)["resources"] if rc == 0 else None
    except (ValueError, KeyError):
        r = None
    if not r:
        return {"t": now, "ok": False, "err": one_line(err, 120) or f"rc {rc}"}, True
    rec = {"t": now, "ok": True, "core": r["core"]["remaining"], "core_limit": r["core"]["limit"],
           "graphql": r["graphql"]["remaining"], "graphql_limit": r["graphql"]["limit"],
           "core_reset": r["core"].get("reset"), "graphql_reset": r["graphql"].get("reset"),
           "graphql_src": "the rate_limit page (the GraphQL endpoint was not read)"}
    # The endpoint is served by TWO counters with different resets, and each read is answered (and charged) by one of
    # them (20 Dec 09:44 AEDT, measured by the observer and the optimiser: 3670 reset 23:02:00Z and 4570 reset 23:30:56Z
    # in six reads; the 09:29 refusals came from the counter the rate_limit page does not show). Read up to GH_GQL_READS
    # times, stop once two different resets are seen, keep the lowest per counter, and alert on the lowest. A read refused
    # for its rate limit means a counter is empty: 0.
    seen, refused, other_err = {}, None, None
    for _ in range(GH_GQL_READS):
        rc, out, err = T.run(["gh", "api", "graphql", "-f", "query={rateLimit{limit remaining resetAt}}"], timeout=30)
        try:
            q = json.loads(out)["data"]["rateLimit"] if rc == 0 else None
        except (ValueError, KeyError, TypeError):
            q = None
        if q and q.get("remaining") is not None:
            k = q.get("resetAt") or "?"
            seen[k] = min(seen.get(k, q["remaining"]), q["remaining"])
            rec["graphql_limit"] = q.get("limit") or rec["graphql_limit"]
        elif re.search(r"rate limit|exceeded|secondary", (err or "") + (out or ""), re.I):
            refused = one_line(err or out, 100)
            break
        else:
            other_err = one_line(err or out, 80) or f"rc {rc}"
        if len(seen) >= 2:
            break
    if refused:
        rec.update(graphql=0, graphql_src="a GraphQL read was refused for its rate limit: " + refused)
    elif seen:
        low_reset, low = min(seen.items(), key=lambda kv: kv[1])
        try:
            low_reset_t = calendar.timegm(time.strptime(low_reset, "%Y-%m-%dT%H:%M:%SZ"))
        except ValueError:
            low_reset_t = None
        page = r["graphql"]["remaining"]
        if low < page:
            rec.update(graphql=low, graphql_reset=low_reset_t)
        rec["graphql_src"] = ("the lowest of the GraphQL endpoint's counters (" +
                              ", ".join(f"{v} reset {k[11:16]}Z" for k, v in sorted(seen.items())) +
                              f") and the rate_limit page ({page})")
    elif other_err:
        rec["graphql_src"] = "the rate_limit page (the GraphQL endpoint was not read: " + other_err + ")"
    return rec, True


# ---------------------------------------------------------------- facts

def match_loops(procs, units, agent, kv, now):
    """Pure: fold the process list, unit states, agent answer and heartbeats into one record per loop."""
    loops = collections.OrderedDict()
    for name, label, what, rx, unit_names, read in LOOPS:
        r = re.compile(rx)
        mine = [p for p in procs if r.search(p["cmd"])]
        if name == "merge-int":   # another folder's amrun.sh is not this runner
            mine = [p for p in mine if T.STAGE89 + "/amrun.sh" in p["cmd"] or p.get("cwd") == T.STAGE89]
        us = {u: units[u] for u in unit_names if u in units}
        act = [u for u, s in us.items() if s.get("active") == "active"]
        up = bool(mine) or bool(act)
        starts = [p["start"] for p in mine if p.get("start")] + [us[u]["start"] for u in act if us[u].get("start")]
        detail = ""
        if name == "build-agent":   # the test that matters is whether the agent answers with a key
            up = agent == 0
            detail = {0: "", 1: "the agent answers but holds no key", 2: "no agent answers on the socket"}.get(
                agent, f"ssh-add -l returned {agent}")
        pid = mine[0]["pid"] if mine else (us[act[0]].get("pid") if act else None)
        how = (f"unit {act[0]}" if act else "plain process (no unit)") + (f", pid {pid}" if pid else "")
        loops[name] = {"label": label, "what": what, "kind": "agent" if name == "build-agent" else "process", "up": up,
                       "pids": [p["pid"] for p in mine], "since": min(starts) if starts else None, "how": how if (mine or act) else "",
                       "units": us, "detail": detail, "read": read}
    for name, label, what, key, required in HEARTBEATS:
        hb = kv.get(key)
        state = "not-deployed" if hb is None and not required else ""
        age = None if hb is None else now - int(hb)
        loops[name] = {"label": label, "what": what, "kind": "heartbeat", "up": age is not None and age <= HEARTBEAT_STALE_S,
                       "pids": [], "since": None, "how": f"unit {name}" if (units.get(name) or {}).get("active") == "active" else "",
                       "units": {name: units[name]} if name in units else {}, "detail": "", "state": state, "age": age,
                       "read": f"journalctl --user -u {name}"}
    return loops


def picker_wait(f):
    """Launches waiting at the slot picker (no row on any host yet) beside a build host with spare capacity.
    -> {"waiting", "classes": {class: {"n", "real_median_s"}}, "free": {host: load5}, "holds": {reason: n in the sample's
    minute}, "picks"} or None. Read from the event recorder's last admission sample; None when the sample is missing or
    over 5 minutes old, when no class has PICKER_WAIT_N waiters with a median real wait over PICKER_WAIT_S, or when no
    reachable host is under LOAD_FREE. The REAL wait is the age of the waiting process, not the picker's listed wait
    (a waiter that loses its place is listed as new)."""
    ad = f.get("admission") or {}
    if not isinstance(ad.get("t"), (int, float)) or f["now"] - ad["t"] > 300:
        return None
    real = (((ad.get("ordered_picker") or {}).get("real") or {}).get("by_class")) or {}
    cls = {k: {"n": v.get("n") or 0, "real_median_s": v.get("real_median_s")} for k, v in real.items()
           if (v.get("n") or 0) >= PICKER_WAIT_N and isinstance(v.get("real_median_s"), (int, float)) and v["real_median_s"] > PICKER_WAIT_S}
    free = {h["host"]: h["load5"] for h in f["hosts"] if reachable(h, f["now"]) and h.get("load5") is not None and h["load5"] < LOAD_FREE}
    if not cls or not free:
        return None
    return {"waiting": sum(v["n"] for v in cls.values()), "classes": cls, "free": free,
            "holds": ad.get("holds") or {}, "picks": ad.get("picks")}


def conditions(f):
    """Timed conditions -> {key: value}. A key keeps its start time in kv while its value stays the same."""
    c = {}
    # the clock keeps running while a launcher that GAVE UP has not been put back or ruled: a waiter that stops asking
    # leaves the picker's list, so the count falls without anything having started (XO's condition, 7 Dec)
    if not f["store_stale"] and (picker_wait(f) or (f.get("gaveup") or {}).get("open")):
        c["picker-wait"] = True
    for name, L in f["loops"].items():
        if L["kind"] == "heartbeat" or L["up"]:
            continue
        if name == "merge-int" and not f["queues"]["integration"]:
            continue   # an empty integration queue is the runner's normal reason to be absent
        c["loop-absent:" + name] = True
    for q, lines in f["queues"].items():
        if lines:
            c["queue-head:" + q] = f"{lines[0]['pr']} {lines[0]['head']}"
    for h in (f.get("release_conflict") or {}).get("hits") or []:
        c[f"release-conflict:{h['pr']}"] = h.get("head")
    if not f["store_stale"]:
        busy = collections.Counter(r["host"] for r in f["rows"])
        for h in f["hosts"]:
            if reachable(h, f["now"]) and not (h.get("running") or 0) and not (h.get("queued") or 0) and not busy[h["host"]]:
                c["host-empty:" + h["host"]] = True
    return c


def track(prev, conds, now, keep=()):
    """Pure: carry each condition's first-seen time. prev/-> {key: {"v": value, "t": first seen}}.
    Keys starting with a `keep` prefix are carried untouched (their inputs could not be read this pass)."""
    out = {k: v for k, v in prev.items() if keep and k.startswith(tuple(keep))}
    for k, v in conds.items():
        p = prev.get(k)
        out[k] = p if p and p.get("v") == v else {"v": v, "t": now}
    return out


def read_store(c, now, dry=False, inject=None):
    f = {}
    f["kv"] = {}
    # admission.launchers_waiting feeds the SCHED-V3-STALL rule: without it here that rule could never fire (found 6 Dec)
    for k in ("evlog.heartbeat", "reaper.heartbeat", "drift.last_commit_t", "drift.push_rc", "admission.launchers_waiting", "admission.picker_waiting", "admission.last_t"):
        v = T.kv_get(c, k)
        try:
            f["kv"][k] = None if v is None else int(float(v))
        except ValueError:
            f["kv"][k] = None
    f["hosts"] = [dict(r) for r in c.execute(
        "SELECT host, reachable, load5, running, queued, disk_free_gb, updated_at FROM hosts ORDER BY host")]
    f["rows"] = [dict(r) for r in c.execute(
        "SELECT tag, host, slot, kind, pr, state, queued_at, launched_at, started_at, log_mtime, steps, stem FROM rows "
        "WHERE state IN ('queued','running')")]
    f["slot_starts"] = {}
    for h, sl, t in c.execute("SELECT host, slot, started_at FROM rows WHERE started_at > ?", (now - 12 * 3600,)):
        f["slot_starts"].setdefault((h, sl), []).append(t)
    # the newest ended scheduled security row per tag prefix (P2 scheduled-security-row-no-data-graded-fine, 20 Dec 2026)
    f["sched_security"] = []
    for pre in SCHED_SECURITY_TAGS:
        r = c.execute("SELECT tag, ended_at, steps FROM rows WHERE state = 'ended' AND tag LIKE ? AND ended_at > ? "
                      "ORDER BY ended_at DESC LIMIT 1", (pre + "-%", now - SCHED_SECURITY_LOOK_S)).fetchone()
        if r:
            f["sched_security"].append(dict(r))
    usual = {}
    for stem, secs in c.execute("SELECT stem, MAX(ended_at - started_at) FROM rows WHERE state = 'ended' AND rc = 0 "
                                "AND ended_at > ? AND started_at IS NOT NULL AND stem IS NOT NULL GROUP BY stem",
                                (now - FROZEN_ROW_USUAL_DAYS * 86400,)):
        k = usual_key(stem)
        if secs and secs > usual.get(k, 0):
            usual[k] = int(secs)
    for r in f["rows"]:
        if r["state"] == "running" and usual.get(usual_key(r.get("stem"))):
            r["usual_s"] = usual[usual_key(r.get("stem"))]
    f["waits"] = [r[0] for r in c.execute(
        "SELECT started_at - queued_at FROM rows WHERE started_at >= ? AND queued_at IS NOT NULL", (now - CAP_WINDOW_S,))]
    f["row_cpu"] = {}   # tag -> [[t, cpu_s, procs], ...] oldest first: evlog's one sample per running row per round
    try:
        for r in c.execute("SELECT tag, t, cpu_s, procs FROM row_cpu ORDER BY tag, t"):
            f["row_cpu"].setdefault(r[0], []).append([r[1], r[2], r[3]])
    except sqlite3.OperationalError:
        pass            # no such table until an evlog that takes the samples has run a round
    f["row_tree"] = {}  # tag -> {"tree": its live processes by name, busiest first, "own_s"}: the latest round only
    for host in T.HOSTS:
        try:
            f["row_tree"].update(json.loads(T.kv_get(c, f"rowtree.{host}") or "{}"))
        except (ValueError, TypeError):
            pass
    added = {r[0]: r[1] for r in c.execute(
        "SELECT subject, MAX(t) FROM events WHERE kind='change.label_added' AND data LIKE '%\"hold\": true%' GROUP BY subject")}
    f["held_changes"] = []
    f["open_prs"] = {r[0] for r in c.execute("SELECT pr FROM changes WHERE state='OPEN'")}
    # STALE HOLD (the XO, 7 Dec: #85892's train-hold stayed on for 4.4 h after its receipt, at the head of the chat queue,
    # with six signed changes behind it): an OPEN change that carries a hold label AND has the signer's receipt at its
    # CURRENT head. The receipt's time is when the hold stopped having anything to wait for.
    f["stale_holds"] = []
    for r in c.execute("SELECT pr, head, base, labels FROM changes WHERE state='OPEN' AND labels LIKE '%hold%'"):
        try:
            hl = [l for l in json.loads(r["labels"] or "[]") if l == "train-hold"]   # a plain `hold` is a person's decision and stands (the observer, 7 Dec)
        except ValueError:
            hl = []
        rt = mtime(os.path.join(RECEIPTS, r["head"])) if hl and r["head"] and re.fullmatch(r"[0-9a-f]{40}", r["head"]) else None
        if rt is not None:
            f["stale_holds"].append({"pr": r["pr"], "head": r["head"], "base": r["base"], "labels": hl, "receipt_t": rt})
    main_stale = [h for h in f["stale_holds"] if h["base"] == "main"]
    times, read_at = ((inject or {})["label_times"] if "label_times" in (inject or {}) else
                      label_times(main_stale, now, keep=not dry) if main_stale else ({}, {}))
    for h in main_stale:
        h["label_t"] = times.get(h["pr"])
        h["label_read_t"] = read_at.get(h["pr"])
    f["hold_answers"] = hold_answers()
    f["hold_after"] = hold_file_reasons([h["pr"] for h in f["stale_holds"]])
    named = sorted({n for v in f["hold_after"].values() for n in v})
    f["after_state"] = {r["pr"]: (r["state"], r["closed_seen"]) for r in
                        c.execute("SELECT pr, state, closed_seen FROM changes WHERE pr IN (%s)" % ",".join("?" * len(named)), named)} if named else {}
    # when each change's hold last ENDED (its hold label came off, or the merge loop stopped refusing it for a hold label):
    # a change that was held is not "signed and not merging" for the time it was held (7 Dec 07:33 AEDT: #85892 was warned
    # as stuck for 3 h 43 min one minute after its train-hold label was removed)
    f["hold_ended"] = {}
    for sub, t in c.execute("SELECT subject, MAX(t) FROM events WHERE (kind='change.label_removed' AND data LIKE '%\"hold\": true%') "
                            "OR (kind='merge.refusal_ended' AND data LIKE '%\"reason\": \"hold-label\"%') GROUP BY subject"):
        try:
            f["hold_ended"][int(sub)] = t
        except (TypeError, ValueError):
            pass
    for r in c.execute("SELECT pr, author, base, labels, first_seen FROM changes WHERE state='OPEN' AND labels LIKE '%hold%'"):
        try:
            hl = [l for l in json.loads(r["labels"] or "[]") if "hold" in l.lower()]
        except ValueError:
            hl = []
        if hl:   # the exact time is known only when the recorder saw the label go on; else "held since at least first seen"
            exact = str(r["pr"]) in added
            f["held_changes"].append({"pr": r["pr"], "author": r["author"], "base": r["base"], "labels": hl,
                                      "since": added[str(r["pr"])] if exact else r["first_seen"], "exact": exact})
    f["rowenv"] = {}   # per host: rowscan's row-environment report as evlog stored it (names; no values but the launcher's)
    for host in T.HOSTS:
        try:
            f["rowenv"][host] = json.loads(T.kv_get(c, f"rowenv.{host}") or "null")
        except ValueError:
            f["rowenv"][host] = None
    return f


def gather(c, now=None, inject=None, dry=False):
    """Everything the rules and the status page read. `inject` replaces a live probe (tests): procs, units, agent, gh,
    arm_units."""
    inject = inject or {}
    now = T.now() if now is None else now
    f = {"now": now, "errors": []}
    try:
        f.update(read_store(c, now, dry=dry, inject=inject))
    except sqlite3.Error as e:
        f["errors"].append(f"state store unreadable: {e}")
        f.update({"kv": {}, "hosts": [], "rows": [], "waits": [], "held_changes": [], "rowenv": {}, "row_cpu": {}, "row_tree": {}})
    hb = f["kv"].get("evlog.heartbeat")
    # host and row facts come from evlog: when it is not writing, rules over them would judge old data as if it were now
    f["store_stale"] = hb is None or now - hb > HEARTBEAT_STALE_S
    f["queues"] = {q: read_queue(path) for q, path, _ in QUEUES}
    f["holds"] = {n: i for n in HOLD_NAMES for i in [file_info(os.path.join(T.RR, n), 120)] if i}
    f["gate_holds"] = {n: i for n, _ in GATE_HOLDS for i in [file_info(os.path.join(T.RR, n), 120)] if i}
    f["window_priority"] = inject["window_priority"] if "window_priority" in inject else window_priority_facts()   # L6 15 Dec
    f["review_verdict"] = inject["review_verdict"] if "review_verdict" in inject else review_verdict_facts()   # optimiser 16 Dec
    f["mem"] = inject["mem"] if "mem" in inject else mem_facts(now)   # optimiser 20 Dec: the slot trial's memory brake
    f["oom_own"] = inject["oom_own"] if "oom_own" in inject else oom_own_units(f["mem"], now)   # 27 Dec: the memory test's own kills
    f["pair_reds"] = inject["pair_reds"] if "pair_reds" in inject else (lambda a, b: None if a is None and b is None else (a or []) + (b or []))(pairwatch_reds(now), pairwatch_reds(now, OPTIONAL_RESULTS))
    f["pair_notrun"] = inject["pair_notrun"] if "pair_notrun" in inject else pairwatch_notrun(now)
    try:   # rows VOIDed by the XO or a lane: never waiting (20 Dec 2026)
        f["void_tags"] = inject["void_tags"] if "void_tags" in inject else {
            l.split()[0] for l in open(os.path.join(T.RR, "void-rows.txt"), errors="replace") if l.strip() and not l.startswith("#")}
    except OSError:
        f["void_tags"] = set()
    try:   # per-change hold files: HOLD-<number>.txt exactly (released ones carry a suffix)
        f["pr_holds"] = sorted(int(m.group(1)) for m in (re.match(r"^HOLD-(\d+)\.txt$", n) for n in os.listdir(T.RR)) if m)
    except OSError:
        f["pr_holds"] = []
    # rr/chain-order.txt: "A B" = change A must merge before change B. A queued change whose predecessor is still open is
    # waiting on the chain, not stuck (XO, 6 Dec: #85295 behind #84943).
    f["chain_order"] = []
    try:
        for line in open(os.path.join(T.RR, "chain-order.txt"), errors="replace"):
            w = line.split("#", 1)[0].split()
            if len(w) >= 2 and w[0].isdigit() and w[1].isdigit():
                f["chain_order"].append((int(w[0]), int(w[1])))
    except OSError:
        pass
    try:
        f["open_prs"] = {r[0] for r in c.execute("SELECT pr FROM changes WHERE state='OPEN'")}
        f["open_heads"] = {r[0]: r[1] for r in c.execute("SELECT pr, head FROM changes WHERE state='OPEN'")}
        f["head_since"] = {r[0]: (r[1], r[2]) for r in c.execute("SELECT pr, head, head_since FROM changes WHERE state='OPEN'")}
    except Exception:   # noqa: BLE001
        f["open_prs"] = None
        f["open_heads"] = None
        f["head_since"] = None
    f["amrun_stopped"] = file_info(AMRUN_STOPPED, 200)
    f["rustov_lines"] = [l for l in tail_lines(RUSTOV_LOG, 32768) if l.strip()][-200:]
    f["rustov_off"] = file_info(RUSTOV_OFF, 300)
    last = [l for l in tail_lines(LOOP2_OUT, 4096) if l.strip()][-1:]
    m = re.search(r"LOOP2-EXIT rc=(\d+)", last[0]) if last else None
    f["loop2_exit"] = int(m.group(1)) if m else None
    f["loop2_tail"] = one_line(last[0], 200) if last else ""
    f["logs"] = silent_log_mtimes()
    # the union prune loop writes its log only when a branch tip or a merge queue changed since its last pass (its marker
    # file holds what it last saw), or a chain row is stuck: with nothing changed, a quiet log is the loop doing its job
    f["prune_marker_m"] = mtime(PRUNE_MARKER)
    f["queue_m"] = max([m for m in (mtime(Q_MAIN), mtime(Q_INT)) if m is not None], default=None)
    f["prune_idle"] = prune_marker_matches(PRUNE_MARKER, Q_INT, Q_MAIN)
    f["sampler_m"] = inject["sampler_m"] if "sampler_m" in inject else mtime(SAMPLER_LOG)
    f["timers"] = inject["timers"] if "timers" in inject else timer_states()
    merge_lines = tail_lines(MERGE_LOG, 2 << 20)
    f["merges"] = [merge_line(l) for l in merge_lines if " AUTOMERGED #" in l][-5:]
    f["merge_stall"] = merge_stall(merge_lines, now)
    procs = inject["procs"] if "procs" in inject else scan_procs()
    units = inject["units"] if "units" in inject else unit_states()
    agent = inject["agent"] if "agent" in inject else agent_rc()
    f["loops"] = match_loops(procs, units, agent, f["kv"], now)
    f["arms"] = arm_facts(inject["arm_units"] if "arm_units" in inject else arm_units(), ARM_WORKER)
    f["rowenv_policy"] = E.load_policy(ROWENV_POLICY)
    f["known_slow"] = inject["known_slow"] if "known_slow" in inject else known_slow()
    f["release_class"] = inject["release_class"] if "release_class" in inject else release_class_facts(now)
    f["headcache"] = inject["headcache"] if "headcache" in inject else headcache_facts()
    f["release_conflict"] = inject["release_conflict"] if "release_conflict" in inject else release_conflict_facts(now)
    f["live_signs"] = inject["live_signs"] if "live_signs" in inject else live_signs_facts()
    slines = [] if "signer_rounds" in inject and "signer_verdicts" in inject else tail_lines(SIGNER_LOG, 1 << 20)
    f["signer_rounds"] = inject["signer_rounds"] if "signer_rounds" in inject else signer_rounds(slines)
    try:   # NOTHING RUNNING, NOTHING PLACED (optimiser 18 Dec, the observer)
        f["dead_ends"] = dead_end_heads(inject["signer_verdicts"] if "signer_verdicts" in inject else signer_verdicts(slines), now,
                                        inject["autoone_lines"] if "autoone_lines" in inject else tail_lines(AUTOONE_LOG, 1 << 19),
                                        f.get("head_since"), {h["pr"] for h in f.get("held_changes") or []})
        lanes = None
        for d in f["dead_ends"]:
            if d.get("main_test"):
                d["main_added"] = inject["main_added"].get(d["main_test"]) if "main_added" in inject else main_added_test(*d["main_test"])
                if lanes is None:
                    lanes = inject["pr_lanes"] if "pr_lanes" in inject else pr_owner_lanes()
                d["owner"] = lanes.get(d["pr"])
    except Exception as e:   # noqa: BLE001  the page line is a report: a parse fault must not take gather down
        f["dead_ends"] = []
        f["errors"].append(f"dead-end heads unreadable: {e}")
    # which engine decides row starts (bash picker, v3 engine, or v3 in shadow), and whether the stall guard is up
    try:
        f["sched"] = inject["sched"] if "sched" in inject else SS.facts(T.RR, now)
    except Exception as e:   # noqa: BLE001
        f["sched"] = {"mode": "bash", "tripped": None, "shadow_n": 0, "shadow_diff": 0, "load_hold": 90.0}
        f["errors"].append(f"scheduler state unreadable: {e}")
    f["sched_guard_up"] = inject["sched_guard_up"] if "sched_guard_up" in inject else ((units["train-sched-guard"].get("active") == "active") if isinstance(units, dict) and "train-sched-guard" in units else None)
    f["launchers_waiting"] = launchers_waiting(f["kv"], now)
    f["picker_waiting"] = picker_waiting(f["kv"], now)
    f["pacing"] = inject["pacing"] if "pacing" in inject else pacing_facts(T.RR, now)
    f["pacing_aside"] = inject["pacing_aside"] if "pacing_aside" in inject else pacing_aside(T.RR, now)
    f["gaveup"] = inject["gaveup"] if "gaveup" in inject else gaveup_facts(T.RR, now)
    f["head_unsafe"] = inject["head_unsafe"] if "head_unsafe" in inject else head_unsafe_facts(now)
    f["head_rule"] = inject["head_rule"] if "head_rule" in inject else head_rule_mode(T.RR)
    f["rule_watches"] = inject["rule_watches"] if "rule_watches" in inject else rule_watch_facts(T.RR, now)
    f["modelcheck_age"] = inject["modelcheck_age"] if "modelcheck_age" in inject else modelcheck_age(now)
    f["launcher_drops"] = inject["launcher_drops"] if "launcher_drops" in inject else launcher_drops(now)
    f["stacks"] = inject["stacks"] if "stacks" in inject else stack_bottoms(c, now)
    f["hold_file"] = inject["hold_file"] if "hold_file" in inject else hold_file_prs(T.RR)
    f["placements"] = inject["placements"] if "placements" in inject else placements_facts(now, f["stacks"])
    if "waiting_stems" in inject:
        f["waiting_stems"] = inject["waiting_stems"]
    else:
        ws = waiting_stems()
        f["waiting_stems"] = None if ws is None else ws | picked_stems(now)
    f["wholecrate"] = inject["wholecrate"] if "wholecrate" in inject else wholecrate_facts(now)
    f["one_host"] = inject["one_host"] if "one_host" in inject else one_host_test(c, now)
    f["disk_rate"] = inject["disk_rate"] if "disk_rate" in inject else disk_rates(c, now)
    f["recorder_skipped"] = inject["recorder_skipped"] if "recorder_skipped" in inject else recorder_skipped()
    f["guest_waiting"] = inject["guest_waiting"] if "guest_waiting" in inject else guest_waiting_facts(c, now)
    f["disk_fall"] = inject["disk_fall"] if "disk_fall" in inject else ({} if "disk_rate" in inject else disk_falls(c, now))
    f["refusals"] = inject["refusals"] if "refusals" in inject else refusal_facts(c, now)
    f["union_launches"] = inject["union_launches"] if "union_launches" in inject else union_launches(c, now)
    f["chain_pause"] = inject["chain_pause"] if "chain_pause" in inject else chain_pause_text()
    f["union_chain"] = inject["union_chain"] if "union_chain" in inject else union_chain_facts(c, now)
    f["full_runs"] = inject["full_runs"] if "full_runs" in inject else full_runs(c, now)
    f["merges_since"] = inject.get("merges_since", {})
    if "merges_since" not in inject and f["full_runs"]:
        for branch, _ in FULL_RUN_BRANCHES:
            _, done = full_run_facts(f["full_runs"], branch)
            if done and done.get("created"):
                try:
                    f["merges_since"][branch] = c.execute(
                        "SELECT count(*) FROM events WHERE kind='merge.merged' AND t > ? AND data LIKE ?",
                        (done["created"], '%"target": "' + branch + '"%')).fetchone()[0]
                except Exception:   # noqa: BLE001
                    pass
    if "over_budget" in inject:
        f["over_budget"] = inject["over_budget"]
    else:
        try:
            f["over_budget"] = [dict(r) for r in c.execute(
                "SELECT l.pr, l.launches, l.heads, c.author FROM change_launches l JOIN changes c ON c.pr = l.pr "
                "WHERE upper(c.state) = 'OPEN' AND l.launches > ? ORDER BY l.launches DESC LIMIT 12", (LAUNCH_BUDGET,))]
        except Exception as e:   # noqa: BLE001
            f["over_budget"] = []
            f["errors"].append(f"launch counts unreadable: {e}")
    # the latest admission sample: launches still waiting at the picker, BEFORE any row exists on a host (panel K1, 6 Dec)
    f["admission"] = inject.get("admission") if "admission" in inject else None
    if "admission" not in inject:
        try:
            row = c.execute("select t, data from events where kind='admission.sample' order by id desc limit 1").fetchone()
            if row:
                f["admission"] = dict(json.loads(row[1]), t=row[0])
        except Exception as e:   # noqa: BLE001
            f["errors"].append(f"admission sample unreadable: {e}")
    try:
        prev_gh = json.loads(T.kv_get(c, "watchdog.gh", "null"))
        prev_since = json.loads(T.kv_get(c, "watchdog.since", "{}"))
    except (ValueError, sqlite3.Error):
        prev_gh, prev_since = None, {}
    f["gh"], f["gh_fresh"] = (inject["gh"], False) if "gh" in inject else gh_quota(prev_gh, now)
    f["since"] = track(prev_since, conditions(f), now, keep=("host-empty:",) if f["store_stale"] else ())
    f["held"] = {k: now - v["t"] for k, v in f["since"].items()}
    return f


# ---------------------------------------------------------------- rules: pure functions over facts

def rule_loop_down(f):
    out = []
    for name, L in f["loops"].items():
        if L["up"] or L.get("state") == "not-deployed" or loop_retired(name):
            continue
        if L["kind"] == "heartbeat":
            age = L.get("age")
            said = "has never written a heartbeat" if age is None else f"last wrote its heartbeat {dur(age)} ago"
            effect = " Host and row figures are not being updated." if name == "train-evlog" else ""
            out.append(Alert(f"LOOP-DOWN {name}", "page",
                             f"The {L['label']} ({L['what']}) {said}: it is down or hung.{effect} Read: {L['read']}.",
                             {"heartbeat_age_s": age}))
            continue
        held = f["held"].get("loop-absent:" + name, 0)
        if name == "merge-int":
            n = len(f["queues"]["integration"])
            if not n or held <= INT_RUNNER_ABSENT_S:
                continue
            msg = (f"The {L['label']} has not been running for {dur(held)} while {n} signed change(s) wait in the integration "
                   f"queue; nothing can merge there. Read: {L['read']}.")
        else:
            if held < LOOP_DOWN_GRACE_S:
                continue
            msg = (f"The {L['label']} ({L['what']}) is not running: no process and no active unit for {dur(held)}"
                   + (f" ({L['detail']})" if L["detail"] else "") + f". Read: {L['read']}.")
        out.append(Alert(f"LOOP-DOWN {name}", "page", msg,
                         {"down_s": held, "units": {u: s.get("active") for u, s in L["units"].items()}, "detail": L["detail"]}))
    return out


def rule_loop_stopped_on_purpose(f):
    out = []
    for name, L in f["loops"].items():
        if L["up"] or L["kind"] != "process":
            continue
        why = None
        if name == "merge-main" and f.get("loop2_exit") in (2, 7):
            rc = f["loop2_exit"]
            why = (rc, f"{LOOP2_OUT} ends with '{f['loop2_tail']}'", {"file": LOOP2_OUT, "last_line": f["loop2_tail"]})
        for u, s in L["units"].items():   # code 1 = exited by itself (a signal's number is not an exit status)
            if (not why and u.startswith("train-") and s.get("active") in ("inactive", "failed") and s.get("code") == 1
                    and s.get("status") in STOP_CODES):
                why = (s["status"], f"unit {u} exited with status {s['status']}", {"unit": u, "status": s["status"]})
        if why:
            rc, said, ev = why
            out.append(Alert(f"LOOP-STOPPED-ON-PURPOSE {name}", "page",
                             f"The {L['label']} stopped itself and will not restart until a person has read why: {said} "
                             f"({STOP_MEANING.get(rc, f'exit {rc}')}). Read: {L['read']}.", dict(ev, rc=rc)))
    return out


def prune_marker_matches(marker, q_int, q_main):
    """Has either merge queue changed IN CONTENT since the union prune loop's last pass? The loop's marker file holds what it
    last saw: "<tip> <tip> <md5 of the integration queue, 12 hex> <md5 of main's queue, 12 hex>" (union-prune-loop.sh). True =
    both queue files still hash to the marker's values (nothing for the loop to do, as far as the queues go); False = one
    differs; None = could not tell (marker or a queue unreadable, or not in that form). By content, not by file time: a queue
    file rewritten with the same lines (7 Dec 07:17 AEDT, main's empty queue) is not a change."""
    import hashlib
    try:
        fld = open(marker).read().split()
        if len(fld) != 4 or not all(re.fullmatch(r"[0-9a-f]{12}", x) for x in fld[2:]):
            return None
        return [hashlib.md5(open(q, "rb").read()).hexdigest()[:12] for q in (q_int, q_main)] == fld[2:]
    except OSError:
        return None


def rule_loop_silent(f):
    out = []
    any_queue = any(f["queues"].values())
    main_held = "HOLD-ALL" in f["holds"] or "HOLD-MAIN" in f["holds"]   # a held loop writes nothing to its log by design
    # union-prune: silent only counts when a queue changed AFTER the loop's last pass and it has had its three rounds to
    # react (7 Dec 06:46 AEDT: a false warn while main was frozen for the release run: tips and queues had not moved, the
    # loop's marker equalled the tips, and its log was quiet by design). Judged by CONTENT (the queues hash to what the
    # loop's marker holds); when that cannot be read, by file times; when neither can, the old rule.
    pm, qm = f.get("prune_marker_m"), f.get("queue_m")
    prune_idle = f.get("prune_idle") is True or (f.get("prune_idle") is None and pm is not None and qm is not None and qm <= pm)
    # merge-main: silent counts only while a main queue entry has no hold on it (the observer, 15 Dec 12:41 AEDT: a head under
    # a hold label, #86772's train-hold, keeps the loop quiet by design; the warn fired and cleared about once a check). A
    # silent loop with an unheld entry waiting is the real case and still warns.
    held_prs = set(f.get("pr_holds") or []) | {h["pr"] for h in f.get("held_changes") or []}
    main_unheld = [q for q in f["queues"]["main"] if q["pr"] not in held_prs]
    wanted = {"signer": True, "union-prune": any_queue and not prune_idle, "merge-main": bool(main_unheld) and not main_held}
    for loop, (path, limit) in SILENT_LOGS.items():
        m, L = f["logs"].get(loop), f["loops"].get(loop)
        if loop == "union-prune" and m is not None and qm is not None and f.get("prune_idle") is False:
            m = max(m, qm)      # there has been something to do only since the queue changed: silence is counted from then
        if not L or not L["up"] or not wanted[loop] or m is None or f["now"] - m <= limit:
            continue
        out.append(Alert(f"LOOP-SILENT {loop}", "warn",
                         f"The {L['label']} is running but its log has not grown for {dur(f['now'] - m)} (more than three of its "
                         f"rounds): it may be stuck. Read: {path}.", {"log": path, "silent_s": f["now"] - m, "limit_s": limit}))
    return out


def rule_rust_overlap(f):
    """rust-overlap.sh fails OPEN when it cannot run (the merge goes ahead): say so, once per hour it happens (observer
    17 Dec: "fails open and loud, never silent"). And its OFF switch (the brake, or a person) is shown while it stands."""
    out, now = [], f["now"]
    bad = []
    for l in f.get("rustov_lines") or []:
        m = re.match(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) pr=(\d+) .* CANNOT-RUN ", l)
        if m:
            try:
                t = calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%SZ"))
            except ValueError:
                continue
            if now - t <= 3600:
                bad.append((m.group(2), l.split(" :: ", 1)[-1][:160]))
    if bad:
        out.append(Alert("RUST-OVERLAP-CANNOT-RUN", "warn",
                         f"The Rust compile check before a merge could not run {len(bad)} time(s) in the last hour, so those merges "
                         f"went ahead unchecked (it fails open by order). Last: #{bad[-1][0]}: {bad[-1][1]}. Read: {RUSTOV_LOG}.",
                         {"count": len(bad), "prs": [p for p, _ in bad]}))
    o = f.get("rustov_off")
    if o:
        out.append(Alert("RUST-OVERLAP-OFF", "warn",
                         f"{RUSTOV_OFF} exists (for {dur(now - o['mtime'])}): merges are not compile-checked against main's newer "
                         f"Rust changes. It says: {o['head']}", {"file": RUSTOV_OFF, "age_s": now - o["mtime"]}))
    return out


def rule_runner_stop_file(f):
    s = f.get("amrun_stopped")
    if not s:
        return []
    return [Alert("RUNNER-STOP-FILE", "page",
                  f"{AMRUN_STOPPED} exists (for {dur(f['now'] - s['mtime'])}): merges into the integration branch are blocked "
                  f"until a person reads it and removes it. It says: {s['head']}", {"file": AMRUN_STOPPED, "head": s["head"],
                                                                                 "age_s": f["now"] - s["mtime"]})]


# L6 15 Dec (Captain 15 Dec via the observer: chat window priority once a day; staged window-priority-20261215).
# rr/WINDOW-PRIORITY (written by rr/window-priority-write.sh, read by rr/window-priority.py in the main merge loop) makes
# changes that would conflict with the window head wait. The loop lapses it (renames it to WINDOW-PRIORITY.lapsed-<stamp>)
# at the window's merge or at its expiry, so a file still present after its expiry means the lapse did not happen: a page.
# REVIEW-VERDICT (observer 16 Dec 2026 ~01:31 AEDT, built by the optimiser; L9's spec): since signer .86 (15 Dec 14:25Z) no
# change signs without an L9 CLEAN at exactly its head (reason "V: ..."). The signer writes review-verdict-wait.tsv in --sign
# rounds, atomically: one line "<PR>\t<head40>\t<first-seen utc>\t<first-seen epoch>" per PR whose ONLY reasons are V: lines;
# dropped when it signs or gains another reason, a new head restarts the clock, empty or absent = nothing waits.
# The verdict file (written only by verdict.py) is read with the signer's own pattern (autosign-l9.py _RV_LINE/_rv_read): a
# malformed line or an unreadable file makes the signer refuse EVERY change (fail closed). These pages tell; they never write a
# verdict, restart or hold anything. They go wherever every train page goes, so they do not depend on L9's session.
REVIEW_VERDICT_FILE = os.path.join(T.STAGE89, "review-verdicts.tsv")
REVIEW_VERDICT_WAIT = os.path.join(T.STAGE89, "review-verdict-wait.tsv")
REVIEW_VERDICT_WAIT_S = _env("REVIEW_VERDICT_WAIT_S", 900)
# a copy of autosign-l9.py's _RV_LINE (signer .86); tests/test_watchdog.py checks it against the live signer's source
_RV_LINE = re.compile(r'([1-9][0-9]{0,6})\t([0-9a-f]{40})\t(CLEAN|HIGH)\t(20[0-9]{2}-[01][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z)\t([^\t]*)')
_RV_WAIT_LINE = re.compile(r'([1-9][0-9]{0,6})\t([0-9a-f]{40})\t(20[0-9]{2}-[01][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z)\t([0-9]{9,11})')


def _rv_read(path):
    """The signer's _rv_read: ({pr: [(head40, verdict, utc, note)]}, None) or (None, its error text, word for word)."""
    try:
        text = open(path, encoding="utf-8", errors="strict").read()
    except FileNotFoundError:
        return {}, None
    except (OSError, UnicodeDecodeError) as e:
        return None, f"unreadable ({type(e).__name__})"
    out = {}
    for n, ln in enumerate(text.splitlines(), 1):
        if not ln.strip() or ln.startswith("#"):
            continue
        m = _RV_LINE.fullmatch(ln)
        if not m:
            return None, f"line {n} malformed"
        out.setdefault(int(m.group(1)), []).append(m.groups()[1:])
    return out, None


def _rv_file_error(path):
    return _rv_read(path)[1]


def review_verdict_facts(verdicts=None, wait=None):
    """-> {"file_err": str|None, "verdicts": {pr: [(head40, verdict, utc, note)]}, "wait": [(pr, head40, utc, epoch)],
    "wait_err": str|None}. Never raises."""
    by, err = _rv_read(verdicts or REVIEW_VERDICT_FILE)
    out = {"file_err": err, "verdicts": by or {}, "wait": [], "wait_err": None}
    try:
        text = open(wait or REVIEW_VERDICT_WAIT, encoding="utf-8", errors="strict").read()
    except FileNotFoundError:
        return out
    except (OSError, UnicodeDecodeError) as e:
        out["wait_err"] = f"unreadable ({type(e).__name__})"
        return out
    for n, ln in enumerate(text.splitlines(), 1):
        if not ln.strip() or ln.startswith("#"):
            continue
        m = _RV_WAIT_LINE.fullmatch(ln)
        if not m:
            out["wait_err"] = f"line {n} malformed: {ln[:80]!r}"
            return out
        out["wait"].append((int(m.group(1)), m.group(2), m.group(3), int(m.group(4))))
    return out


def rule_review_verdict_file(f):
    """Pages AT ONCE: the verdict file broken (every change refuses), or a malformed wait-file line. Clears when fixed."""
    rv = f.get("review_verdict") or {}
    out = []
    if rv.get("file_err"):
        out.append(Alert("REVIEW-VERDICT-FILE-BROKEN", "page",
                         f"The L9 review-verdict file {REVIEW_VERDICT_FILE} is {rv['file_err']} (read with the signer's own "
                         f"pattern): the signer refuses EVERY change until it is fixed. L9 fixes it through verdict.py; if L9 is "
                         f"silent, the XO names a lane (SIGNER-RUNBOOK.md).", {"file": REVIEW_VERDICT_FILE, "error": rv["file_err"]}))
    if rv.get("wait_err"):
        out.append(Alert("REVIEW-VERDICT-FILE-WAIT-MALFORMED", "page",
                         f"The signer's wait list {REVIEW_VERDICT_WAIT} is {rv['wait_err']}: the 15-minute review-verdict page "
                         f"cannot be judged. Only the signer writes it; tell L9.", {"file": REVIEW_VERDICT_WAIT, "error": rv["wait_err"]}))
    return out


# 24 Dec 2026 (the observer via the XO and L6): the page names the reader each PR was ROUTED to (L9, L7, L15, L8), so a
# wait sitting on the wrong lane shows. The routing is written in words in rr/HOLD-<PR>.txt ("kind a: L9 reads it", "L9 delta
# a..b", "L8 files the reader line", "on a reader line (L8)", "L8 CLEAN kind b"); the LAST such phrase is the current route.
# "reader: L7" is the form every hold line carries since 23 Dec (XO and optimiser); it routes too.
# No hold file, or none of these phrases: the reader comes from the change's PATHS (below), else L9.
_RV_ROUTE = re.compile(r"\b(L\d+)(?:'s)? (?:files the reader line|reads?\b|delta\b|CLEAN\b)|reader line \((L\d+)\)"
                       r"|\breader: (L\d+)\b")

# 24 Dec 2026 (the XO, the observer's direction; readers are the train's limit): with no routing phrase, the page takes
# the reader from the change's files in the page's cache (pr-changes.json, no new GitHub read):
#   any file that decides something (not frontend UI, i18n, docs or tests)  -> L9
#   frontend UI (with only i18n, docs or tests beside it)  -> the OTHER S23 lane: L16's -> L18, L18's and L15's -> L16;
#                                                             an author lane that is not one of those three -> L9
#   only i18n, docs or tests                                -> L7 (L8 if L7 is silent)
# Files not all known (no cache entry, or fewer names than the count): L9.
_S23_OTHER = {"L16": "L18", "L18": "L16", "L15": "L16"}
_RV_BRANCH_LANE = re.compile(r"(?:^|[-/])l(1[568])(?=-|$)", re.I)
_RV_TEXT_LANE = re.compile(r"\bL(1[568])\b")


def _rv_path_kind(p):
    """'i18n', 'doc', 'test', 'ui' (frontend, not tests or i18n) or 'code' (anything else) for one changed path."""
    low = p.lower()
    name = low.rsplit("/", 1)[-1]
    if "/i18n/" in low or "/l10n/" in low or name.endswith(".arb"):
        return "i18n"
    # 24 Dec 2026 (L9's read via L6): under docs/ only *.md is prose; a .tsv/.json/.toml there can be data a gate reads
    if name.endswith(".md"):
        return "doc"
    if low.startswith(("docs/", "documentation/")):
        return "code"
    parts = low.split("/")
    # 24 Dec 2026 (L6, optimiser): a backend/ or tools/ test can loosen a server check, so it decides (L9); only Dart
    # test-only changes (frontend/, chat/, other Dart) stay with L7
    if low.startswith(("backend/", "tools/")):
        return "code"
    # 24 Dec 2026 (L9's read via L6): dependency bumps and the web shell (index.html CSP, service worker) decide: L9
    if low.startswith(("frontend/pubspec.", "frontend/web/")):
        return "code"
    if "test" in parts[:-1] or "tests" in parts[:-1] or name.endswith("_test.dart"):
        return "test"
    if low.startswith("frontend/"):
        return "ui"
    return "code"


def _rv_author_lane(meta):
    """The S23 lane that wrote the change (L15, L16 or L18) from its branch name, then its title, then its body when
    the body names exactly one of them; None when it cannot be told."""
    m = _RV_BRANCH_LANE.search(str(meta.get("head") or ""))
    if m:
        return "L" + m.group(1)
    for text in (meta.get("t"), meta.get("b")):
        found = set(_RV_TEXT_LANE.findall(str(text or "")))
        if len(found) == 1:
            return "L" + found.pop()
    return None


def reader_by_paths(pr, changes=None):
    """-> (reader, 'by paths (<rule>)') for change #pr from its files in the page's cache; ("L9", None) when they are
    not all known. Never raises."""
    try:
        d = pr_changes() if changes is None else changes
        meta = ((d or {}).get("p") or {}).get(str(pr))
        files = list(meta.get("files") or []) if isinstance(meta, dict) else []
        if not files or len(files) < int(meta.get("nfiles") or 0):
            return "L9", None
        kinds = {_rv_path_kind(str(p)) for p in files}
        if "code" in kinds:
            return "L9", "by paths (a file that decides something: L9)"
        if "ui" in kinds:
            author = _rv_author_lane(meta)
            other = _S23_OTHER.get(author)
            if other:
                return other, f"by paths (frontend only, {author}'s change: the other S23 lane)"
            return "L9", "by paths (frontend only, but no S23 author lane: L9)"
        return "L7", "by paths (" + ", ".join(sorted(kinds)) + " only: L7, then L8 if L7 is silent)"
    except Exception:   # noqa: BLE001  a malformed cache entry must not take the page down
        return "L9", None


def review_reader(pr, rr_dir=None, changes=None):
    """-> (reader, source) for change #pr: the lane its review verdict is routed to, from the last routing phrase in
    <rr_dir>/HOLD-<pr>.txt (source: that path); else from its paths (source: 'by paths (...)'); ("L9", None) when
    neither names one. Never raises."""
    path = os.path.join(rr_dir or T.RR, f"HOLD-{pr}.txt")
    try:
        text = open(path, encoding="utf-8", errors="replace").read(200000)
    except OSError:
        text = ""
    found = [m.group(1) or m.group(2) or m.group(3) for m in _RV_ROUTE.finditer(text)]
    if found:
        return found[-1], path
    return reader_by_paths(pr, changes)


# 24 Dec 2026 (the observer's order via the XO and L6; a PR-hour cut): an S23 screen-fix reader wait is a WARN, never a page.
# Pages stay for package-4 items, 44-cut MAJORs and main reds: a PR on rr/crit-prs.txt, or whose hold file names CRIT, pages.
# S23 screen fix: the reader came from the S23 cross-read rule (frontend screens only), or its branch starts s23- (after any
# "PR/") or its title carries "[S23" or "fix(s23)".
_S23_BRANCH = re.compile(r"(?:^|/)s23-", re.I)
_S23_TITLE = re.compile(r"\[s23|fix\(s23\)", re.I)


def _crit_prs(rr_dir=None):
    """The PR numbers on <rr>/crit-prs.txt (a line starting with the number); empty when unreadable. Never raises."""
    try:
        return {int(m.group(1)) for m in re.finditer(r"(?m)^(\d+)\b", open(os.path.join(rr_dir or T.RR, "crit-prs.txt"),
                                                                              encoding="utf-8", errors="replace").read())}
    except OSError:
        return set()


def review_wait_severity(pr, src, rr_dir=None, changes=None):
    """'warn' for an S23 screen fix that is not critical, else 'page'. Never raises."""
    try:
        meta = (((pr_changes() if changes is None else changes) or {}).get("p") or {}).get(str(pr)) or {}
        s23 = bool(src and src.startswith("by paths (frontend only")) or bool(
            _S23_BRANCH.search(str(meta.get("head") or "")) or _S23_TITLE.search(str(meta.get("t") or "")))
        if not s23:
            return "page"
        # 24 Dec 2026 (L9's read via L6): an S23 branch or title alone is not enough; warn only when every file is known
        # and none decides something ("code"); an unknown file list pages
        files = list(meta.get("files") or [])
        if not files or len(files) < int(meta.get("nfiles") or 0) or any(_rv_path_kind(str(x)) == "code" for x in files):
            return "page"
        if pr in _crit_prs(rr_dir):
            return "page"
        try:
            if "CRIT" in open(os.path.join(rr_dir or T.RR, f"HOLD-{pr}.txt"), encoding="utf-8", errors="replace").read(200000):
                return "page"
        except OSError:
            pass
        return "warn"
    except Exception:   # noqa: BLE001  never lose a page to a malformed cache
        return "page"


def rule_review_verdict_wait(f):
    """Pages per PR: on the signer's wait list for REVIEW_VERDICT_WAIT_S or more, still that PR's open head (store), AND no
    verdict line at that head. A HIGH at the head is a review that happened (the change waits for its author's fix, not for L9):
    it pages nothing (observer 16 Dec 01:3x AEDT; the signer's wait list records HIGH too)."""
    rv = f.get("review_verdict") or {}
    if not rv.get("wait"):
        return []
    heads = f.get("open_heads")
    if heads is None:
        raise RuntimeError("the open changes' heads could not be read from the store")
    out = []
    for pr, head, utc, ep in rv["wait"]:
        waited = f["now"] - ep
        if waited < REVIEW_VERDICT_WAIT_S or heads.get(pr) != head:
            continue
        if any(g[0] == head for g in (rv.get("verdicts") or {}).get(pr, [])):
            continue   # L9 has given a verdict at this head (HIGH): not a review wait
        reader, src = review_reader(pr, f.get("rr_dir"), f.get("pr_changes_v"))
        if src and src.startswith("by paths"):
            routed = f"no hold file names a reader, so {src}"
        else:
            routed = f"routed in {os.path.basename(src)}" if src else "no hold file names a reader, so L9's by default"
        sev = review_wait_severity(pr, src, f.get("rr_dir"), f.get("pr_changes_v"))
        out.append(Alert(f"REVIEW-VERDICT-WAIT #{pr}", sev,
                         f"Change #{pr} at {head[:8]} has waited {waited // 60} min (since {utc}) for {reader}'s review verdict "
                         f"({routed}): its only refusal is V:, so it signs as soon as {reader}'s CLEAN at this head is filed "
                         f"through verdict.py. If {reader} has been silent over 30 min, the XO names a lane to read it "
                         f"(SIGNER-RUNBOOK.md).",
                         {"pr": pr, "head": head, "first_seen": utc, "waited_s": waited, "file": REVIEW_VERDICT_WAIT,
                          "reader": reader, "routed_by": src}))
    return out


WINDOW_PRIORITY = os.path.join(T.RR, "WINDOW-PRIORITY")
WINDOW_PRIORITY_TTL_MAX_S = 10800                                  # the cap: expiry at most 180 min after written-at (Captain 15 Dec ~19:22 AEDT, "max 3 h")
WINDOW_PRIORITY_GRACE_S = _env("WINDOW_PRIORITY_GRACE_S", 900)     # the loop lapses at a round start; a pass can run ~10 min
WINDOW_PRIORITY_UNREADABLE_PAGE_S = _env("WINDOW_PRIORITY_UNREADABLE_PAGE_S", 900)   # an unreadable file pages at grace + this (it blocks every write)


def window_priority_facts(path=None):
    """-> None when absent; else {"mtime", "pr", "head", "written", "expires", "error"} (error set when unreadable or invalid,
    with the other fields as far as they were read). Never raises."""
    path = path or WINDOW_PRIORITY
    try:
        st = os.stat(path)
    except OSError:
        return None
    out = {"mtime": int(st.st_mtime), "pr": None, "head": None, "written": None, "expires": None, "error": None}
    try:
        kv = dict(ln.split("=", 1) for ln in open(path, encoding="utf-8", errors="replace").read().splitlines() if "=" in ln)
        out["pr"], out["head"] = kv.get("pr", "").strip() or None, kv.get("head", "").strip() or None
        out["written"], out["expires"] = int(kv["written_at_epoch"]), int(kv["expires_at_epoch"])
        if not (out["pr"] or "").isdigit() or not re.fullmatch(r"[0-9a-f]{40}", out["head"] or ""):
            out["error"] = "pr or head malformed"
        elif not 0 < out["expires"] - out["written"] <= WINDOW_PRIORITY_TTL_MAX_S:
            out["error"] = f"expiry not within {WINDOW_PRIORITY_TTL_MAX_S // 60} min of written-at"
    except (OSError, KeyError, ValueError) as e:
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def rule_window_priority(f):
    """The chat window's priority file. Live: info (each window leaves a raised and a cleared line in ALERTS.jsonl).
    Present past its expiry by more than the grace: PAGE (the merge loop did not lapse it; while it stands the loop's helper
    lets everything through, so it holds nothing, but the loop's own lapse is broken or the loop is not running).
    Unreadable or invalid: warn (nothing waits behind it: the helper fails open), a page once its age passes grace + 15 min (it blocks every window write)."""
    w = f.get("window_priority")
    if not w:
        return []
    now = f["now"]
    ev = {"file": WINDOW_PRIORITY, **{k: w.get(k) for k in ("pr", "head", "written", "expires", "error", "mtime")}}
    if w.get("error"):
        age = now - w["mtime"]
        if age > WINDOW_PRIORITY_GRACE_S + WINDOW_PRIORITY_UNREADABLE_PAGE_S:   # observer 15 Dec 19:31 AEDT: not tied to the window's length
            return [Alert("WINDOW-PRIORITY-STALE", "page",
                          f"{WINDOW_PRIORITY} is unreadable ({w['error']}) and {dur(age)} old: the merge "
                          f"loop has not lapsed it. Nothing waits behind it (the loop fails open), but no window can be written "
                          f"while it is there. Read it, then move it aside to WINDOW-PRIORITY.lapsed-<stamp>.", ev)]
        return [Alert("WINDOW-PRIORITY-UNREADABLE", "warn",
                      f"{WINDOW_PRIORITY} is unreadable ({w['error']}): the merge loop lets every change through (fail open), so "
                      f"the chat window has no priority now.", ev)]
    over = now - w["expires"]
    if over > WINDOW_PRIORITY_GRACE_S:
        return [Alert("WINDOW-PRIORITY-STALE", "page",
                      f"Window priority for #{w['pr']} {w['head'][:8]} expired {dur(over)} ago and the file is still present: the "
                      f"main merge loop did not lapse it (is train-merge-main running? see automerge.log for WINDOW-PRIORITY lines). "
                      f"An expired file holds nothing, but it blocks the next window's write.", ev)]
    if over >= 0:
        return []   # expired, inside the grace: the loop lapses it at its next round start
    return [Alert("WINDOW-PRIORITY-LIVE", "info",
                  f"Window priority live for #{w['pr']} {w['head'][:8]} until {clock(w['expires'])}: changes that would conflict "
                  f"with its head wait; red fixes in crit-prs.txt never wait.", ev)]


def rule_hold_file(f):
    out = []
    for name, s in sorted(f["holds"].items()):
        age = f["now"] - s["mtime"]
        scope = {"HOLD-ALL": "both branches", "HOLD-MAIN": "main", "HOLD-INTEGRATION": "the integration branch"}[name]
        out.append(Alert(f"HOLD-FILE {name}", "warn" if age > HOLD_WARN_S else "info",
                         f"Hold file {name} has stopped merges into {scope} for {dur(age)}. It says: {s['head']}",
                         {"file": os.path.join(T.RR, name), "head": s["head"], "age_s": age}))
    for name, what in GATE_HOLDS:
        s = (f.get("gate_holds") or {}).get(name)
        if s:
            age = f["now"] - s["mtime"]
            old = age > GATE_HOLD_WARN_S
            out.append(Alert(f"HOLD-FILE {name}", "warn" if old else "info",
                             f"Hold file {name} has kept {what} for {dur(age)}. It stops no merge. Remove the file to end it. "
                             + ("It is over a day old: check it was not forgotten. " if old else "") + f"It says: {s['head']}", {"file": os.path.join(T.RR, name), "head": s["head"], "age_s": age}))
    return out


HEAD_SLOW_MS = _env("HEAD_SLOW_MS", 20000)       # a decision slower than this that passes a waiter as "not asking" is unsafe
HEAD_ALARM_S = _env("HEAD_ALARM_S", 600)         # the alarm stands this long after the last such decision
DECISIONS = os.path.join(T.STATE, "sched-decisions.jsonl")
HEAD_SH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sched", "head.sh"))


def head_unsafe(lines, now, slow_ms=None, window=None):
    """Pure. The observer's condition for the asking-head rule being ON (7 Dec 2026): no waiter is passed as "not asking"
    while the decision itself was slow. A waiter counts as not asking when the picker has not seen it for `asking`
    seconds; a slow decision makes every waiter look unseen at once (7 Dec 07:06Z: 48 better-ranked waiters were 112 s
    unseen while decisions took 22 to 37 s). Same condition as the hand-started tripwire it replaces: mode "on", any
    waiter in "passed" with a "not asking" reason, the decision over 20 s; the answer given (start or wait) is not read.
    Observe-mode lines are left out on purpose: nothing starts on them. lines: decision-log lines (text). -> the offending decisions of the last
    `window` seconds, newest last: [{"t", "ms", "n", "waiter", "unseen", "hint"}]."""
    slow_ms = HEAD_SLOW_MS if slow_ms is None else slow_ms
    window = HEAD_ALARM_S if window is None else window
    out = []
    for ln in lines:
        if '"not asking' not in ln:
            continue
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        h = r.get("head") or {}
        if h.get("mode") != "on" or (r.get("ms") or 0) <= slow_ms or now - r.get("t", 0) > window:
            continue
        na = [(w, m.group(1)) for w, why in (h.get("passed") or []) for m in [re.match(r"not asking: last seen (\d+)s ago", why or "")] if m]
        if na:
            out.append({"t": r["t"], "ms": r.get("ms"), "n": len(na), "waiter": na[0][0][:60], "unseen": int(na[0][1]), "hint": (r.get("hint") or "")[:60]})
    return out


def _first_t(lines):
    for ln in lines[:50]:
        try:
            return json.loads(ln).get("t", 0)
        except ValueError:
            continue
    return float("inf")


def head_unsafe_facts(now, path=None, back=3 << 20, cap=96 << 20):
    """The tail of the engine's decision log read for head_unsafe. 3 MiB reached back 43 minutes when measured (8 Dec
    2026, 21:10Z: 2,313 decisions, about 0.9 a second, longest line 1,790 bytes). If the tail does not reach back the
    whole alarm window the read is widened fourfold, up to `cap`; past that the answer is None.
    -> list, or None when the log cannot be read or cannot be read far enough back (the rule then warns that it is blind)."""
    path = path or DECISIONS
    try:
        size = os.path.getsize(path)
        while True:
            with open(path, "rb") as fh:
                fh.seek(max(0, size - back))
                lines = fh.read().decode("utf-8", "replace").split("\n")
            whole = back >= size
            if not whole:
                lines = lines[1:]            # the first piece is the end of a cut line
            if whole or _first_t(lines) <= now - HEAD_ALARM_S:
                break
            if back >= cap:
                return None
            back *= 4
    except OSError:
        return None
    return head_unsafe(lines, now)


def head_rule_mode(rr):
    """rr/SCHED-V3-HEAD -> "on", "observe", or None when the file is absent. Parsed by the engine's own function
    (train/sched/pick.py head_params), so a default or a spelling cannot drift from it; if the engine cannot be loaded
    here a present file counts as "on" (the alarm then errs towards speaking)."""
    try:
        text = open(os.path.join(rr, "SCHED-V3-HEAD"), errors="replace").read()
    except OSError:
        return None
    try:
        sys.path.insert(0, os.path.dirname(HEAD_SH))
        import pick
        return (pick.head_params(text) or {}).get("mode")
    except Exception:   # noqa: BLE001
        return "on"
    finally:
        if sys.path and sys.path[0] == os.path.dirname(HEAD_SH):
            sys.path.pop(0)


def rule_head_rule_slow_decision(f):
    """STANDING ALARM for the asking-head rule (the observer, 8 Dec: its twelve-hour tripwire becomes this). It runs on
    every pass for as long as the watchdog runs; nothing restarts it. The watchdog never acts: the page gives the one
    command that turns the rule off. OWNER of the page (the observer, 8 Dec): the build-train session runs that command
    at once, without asking, and tells the XO and the observer afterwards; when that session is down, the XO does.
    With the rule on and the log unreadable it warns that it is blind (HEAD-RULE-ALARM-BLIND)."""
    if f.get("head_unsafe") is None:
        if f.get("head_rule") != "on":
            return []
        return [Alert("HEAD-RULE-ALARM-BLIND", "warn",
                      f"The asking-head rule is on and its standing alarm cannot read the scheduler's decision log ({DECISIONS}) "
                      f"back {dur(HEAD_ALARM_S)}: a slow decision that passed a waiter as \"not asking\" would not be seen. Check the "
                      f"file exists and is being written; if it cannot be mended soon, turn the rule off (bash {HEAD_SH} off '<why>').",
                      {})]
    bad = f["head_unsafe"]
    if not bad:
        return []
    last = bad[-1]
    return [Alert("HEAD-RULE-SLOW-DECISION", "page",
                  f"The asking-head rule passed over {sum(b['n'] for b in bad)} waiter(s) as \"not asking\" in {len(bad)} decision(s) "
                  f"that each took over {HEAD_SLOW_MS // 1000} s, in the last {dur(HEAD_ALARM_S)}; the newest at {clock(last['t'])} took "
                  f"{last['ms'] / 1000.0:.0f} s and passed {last['waiter']} (unseen {last['unseen']} s) for {last['hint']}. When "
                  f"decisions are that slow every waiter looks absent, so rows can start ahead of better-ranked ones. Turn the "
                  f"rule off until decisions are fast again: bash {HEAD_SH} off "
                  f"'<who>' (or remove rr/SCHED-V3-HEAD). The watchdog does not do it: the build-train session does, at once and "
                  f"without asking, then tells the XO and the observer; the XO does when that session is down.",
                  {"decisions": len(bad), "newest_t": last["t"], "newest_ms": last["ms"]})]


SCHED_DIR = os.path.dirname(HEAD_SH)
# where the watch units run from (train/units/*.service: %h/src/build-train), whatever checkout this file is read from:
# the swap tool runs from a candidate's checkout and must still find the live watches
INSTALLED_SCHED = os.environ.get("TRAIN_V3_INSTALLED_SCHED", os.path.expanduser("~/src/build-train/train/sched"))
CHARGE_BEAT = os.path.join(T.STATE, "charge-tripwire.beat")
WATCH_BEAT_S = 120
# (the rule's file in rr, the mode in which it acts or None when its presence is enough, its watch's script, a heartbeat
#  file or None, what a person does when the watch is dead)
RULE_WATCHES = (
    ("PICK-CHARGE-BY-KIND", None, "charges/charge-tripwire-v4.py", CHARGE_BEAT,
     "take the file out (mv {rr}/PICK-CHARGE-BY-KIND {rr}/PICK-CHARGE-BY-KIND.withdrawn-<UTC>: the flat charge of 10 a start applies again), "
     "or start the watch again (bash {sched}/charges/charge-watch-run.sh)"),
    ("SCHED-V3-FLOOR", "on", "floor-watch.py", None,
     "put the floor back to observe (bash {sched}/floor.sh observe '<why>'), or start the watch again (python3 {sched}/floor-watch.py)"),
    ("SCHED-V3-CAPHEAD", "on", "caphead-watch.py", None,
     "put the rule back to observe (bash {sched}/caphead.sh observe '<why>'), or start the watch again (python3 {sched}/caphead-watch.py)"),
    ("SCHED-V3-NEXT", "on", "next-watch.py", None,
     "put the rule back to observe (bash {sched}/next.sh observe '<why>'), or start the watch again (python3 {sched}/next-watch.py)"),
)


def all_cmdlines():
    out = []
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                out.append([x.decode("utf-8", "replace") for x in open(f"/proc/{d}/cmdline", "rb").read().split(b"\0") if x])
            except OSError:
                pass
    return out


def rule_watch_facts(rr, now, cmdlines=None, watches=RULE_WATCHES, sched=None):
    """For each rule file that is ACTING (present, and in its acting mode when it has one): is its watch alive? A watch is
    what takes its rule back when the rule's bar is passed; a rule left acting with no watch has no bar (the observer,
    8 Dec 2026: "a pacing file in with nothing watching, tonight of all nights"). Alive: a python process whose
    arguments name the watch's INSTALLED script by its full path (INSTALLED_SCHED, where the units run from), and, where the watch writes a heartbeat, that file no older than WATCH_BEAT_S.
    -> [{"file", "watch", "running", "beat_age" (seconds, None = no heartbeat kept or unread), "dead", "step"}]. Read-only."""
    out = []
    for name, acting, script, beat, step in watches:
        try:
            text = open(os.path.join(rr, name), errors="replace").read()
        except OSError:
            continue
        if acting is not None:
            mode = "observe"
            for line in text.split("\n"):
                w = line.split("#", 1)[0].split()
                if len(w) >= 2 and w[0] == "mode" and w[1] in ("observe", "on"):
                    mode = w[1]
            if mode != acting:
                continue
        if cmdlines is None:
            cmdlines = all_cmdlines()
        # the INSTALLED script by its full path (the observer, 8 Dec 2026: a test run of a copy elsewhere, with the same
        # file name, read as the live watch for its minute)
        full = os.path.join(sched or INSTALLED_SCHED, script)
        running = any(c and os.path.basename(c[0]).startswith("python") and any(os.path.abspath(x) == full for x in c[1:3] if x.startswith("/"))
                      for c in cmdlines)
        age, stale = None, False
        if beat is not None:
            try:
                age = now - int(open(beat).read().split()[0])
            except (OSError, ValueError, IndexError):
                age = None
            stale = age is None or age > WATCH_BEAT_S
        out.append({"file": name, "watch": os.path.basename(script), "running": running, "beat_age": age, "beat_kept": beat is not None,
                    "dead": (not running) or stale, "step": step.format(rr=rr, sched=sched or INSTALLED_SCHED)})
    return out


MODELCHECK_LOG = os.environ.get("TRAIN_WD_MODELCHECK_LOG") or (
    "/home/reviewer/src/example-observer/reports/orchestrator/observer-model-check/modelcheck.log")
MODELCHECK_WARN_S = _env("MODELCHECK_WARN_S", 1200)     # the observer, 27 Dec 2026: a line on the page after 20 minutes
MODELCHECK_PAGE_S = _env("MODELCHECK_PAGE_S", 2700)     # to the operator after 45: at 20 it was 33 false pages in 3 days, at 45 one


def modelcheck_age(now):
    """Seconds since the check's last line, None when there is no log."""
    m = mtime(MODELCHECK_LOG)
    return None if m is None else now - m


def rule_model_check(f):
    """The observer's session checks the XO's model every 15 minutes (the operator, 27 Dec 2026, 19:40 AEDT) and writes a
    line each time, "ok" included. The check ends with that session, and nothing else looks (the guard is off). Its log's
    age is the check's age. Only said: nothing is done to any pane."""
    if "modelcheck_age" not in f:
        return []
    age = f["modelcheck_age"]
    if age is not None and age <= MODELCHECK_WARN_S:
        return []
    what = "its log is missing" if age is None else f"its last line is {dur(age)} old"
    if age is not None and age <= MODELCHECK_PAGE_S:
        return [Alert("MODEL-CHECK-LATE", "warn", f"The observer's check of the XO's model is late: {what} (one every 15 minutes is "
                      "expected; a long turn of the observer makes it late).", {"age": age})]
    return [Alert("MODEL-CHECK-STOPPED", "page", f"Nobody is checking the XO's model: {what} (one every 15 minutes is expected). The check "
                  "runs in the observer's session: look whether that session is alive and has its job.", {"age": age})]


def rule_rule_watch_dead(f):
    """Page when a rule file is acting and its watch is dead. The watchdog never acts: the page gives the step. OWNER: the
    build-train session, at once; the XO when that session is down."""
    out = []
    for w in f.get("rule_watches") or []:
        if not w["dead"]:
            continue
        how = ("no process is running it" if not w["running"] else
               "its heartbeat could not be read" if w["beat_age"] is None else f"its heartbeat is {dur(w['beat_age'])} old (it writes every few seconds)")
        out.append(Alert(f"RULE-WATCH-DEAD {w['file']}", "page",
                         f"rr/{w['file']} is acting and its watch ({w['watch']}) is dead: {how}. The watch is what takes this rule back "
                         f"when its bar is passed; with the watch dead nothing does. Now: {w['step']}. The watchdog does not do it: the "
                         f"build-train session does, at once, and tells the XO and the observer; the XO does when that session is down.",
                         {"file": w["file"], "running": w["running"], "beat_age": w["beat_age"]}))
    return out


HOLD_ANSWERS = os.path.join(T.STATE, "stale-hold-answers.txt")
LABEL_TIMES = os.path.join(T.STATE, "label-times.json")


def parse_label_time(out):
    """Pure. The newest ISO time in `gh api .../events` output filtered to the label's 'labeled' events -> epoch or None."""
    best = None
    for ln in (out or "").split():
        try:
            t = calendar.timegm(time.strptime(ln.strip().strip('"'), "%Y-%m-%dT%H:%M:%SZ"))
        except ValueError:
            continue
        best = t if best is None or t > best else best
    return best


LABEL_READ_BUDGET_S = _env("LABEL_READ_BUDGET_S", 20)   # all of one pass's GitHub reads for label dates together
LABEL_DATE_OLD_S = _env("LABEL_DATE_OLD_S", 7 * 3600)    # a kept label date read longer ago than this is said to be old (it is re-read every six hours)


def label_times(holds, now, path=None, limit=12, max_age=6 * 3600, keep=True, budget_s=None, run=None, clock=None):
    """When each change's train-hold label was put on, by GitHub's own event (not this page's first sight of it). Kept in
    <STATE>/label-times.json and re-read after six hours; at most `limit` GitHub reads a round and at most `budget_s`
    seconds for all of them together (8 Dec: twelve reads of 40 s each could have held one pass for minutes and let the
    page go stale). A date that could not be re-read is still returned, with the time it was read, so the page can say
    it is old; it is never dropped to a blank. keep=False (a --dry pass) writes nothing.
    -> ({pr: epoch or None}, {pr: when that date was read, or None})"""
    path = path or LABEL_TIMES
    run = run or T.run
    clock = clock or time.time
    budget_s = LABEL_READ_BUDGET_S if budget_s is None else budget_s
    try:
        cache = json.load(open(path))
    except (OSError, ValueError):
        cache = {}
    out, read_at, reads, t0 = {}, {}, 0, clock()
    for h in holds:
        k = str(h["pr"])
        c = cache.get(k)
        left = budget_s - (clock() - t0)
        if (c is None or now - c.get("read", 0) > max_age) and reads < limit and left >= 1:
            reads += 1
            rc, txt, _ = run(["gh", "api", f"repos/{T.REPO_SLUG}/issues/{h['pr']}/events", "--paginate", "--jq",
                              '.[] | select(.event=="labeled" and .label.name=="train-hold") | .created_at'],
                             timeout=max(1, min(15, int(left))))
            if rc == 0:
                c = {"t": parse_label_time(txt), "read": now}
                cache[k] = c
        out[h["pr"]] = (c or {}).get("t")
        read_at[h["pr"]] = (c or {}).get("read")
    if reads and keep:
        try:
            with open(path + ".tmp", "w") as fh:
                json.dump(cache, fh)
            os.replace(path + ".tmp", path)
        except OSError:
            pass
    return out, read_at


REASON_LINE = re.compile(r"^\s*(Reason now|Reason)\s*:\s*(.*)$", re.M)


STALE_HOLD_RELEASED_S = 300   # the observer, 14 Dec 2026: once a merge order's release event has happened, the hold files say
                              # "lift label and file in the same minute": 5 min of grace, not STALE_HOLD_S's 30


def merge_after_of(text, pr):
    """The changes a held change waits on, from its hold file's text -> list of PR numbers, or None if its reason is not a
    MERGE-AFTER order. 'Reason now:' wins over 'Reason:' (L9's converted files keep the original reason above it). Only
    the MERGE-AFTER clause counts: the text after 'MERGE-AFTER', cut at the first '. ' or '(' (#86496's line goes on to name a
    cherry-picked #86444 that is no condition). The held change's own number is never a condition (#86478's names itself).
    Holds written another way ('Reason: merge order ... must merge AFTER #N') are not read: L9 is asked to write every
    merge order as 'MERGE-AFTER: #A #B'."""
    lines = {m.group(1): m.group(2) for m in REASON_LINE.finditer(text)}
    line = lines.get("Reason now") or lines.get("Reason") or ""
    k = line.find("MERGE-AFTER")
    if k < 0:
        return None
    clause = line[k + len("MERGE-AFTER"):]
    cut = min([x for x in (clause.find(". "), clause.find("(")) if x >= 0] or [len(clause)])
    out = []
    for n in re.findall(r"#(\d+)", clause[:cut]):
        if int(n) != pr and int(n) not in out:
            out.append(int(n))
    return out


def hold_file_reasons(prs, rr=None):
    """13 Dec 2026 (the XO, L9, the observer): most holds on signed changes are deliberate ORDERS written in
    <rr>/HOLD-<pr>.txt ('Reason now: MERGE-AFTER W1 #86058'). STALE-HOLD read only the label's age and called them stale.
    -> {pr: [the changes it waits on]} for the held changes whose reason is a MERGE-AFTER order ([] = none named)."""
    out = {}
    for pr in prs:
        try:
            t = open(os.path.join(rr or T.RR, f"HOLD-{pr}.txt"), errors="replace").read(20000)
        except OSError:
            continue
        a = merge_after_of(t, pr)
        if a is not None:
            out[pr] = a
    return out


def hold_answers(path=None):
    """<STATE>/stale-hold-answers.txt: one line a change, '<number> <why the hold stands, who, when>'; '#' starts a comment.
    An answered hold is shown as information with its answer. -> {pr: text}"""
    out = {}
    try:
        for ln in open(path or HOLD_ANSWERS, errors="replace"):
            ln = ln.split("#", 1)[0].strip()
            n, _, why = ln.partition(" ")
            if n.isdigit() and why.strip():
                out[int(n)] = why.strip()[:200]
    except OSError:
        pass
    return out


def rule_stale_hold(f):
    """A change still carries a hold label STALE_HOLD_S after the signer wrote its receipt at the same head. If it is first in
    a merge queue, everything signed behind it waits on that label: the message says how many, and for how long."""
    out = []
    for h in f.get("stale_holds") or []:
        age = f["now"] - h["receipt_t"]
        after = (f.get("hold_after") or {}).get(h["pr"])
        # the observer, 14 Dec 2026: a released or CLOSED merge order must not wait for the receipt-age filter below (a change
        # signed 10 min before its release would otherwise stay quiet for 30); only the plain and the still-waiting cases wait
        if age <= STALE_HOLD_S and not (after and any((f.get("after_state") or {}).get(n, (None, None))[0] in ("MERGED", "CLOSED")
                                                       for n in after)):
            continue
        if after is not None:   # a written merge order (13 Dec 2026): information while it waits, a warning once it is released
            path = os.path.join(T.RR, f"HOLD-{h['pr']}.txt")
            if not after:
                out.append(Alert(f"STALE-HOLD #{h['pr']}", "info",
                                 f"Change #{h['pr']} is signed at {h['head'][:8]} and held by a written merge order; no release change is "
                                 f"named in its hold file ({path}).", {"pr": h["pr"], "head": h["head"], "merge_after": [], "age_s": age}))
                continue
            st = (f.get("after_state") or {})
            closed = [n for n in after if (st.get(n) or (None, None))[0] == "CLOSED"]
            if closed:   # closed without merging: the order can never release by itself
                out.append(Alert(f"STALE-HOLD #{h['pr']}", "warn",
                                 f"Change #{h['pr']} is signed at {h['head'][:8]} and held by a written merge order on "
                                 + " and ".join(f"#{n}" for n in after) + ", but " + " and ".join(f"#{n}" for n in closed)
                                 + f" {'was' if len(closed) == 1 else 'were'} CLOSED without merging, so the order can never release: "
                                 f"it needs a person ({path}).", {"pr": h["pr"], "head": h["head"], "merge_after": after, "closed": closed}))
                continue
            merged = [n for n in after if (st.get(n) or (None, None))[0] == "MERGED"]
            if len(merged) == len(after):
                mt = [st[n][1] for n in merged if st[n][1]]
                since = f["now"] - max(mt) if mt else None
                if since is not None and since <= STALE_HOLD_RELEASED_S:
                    continue
                out.append(Alert(f"STALE-HOLD #{h['pr']}", "warn",
                                 f"Change #{h['pr']} is signed at {h['head'][:8]} and its hold is still on, but the change(s) it waited on "
                                 f"have merged: " + ", ".join(f"#{n}" + (f" at {clock(st[n][1])}" if st[n][1] else "") for n in merged)
                                 + (f" ({dur(since)} ago)" if since is not None else "") + f". Its release event has happened: whoever placed "
                                 f"the hold lifts the label and {path} now.",
                                 {"pr": h["pr"], "head": h["head"], "merge_after": after, "released_s": since}))
                continue
            if age <= STALE_HOLD_S:   # still waiting and the receipt is young: no line yet, as before
                continue
            waiting = [n for n in after if n not in merged]
            out.append(Alert(f"STALE-HOLD #{h['pr']}", "info",
                             f"Change #{h['pr']} is signed at {h['head'][:8]} and held on purpose: its hold file says MERGE-AFTER "
                             + " and ".join(f"#{n}" for n in after) + ". It releases when " + " and ".join(f"#{n}" for n in waiting)
                             + (" merge" if len(waiting) > 1 else " merges") + "; the merge loop refusing it meanwhile is the hold working.",
                             {"pr": h["pr"], "head": h["head"], "merge_after": after, "waiting_on": waiting, "age_s": age}))
            continue
        behind, qname = 0, None
        for q, _, _hold in QUEUES:
            lines = f["queues"].get(q) or []
            if lines and lines[0]["pr"] == h["pr"]:
                behind, qname = len(lines) - 1, q
        if not qname:
            continue          # away from a queue's head it is listed on the page (stale_hold_line), with no alert
        # The two queues are drained differently (7 Dec, the XO: this alert said a held head blocked main's queue, and it does
        # not). Main's loop (rr/automerge-loop2.sh) reads every line each pass: a labelled line gets its own REFUSE and the
        # loop goes on, so nothing behind it waits. The integration runner works head-first: there the changes behind do wait.
        if qname == "main":
            # Information while the label is young; a warning once it is older than STALE_HOLD_MAIN_WARN_S by GitHub's own
            # label event (the observer's condition, 8 Dec: #84357 sat signed on main under a hold of 22 Nov whose reason
            # named a commit that no longer existed, unread for fifteen days). An owner's answer in the answers file makes
            # it information again, once, for that label.
            lt = h.get("label_t")
            ans = (f.get("hold_answers") or {}).get(h["pr"])
            old = lt is not None and f["now"] - lt > STALE_HOLD_MAIN_WARN_S
            sev = "warn" if old and not ans else "info"
            rd = h.get("label_read_t")
            stale_read = (f"; that record was last read {dur(f['now'] - rd)} ago and could not be re-read since"
                          if rd is not None and f["now"] - rd > LABEL_DATE_OLD_S else "")
            when = (f" The label went on {dur(f['now'] - lt)} ago ({clock(lt)}, GitHub's record{stale_read})." if lt is not None
                    else " GitHub's time for the label could not be read, so its age is unknown.")
            tail = (f" It is first in the main merge queue with {behind} signed change(s) behind it. Those are NOT blocked: the main "
                    f"merge loop skips a labelled change and goes on to the next. Only this change waits, and only for its label.{when}")
            if ans:
                tail += f" Its owner has answered: {ans}"
            elif old:
                tail += (f" That is over {dur(STALE_HOLD_MAIN_WARN_S)}: whoever owns the hold re-reads its reason, then lifts it or "
                         f"answers once in {os.path.basename(HOLD_ANSWERS)} (one line: the change number, then why it stands).")
        else:
            sev = "warn"
            tail = (f" It is FIRST in the {qname} merge queue: {behind} signed change(s) wait behind it and none can merge until the "
                    f"label comes off (this queue is worked head-first).")
        out.append(Alert(f"STALE-HOLD #{h['pr']}", sev,
                         f"Change #{h['pr']} still carries the hold label {', '.join(h['labels'])} {dur(age)} after the signer's receipt at "
                         f"its current head {h['head'][:8]} (receipt written {clock(h['receipt_t'])}): it is signed, so its checks are no "
                         f"longer what it waits for.{tail} Nothing in the train's code removes this label: it is lifted by hand. If the "
                         f"hold is deliberate (an order of merging, a freeze before a cut), it stands; otherwise whoever placed it, or "
                         f"lane 9, lifts it.",
                         {"pr": h["pr"], "head": h["head"], "labels": h["labels"], "receipt_t": h["receipt_t"], "age_s": age,
                          "queue": qname, "behind": behind}))
    return out


def stale_hold_line(f):
    """The page's list of train-hold labels that outlived the receipt at the same head and are NOT at a queue's head."""
    heads = {(f["queues"].get(q) or [{}])[0].get("pr") for q, _, _h in QUEUES}
    rows = [h for h in f.get("stale_holds") or [] if h["pr"] not in heads and f["now"] - h["receipt_t"] > STALE_HOLD_S]
    if not rows:
        return None
    return ("train-hold labels still on after the signer's receipt at the same head (not first in a queue; listed, no alert): "
            + ", ".join(f"#{h['pr']} (receipt {clock(h['receipt_t'])}, {dur(f['now'] - h['receipt_t'])} ago)" for h in rows))


def rule_signed_not_merging(f):
    out = []
    held_prs = set(f.get("pr_holds") or []) | {h["pr"] for h in f.get("held_changes") or []}
    for q, _, hold in QUEUES:
        lines, held = f["queues"][q], f["held"].get("queue-head:" + q, 0)
        if not lines or held <= QUEUE_STUCK_S or "HOLD-ALL" in f["holds"] or hold in f["holds"] or lines[0]["pr"] in held_prs:
            continue
        ended = (f.get("hold_ended") or {}).get(lines[0]["pr"])
        if ended is not None and f["now"] - ended <= QUEUE_STUCK_S:
            continue          # its hold ended less than the stuck time ago: the clock runs from there, not from when it was queued
        if ended is not None:
            held = min(held, f["now"] - ended)
        open_prs = f.get("open_prs")
        before = sorted(a for a, b in f.get("chain_order") or [] if b == lines[0]["pr"] and open_prs is not None and a in open_prs)
        if before:
            out.append(Alert(f"WAITING-ON-CHAIN {q}", "info",
                             f"Change #{lines[0]['pr']} has been first in the {q} merge queue for {dur(held)}: it is signed and waits, "
                             f"by rr/chain-order.txt, for change(s) {', '.join('#%d' % a for a in before)} to merge first (still open). "
                             f"Not stuck; look at the predecessor if this goes on.",
                             {"queue": q, "pr": lines[0]["pr"], "waits_for": before, "first_for_s": held}))
            continue
        out.append(Alert(f"SIGNED-NOT-MERGING {q}", "warn",
                         f"Change #{lines[0]['pr']} has been first in the {q} merge queue for {dur(held)} with no hold in force: "
                         f"it is signed (passed every check) and not merging. {len(lines)} change(s) are queued behind it or with it.",
                         {"queue": q, "pr": lines[0]["pr"], "head": lines[0]["head"], "first_for_s": held, "length": len(lines)}))
    return out


# A signed change the merge loop refuses for the same reason round after round. 8 Dec 2026: three signed fixes for main
# were refused "union check pending" for 32 minutes with no union ever launched (a pause on the union chain held main's
# too) and nothing said so: SIGNED-NOT-MERGING waits QUEUE_STUCK_S (two hours). From a week of the recorder's refusal
# episodes: "union pending" on main lasts 18 minutes at the median, 63 at the 90% point, 136 at the 99%.
UNION_UNLAUNCHED_WARN_S = _env("UNION_UNLAUNCHED_WARN_S", 600)     # refused "union pending" this long with no union launched
UNION_UNLAUNCHED_PAGE_S = _env("UNION_UNLAUNCHED_PAGE_S", 1800)
REFUSED_SAME_S = _env("REFUSED_SAME_S", 3600)                      # any other non-deliberate reason, main queue
REFUSED_UNION_RUNNING_S = _env("REFUSED_UNION_RUNNING_S", 5400)    # "union pending" with its union launched
REFUSAL_LIVE_S = 900          # the recorder closes an episode 10 minutes after its last line: older than this is over
REFUSED_DELIBERATE = ("hold-file", "hold-label", "chain-order", "state", "draft", "head-moved")
_QNAME = {"main": "main", "int": "integration"}


# MERGES-STOPPED (24 Dec 2026, the observer's order): after a power cut, two empty git refs made the main loop refuse all 14
# signed changes for eleven minutes; every loop read UP and nothing paged. One change refused round after round is ordinary
# (the loop tries every line each round, so it blocks nobody); several DIFFERENT changes refused with no merge between them
# is not. Replayed over 12 days of automerge.log: 3 changes over 5 minutes fires twice, 24 Dec 01:04Z (this fault) and
# 20 Dec 11:17Z (GitHub's API refusing the poster), both real. "First in the queue for N minutes" fired about twice a day.
MERGES_STOPPED_S = _env("MERGES_STOPPED_S", 300)
MERGES_STOPPED_N = _env("MERGES_STOPPED_N", 3)
MERGES_STOPPED_GAP_S = _env("MERGES_STOPPED_GAP_S", 600)   # no refusal for this long: the loop moved on, so the run is over
_MERGE_EV = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (REFUSE|AUTOMERGED) #(\d+) ?([^\0]*)")
_MERGE_DELIBERATE = re.compile(r"hold label|hold file|chain order|draft|state (?:MERGED|CLOSED)|head moved|HEAD-MOVED")


def merge_stall(lines, now):
    """Pure. The run of refusals on main since its last merge, from automerge.log's lines -> {first, last, prs, reason} or None.
    A deliberate refusal (a hold, the chain order, a draft, a moved head) neither starts nor joins a run."""
    run = None
    for line in lines:
        for stamp, verb, pr, why in _MERGE_EV.findall(line):      # after a crash a line can start with NUL bytes
            t = calendar.timegm(time.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ"))
            if verb == "AUTOMERGED":
                run = None
                continue
            if _MERGE_DELIBERATE.search(why):
                continue
            if run is None or t - run["last"] > MERGES_STOPPED_GAP_S:
                run = {"first": t, "prs": []}
            run["last"], run["reason"] = t, why.strip()[:120]
            if int(pr) not in run["prs"]:
                run["prs"].append(int(pr))
    return run if run and now - run["last"] <= MERGES_STOPPED_GAP_S else None


def rule_merges_stopped(f):
    r = f.get("merge_stall")
    if not r or len(r["prs"]) < MERGES_STOPPED_N or r["last"] - r["first"] < MERGES_STOPPED_S:
        return []
    return [Alert("MERGES-STOPPED main", "page",
                  f"Nothing has merged into main since {clock(r['first'])}: the merge loop is running and has refused {len(r['prs'])} "
                  f"different signed changes one after another ({', '.join('#%d' % p for p in r['prs'][:6])}). Several changes "
                  f"refused together is a fault in the loop, its git clone or GitHub, not in the changes. The latest reason: "
                  f"{r['reason']}. Read rr/automerge.log; for 'sim: FETCH-FAIL' see docs/RUNBOOK.md, 'After a fleet-box reboot', step 0.",
                  {"first": r["first"], "last": r["last"], "prs": r["prs"], "reason": r["reason"]})]


def refusal_facts(c, now):
    """The refusal episodes still open in the recorder's table. -> [{log, pr, head, reason, first_seen, last_seen, n,
    sample}] or None when the table cannot be read (an older store)."""
    try:
        return [dict(r) for r in c.execute("SELECT log, pr, head, reason, first_seen, last_seen, n, sample FROM refusals "
                                           "WHERE open=1 AND last_seen > ? ORDER BY first_seen", (now - 86400,))]
    except sqlite3.Error:
        return None


def union_launches(c, now, back_s=12 * 3600):
    """When a union check was placed or started for each change in the last back_s seconds. -> {change: [times]}"""
    out = collections.defaultdict(list)
    try:
        for pr, t in c.execute("SELECT pr, COALESCE(launched_at, queued_at, started_at) FROM rows WHERE kind='union' AND pr IS NOT NULL "
                               "AND COALESCE(launched_at, queued_at, started_at) > ?", (now - back_s,)):
            out[int(pr)].append(t)
    except (sqlite3.Error, TypeError, ValueError):
        return {}
    return dict(out)


def union_chain_facts(c, now):
    """What the union chain has done lately, to tell a stalled chain from a queue that moves. -> {'running': union rows
    running now, 'last': the latest time a union row was placed, started or ended, or a union verdict (PASS, FAIL or
    nothing-to-compile) was written} or None when the store cannot say."""
    try:
        running = c.execute("SELECT COUNT(*) FROM rows WHERE kind='union' AND state='running'").fetchone()[0]
        a = c.execute("SELECT MAX(MAX(COALESCE(launched_at, 0)), MAX(COALESCE(started_at, 0)), MAX(COALESCE(ended_at, 0))) "
                      "FROM rows WHERE kind='union'").fetchone()[0] or 0
        b = c.execute("SELECT MAX(updated_at) FROM unions").fetchone()[0] or 0
    except (sqlite3.Error, TypeError):
        return None
    return {"running": int(running or 0), "last": max(a, b)}


def chain_pause_text():
    """The first line of lane 9's pause marker for the union chain (lane-nine/union/CHAIN-PAUSED*.txt), or None."""
    try:
        d = os.path.join(T.STAGE89, "union")
        for n in sorted(os.listdir(d)):
            if n.startswith("CHAIN-PAUSED") and n.endswith(".txt"):
                return (open(os.path.join(d, n), errors="replace").readline().strip() or "(the marker file is empty)")[:200]
    except OSError:
        pass
    return None


def rule_refused_same_reason(f):
    """A signed, queued change is refused by the merge loop for the same reason, round after round.
      UNION-NOT-LAUNCHED <queue>: refused "union check pending" for over 10 minutes, no union check has been placed
        for the change since the refusals began and the refusal names no union row, AND the union chain is stalled:
        lane 9's pause marker is in, or nothing has happened on the chain for 10 minutes (no union row running, none
        placed, started or ended, no verdict written). A warning; a page when both the wait and the silence pass 30
        minutes. A change waiting its turn behind a chain that moves, or one whose union is "nothing to compile" (no
        row is ever launched for it), is a queue and is not said (9 Dec 2026: #86060 and #86074 were, falsely). When
        the chain's state cannot be read the rule cannot tell the two apart and says so as an info line.
      REFUSED-SAME-REASON main <reason>: on the main queue, any reason that is not a deliberate hold, for an hour
        ("union pending" with its union launched: 90 minutes, between the 90% and 99% points of a week of episodes).
    Deliberate holds (a hold file or label, the chain order, a draft, a moved head) are other alerts' business."""
    refs = f.get("refusals")
    if not refs:
        return []
    now, launches = f["now"], f.get("union_launches") or {}
    live = [r for r in refs if now - r["last_seen"] <= REFUSAL_LIVE_S and r["reason"] not in REFUSED_DELIBERATE]
    age = lambda r: now - r["first_seen"]
    name = lambda r: f"#{r['pr']} ({age(r) // 60} min, {r['n']} rounds)"
    out = []
    for log in ("main", "int"):
        up = [r for r in live if r["log"] == log and r["reason"] == "union-pending"]
        none = [r for r in up if age(r) > UNION_UNLAUNCHED_WARN_S
                and not any(t >= r["first_seen"] - 120 for t in launches.get(int(r["pr"]), []))
                and "(l9union" not in (r.get("sample") or "")]      # the refusal names the union row carrying its tree
        pause, chain = f.get("chain_pause"), f.get("union_chain")
        quiet = None if chain is None else (0 if chain.get("running") else max(0, now - (chain.get("last") or 0)))
        if none and not pause and quiet is not None and quiet <= UNION_UNLAUNCHED_WARN_S:
            none = []       # the chain is working: these wait their turn, or have nothing to compile and no row to launch
        if none:
            none.sort(key=lambda r: r["first_seen"])
            if pause:
                sev, state = ("page" if age(none[0]) > UNION_UNLAUNCHED_PAGE_S else "warn"), ""
            elif quiet is None:
                sev, state = "info", (" The watchdog cannot read the union chain's state from the store, so it cannot tell a stalled "
                                      "chain from a queue that moves: this is the age only.")
            else:
                sev = "page" if age(none[0]) > UNION_UNLAUNCHED_PAGE_S and quiet > UNION_UNLAUNCHED_PAGE_S else "warn"
                state = (f" Nothing has happened on the union chain for {dur(quiet)}: no union row is running, none was placed, "
                         f"started or ended, and no verdict was written.")
            out.append(Alert(f"UNION-NOT-LAUNCHED {_QNAME[log]}", sev,
                             f"{len(none)} signed change(s) in the {_QNAME[log]} merge queue are refused round after round with "
                             f"\"{none[0]['sample'][:80]}\", and NO union check has been launched for them since the refusals "
                             f"began: {', '.join(name(r) for r in none[:8])}{' and more' if len(none) > 8 else ''}.{state}"
                             + (f" Lane 9's pause marker for the chain says: \"{pause}\"." if pause else "")
                             + (" When the chain that launches union checks is paused or stuck, every signed change behind it waits."
                                " Lane 9 owns the chain (lane-nine/union): it resumes it, or launches these unions by hand." if sev != "info" else ""),
                             {"queue": _QNAME[log], "changes": [r["pr"] for r in none], "oldest_s": age(none[0]), "chain_quiet_s": quiet}))
        if log != "main":
            continue
        by = collections.OrderedDict()
        for r in sorted((r for r in live if r["log"] == log), key=lambda r: r["first_seen"]):
            bar = REFUSED_UNION_RUNNING_S if r["reason"] == "union-pending" else REFUSED_SAME_S
            if age(r) > bar and r not in none:
                by.setdefault(r["reason"], []).append(r)
        for reason, rows in by.items():
            out.append(Alert(f"REFUSED-SAME-REASON main {reason}", "warn",
                             f"{len(rows)} signed change(s) in the main merge queue have been refused for the same reason for "
                             f"{dur(age(rows[0]))}: \"{rows[0]['sample'][:120]}\". "
                             f"{', '.join(name(r) for r in rows[:8])}{' and more' if len(rows) > 8 else ''}. "
                             + ("Their union checks were launched and have not answered in that time: look at those rows. "
                                if reason == "union-pending" else "It is not a hold anyone placed: someone has to clear the reason. ")
                             + "Detail: the merge loop's log (rr/automerge.log), lines REFUSE #<number>.",
                             {"queue": "main", "reason": reason, "changes": [r["pr"] for r in rows], "oldest_s": age(rows[0])}))
    return out


def rule_union_not_launched(f):
    return [a for a in rule_refused_same_reason(f) if a.id.startswith("UNION-NOT-LAUNCHED ")]


def rule_refused_same(f):
    return [a for a in rule_refused_same_reason(f) if a.id.startswith("REFUSED-SAME-REASON ")]


def _dead_queued(f, r):
    """A state.db 'queued' row nothing will start (the observer, 20 Dec 2026: PAGE CAPACITY counted the same 60 for 70 min while
    the picker's queue went 56 -> 0; 38 were VOIDed and 22 had lost their slot queue at the resize reboot): named in
    rr/void-rows.txt, or queued over an hour ago on a slot that has since STARTED two or more rows queued after it (a slot's
    lock queue does not hold a row that later rows passed twice; two, not one, because flock does not wake strictly in order)."""
    if r.get("tag") in (f.get("void_tags") or ()):
        return True
    q = r.get("queued_at") or r.get("launched_at") or f["now"]
    if f["now"] - q <= 3600:
        return False
    later = sum(1 for t in (f.get("slot_starts") or {}).get((r.get("host"), r.get("slot")), ()) if t > q)
    return later >= 2


def _waiting(f, secs):
    return [r for r in f["rows"] if r["state"] == "queued"
            and f["now"] - (r.get("queued_at") or r.get("launched_at") or f["now"]) > secs and not _dead_queued(f, r)]


EMPTY_SLOT_S = 180
_EMPTY_SINCE = {}   # (host, slot) -> first pass it was seen with rows queued and nothing running (the watchdog is one long process)


def rule_rows_waiting_beside_empty_slots(f):
    waiting = _waiting(f, ROWS_WAIT_S)
    free = [h for h in f["hosts"] if reachable(h, f["now"]) and h.get("load5") is not None and h["load5"] < LOAD_FREE]
    if len(waiting) <= ROWS_WAIT_N or not free:
        return []
    # An empty slot must exist on the free host: a slot rows are queued on with nothing running there (20 Dec 2026: this
    # warning stood 4 h with all 19 slots running and the memory gate holding starts; a load under 60 is not a free slot)
    busy = {(r.get("host"), r.get("slot")) for r in f["rows"] if r.get("state") == "running"}
    empty = {(r.get("host"), r.get("slot")) for r in f["rows"] if r.get("state") == "queued"} - busy
    # ... and stay empty EMPTY_SLOT_S: between one row's end and the next row's start a slot is empty for a minute or so,
    # and the store sees the start late (20 Dec: slot 4 "empty" at 03:53Z was l2hs starting after l6va ended at 03:52:37Z)
    for k in list(_EMPTY_SINCE):
        if k not in empty:
            del _EMPTY_SINCE[k]
    for k in empty:
        _EMPTY_SINCE.setdefault(k, f["now"])
    empty = {k for k in empty if f["now"] - _EMPTY_SINCE[k] >= EMPTY_SLOT_S}
    if not empty:
        return []
    loads = {h["host"]: h.get("load5") for h in f["hosts"]}
    return [Alert("ROWS-WAITING-BESIDE-EMPTY-SLOTS", "warn",
                  f"{len(waiting)} rows (test runs) have waited over {dur(ROWS_WAIT_S)} while {', '.join(h['host'] for h in free)} "
                  f"has spare capacity (5-minute load under {LOAD_FREE}): rows are queued behind busy slots beside empty ones.",
                  {"waiting": len(waiting), "queued_total": sum(1 for r in f["rows"] if r["state"] == "queued"),
                   "running_total": sum(1 for r in f["rows"] if r["state"] == "running"), "load5": loads,
                   "oldest": sorted(r["tag"] for r in waiting)[:5]})]


def picker_wait_cause(pw):
    """The sentence that says why and what clears it (observer, 7 Dec: this warning is true for hours at a time; one that
    is always on and names no cause is read once and then ignored)."""
    holds = pw.get("holds") or {}
    top = max(holds.items(), key=lambda kv: kv[1])[0] if holds else None
    if top == "PACE":
        return ("This is the KNOWN PACING LIMIT, not a new fault: the picker refuses starts by its start gap (120 s a host) and "
                "its charge window (each start counted against the load hold for 300 s) while the hosts are under the hold. It "
                "is with the build-train session under the Captain's order of 6 Dec. It clears when the waiting drains, or "
                "when the placement rule (rr/SCHED-V3-PLACE, which admits on projected load) is switched from observe to on "
                "after the new scheduler's switch-on; a change to the gap or the charge before then goes measured through the "
                "observer to the XO.")
    if top:
        return (f"The refusals in that minute were mostly {top}, NOT the known pacing limit: read the HOLD lines in "
                f"rr/slotpick-recent.txt and tell the build-train session.")
    return ("The picker logged no refusal in that minute, so the cause is not the known pacing limit: look for launchers that "
            "have stopped asking (the picker's waiter list, rr/slotpick-waiters.tsv) and tell the build-train session.")


def release_lines(text):
    """Pure. rr/class-release.txt -> (numbers, stems): the first token of each line, # comments cut, as the picker reads."""
    nums, stems = set(), []
    for line in (text or "").split("\n"):
        w = line.split("#", 1)[0].split()
        if not w:
            continue
        if re.fullmatch(r"\d{1,9}", w[0]):
            nums.add(w[0])
        elif w[0].startswith("tag:") and len(w[0]) > 4:
            stems.append(w[0][4:])
    return nums, stems


def picker_release(hint, nums, stems):
    """Pure. Does the slot picker's own lookup put this hint in the release class? (rr/slotpick.sh 142-161)"""
    m = re.search(r"#(\d+)", hint)
    opr = m.group(1) if m else next((w for w in hint.split() if re.fullmatch(r"\d{4,6}", w)), None)
    if opr is not None and opr in nums:
        return True
    return any((" " + s) in (" " + hint) for s in stems)


def release_miss(hint, nums, stems, release):
    """Pure. A release row the picker's lookup misses -> why, in a few words, or None. EXACT matches only (observer 10 Dec
    02:55 AEDT: substring matches made five false warnings in 40 min: cover14984g1594 "carried" 1594, a gate-hash suffix,
    and l5r15546 "carried" the number of the fronted stem l5tls15546). A row counts as release only by its change number
    read from a "#NNNN" in its hint, or by an exact tag stem; a number inside a row name proves nothing. Cases said:
      a release change's "#NNNN" in the hint after another "#digits" (the picker reads only the first);
      a hint whose "#digits" is the release number itself (`l4abg #39`): a release row named by its release, not a change.
    A stem match needs no case: the picker itself matches a hint word that starts with a stem."""
    if picker_release(hint, nums, stems):
        return None
    marks = re.findall(r"#(\d+)", hint)
    for n in marks[1:]:
        if n in nums:
            return f"release change #{n} is in the hint after another \"#<number>\", where the picker does not read it"
    if release and marks and marks[0] == str(release):
        return f"the hint names release #{release}, not a change: no line of rr/class-release.txt can match it"
    return None


def release_class_facts(now, waiters=None, release_text=None, release=None):
    """The waiters the picker answers at a class other than 0 or 1 although they belong to the release by a mechanical
    reading. -> {"hits": [{"hint", "cls", "waited", "why"}], "unread": reason or None}. Read only."""
    try:
        if release_text is None:
            release_text = open(CLASS_RELEASE, errors="replace").read()
        if waiters is None:
            waiters = []
            for line in open(WAITERS_TSV, errors="replace"):
                c = line.rstrip("\n").split("\t")
                if len(c) >= 4 and c[1].isdigit() and c[2].isdigit() and c[3].isdigit():
                    waiters.append((c[0].rsplit("|", 1)[0].strip(), int(c[1]), int(c[2]), int(c[3])))
        if release is None:
            try:
                release = open(NEXT_RELEASE).read().split()[0]
            except (OSError, IndexError):
                release = None
    except OSError as e:
        return {"hits": [], "unread": f"{type(e).__name__}: {e}"}
    nums, stems = release_lines(release_text)
    hits = []
    for hint, cls, enq, last in waiters:
        if cls in (0, 1) or now - enq < RELEASE_WAIT_S or now - last > RELEASE_ALIVE_S:
            continue
        why = release_miss(hint, nums, stems, release)
        if why:
            hits.append({"hint": hint, "cls": cls, "waited": int(now - enq), "why": why})
    return {"hits": sorted(hits, key=lambda h: -h["waited"]), "unread": None}


# L6 10 Dec 16:45Z (XO order; the build-train session's fork measure: coversplit's per-row `git ls-remote` every 60 s was ~66
# GitHub fetches a minute): unit l6-headcache writes every open PR's head to rr/pr-heads.tsv ("# written <epoch> ... n=<count>"
# then "<PR>\t<head40>"), and coversplit's headnow() reads it. A stale cache falls back to ls-remote, so a dead writer costs
# GitHub calls, not rows: a warning, never a page.
HEADCACHE = os.path.join(T.RR, "pr-heads.tsv")
HEADCACHE_STALE_S = 300


def headcache_facts(path=None):
    """Read only. -> {"written": epoch or None, "n": count or None, "state": "ok" | "absent" | "unreadable"}."""
    try:
        with open(path or HEADCACHE, errors="replace") as fh:
            first = fh.readline()
    except FileNotFoundError:
        return {"written": None, "n": None, "state": "absent"}
    except OSError:
        return {"written": None, "n": None, "state": "unreadable"}
    m = re.match(r"^# written (\d+)\b.*?(?:\bn=(\d+))?\s*$", first)
    if not m:
        return {"written": None, "n": None, "state": "unreadable"}
    return {"written": int(m.group(1)), "n": int(m.group(2)) if m.group(2) else None, "state": "ok"}


def rule_headcache_stale(f):
    """The PR head cache is older than HEADCACHE_STALE_S, or its first line cannot be read. Absent = not deployed: silent."""
    h = f.get("headcache")
    if not h or h.get("state") == "absent":
        return []
    if h.get("state") == "unreadable":
        why = "its first line is not \"# written <epoch> ...\""
    elif f["now"] - h["written"] > HEADCACHE_STALE_S:
        why = f"it was last written {dur(f['now'] - h['written'])} ago (it should be rewritten every minute)"
    else:
        return []
    return [Alert("HEADCACHE-STALE", "warn",
                  f"The PR head cache (rr/pr-heads.tsv, written by lane 6's train-headcache) is not current: {why}. Cover launchers "
                  f"fall back to one `git ls-remote` to GitHub per waiting row per minute meanwhile. Lane 6 owns it: "
                  f"systemctl --user status train-headcache and rr/loop-logs/train-headcache.out.",
                  {"written_t": h.get("written"), "state": h.get("state")})]


# XO 10 Dec (L9's live-signs writer): /var/tmp/lane-nine/live-signs.tsv ("# written <epoch> ... open=<n>", then one line per signed
# head) is read by the skip-signed-head fix (coversplit's signed(): a list older than 600 s counts as unknown and the cover goes
# ahead), so a stale list lets rows launch at signed heads again: a warning, as for the head cache.
LIVE_SIGNS = os.environ.get("TRAIN_LIVE_SIGNS", os.path.join(T.STAGE89, "live-signs.tsv"))
LIVE_SIGNS_STALE_S = 600


def live_signs_facts(path=None):
    """Read only. -> {"written": epoch or None, "state": "ok" | "absent" | "unreadable"}."""
    try:
        with open(path or LIVE_SIGNS, errors="replace") as fh:
            first = fh.readline()
    except FileNotFoundError:
        return {"written": None, "state": "absent"}
    except OSError:
        return {"written": None, "state": "unreadable"}
    m = re.match(r"^# written (\d+)\b", first)
    return {"written": int(m.group(1)), "state": "ok"} if m else {"written": None, "state": "unreadable"}


def rule_live_signs_stale(f):
    """The signer's live-sign list is older than LIVE_SIGNS_STALE_S or unreadable. Absent = not deployed: silent."""
    h = f.get("live_signs")
    if not h or h.get("state") == "absent":
        return []
    if h.get("state") == "unreadable":
        why = "its first line is not \"# written <epoch> ...\""
    elif f["now"] - h["written"] > LIVE_SIGNS_STALE_S:
        why = f"it was last written {dur(f['now'] - h['written'])} ago"
    else:
        return []
    return [Alert("LIVE-SIGNS-STALE", "warn",
                  f"The signer's live-sign list ({LIVE_SIGNS}, lane 9's writer) is not current: {why}. While it is stale, the "
                  f"skip-signed-head check treats every head as unknown, so cover rows can launch at heads that are already "
                  f"signed (and void their sign). Lane 9 owns it: /var/tmp/lane-nine/live-signs.sh and its unit.",
                  {"written_t": h.get("written"), "state": h.get("state")})]


# Observer 10 Dec: #86124, the release-39 critical path, sat CONFLICTING with main from 18:58Z and nobody saw it for 50 min (the
# signer's NOT-QUEUED was read as "awaiting union"). A change of the release (rr/class-release.txt: its number, or the PR number a
# tag: stem carries as its first 4-6 digit run) that GitHub reports CONFLICTING pages at once. Read from pr-track's latest.jsonl (written every 10 min:
# no new gh calls); the watchdog times it from when it first saw it, so "since" is within 10 min of the real turn.
PRTRACK_LATEST = os.path.join(T.STATE, "pr-track", "latest.jsonl")


def release_kinds(text):
    """Pure. rr/class-release.txt -> {pr: "content" | "front"}. A number line names its PR; a tag: stem names the PR of its
    first 4-6 digit run (l4nb16124, gated86139b, cover16118g1594 -> 16118; a stem with no such run names none). A line whose
    comment says "L<n> front" is a FRONT (lane 6 fronting a chain head, a docs PR or a branch-wide red tonight), not 39
    content (observer ruling 10 Dec). A PR named by any content line is content."""
    out = {}
    for line in (text or "").split("\n"):
        body, _, note = line.partition("#")
        w = body.split()
        if not w:
            continue
        pr = None
        if re.fullmatch(r"\d{1,9}", w[0]):
            pr = int(w[0])
        elif w[0].startswith("tag:") and len(w[0]) > 4:
            m = re.search(r"(?<!\d)(\d{4,6})(?!\d)", w[0][4:])
            pr = int(m.group(1)) if m else None
        if pr is None:
            continue
        k = "front" if re.search(r"\bL\d+ front\b", note) else "content"
        if out.get(pr) != "content":
            out[pr] = k
    return out


def release_conflict_facts(now, path=None, release_text=None):
    """Read only. -> {"hits": [{"pr", "head", "owner", "base", "stage"}], "age": seconds or None, "unread": reason or None}."""
    try:
        if release_text is None:
            release_text = open(CLASS_RELEASE, errors="replace").read()
        lines = open(path or PRTRACK_LATEST, errors="replace").read().splitlines()
    except OSError as e:
        return {"hits": [], "age": None, "unread": f"{type(e).__name__}: {e}"}
    kinds = release_kinds(release_text)
    try:
        age = now - json.loads(lines[0]).get("t", now) if lines else None
    except ValueError:
        age = None
    hits = []
    for ln in lines[1:]:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if r.get("pr") in kinds and (r.get("mergeable") == "CONFLICTING" or (not r.get("mergeable") and r.get("stage") == "CONFLICT")):
            hits.append(dict({k: r.get(k) for k in ("pr", "head", "owner", "base", "stage")}, kind=kinds[r["pr"]]))
    return {"hits": sorted(hits, key=lambda h: h["pr"]), "age": age, "unread": None}


def main_merges_before(t, text=None):
    """Pure on text (the merge log's tail). -> the last "HH:MM:SSZ AUTOMERGED #n <sha> -> main <sha>" line at or before t
    (UTC epoch; the log has no date: today's date is assumed, yesterday's when that would be after t), as a short line, or None."""
    if text is None:
        text = "\n".join(tail_lines(MERGE_LOG, 1 << 20))
    day = time.strftime("%Y-%m-%d", time.gmtime(t))
    best = None
    for ln in text.splitlines():
        m = re.search(r"(\d\d:\d\d:\d\d)Z AUTOMERGED #(\d+) (\w+) -> main ([0-9a-f]{8})", ln)
        if not m:
            continue
        lt = calendar.timegm(time.strptime(day + "T" + m.group(1) + "Z", "%Y-%m-%dT%H:%M:%SZ"))
        if lt > t:
            lt -= 86400
        if lt <= t and (best is None or lt >= best[0]):
            best = (lt, f"#{m.group(2)} merged into main as {m.group(4)} at {m.group(1)}Z")
    return best[1] if best else None


def rule_release_pr_conflict(f):
    rc = f.get("release_conflict") or {}
    out = []
    for h in rc.get("hits") or []:
        held = f["held"].get(f"release-conflict:{h['pr']}", 0)
        first = f["now"] - held
        mv = f.get("main_moved_by", {}).get(h["pr"]) if f.get("main_moved_by") else main_merges_before(first)
        front = h.get("kind") == "front"
        out.append(Alert(f"RELEASE-PR-CONFLICT #{h['pr']}", "warn" if front else "page",
                         ("A FRONTED change (lane 6 fronts it in rr/class-release.txt: not 39 content, so a warning; its rows cannot "
                          "lead to a merge while it conflicts). " if front else "") + f"Release change #{h['pr']} (owner {h.get('owner') or 'unknown'}, head {h.get('head')}, base {h.get('base')}) "
                         f"is CONFLICTING with its base, first seen {dur(held)} ago (pr-track reads GitHub every 10 min). It cannot "
                         f"merge until its owner rebases it; the signer's NOT-QUEUED for it means this, not a wait for a union. "
                         f"The last merge into main before it was seen: {mv or 'none in the merge log'}. "
                         f"{h.get('owner') or 'The owning lane'} rebases it onto its base now.",
                         {"pr": h["pr"], "head": h.get("head"), "owner": h.get("owner"), "first_seen_t": first}))
    return out


def rule_release_wrong_class(f):
    rc = f.get("release_class") or {}
    hits = rc.get("hits") or []
    if not hits:
        return []
    show = "; ".join(f"{one_line(h['hint'], 70)} at class {h['cls']} for {dur(h['waited'])} ({h['why']})" for h in hits[:4])
    more = f" and {len(hits) - 4} more" if len(hits) > 4 else ""
    return [Alert("RELEASE-ROW-WRONG-CLASS", "warn",
                  f"{len(hits)} release row(s) waiting at the picker at a class other than 1 for over "
                  f"{RELEASE_WAIT_S // 60} min: {show}{more}. The picker reads a release change only from the first "
                  f"\"#<number>\" in the hint, or a row name that starts with a tag: stem of rr/class-release.txt. Re-place the "
                  f"row with \"#<change number>\" in its hint (lane 6), or add its stem to rr/class-release.txt (XO).",
                  {"rows": hits})]


def rule_launches_waiting_at_picker(f):
    """Since 4 Dec a row starts within seconds of reaching a host; the waiting is upstream, in launchers the picker
    answers HOLD. The rule above cannot see it (it counts rows on hosts). Found 7 Dec 08:39 AEDT by the observer, not by
    this watchdog: 108 launches waiting, both hosts at a third of the load hold, every refusal a pacing one."""
    pw = picker_wait(f)
    held = f["held"].get("picker-wait", 0)
    gone = (f.get("gaveup") or {}).get("open") or []
    if held < PICKER_WAIT_HELD_S or not (pw or gone):
        return []
    gave = ""
    if gone:
        names = ", ".join(f"#{g['pr']} {g['tag']} ({dur(f['now'] - g['t'])} ago" + (f", after waiting {dur(g['waited_s'])}" if g.get("waited_s") is not None else "") + ")" for g in gone[:5])
        gave = (f"{len(gone)} launch(es) GAVE UP waiting and have not been put back in the queue or ruled not needed "
                f"(lane 6's log rr/picker-gaveup.log): {names}{' and more' if len(gone) > 5 else ''}. A launcher that gives up leaves "
                f"the picker's list, so a falling count is not a start. Owner: lane 6 puts each back (a REPLACED line) or the XO "
                f"rules it not needed (a RULED line); this warning stays until every one has such a line, or is a day old.")
    if not pw:
        return [Alert("LAUNCHES-WAITING-AT-PICKER", "warn",
                      f"The count of launches waiting at the slot picker is under the warning line now, but not because they all "
                      f"started: " + gave, {"waiting": None, "gave_up_open": gone[:20], "held_s": held})]
    worst = max(pw["classes"].items(), key=lambda kv: kv[1]["real_median_s"])
    holds = ", ".join(f"{n} for {k}" for k, n in sorted(pw["holds"].items(), key=lambda kv: -kv[1])) or "none"
    hold = (f.get("sched") or {}).get("load_hold")
    return [Alert("LAUNCHES-WAITING-AT-PICKER", "warn",
                  f"{pw['waiting']} launches (test runs not yet on any host) have waited at the slot picker, half of those in "
                  f"class {worst[0]} for over {dur(worst[1]['real_median_s'])} by the age of the waiting process, while "
                  f"{', '.join(f'{h} is at 5-minute load {v:g}' for h, v in sorted(pw['free'].items()))}"
                  f"{f' (the load hold is {hold:g})' if isinstance(hold, (int, float)) else ''}, for the last {dur(held)}. "
                  f"In the last sampled minute the picker started {pw['picks'] if pw['picks'] is not None else '?'} and answered HOLD: {holds}. "
                  f"Starts are being held back by the picker's rules, not by the hosts. " + picker_wait_cause(pw)
                  + (" Also: " + gave if gave else ""),
                  {"waiting": pw["waiting"], "classes": pw["classes"], "free": pw["free"], "holds": pw["holds"],
                   "picks": pw["picks"], "held_s": held, "load_hold": hold, "gave_up_open": gone[:20]})]


def rule_host_empty(f):
    out = []
    for h in f["hosts"]:
        held = f["held"].get("host-empty:" + h["host"], 0)
        if held >= HOST_EMPTY_S:
            out.append(Alert(f"HOST-EMPTY {h['host']}", "info",
                             f"Build host {h['host']} has had no rows running or waiting for {dur(held)}: a candidate to stop "
                             f"(stopping is the XO's action; the watchdog never does it).", {"empty_s": held, "load5": h.get("load5")}))
    return out


def host_expected(name):
    """Is this a build host the train still expects to read? Not when it is no longer configured (T.HOSTS) or carries lane
    9's flag STAGE89/HOST-STOPPED-<host>. 15 Dec 2026: worker_a was stopped for good on 12 Dec; evlog stopped reading it, its
    last hosts row stayed, and HOST-UNREACHABLE and DISK worker_a stood on that row for 3 days."""
    return name in T.HOSTS and not T.host_stopped(name)


# terminated and its disk deleted, the Captain 15 Dec 2026
RETIRED_HOSTS = {"worker_a"}


def rule_host_unreachable(f):
    out = []
    for h in f["hosts"]:
        if h["host"] in RETIRED_HOSTS:
            continue
        if not host_expected(h["host"]):   # 15 Dec 2026: a stopped or unconfigured host is not expected to answer
            continue
        age = f["now"] - (h.get("updated_at") or 0)
        if h.get("reachable") == 1 and age <= HOST_STALE_S:
            continue
        said = "could not be reached on the last read" if h.get("reachable") != 1 else f"has had no fresh reading for {dur(age)}"
        out.append(Alert(f"HOST-UNREACHABLE {h['host']}", "page",
                         f"Build host {h['host']} {said}: its rows cannot be seen, and may not be running.",
                         {"reachable": h.get("reachable"), "reading_age_s": age}))
    return out


def rule_capacity(f):
    up = [h for h in f["hosts"] if reachable(h, f["now"])]
    if len(up) != 1:
        return []
    longq = _waiting(f, CAP_ROWS_S)
    p90 = percentile(f["waits"], 90) if len(f["waits"]) >= CAP_MIN_SAMPLES else None
    why = []
    if len(longq) > CAP_ROWS_N:
        why.append(f"{len(longq)} rows have waited over {dur(CAP_ROWS_S)}")
    if p90 is not None and p90 > CAP_P90_S:
        why.append(f"one row in ten started in the last hour waited over {dur(p90)}")
    if not why:
        return []
    return [Alert("CAPACITY", "page",
                  f"One build host ({up[0]['host']}) is not enough right now: {' and '.join(why)}. "
                  f"Tell the observer with these figures: a resize of worker_b is the Captain's to order (15 Dec 2026), never another machine.",
                  {"host": up[0]["host"], "load5": up[0].get("load5"), "queued_long": len(longq), "wait_p90_s": p90,
                   "samples": len(f["waits"])})]


def rule_load_sampler(f):
    """The load sampler has stopped writing: no reading for over SAMPLER_WARN_S (a warning), over SAMPLER_PAGE_S (a page:
    the charge watch and the rule watches cannot judge their bars without it), or no log at all (a warning)."""
    if "sampler_m" not in f:
        return []
    m, now = f["sampler_m"], f["now"]
    if m is not None and now - m <= SAMPLER_WARN_S:
        return []
    said = "has written no log at all" if m is None else f"has not written a reading for {dur(now - m)}"
    sev = "page" if m is not None and now - m > SAMPLER_PAGE_S else "warn"
    return [Alert("LOAD-SAMPLER-SILENT", sev,
                  f"The load sampler {said} ({SAMPLER_LOG}; it writes a line for each build host every 30 s). The charge watch "
                  f"and the rule watches judge their bars from those lines and are blind without them. It is the unit "
                  f"train-load-sampler: systemctl --user status train-load-sampler, then restart it; if it cannot reach the "
                  f"build hosts, the build ssh agent is the place to look.", {"last_reading_t": m})]


def rule_timers(f):
    """A timer the train depends on is not active, or has not fired for over three of its periods. A timer that is not on
    this box (not-found), or whose state could not be read, says nothing."""
    out, now, ts = [], f["now"], f.get("timers") or {}
    for unit, label, what, period, owner in TIMERS:
        t = ts.get(unit)
        if not t or t.get("load") == "not-found":
            continue
        last = t.get("last")
        if t.get("active") != "active":
            why = f"is {t.get('active') or 'in an unknown state'}, not active"
        elif last is None:
            why = "is active and has never fired"
        elif now - last > 3 * period:
            why = f"is active and last fired {dur(now - last)} ago (it should fire every {dur(period)})"
        else:
            sv = ts.get(timer_service(unit)) or {}
            if sv.get("result") in (None, "", "success") or sv.get("load") == "not-found":
                continue
            out.append(Alert(f"TIMER-RUN-FAILED {unit}", "warn",
                             f"The {label} ({unit}: {what}) fires, but its last run did not succeed (result {sv.get('result')}, "
                             f"exit status {sv.get('status')}). {owner} owns it: journalctl --user -u {timer_service(unit)} -n 50.",
                             {"unit": timer_service(unit), "result": sv.get("result"), "status": sv.get("status")}))
            continue
        out.append(Alert(f"TIMER-STOPPED {unit}", "warn",
                         f"The {label} ({unit}: {what}) {why}. {owner} owns it: systemctl --user status {unit}, and "
                         f"systemctl --user start {unit} if it was stopped by mistake.", {"unit": unit, "last_t": last, "active": t.get("active")}))
    return out


def rule_drift(f):
    t = f["kv"].get("drift.last_commit_t")
    if t is not None and f["now"] - t <= DRIFT_STALE_S:
        return []
    said = "has never run" if t is None else f"last ran {dur(f['now'] - t)} ago"
    return [Alert("DRIFT", "warn",
                  f"The drift recorder is not running: it {said}. Edits to the live train scripts are not reaching git "
                  f"(it should run every 10 min: unit train-drift.timer).", {"last_run_t": t})]


# the build-train checkout this program runs from (TRAIN_BT_REPO points it elsewhere, for tests)
BT_REPO = os.environ.get("TRAIN_BT_REPO") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKIP_KNOWN = "train/RECORDER-SKIP-KNOWN.tsv"      # path <tab> reason in one line <tab> who judged it and when


def parse_skipped(text):
    """Pure. live/SKIPPED.txt -> [(path, reason)] for the files the recorder left out for a SECRET match (its own pattern
    check, 'SECRET-PATTERN', or the staged-secret scan, 'SECRET-SCAN'). Other reasons (unreadable, absent) are not these."""
    out = []
    for ln in text.split("\n"):
        if ln.startswith("#") or "\t" not in ln:
            continue
        path, why = ln.split("\t", 1)
        if "SECRET" in why:
            out.append((path.strip(), why.strip()))
    return out


def parse_skip_known(text):
    """Pure. train/RECORDER-SKIP-KNOWN.tsv -> {path: (reason, who and when)}. A line needs all three fields: an entry with
    no reason or no judge is not an entry (the observer's rule, 9 Dec 2026: a path, the reason in one line, who judged it
    and when; never added by the lane that owns the file)."""
    out = {}
    for ln in text.split("\n"):
        if ln.startswith("#"):
            continue
        f3 = [x.strip() for x in ln.split("\t")]
        if len(f3) >= 3 and all(f3[:3]):
            out[f3[0]] = (f3[1], f3[2])
    return out


def recorder_skipped(repo=None):
    """The files the recorder is leaving out for a secret match, each marked known or not. -> {"files": [{"path", "why",
    "known": (reason, judge) or None}]}, or None when live/SKIPPED.txt cannot be read (the rule then says nothing)."""
    repo = repo or BT_REPO
    try:
        with open(os.path.join(repo, "live", "SKIPPED.txt"), errors="replace") as fh:
            skipped = parse_skipped(fh.read())
    except OSError:
        return None
    try:
        with open(os.path.join(repo, SKIP_KNOWN), errors="replace") as fh:
            known = parse_skip_known(fh.read())
    except OSError:
        known = {}
    # SKIPPED.txt names the staged-scan's files as live/<rel> and the pattern check's by their source path: both forms are keys
    return {"files": [{"path": p, "why": w, "known": known.get(p)} for p, w in skipped]}


def rule_recorder_skipped(f):
    """A live train file is not being recorded because it matched a secret check. 9 Dec 2026: two scripts had been left
    out on every pass for days, said nowhere but a file in the repo; and the recorder now also leaves out a file the
    staged-secret scan flags. A false match is noise; a true one is a secret sitting in a live train script. So: ONE
    WARNING naming every such file that is not on the known list, and one INFO line for those that are (each judged by
    someone other than the file's owner, with the reason). Both clear when the file is recorded or gone."""
    r = f.get("recorder_skipped")
    if not r:
        return []
    new = [x for x in r["files"] if not x["known"]]
    old = [x for x in r["files"] if x["known"]]
    out = []
    if new:
        out.append(Alert("RECORDER-SKIPPED", "warn",
                         f"{len(new)} live train file(s) are NOT being recorded because a secret check matched: "
                         + "; ".join(f"{x['path']} ({x['why']})" for x in new[:6]) + (f" and {len(new) - 6} more" if len(new) > 6 else "")
                         + ". Read the matched line with its text hidden (never print it). If it is a real secret: it is sitting in a "
                           "live train script; tell the observer now. If it is a false match: the file's owner changes the line, or "
                           f"someone OTHER than the owner adds the path to {SKIP_KNOWN} with the reason and their name and the date.",
                         {"files": [{"path": x["path"], "why": x["why"]} for x in new]}))
    if old:
        out.append(Alert("RECORDER-SKIPPED-KNOWN", "info",
                         f"{len(old)} live train file(s) are left out of the record by a secret check and are on the known list "
                         f"({SKIP_KNOWN}): " + "; ".join(f"{x['path']}: {x['known'][0]} ({x['known'][1]})" for x in old[:6])
                         + (f" and {len(old) - 6} more" if len(old) > 6 else "") + ". They have no history in the repo until their owners change them.",
                         {"files": [{"path": x["path"], "why": x["why"], "reason": x["known"][0], "judged": x["known"][1]} for x in old]}))
    return out


GUEST_WAITING_S = _env("GUEST_WAITING_S", 7200)    # a guest change this long with nothing started for it is said
GUEST_WAITING_NAMES = 6                             # the alert names this many changes, then "and N more"
# The status page's cache of what GitHub says of every open change, with each change's file list (train/bin/live.py's
# pr_meta writes it every ten minutes). The watchdog only READS it: it never asks GitHub what a change touches.
PR_CHANGES = os.path.join(os.environ.get("TRAIN_V3_CACHE") or T.STATE, "pr-changes.json")
PR_CHANGES_MAX = 4 * 1024 * 1024                    # a cache larger than this is not read: "not known"
NO_BASE = "0" * 40                                  # a placeholder base for the planner: see guest_runnable()
GUEST_PATH_NAMES, GUEST_PATH_MAX = 3, 80            # files with no row: this many are named, each cut at this many characters
_PRC = {"key": None, "v": None}                     # the cache as last parsed: parsed again only when the file changes
_PLANNER = [False]                                  # train/bin/guest_rows.py, loaded once (None = it could not be loaded)


def pr_changes(path=None):
    """The page's cache of the open changes -> its dict ({'at', 'ok', 'p': {'<number>': {'files', 'nfiles', 'seen', ...}}}),
    or None when it is missing, unreadable, over PR_CHANGES_MAX or not that shape ("not known"). Read only; parsed again
    only when the file's time or size changes."""
    path = path or PR_CHANGES
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (path, st.st_mtime_ns, st.st_size)
    if _PRC["key"] != key:
        v = None
        try:
            if st.st_size <= PR_CHANGES_MAX:
                with open(path, "rb") as fh:
                    d = json.loads(fh.read(PR_CHANGES_MAX + 1).decode("utf-8", "replace"))
                if isinstance(d, dict) and isinstance(d.get("p"), dict):
                    v = d
        except (OSError, ValueError):
            v = None
        _PRC.update(key=key, v=v)
    return _PRC["v"]


def _planner():
    """The planner of a guest change's own rows (train/bin/guest_rows.py), as a module, or None when it cannot be loaded.
    Only its pure functions are used here: plan() and why_nothing(), and load_is_doc() for lane 6's documentation rule.
    It does not load the status page, and nothing here calls its GitHub read."""
    if _PLANNER[0] is False:
        try:
            here = os.path.dirname(os.path.abspath(__file__))
            if here not in sys.path:
                sys.path.insert(0, here)
            import guest_rows
            _PLANNER[0] = guest_rows
        except Exception:   # noqa: BLE001  a planner that cannot be loaded must not take the watchdog down
            _PLANNER[0] = None
    return _PLANNER[0]


def guest_runnable(pr, head, since, meta, planner, is_doc=None):
    """Has the train anything of its own to run for this guest change? -> (answer, words, files with no row). The answer:
      True      the planner's table has at least one row for it (the third value: those of its files that have NO row
                all the same, maybe none);
      False     nothing to run: the plan has no row and EVERY file is in a class the planner names as not run on the
                train (documentation by lane 6's rule, end-to-end, instruction files, lock and manifest files outside
                the build trees, bench, tests/embed, MCP-chrome-testing); the words say which;
      "no-row"  the plan has no row and at least one file is in NO such class (the third value): "the planner has no row
                for them" is not "nothing to run", it is "nobody has said what tests these";
      None      not known; the words say why.
    From the page's cache `meta` (pr_changes()) and the planner's PURE plan(): no GitHub.
    Known only when the change's file list is WHOLE (GitHub lists at most 100 paths: the list must be as long as the
    count beside it) and was read AFTER the change's present commit appeared (else it may be an older commit's list).
    plan() is given what the watchdog has: the files, the number, the commit; NO_BASE as the base, a placeholder, so
    that the two rows that need a base (gated, scoped tests-lane) are still counted as rows; and no arm result, no
    gated read, no file tree, no feature lists and no step text, none of which can turn a change with a runnable file
    into one with none. is_doc: lane 6's documentation rule when it could be loaded."""
    if planner is None:
        return None, "the planner could not be loaded", []
    e = ((meta or {}).get("p") or {}).get(str(pr))
    if not isinstance(e, dict):
        return None, "the page's cache has no file list for it", []
    files, n, seen = e.get("files"), e.get("nfiles"), e.get("seen")
    if not (isinstance(files, list) and isinstance(n, int) and not isinstance(n, bool) and n > 0 and len(files) == n
            and all(isinstance(x, str) and x for x in files)):
        return None, "its file list in the page's cache is not whole", []
    if not (isinstance(seen, (int, float)) and not isinstance(seen, bool) and since and seen > since):
        return None, "its file list in the page's cache was read before this commit appeared", []
    try:
        rows, notes = planner.plan(files, pr, head, NO_BASE, arm=None, gated=None, test_tree=None, is_doc=is_doc)
        norow = list(planner.no_row_files(files, rows, notes))
        if rows:
            return True, "", norow
        if norow:
            return "no-row", "", norow
        return False, planner.why_nothing(notes), []
    except Exception as ex:   # noqa: BLE001  whatever the planner trips on, the answer is "not known", never "nothing"
        return None, f"the planner failed ({type(ex).__name__})", []


def guest_waiting_facts(c, now, arm_worker=None, changes_path=None):
    """Every OPEN change of a guest author, with what the rule needs -> {"changes": [{"pr", "head", "since" (when its
    present commit appeared), "draft", "labels", "arm" (guests.arm_state(): do the guest arm's standard checks have a
    result for that commit), "arm_when" (when that result file was written), "own_rows" (the store's rows whose name
    carries the commit's first 8 hex, any state), "unseen" (those of them, for this change or for no change on record,
    whose name the guest verdict writer does not look for: guests.row_seen()), "log" (the last line of the arm's own log, when the arm has no result
    for the commit), and for a change whose standard checks are done with no row of its own: "runnable" (True, False,
    "no-row" or None = not known), "why" and "norow" (its files that have no row), all three guest_runnable()'s}]}, or
    None when the store cannot be read (the rule then says nothing).
    Cost: two store reads in all (the open changes; the rows at the guests' commits), for each guest change the arm's
    small result file through guests.read_arm(), which keeps what it has read, and, only when some change has had its
    checks and has no row, the page's cache of file lists (parsed again only when it changes) and the planner's pure
    plan() for each such change. No GitHub. Nothing is written.
    A launch still waiting at the picker is counted only when the store already holds its row.
    arm_worker: the arm's folder; the watchdog's own ARM_WORKER when not given (beside rr, or $TRAIN_ARM_WORKER).
    changes_path: the page's cache; PR_CHANGES when not given."""
    arm_worker = arm_worker or ARM_WORKER
    try:
        opens = c.execute("SELECT pr, head, draft, labels, author, head_since FROM changes WHERE state = 'OPEN'").fetchall()
        mine = []
        for pr, head, draft, labels, author, since in opens:
            if GU.author_kind(author) != "guest":
                continue
            try:
                labs = json.loads(labels or "[]")
            except ValueError:
                labs = []
            mine.append({"pr": int(pr), "head": str(head or ""), "since": since if isinstance(since, (int, float)) else None, "draft": bool(draft),
                         "labels": [str(x) for x in labs] if isinstance(labs, list) else []})
        heads = sorted({m["head"][:8] for m in mine if len(m["head"]) >= 8})
        at = c.execute("SELECT sha8, tag, pr FROM rows WHERE sha8 IN (%s)" % ",".join("?" * len(heads)), heads).fetchall() if heads else []
        started = collections.Counter(r[0] for r in at)
    except (sqlite3.Error, TypeError, ValueError):
        return None
    for m in mine:
        res = GU.read_arm(m["pr"], arm_worker)
        m["arm"] = GU.arm_state(res, m["since"], m["head"])
        m["arm_when"] = (res or {}).get("when")
        m["own_rows"] = started.get(m["head"][:8], 0) if len(m["head"]) >= 8 else 0
        m["log"] = GU.arm_log_tail(m["pr"], arm_worker) if m["arm"] in ("none", "earlier") else ""
        # its rows at its present commit (the store's own change number for the row, or none on record) under a name
        # the guest verdict writer does not look for
        m["unseen"] = sorted(str(tag) for sha8, tag, pr in at if len(m["head"]) >= 8 and sha8 == m["head"][:8] and pr in (None, m["pr"])
                             and not GU.row_seen(str(tag), m["pr"], m["head"]))
    ask = [m for m in mine if m["arm"] == "here" and not m["own_rows"]]
    if ask:
        meta, planner = pr_changes(changes_path), _planner()
        try:
            is_doc = planner.load_is_doc(T.RR) if planner is not None else None
        except Exception:   # noqa: BLE001
            is_doc = None
        for m in ask:
            m["runnable"], m["why"], m["norow"] = guest_runnable(m["pr"], m["head"], m["since"], meta, planner, is_doc)
    return {"changes": mine}


def rule_guest_waiting(f):
    """A guest's change is waiting and nothing has been started for it. The owner's order of 9 Dec 2026: "guest access to
    the train needs to work correctly and smoothly without hand holding". That day #86105 sat admitted while its arm had
    refused it as "not open" and nothing relaunched the arm; and four changes had their standard checks and then nothing
    started their own tests until a lane placed rows by hand. ONE warning naming every such change: an OPEN change of a
    guest author (guests.author_kind) with a train label, not a draft, with no hold label and not held by a line of
    rr/hold-int.txt, when either
      (i)  it has been at its present commit for over GUEST_WAITING_S and the guest arm has NO standard-check result for
           that commit ("armed, no standard checks"); the last line of the arm's own log is shown when there is one; or
      (ii) its standard checks have a result for that commit, and for over GUEST_WAITING_S since that result no row of
           its own is in the store at that commit ("standard checks done, own tests not started").
    Whether the arm's result counts for the commit is guests.arm_state(), the page's rule. A result that cannot be read,
    or a commit with no time on record, says nothing (not known is not none).
    A change of kind (ii) with NOTHING the train can run (browser specs, instruction files, documentation: #86083 on
    9 Dec) would be named all day, and a warning that names the same change all day is read once and ignored. So for
    kind (ii) the facts say whether the change is runnable (guest_runnable(): the page's cache of file lists and the
    planner's own table; no GitHub):
      runnable        (ii) is raised as above; when some of its files have no row all the same, the text adds how many;
      nothing to run  EVERY file is in a class the planner names as not run on the train: no warning; the change is
                      counted in ONE info line, GUEST-NOTHING-RUNNABLE, with why;
      no row          no row, and some file is in no such class: (ii) is raised, saying that the train has no row for
                      those files and naming up to three of them (made safe to print): nobody has said what tests
                      them, which is the hand-holding this rule exists to show;
      not known       (ii) is raised and its text says that what the change touches is not known here."""
    g = f.get("guest_waiting")
    if not g:
        return []
    now, held = f["now"], (f.get("hold_file") or set())
    hits, nothing = [], []
    for ch in g["changes"]:
        labs = ch["labels"]
        if ch["draft"] or not any(x in GU.TRAIN_LABELS for x in labs) or any(GU.HOLD_LABEL.search(x) for x in labs) or str(ch["pr"]) in held:
            continue
        h8 = ch["head"][:8]
        if ch["arm"] in ("none", "earlier") and ch["since"] and now - ch["since"] > GUEST_WAITING_S:
            hits.append((ch["pr"], "i", now - ch["since"], h8,
                         f"#{ch['pr']} (armed, no standard checks: {dur(now - ch['since'])} at commit {h8} and the guest arm has no result for it"
                         + (f"; the arm's log ends: \"{ch['log']}\"" if ch.get("log") else "; the arm has left no log") + ")"))
        elif ch["arm"] == "here" and not ch["own_rows"] and ch["arm_when"] and now - ch["arm_when"] > GUEST_WAITING_S:
            run, norow = ch.get("runnable"), list(ch.get("norow") or [])
            if run is False:
                nothing.append((ch["pr"], h8, ch.get("why") or "nothing the planner has a row for"))
                continue
            if run == "no-row":
                eg = ", ".join(GU.safe_line(x, GUEST_PATH_MAX) for x in norow[:GUEST_PATH_NAMES])
                hits.append((ch["pr"], "ii", now - ch["arm_when"], h8,
                             f"#{ch['pr']} (standard checks done; the train has no row for {len(norow)} of its files, for example {eg}: "
                             "someone must say what tests them)", "no", f"no row for {len(norow)} of its files"))
                continue
            hits.append((ch["pr"], "ii", now - ch["arm_when"], h8,
                         f"#{ch['pr']} (standard checks done, own tests not started: {dur(now - ch['arm_when'])} since the checks ended and no "
                         f"test run of its own has started at commit {h8}" + (f"; {len(norow)} of its files have no row" if run is True and norow else "") + ")"
                         + ("" if run is True else " (what it touches is not known here, so it may have nothing runnable)"),
                         "yes" if run is True else "not known", (f"{len(norow)} of its files have no row" if norow else "") if run is True else (ch.get("why") or "not looked at")))
    out = []
    if nothing:
        nothing.sort()
        out.append(Alert("GUEST-NOTHING-RUNNABLE", "info",
                         f"{len(nothing)} guest change(s) have had their standard checks and have nothing more the train can run: "
                         + "; ".join(f"#{n} ({why})" for n, _, why in nothing[:GUEST_WAITING_NAMES])
                         + (f" and {len(nothing) - GUEST_WAITING_NAMES} more" if len(nothing) > GUEST_WAITING_NAMES else "")
                         + ". Their standard checks are their whole evaluation; the signer decides.",
                         {"changes": [{"pr": n, "head": h, "why": why} for n, h, why in nothing]}))
    if not hits:
        return out
    hits.sort(key=lambda x: x[0])
    said = "; ".join(x[4] for x in hits[:GUEST_WAITING_NAMES]) + (f" and {len(hits) - GUEST_WAITING_NAMES} more" if len(hits) > GUEST_WAITING_NAMES else "")
    do = []
    if any(x[1] == "i" for x in hits):
        do.append("For a change with no standard checks: the guest arm has not run for its present commit; read the arm's log "
                  "line and have lane 6 relaunch the arm.")
    if any(x[1] == "ii" and x[5] != "no" for x in hits):
        do.append("For a change whose own tests have not started: if nothing of it is runnable (documentation, end-to-end or "
                  "instruction files only), say so on the change; otherwise its own rows have not been started.")
    if any(x[1] == "ii" and x[5] == "no" for x in hits):
        do.append("For files the train has no row for: the planner's table (train/bin/guest_rows.py, docs/GUEST-ROWS.md) has no "
                  "rule for them; until it has, a person places their tests or says on the change that there are none.")
    return [Alert("GUEST-WAITING", "warn",
                  f"{len(hits)} guest change(s) have waited over {dur(GUEST_WAITING_S)} with nothing started for them: {said}. " + " ".join(do),
                  {"changes": [dict({"pr": x[0], "which": x[1], "secs": int(x[2]), "head": x[3]},
                                    **({"runnable": x[5] + (": " + x[6] if x[6] else "")} if x[1] == "ii" else {})) for x in hits]})] + out


def rule_guest_row_unseen(f):
    """A guest's row runs under a name the guest verdict writer cannot find. Lane 9's writer finds a guest's runs ONLY by
    commit and the change number (guests.row_seen(): the writer's own rule since 9 Dec; this check took it on 17 Dec, after
    the 9 Dec letters-only form called every auto-one row l6one<PR> unseen, #87221 and #87234, rows the writer did show). ONE warning naming every OPEN guest change that has a row at its PRESENT commit under another name, with
    up to six such names for each. Rows at other commits (a base, main, a merged result) are not counted."""
    g = f.get("guest_waiting")
    if not g:
        return []
    hits = sorted((ch["pr"], ch["head"][:8], list(ch.get("unseen") or [])) for ch in g["changes"] if ch.get("unseen"))
    if not hits:
        return []
    said = "; ".join(f"#{n} at {h8}: " + ", ".join(GU.safe_line(t, 80) for t in tags[:GUEST_WAITING_NAMES])
                     + (f" and {len(tags) - GUEST_WAITING_NAMES} more" if len(tags) > GUEST_WAITING_NAMES else "") for n, h8, tags in hits[:GUEST_WAITING_NAMES])
    return [Alert("GUEST-ROW-UNSEEN", "warn",
                  f"{len(hits)} guest change(s) have test runs under a name the guest's verdict does not show: {said}"
                  + (f" and {len(hits) - GUEST_WAITING_NAMES} more changes" if len(hits) > GUEST_WAITING_NAMES else "")
                  + ". These runs will not appear in the guest's verdict: the verdict writer finds a guest's runs by the commit (a letter, "
                    "then letters, digits or dashes, -<commit>-<slot>) and by the change number, which the name must hold (not inside a "
                    "longer number) or hold no number as long as. Re-place them under a name of that form.",
                  {"changes": [{"pr": n, "head": h8, "tags": tags} for n, h8, tags in hits]})]


def rule_github_quota(f):
    g = f.get("gh")
    if not g or not g.get("ok"):
        return []
    low = [f"{k} {g[k]} of {g.get(k + '_limit')}" for k in ("core", "graphql") if g.get(k) is not None and g[k] < GH_MIN_REMAINING]
    if not low:
        return []
    return [Alert("GITHUB-QUOTA", "warn",
                  f"GitHub's hourly request allowance is nearly used up ({'; '.join(low)} left; alert under {GH_MIN_REMAINING}): "
                  f"the signer and merge loops fail closed without it.",
                  {k: g.get(k) for k in ("core", "graphql", "core_reset", "graphql_reset")})]


def usual_key(stem):
    """The history a row's length is judged by: its stem, with a scheduled gate row's int twin (crschedgig<x>) read as
    its main twin (crschedgg<x>), the same gate at the other tip."""
    return re.sub(r"^crschedgig([0-9a-f]+)$", r"crschedgg\1", stem or "")


def _base_frozen_limit(r):
    return FROZEN_ROW_S if r.get("steps") not in (None, "", "[]") else FROZEN_ROW_FIRST_STEP_S


def _frozen_limit(r):
    return max(_base_frozen_limit(r), int(FROZEN_ROW_USUAL_X * r["usual_s"])) if r.get("usual_s") else _base_frozen_limit(r)


def rule_frozen_row(f):
    frozen = sorted((r for r in f["rows"] if r["state"] == "running" and r.get("log_mtime")
                     and f["now"] - r["log_mtime"] > _frozen_limit(r)), key=lambda r: r["log_mtime"])
    return [Alert(f"FROZEN-ROW {r['tag']}", "warn",
                  f"Row {r['tag']} on {r.get('host') or 'an unknown host'} is marked running but its log has not grown for "
                  f"{dur(f['now'] - r['log_mtime'])} (limit {dur(_frozen_limit(r))} for a row "
                  f"{'that has finished a step' if _base_frozen_limit(r) == FROZEN_ROW_S else 'still in its first step'}"
                  + (f"; its longest clean run is {dur(r['usual_s'])}" if r.get("usual_s") else "") + "): "
                  f"it may be hung and is holding a build slot.",
                  {"host": r.get("host"), "pr": r.get("pr"), "silent_s": f["now"] - r["log_mtime"], "limit_s": _frozen_limit(r),
                   "frozen_total": len(frozen)})
            for r in frozen[:FROZEN_ROW_MAX]]


def cpu_flat(samples, now):
    """Pure. How long a row's CPU time has been flat, counted back from its newest sample.
    samples [[t, cpu_s, procs], ...] oldest first -> None (no sample, or the newest is too old to speak for now), or
    {"flat_s", "since", "cpu_s", "procs"}: since `since` the figure grew by less than HUNG_ROW_FLAT_S and never dropped."""
    if not samples or now - samples[-1][0] > HEARTBEAT_STALE_S:
        return None
    t1, c1, procs = samples[-1][:3]
    since = t1
    for i in range(len(samples) - 2, -1, -1):
        t, cpu = samples[i][0], samples[i][1]
        if cpu - samples[i + 1][1] > HUNG_ROW_DROP_S or c1 - cpu >= HUNG_ROW_FLAT_S:
            break       # a drop after this sample (a process ended), or real growth since it: the row was moving
        since = t
    return {"flat_s": t1 - since, "since": since, "cpu_s": c1, "procs": procs}


KNOWN_SLOW = os.path.join(T.STATE, "HUNG-ROW-KNOWN-SLOW")


def known_slow(path=None):
    """~/train-v3/HUNG-ROW-KNOWN-SLOW: lines "<regex on the row tag> <minutes> # why". A running row whose tag matches is
    not reported as hung until it has run longer than that many minutes: some steps wait for a long time without using
    CPU by design or by a known defect, and paging on them teaches people to ignore the alert. Bad lines are skipped."""
    out = []
    try:
        for line in open(path or KNOWN_SLOW, errors="replace"):
            w = line.split("#", 1)[0].split()
            if len(w) >= 2 and w[1].isdigit():
                try:
                    out.append((re.compile(w[0]), int(w[1]) * 60))
                except re.error:
                    pass
    except OSError:
        pass
    return out


def hung_rows(f):
    """Pure: running rows whose CPU time has been flat for HUNG_ROW_WARN_S or more, longest first. -> [(row, flat)]"""
    cpu, out = f.get("row_cpu") or {}, []
    slow = f.get("known_slow") or []
    for r in f["rows"]:
        fl = cpu_flat(cpu.get(r["tag"]), f["now"]) if r["state"] == "running" else None
        if fl and fl["flat_s"] >= HUNG_ROW_WARN_S:
            limit = max([s for rx, s in slow if rx.search(r["tag"])] or [0])
            if limit and r.get("started_at") and f["now"] - r["started_at"] < limit:
                continue
            out.append((r, fl))
    return sorted(out, key=lambda x: (-x[1]["flat_s"], x[0]["tag"]))


def rule_hung_row(f):
    """A running row whose whole process tree has used (almost) no CPU time for 15 min (warn) or 30 min (page).
    Silent without samples spanning that long, and for a row that is no longer running."""
    out, hung = [], hung_rows(f)
    for r, fl in hung[:HUNG_ROW_MAX]:
        tag, host = r["tag"], r.get("host") or "an unknown host"
        slot = (T.parse_tag(tag) or {}).get("slot")
        tree = ((f.get("row_tree") or {}).get(tag) or {}).get("tree")
        out.append(Alert(f"HUNG-ROW {tag}", "page" if fl["flat_s"] >= HUNG_ROW_PAGE_S else "warn",
                         f"Row {tag} on {host}" + (f", slot {slot}" if slot else "") + (f", change #{r['pr']}" if r.get("pr") else "")
                         + f", is marked running but its processes have used no CPU time for {dur(fl['flat_s'])}: its CPU time has "
                           f"stood at {fl['cpu_s']:.0f} s since {clock(fl['since'])}"
                         + (f", with {fl['procs']} live process(es)" if fl.get("procs") is not None else "")
                         + (f" (by name, busiest first, with each one's own CPU seconds: {one_line(tree, 200)})" if tree else "")
                         + f". It is holding its seat (a build slot), so other rows wait behind it. A row waiting for a build lock "
                           f"or a test lane looks the same, so first read its processes on {host} (the tree under `bash {tag}.sh`: "
                           f"ps -eo pid,ppid,stat,time,cmd --forest); if it is hung, stop it with rr/ec2-stop-started.sh {tag} "
                           f"<reason>. The watchdog never acts.",
                         {"host": r.get("host"), "slot": slot, "pr": r.get("pr"), "flat_s": fl["flat_s"], "flat_since": fl["since"],
                          "cpu_s": fl["cpu_s"], "procs": fl.get("procs"), "tree": tree, "hung_total": len(hung)}))
    return out


def disk_rate_of(samples, now, window_s=3600, min_n=10, min_span_s=1200):
    """Pure. samples [(t, free GB)] -> GB an hour over the last window_s (negative = filling), or None when there are
    fewer than min_n samples or they span less than min_span_s: too little to call a rate."""
    w = [(t, g) for t, g in samples if t >= now - window_s]
    if len(w) < min_n or w[-1][0] - w[0][0] < min_span_s:
        return None
    return (w[-1][1] - w[0][1]) / ((w[-1][0] - w[0][0]) / 3600.0)


def disk_fall_of(samples, now, window_s=None, min_n=6, min_span_frac=0.6, min_fall_gb=None):
    """Pure. A FAST fall: samples [(t, free GB)] -> {"rate": GB an hour (negative), "fall_gb": GB lost over the window by the
    fitted line, "window_s": seconds the samples span}, or None. The rate is the least-squares line through the last
    window_s seconds (ten minutes), because one minute's reading moves by 9 GB at the median and by 80 at the 99th
    percentile; it counts only when the fitted line has lost min_fall_gb or more. 9 Dec 2026: worker_b lost about 450 GB in
    twelve minutes from 02:38Z; the hour's rate, which is all rule_disk had, said 259 GB an hour and two hours to the line
    when the pace of those minutes said fifteen. Replayed on three days of samples from both hosts, ten minutes and
    150 GB raise three episodes: that one, and two dips of a few minutes that came back by themselves."""
    window_s = DISK_FAST_WINDOW_S if window_s is None else window_s
    min_fall_gb = DISK_FAST_FALL_GB if min_fall_gb is None else min_fall_gb
    w = [(t, g) for t, g in samples if now - window_s <= t <= now]
    if len(w) < min_n or w[-1][0] - w[0][0] < window_s * min_span_frac:
        return None
    mt, mg = sum(t for t, _ in w) / len(w), sum(g for _, g in w) / len(w)
    den = sum((t - mt) ** 2 for t, _ in w)
    if not den:
        return None
    per_s = sum((t - mt) * (g - mg) for t, g in w) / den
    span = w[-1][0] - w[0][0]
    fall = -per_s * span
    if fall < min_fall_gb:
        return None
    return {"rate": per_s * 3600.0, "fall_gb": fall, "window_s": span}


def disk_samples(c, now, back_s=3600):
    """Each build host's free-disk samples from the recorder, oldest first. -> {host: [(t, GB)]}; {} when the store cannot be read."""
    by = collections.defaultdict(list)
    try:
        for t, subj, data in c.execute("SELECT t, subject, data FROM events WHERE kind='host.sample' AND t > ? ORDER BY t", (now - back_s,)):
            try:
                v = json.loads(data).get("disk_free_gb")
            except ValueError:
                continue
            if isinstance(v, (int, float)):
                by[subj].append((t, v))
    except sqlite3.Error:
        return {}
    return by


def disk_rates(c, now):
    """Each build host's free-disk rate from the recorder's own samples of the last hour. -> {host: GB an hour}."""
    return {h: r for h, r in ((h, disk_rate_of(v, now)) for h, v in disk_samples(c, now).items()) if r is not None}


def disk_falls(c, now):
    """Each build host that is in a fast fall right now (disk_fall_of). -> {host: {"rate", "fall_gb", "window_s"}}."""
    return {h: r for h, r in ((h, disk_fall_of(v, now)) for h, v in disk_samples(c, now, DISK_FAST_WINDOW_S + 60).items()) if r is not None}


def rule_disk(f):
    """A build host's disk is near the row guard's line (90% used, DISK_GUARD_GB free), by its level or by the time left
    at the last hour's rate, or by a fast fall over the last ten minutes (disk_fall_of). 8 Dec 2026: worker_a fell from 2,851 GB free to 1,281 in eight hours while this alert stood
    at 300 GB, below the line at which the guard was about to stop rows; lane 6 caught it, not the page.
    A warning under DISK_WARN_MIN minutes to the line or within DISK_WARN_ABOVE_GB of it; a page under DISK_PAGE_MIN
    minutes, within DISK_PAGE_ABOVE_GB, or past it."""
    out = []
    rates = f.get("disk_rate") or {}
    for h in f["hosts"]:
        free = h.get("disk_free_gb")
        if free is None or not host_expected(h["host"]):   # 15 Dec 2026: no disk to watch on a stopped host
            continue
        rate = rates.get(h["host"])
        above = free - DISK_GUARD_GB
        mins = above / (-rate) * 60 if (rate is not None and rate < -1 and above > 0) else None
        # a fast fall (the last ten minutes) raises a WARNING by itself, never a page: of three in three days two were dips
        # that came back within minutes. The page stays with the hour's rate and the level.
        fast = (f.get("disk_fall") or {}).get(h["host"])
        fmins = above / (-fast["rate"]) * 60 if (fast and fast["rate"] < -1 and above > 0) else None
        if above <= 0 or above < DISK_PAGE_ABOVE_GB or (mins is not None and mins < DISK_PAGE_MIN):
            sev = "page"
        elif above < DISK_WARN_ABOVE_GB or (mins is not None and mins < DISK_WARN_MIN) or (fmins is not None and fmins < DISK_WARN_MIN):
            sev = "warn"
        else:
            continue
        if rate is None:
            trend = "its rate over the last hour is not known"
        elif rate < -1:
            trend = f"it is filling at {-rate:.0f} GB an hour over the last hour"
        else:
            trend = "it is not falling over the last hour"
        left = (f"; at that rate it reaches the line in {dur(mins * 60)}" if mins is not None else "")
        if fmins is not None:
            left += (f". It is FALLING FAST: {fast['fall_gb']:.0f} GB lost in the last {fast['window_s'] / 60:.0f} minutes "
                     f"({-fast['rate'] / 60:.0f} GB a minute); at that pace it reaches the line in {dur(fmins * 60)}. Find the row that "
                     f"is writing (the rows started on that host just before the fall) before anything else")
        past = (f"It is already {-above:.0f} GB past the row guard's line: the guard is stopping rows. " if above <= 0 else "")
        out.append(Alert(f"DISK {h['host']}", sev,
                         f"Build host {h['host']} has {free:.0f} GB of disk free; {trend}{left}. {past}The row guard on the host "
                         f"stops rows at 90% used, about {DISK_GUARD_GB} GB free, and builds fail when the disk fills. Lane 6 "
                         f"reclaims idle slots; check the other host before sending rows to it (python3 train/bin/v3ctl.py status).",
                         {"disk_free_gb": free, "rate_gb_h": rate, "minutes_to_guard": mins,
                          "fast_rate_gb_h": fast["rate"] if fast else None, "fast_fall_gb": fast["fall_gb"] if fast else None,
                          "fast_minutes_to_guard": fmins}))
    return out


def rule_arm_stall(f):
    """Arm units are active, the oldest for a while, and no arm has started or ended for as long: they are waiting."""
    a = f.get("arms") or {}
    n, oldest, last = a.get("units"), a.get("oldest_unit_since"), a.get("last_activity")
    if not n or oldest is None:
        return []
    # only arms that are ready count: one that still waits for its rows launcher is not held up by the arms
    ready = a.get("running", 0) + a.get("at_lock", n)
    if not ready:
        return []
    waited = f["now"] - oldest
    quiet = waited if last is None else f["now"] - last
    stalled = min(waited, quiet)
    if stalled <= ARM_STALL_WARN_S:
        return []
    said = "no arm has written a line yet" if last is None else f"no arm has started or ended since {clock(last)} ({dur(quiet)} ago)"
    return [Alert("ARM-STALL", "page" if stalled > ARM_STALL_PAGE_S else "warn",
                  f"{a.get('at_lock', n)} check-arm unit(s) are waiting at the arm lock and {a.get('running', 0)} hold(s) it (an arm "
                  f"runs the checks a change's head needs before it can be signed; {a.get('for_rows', 0)} more still wait for their "
                  f"rows and are not counted), the oldest since {clock(oldest)} ({dur(waited)}), and {said}: the arm that holds "
                  f"the lock is slow or hung, or the arms wait on each other, and no change that needs an arm can be signed "
                  f"meanwhile. Read: systemctl --user list-units 'l6-arm*' "
                  f"and the newest arm log, {a.get('newest_log') or os.path.join(ARM_WORKER, 'run-*-par.log')}.",
                  {"units": n, "oldest_unit_since": oldest, "newest_unit_since": a.get("newest_unit_since"),
                   "last_activity": last, "stalled_s": stalled, "newest_log": a.get("newest_log")})]


def rowenv_verdict(f, host):
    """Pure: one host's row-environment report judged against the deny list (train/lib/envdeny.py).
    -> {"state": "none" (no report yet) | "error" | "old" | "ok", "t", "viol", "info", "rep"}"""
    r = (f.get("rowenv") or {}).get(host)
    if not isinstance(r, dict) or not r.get("t"):
        return {"state": "none", "t": None, "viol": [], "info": [], "rep": {}}
    out = {"state": "ok", "t": r["t"], "viol": [], "info": [], "rep": r}
    if r.get("error") or not isinstance(r.get("names"), dict):
        out["state"] = "error"
    elif f["now"] - r["t"] > ROWENV_STALE_S:
        out["state"] = "old"
    else:
        out["viol"], out["info"] = E.judge(r["names"], r.get("values"), f.get("rowenv_policy") or E.load_policy(""), r)
    return out


def rule_row_env(f):
    """A deny-listed variable in what a row inherits from the build host (a start-up file, the launching session): the
    signer reads a row's own text and cannot see it. Names only; see train/host/rowscan.py for what the host report can
    and cannot see. Silent until a host has reported."""
    out = []
    source = (f.get("rowenv_policy") or {}).get("source", "built-in list")
    for host in sorted(f.get("rowenv") or {}):
        v = rowenv_verdict(f, host)
        if v["state"] != "ok" or not v["viol"]:
            continue
        names = list(collections.OrderedDict((x[0], 1) for x in v["viol"]))
        shown = [x for x in v["viol"] if x[0] in names[:ROWENV_MAX_NAMES]]
        more = f" and {len(names) - ROWENV_MAX_NAMES} more" if len(names) > ROWENV_MAX_NAMES else ""
        out.append(Alert(f"ROW-ENV {host}", "page",
                         f"A variable that weakens a gate is set in build host {host}'s own environment "
                         f"({', '.join(names[:ROWENV_MAX_NAMES])}{more}); rows there are not trustworthy until it is removed. "
                         + " ".join(f"{n} is in the {where}: {why}." for n, where, why in shown)
                         + f" Checked {clock(v['t'])} against the signer's deny list ({source}); names only, never values. "
                           f"Read on {host}: the file named, or /proc/<pid>/environ of a row's `bash <tag>.sh` process."
                         + (" For PATH the folder itself is not sent: read the line on the host; if it is a toolchain the builds "
                            "need, add the folder to ENV_STD_PATH in train/host/rowscan.py (a reviewed change), else remove the line."
                            if "PATH" in names[:ROWENV_MAX_NAMES] else ""),
                         {"host": host, "names": names[:ROWENV_MAX_NAMES], "violations": [list(x) for x in shown],
                          "names_total": len(names), "checked_t": v["t"], "policy": source,
                          "rows_sampled": v["rep"].get("rows_sampled")}))
    return out


SIGNER_LOG = os.path.join(T.STAGE89, "autosign-timer.log")
_ROUND_READY = re.compile(r"^== (\S+Z) round (\d+) ready")
_ROUND_DONE = re.compile(r"^== round (\d+) done in (\d+) s")
_ROUND_CUT = re.compile(r"ROUND-TIMEOUT judged (\d+) of (\d+)")


def signer_rounds(lines):
    """The signer's finished rounds found in the given log lines, oldest first: number, seconds, how many changes it
    printed a verdict for (lines "#<number> ..."), and the "judged N of M" of a ROUND-TIMEOUT line if it was cut."""
    out, cur = [], None
    for line in lines:
        m = _ROUND_READY.match(line)
        if m:
            cur = {"n": int(m.group(2)), "at": m.group(1), "verdicts": 0, "cut": None}
            continue
        if cur is None:
            continue
        m = _ROUND_DONE.match(line)
        if m:
            if int(m.group(1)) == cur["n"]:
                cur["secs"] = int(m.group(2))
                out.append(cur)
            cur = None
            continue
        if re.match(r"^#\d+ ", line):
            cur["verdicts"] += 1
        m = _ROUND_CUT.search(line)
        if m:
            cur["cut"] = (int(m.group(1)), int(m.group(2)))
    return out


def rule_signer_round(f):
    """A signer round that judged nothing, or was cut by its time limit (observer, 6 Dec: rounds 160 and 161 ran to the
    1500 s limit and printed no verdict; the status page said nothing for that hour)."""
    rounds = f.get("signer_rounds") or []
    if not rounds:
        return []
    last = rounds[-1]
    empty = [r for r in rounds[-3:] if r["verdicts"] == 0]
    if last["verdicts"] == 0:
        return [Alert("SIGNER-ROUND-EMPTY", "page",
                      f"The signer's last finished round ({last['n']}, started {last['at']}, {dur(last['secs'])}) printed no verdict for "
                      f"any change{' (' + str(len(empty)) + ' of the last 3 rounds did the same)' if len(empty) > 1 else ''}: nothing can be "
                      f"signed until a round completes. Read {SIGNER_LOG} for that round (lane 9 owns the signer).",
                      {"round": last["n"], "secs": last["secs"]})]
    if last["cut"]:
        return [Alert("SIGNER-ROUND-CUT", "warn",
                      f"The signer's last finished round ({last['n']}) was cut by its time limit: it judged {last['cut'][0]} of "
                      f"{last['cut'][1]} changes; the rest wait for the next round.", {"round": last["n"], "judged": last["cut"]})]
    return []


# NOTHING RUNNING, NOTHING PLACED (the observer, 18 Dec 2026 08:01 AEDT). Measured by the optimiser over the 24 h to
# 20:52Z 17 Dec: 52 ready heads sat 10 min or more refused by the signer with nothing running at that head, 68 h in all,
# on no page; AUTOONE-UNPLACEABLE.log held 1 of them. Report only: it never places a row or changes a verdict.
AUTOONE_LOG = os.path.join(T.RR, "auto-one.log")
DEAD_END_S = 1800             # 30 min of refusals with nothing running; replayed on 17 Dec: about 12 launcher heads a day
DEAD_END_SHOW = 8
_DE_HEAD = re.compile(r"^#(\d+) ([0-9a-f]{8}) base=(\S+) (\S+)")
_DE_REASON = re.compile(r"^\s+([A-Z]|NXONLY): (.*)")   # a verdict reason; THREE-CHECKS, GATE-AT-CUT and the like are notes
_DE_RUNNING = re.compile(r"^R: still running")
_DE_OWNER = re.compile(r"^(R: T:\S+ newest rc=[1-9]|B: |P: |A: arm bad )")
_DE_LAUNCH = re.compile(r"^(T: |G: |NXONLY: |A: no arm result|A: arm CB |R: no job log|R: \S+ ended DETACHED-END)")
_DE_AUTOONE = re.compile(r"^(\S+Z) (NOTE|SKIP|AUTOONE-UNPLACEABLE) #(\d+) ([0-9a-f]{8}):? (.*)")


def _utc_epoch(s):
    try:
        return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return None


# A reader test added on main after the change's base (the observer via the XO, 23 Dec 2026: #88607 and #88779, ab65612d added
# refused_screens_are_real_labels.rs): the signer's line is "... names <crate>:<test>, which has no test target at this head".
_DE_MAIN_TEST = re.compile(r"names ([A-Za-z0-9_-]+):([A-Za-z0-9_]+), which has no test target at this head")
PRODUCT_CLONE = os.environ.get("TRAIN_PRODUCT_CLONE", "/home/reviewer/src/sample_project6")
_MAIN_ADDED = {}


def main_added_test(crate, test, clone=None):
    """The main commit that added <crate>'s tests/<test>.rs, from the product clone's origin/main (read-only git log):
    (sha8, path) or None. Cached per process; a git fault is None."""
    k = (crate, test)
    if k not in _MAIN_ADDED:
        try:
            out = subprocess.run(["git", "-C", clone or PRODUCT_CLONE, "log", "origin/main", "--diff-filter=A", "--format=%h",
                                  "--name-only", "-1", "--", f"*/{crate}/tests/{test}.rs"],
                                 capture_output=True, text=True, timeout=15).stdout.split()
            _MAIN_ADDED[k] = (out[0][:8], out[1]) if len(out) >= 2 else None
        except (OSError, subprocess.SubprocessError):
            return None
    return _MAIN_ADDED[k]


def pr_owner_lanes(cache_dir=None):
    """{pr: 'L<n>'} from the live page's GitHub cache (pr-changes.json, the first lane its description names), or {}."""
    try:
        d = json.load(open(os.path.join(cache_dir or os.environ.get("TRAIN_V3_CACHE", T.STATE), "pr-changes.json")))
    except (OSError, ValueError):
        return {}
    out, ps = {}, (d.get("p") if isinstance(d, dict) else None) or {}
    for n, v in ps.items():
        m = re.search(r"\bL([0-9]{1,2})\b|\b[Ll]ane ?([0-9]{1,2})\b", (v or {}).get("b") or "")
        if m and n.isdigit():
            out[int(n)] = "L" + (m.group(1) or m.group(2))
    return out


def signer_verdicts(lines):
    """Pure. The signer's FINISHED rounds in the given log lines, oldest first: [(t, {pr: (h8, verdict, [reason lines])})].
    A reason line is an indented "<CODE>: ..." line under the change's "#<pr> <h8> base=<b> <verdict>" line; the "S:"
    line of an unchanged-skip is left out (the reasons it repeats follow it)."""
    out, cur, at, pr = [], None, None, None
    for line in lines:
        m = _ROUND_READY.match(line)
        if m:
            cur, at, pr = {}, _utc_epoch(m.group(1)), None
            continue
        if cur is None:
            continue
        m = _ROUND_DONE.match(line)
        if m:
            if at is not None:
                out.append((at, cur))
            cur, pr = None, None
            continue
        m = _DE_HEAD.match(line)
        if m:
            pr = int(m.group(1))
            cur[pr] = (m.group(2), m.group(4), [])
            continue
        m = _DE_REASON.match(line)
        if m and pr is not None and m.group(1) != "S":
            cur[pr][2].append(f"{m.group(1)}: {m.group(2)}")
    return out


def dead_end_class(reasons):
    """Pure. owner (a red, the merge bar or GENPAGES: the change's owner acts), launcher (a row the launcher places is
    missing), review (only L9's review verdict), other."""
    if any(_DE_OWNER.match(r) for r in reasons):
        return "owner"
    if any(_DE_LAUNCH.match(r) for r in reasons):
        return "launcher"
    if reasons and all(r.startswith("V: ") for r in reasons):
        return "review"
    return "other"


def dead_end_heads(rounds, now, autoone_lines=(), heads=None, held=()):
    """Pure. Ready heads the signer has refused in every finished round for at least DEAD_END_S with no row running or
    queued at that head (no "R: still running" reason), the newest round no older than REFUSAL_LIVE_S. A change held by a
    label, or one auto-one last saw CONFLICTING, is left out (its owner or a rebase moves it, not a row).
    -> [{pr, h8, secs, at_least, cls, reason, push_age}], longest first. at_least: the run reaches the oldest round read.
    `heads` {pr: (head40, head_since)} gives the age since the push when the head is the one judged."""
    if not rounds or now - rounds[-1][0] > REFUSAL_LIVE_S:
        return []
    notes = {}   # (pr, h8) -> auto-one's lines for the head, oldest first: "not placeable here" notes, skips, UNPLACEABLE
    for line in autoone_lines:
        m = _DE_AUTOONE.match(line)
        if m and (m.group(2) != "NOTE" or "not placeable here" in m.group(5)):
            notes.setdefault((int(m.group(3)), m.group(4)), []).append(m.group(5).strip().replace("not placeable here: ", ""))
    out, held = [], set(held)
    for pr, (h8, verdict, reasons) in rounds[-1][1].items():
        if verdict != "REFUSE" or pr in held or any(_DE_RUNNING.match(r) for r in reasons):
            continue
        i = len(rounds) - 1
        while i > 0:
            v = rounds[i - 1][1].get(pr)
            if not v or v[0] != h8 or v[1] != "REFUSE" or any(_DE_RUNNING.match(r) for r in v[2]):
                break
            i -= 1
        secs = rounds[-1][0] - rounds[i][0]
        hn = notes.get((pr, h8), [])
        if secs < DEAD_END_S or (hn and "CONFLICTING" in hn[-1]):
            continue
        cls, hd = dead_end_class(reasons), (heads or {}).get(pr)
        rx = {"owner": _DE_OWNER, "launcher": _DE_LAUNCH}.get(cls)
        # the reason that makes the class: auto-one's own word on it when it gave one, else the signer's
        why = ([n for n in hn if rx and rx.match(n)][-1:] or [r for r in reasons if rx and rx.match(r)][:1]
               or hn[-1:] or reasons[:1] or ["no reason printed"])[0]
        mt = next((m.groups() for m in (_DE_MAIN_TEST.search(r) for r in reasons + hn) if m), None)
        out.append({"pr": pr, "h8": h8, "secs": secs, "at_least": i == 0, "cls": cls, "reason": one_line(why, 160), "main_test": mt,
                    "push_age": now - hd[1] if hd and hd[0] and hd[1] and hd[0].startswith(h8) else None})
    out.sort(key=lambda d: -d["secs"])
    return out


def rule_nothing_placed(f):
    """A warning per launcher-class dead end (a row the launcher places is missing and none is placed); one info line
    listing the owner, review and other classes. Report only (the observer, 18 Dec 2026)."""
    des = f.get("dead_ends") or []
    hold_files = set(f.get("pr_holds") or [])

    def say(d):
        return (f"#{d['pr']} {d['h8']}: {'over ' if d['at_least'] else ''}{dur(d['secs'])} refused with nothing running"
                + (f", pushed {dur(d['push_age'])} ago" if d.get("push_age") is not None else "")
                + f" ({d['cls']}: {d['reason']})"
                + (f"; rr/HOLD-{d['pr']}.txt exists, so auto-arm skips its arm: remove the file to let it arm" if d["pr"] in hold_files else ""))
    def needs_main(d):
        crate, test = d["main_test"]
        at = d.get("main_added")
        return (f"NEEDS MAIN MERGED IN: #{d['pr']} {d['h8']}: the test it must run, {crate}:{test}, was added on main"
                + (f" at {at[0]} ({at[1]})" if at else "") + f", after this change's base, so no row at this head can run it. "
                f"{('Its owner, ' + d['owner'] + ',') if d.get('owner') else 'Its owner'} merges main in (or rebases); then the "
                f"launcher places the row. Refused with nothing running for {'over ' if d['at_least'] else ''}{dur(d['secs'])}.")
    out = [Alert(f"NOTHING-PLACED #{d['pr']}", "warn", needs_main(d),
                 {"pr": d["pr"], "h8": d["h8"], "secs": d["secs"], "cls": d["cls"], "needs_main": True})
           for d in des if d.get("main_test")]
    des = [d for d in des if not d.get("main_test")]
    out += [Alert(f"NOTHING-PLACED #{d['pr']}", "warn",
                 "NOTHING RUNNING, NOTHING PLACED: " + say(d) + ". The signer wants a row the launcher places and auto-one "
                 f"has placed none at this head. Lane 6 owns auto-one ({AUTOONE_LOG}); the signer's reasons: {SIGNER_LOG}.",
                 {"pr": d["pr"], "h8": d["h8"], "secs": d["secs"], "cls": d["cls"]})
           for d in des if d["cls"] == "launcher"]
    rest = [d for d in des if d["cls"] != "launcher"]
    if rest:
        out.append(Alert("NOTHING-RUNNING-OWNER", "info",
                         f"{len(rest)} ready change(s) refused with nothing running, for their owner or L9's review (no row "
                         "would move them): " + "; ".join(say(d) for d in rest[:DEAD_END_SHOW]) + ". The XO chases these.",
                         {"prs": [d["pr"] for d in rest]}))
    return out


def rule_over_budget(f):
    """Open changes with more row launches than the budget. Information only: a cap needs the operator's ruling."""
    ob = f.get("over_budget") or []
    if not ob:
        return []
    return [Alert("CHANGE-OVER-BUDGET", "info",
                  f"{len(ob)} open change(s) have had more than {LAUNCH_BUDGET} row launches: "
                  + ", ".join(f"#{r['pr']} {r['launches']} launches over {r['heads']} commit(s)" for r in ob[:6])
                  + ". Each new commit on a change relaunches its checks; nothing caps this.", {"n": len(ob)})]


def rule_sched(f):
    """The v3 scheduling engine: stalled, switched itself off, running without its guard, or differing in shadow."""
    s, now, out = f.get("sched") or {}, f["now"], []
    if s.get("mode") == "v3":
        why = SS.stalled(s, f["hosts"], f.get("picker_waiting"), now, stall_s=SCHED_STALL_WARN_S)
        if why:
            out.append(Alert("SCHED-V3-STALL", "page",
                             f"The new scheduler has stopped starting rows: {why}. The guard sets it aside by itself after "
                             f"{dur(SCHED_STALL_TRIP_S)} of this; to do it now: mv {T.RR}/SCHED-V3-ON {T.RR}/SCHED-V3-ON.tripped-by-hand "
                             f"(the old picker then decides again, nothing else changes).", {"why": why}))
        if f.get("sched_guard_up") is False:
            out.append(Alert("SCHED-GUARD-DOWN", "page",
                             "The new scheduler is deciding row starts but its stall guard (unit train-sched-guard) is not running: "
                             "start it (systemctl --user start train-sched-guard) or set the scheduler aside.", {}))
    t = s.get("tripped")
    if s.get("mode") != "v3" and t and now - t[0] <= SCHED_TRIPPED_SHOW_S:
        out.append(Alert("SCHED-V3-TRIPPED", "warn",
                         f"The new scheduler switched itself off at {clock(t[0])} and the old picker is deciding row starts; nothing is "
                         f"stopped. Last reason: {one_line(s.get('fallback_last') or 'not recorded', 200)}. To switch it on again after "
                         f"reading why: mv {T.RR}/{t[1]} {T.RR}/SCHED-V3-ON."
                         + (" This reason (\"is not one this picker gives to this call\") can also come from a control file changing "
                            "in the instant between the scheduler's choice and the picker's own list of allowed slots (rr/SLOTPICK-AVOID, "
                            "rr/SLOTPICK-AVOID-DB.d/*, rr/SLOT-EXCLUSIVE): if one of those was written within a few seconds of the time "
                            "above, putting the flag back may be all it needs; if not, it is a fault to read before re-arming."
                            if "is not one this picker gives" in (s.get('fallback_last') or '') else ""), {"file": t[1]}))
    if s.get("shadow_diff"):
        out.append(Alert("SCHED-V3-SHADOW-DIFF", "info",
                         f"Shadow run: the new scheduler would have answered differently from the live picker in {s['shadow_diff']} of "
                         f"{s['shadow_n']} sampled calls in the last hour (python3 train/bin/v3ctl.py shadow 1 lists them).",
                         {"n": s.get("shadow_n"), "diff": s.get("shadow_diff")}))
    return out


def rule_sched_security(f):
    """A scheduled security row whose step could not look (rc 2, NO DATA) or is red. Nobody graded the nightly deny+audit row:
    T:cargo-audit-backend ended rc 2 (NO DATA) night after night and the row's own rc stayed 0 (P2
    scheduled-security-row-no-data-graded-fine, the observer, 20 Dec 2026). A security check that did not look is not a pass."""
    out = []
    for r in f.get("sched_security") or []:
        try:
            steps = json.loads(r.get("steps") or "[]")
        except ValueError:
            steps = []
        nd = [s[1] for s in steps if isinstance(s, list) and len(s) >= 2 and s[0] == 2]
        red = [s[1] for s in steps if isinstance(s, list) and len(s) >= 2 and s[0] not in (0, 2)]
        if not (nd or red):
            continue
        parts = ([f"could not look (NO DATA, rc 2): {', '.join(nd)}"] if nd else []) + ([f"red: {', '.join(red)}"] if red else [])
        out.append(Alert(f"SECURITY-SCHED-COULD-NOT-LOOK {r['tag'].split('-')[0]}", "warn",
                         f"The scheduled security row {r['tag']} (ended {clock(r['ended_at'])}) did not pass every check: "
                         + "; ".join(parts) + ". A NO DATA security step is COULD-NOT-LOOK, never a pass, whatever the row's own "
                         "rc says. Lane 6 owns the row (rr/lintcut/sched-deny-audit.sh); its log names why the step had no data.",
                         {"tag": r["tag"], "no_data": nd, "red": red}))
    return out


def mem_facts(now, path=None):
    """worker_b's HOST memory lines from the load sampler's memory log, last 70 minutes: [(t, avail_eff_g, oom_kill)]."""
    out = []
    try:
        with open(path or MEM_SAMPLES, "rb") as fh:
            fh.seek(0, 2); fh.seek(max(0, fh.tell() - 8 * 1024 * 1024))
            for raw in fh.read().decode("utf-8", "replace").splitlines():
                if " worker_b HOST " not in raw:
                    continue
                try:
                    t = calendar.timegm(time.strptime(raw[:20], "%Y-%m-%dT%H:%M:%SZ"))
                except ValueError:
                    continue
                if t < now - 4200:
                    continue
                d = dict(re.findall(r"(\w+)=(-?[\d.]+)", raw))
                if "avail_eff_g" in d and "oom_kill" in d:
                    out.append((t, float(d["avail_eff_g"]), int(float(d["oom_kill"]))))
    except OSError:
        return None
    return out


def oom_own_units(m, now, run=None):
    """When the kill counter rose in the last hour: the times at which a unit of the memory test (sampleci-over-memory-*) was ended by a
    memory kill, from the build machine's own journal. [] when nothing rose (no call is made); None when the journal could not be read:
    then every kill counts."""
    ks = [k for t, _, k in m or [] if now - t <= 3600]
    if not any(b > a for a, b in zip(ks, ks[1:])):
        return []
    rc, out, _ = (run or T.run)(["bash", BUILD_HOST_SH, "worker_b", "run",
                                 "journalctl --user --since '-75 min' --no-pager -o short-unix && echo OOM-READ-OK"], timeout=25)
    if rc != 0 or "OOM-READ-OK" not in out:
        return None
    return [float(x) for x in re.findall(r"^(\d+\.\d+) \S+ systemd\[\d+\]: sampleci-over-memory-\S+\.service: Failed with result 'oom-kill'\.", out, re.M)]


def rule_memory_brake(f):
    """The slot trial's brake (the observer, 20 Dec 2026 10:25 AEDT: slots 17 -> 19 -> 21 on worker_b): a memory kill in the
    last hour (oom_kill rose), or effective free memory (avail_eff_g, after the floor and the shm reserve) at 0 on every
    sample for MEM_ZERO_S running. Either one: lane 6 puts the slots back to the previous count."""
    m, now = f.get("mem"), f["now"]
    if not m:
        return []
    out = []
    # kills = the RISES between consecutive samples. A counter that goes DOWN is a reboot, not kills (20 Dec 2026: the resize
    # reboot took oom_kill 10 -> 0 and the old max-min reading called it 10 kills for an hour).
    hour = [(t, k) for t, _, k in m if now - t <= 3600]
    ks = [k for _, k in hour]
    # Not counted (the observer, 27 Dec 2026): a kill in a unit of the memory test, sampleci-over-memory-*, which fills its own memory on
    # purpose. One kill a unit at most, and only in the sample gap the unit's own journal line falls in; every other kill counts as before.
    own, rises, spared = sorted(f.get("oom_own") or []), 0, 0
    for (t0, a), (t1, b) in zip(hour, hour[1:]):
        if b <= a:
            continue
        mine = [u for u in own if t0 - 5 < u <= t1 + 5][:b - a]
        for u in mine:
            own.remove(u)
        spared += len(mine)
        rises += b - a - len(mine)
    if spared:
        out.append(Alert("MEMORY-BRAKE own-test", "info",
                         f"{spared} kill{'' if spared == 1 else 's'} in the memory test's own units, not counted "
                         "(sampleci-over-memory-*; the test fills its own memory on purpose).", {"spared": spared}))
    if rises:
        out.append(Alert("MEMORY-BRAKE oom", "warn",
                         f"worker_b had {rises} memory kill(s) in the last hour (oom_kill rose by {rises}; now {ks[-1]}). "
                         "The slot trial's brake: lane 6 puts worker_b's slots back to the previous count (rr/SLOTS-RETIRED) and the "
                         "killed row is read before it is called a test failure.", {"rises": rises, "now": ks[-1]}))
    recent = [(t, e) for t, e, _ in m if now - t <= MEM_ZERO_S]
    if recent and len(recent) >= MEM_ZERO_S // 60 and all(e <= 0 for _, e in recent) and m[0][0] <= now - MEM_ZERO_S:
        out.append(Alert("MEMORY-BRAKE zero", "warn",
                         f"worker_b's effective free memory has been 0 on every sample for {dur(MEM_ZERO_S)} ({len(recent)} samples). "
                         "The slot trial's brake: lane 6 puts worker_b's slots back to the previous count (rr/SLOTS-RETIRED).",
                         {"samples": len(recent)}))
    return out


def pairwatch_reds(now, path=None):
    """The pair watch's reds (train/bin/pairwatch.py): [(time of the failure, tag, line, how it ended, row it last failed in, gone, rows
    that could not prove it since)]. How it ended starts with CURED (a row proved it) or CLOSED (a person's word).
    A red whose line names its failed tests ("| failed ") stays until a later line of the watch says CURED or CLOSED: the watch writes
    CURED only for a row that ran those tests. STILL-RED moves its time to the later failure. An older line has no such record and
    keeps the rule it was written under: shown PAIR_RED_SHOW_S, cured when later GREEN rows ran every merge of it."""
    reds, green = {}, []
    merges = lambda raw: set(re.findall(r"#\d+", (re.search(r"\| merges ([^|]*)", raw) or [""] * 2)[1]))
    try:
        for raw in open(path or PAIRWATCH_RESULTS, errors="replace"):
            m = re.match(r"^(\S+Z) (?:RESULT (\S+) \S+ (RED|GREEN)|(CURED|STILL-RED|NOT-PROVED|CLOSED|GONE) (\S+)(?: (?:by|in) (\S+))?)", raw)
            if not m:
                continue
            try:
                t = calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%SZ"))
            except ValueError:
                continue
            if m.group(3) == "GREEN":
                green.append((t, m.group(2), merges(raw)))
            elif m.group(3) == "RED":
                reds[m.group(2)] = {"t": t, "line": raw.strip(), "named": " | failed " in raw, "cured": None, "again": None, "gone": None, "unproved": []}
            elif m.group(5) in reds:
                r = reds[m.group(5)]
                if m.group(4) == "STILL-RED":
                    r.update(t=t, again=(m.group(6), raw.strip().split(": ", 1)[-1]), unproved=[])
                elif m.group(4) == "NOT-PROVED":
                    r["unproved"].append(m.group(6))
                elif m.group(4) == "GONE":
                    r["gone"] = raw.strip().split(": ", 1)[-1]
                else:                          # CURED only when a row proved it; a person's CLOSED says so
                    r.update(end=t, cured=raw.strip().split(" ", 1)[1] if m.group(4) == "CURED" else
                             f"CLOSED by hand: {raw.strip().split(' by hand: ', 1)[-1]}")
    except OSError:
        return None
    def cure(t, line):
        want, by = merges(line), [(g, prs) for gt, g, prs in green if gt > t and prs & merges(line)]
        return " and ".join(g for g, _ in by) if want and want <= set().union(*(prs for _, prs in by)) else None
    out = []
    for tag, r in reds.items():
        if r["named"]:
            if not r["cured"] or now - r["end"] <= PAIR_RED_SHOW_S:
                out.append((r["t"], tag, r["line"], r["cured"], r["again"], r["gone"], r["unproved"]))
        elif 0 <= now - r["t"] <= PAIR_RED_SHOW_S:
            by = cure(r["t"], r["line"])
            out.append((r["t"], tag, r["line"], by and f"CURED: every merge of this red has since passed in pair row {by}", None, None, []))
    return out


def pairwatch_notrun(now, path=None):
    """The pair watch's rows that ended NOT-RUN in the last PAIR_RED_SHOW_S: [(time, tag, what the line says)]. No green and no red: a test
    file held no test as built, or the row was stopped. The observer, 25 Dec 2026: a result nobody is told of is how pwdo stood GREEN."""
    out = []
    try:
        for raw in open(path or PAIRWATCH_RESULTS, errors="replace"):
            m = re.match(r"^(\S+Z) RESULT (\S+) \S+ (NOT-RUN .*)", raw)
            if m:
                try:
                    t = calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%SZ"))
                except ValueError:
                    continue
                if 0 <= now - t <= PAIR_RED_SHOW_S:
                    out.append((t, m.group(2), m.group(3).split(" | pairs ")[0].strip()))
    except OSError:
        return None
    return out


def rule_pair_notrun(f):
    """One warn per pair-watch row that ended NOT-RUN, on the page as long as an old RED line is."""
    return [Alert(f"PAIR-NOT-RUN {tag}", "warn", f"The post-merge pair row {tag} of {clock(t)} did not test all it was asked to: {what[:400]}. "
                  "The test file's owner looks at its feature switch; a stopped row is run again.", {"tag": tag}) for t, tag, what in (f.get("pair_notrun") or [])]


def rule_pair_red(f):
    """One warn per pair-watch RED (the observer, 20 Dec 2026 18:59 AEDT: pwao-ceaaa03b's red at 14:29 AEDT went unread about
    four and a half hours because its reds needed a session awake to be relayed). The XO owns a red on main. A red that failed again
    on a later main is a new alert, so its age is the age of that failure (the observer, 25 Dec 2026)."""
    out = []
    for t, tag, line, cured, again, gone, unproved in (f.get("pair_reds") or []):
        what = line.split(" RESULT ", 1)[1]
        if cured:
            out.append(Alert(f"PAIR-RED {tag}", "info", f"{cured[:300]}. The red was: {what[:300]}", {"tag": tag, "cured_by": cured}))
            continue
        opt = tag.startswith("mo")      # the optional hourly run, not the pair watch
        msg = f"{'The optional run of all sampleci-mcp and sampleci-agent tests' if opt else 'The post-merge pair watch'} found a red on main at {clock(t)}: {what[:400]}. "
        if again:
            msg = f"Still red on a later main at {clock(t)}, in {again[0]}: {again[1][:300]}. First seen: {what[:300]}. "
        if gone:
            msg += f"No row can prove it, because its test is not on main as it was ({gone[:200]}): a person closes it (pairwatch.py close {tag} <why>). "
        if unproved:
            msg += (f"{len(unproved)} row{'s' * (len(unproved) > 1)} could not prove it: the failed test did not run in {'them' if len(unproved) > 1 else 'it'} "
                    f"(last: {unproved[-1]}). If the test was renamed or removed, close it by hand with a reason (pairwatch.py close {tag} <why>). ")
        out.append(Alert(f"PAIR-RED {tag}" + (f" again in {again[0]}" if again else ""), "warn", msg + (("One of the merges named broke it; " if "| merges #" in line else "It names no merge, so no lane is blamed; ") if opt else "A pair of merges that share Rust files "
                         "failed together; ") + "the XO names an owner (a main red) after reading the names in the gate log the line points to.",
                         {"tag": tag}))
    return out


# (rule, alert-id prefix, reads the state store's host/row tables)
LAUNCH_BUDGET = 40    # row launches per change: the first white paper's 90th percentile

RULES = (
    (rule_over_budget, "CHANGE-OVER-BUDGET", True),
    (rule_full_runs, "FULL-RUN-", False),
    (rule_inert_hold_file, "HOLD-FILE-HOLDS-NOTHING", True),
    (rule_loop_down, "LOOP-DOWN ", False),
    (rule_loop_stopped_on_purpose, "LOOP-STOPPED-ON-PURPOSE ", False),
    (rule_loop_silent, "LOOP-SILENT ", False),
    (rule_runner_stop_file, "RUNNER-STOP-FILE", False),
    (rule_rust_overlap, "RUST-OVERLAP-", False),     # optimiser 17 Dec (observer): fail-open notice and brake
    (rule_hold_file, "HOLD-FILE ", False),
    (rule_window_priority, "WINDOW-PRIORITY-", False),
    (rule_review_verdict_file, "REVIEW-VERDICT-FILE-", False),   # optimiser 16 Dec (observer): L9's verdict file and wait list
    (rule_review_verdict_wait, "REVIEW-VERDICT-WAIT #", True),   # L6 15 Dec: chat window priority file (stale = page)
    (rule_signed_not_merging, "SIGNED-NOT-MERGING ", False),
    (rule_merges_stopped, "MERGES-STOPPED ", False),   # optimiser 24 Dec (observer): several changes refused, no merge between
    (rule_union_not_launched, "UNION-NOT-LAUNCHED ", False),
    (rule_refused_same, "REFUSED-SAME-REASON ", False),
    (rule_stale_hold, "STALE-HOLD ", False),
    (rule_head_rule_slow_decision, "HEAD-RULE-", False),
    (rule_rule_watch_dead, "RULE-WATCH-DEAD ", False),
    (rule_model_check, "MODEL-CHECK-", False),   # optimiser 27 Dec (observer)
    (rule_rows_dropped_and_owed, "ROWS-DROPPED-AND-OWED", False),
    (rule_row_not_launched, "ROW-NOT-LAUNCHED ", False),
    (rule_placements_unread, "PLACEMENTS-UNREAD", False),
    (rule_row_launched_repeatedly, "ROW-LAUNCHED-REPEATEDLY ", False),
    (rule_pacing_aside, "PACING-FILE-SET-ASIDE ", False),
    (rule_wholecrate_list, "WHOLECRATE-LIST-STALE", False),
    (rule_rows_waiting_beside_empty_slots, "ROWS-WAITING-BESIDE-EMPTY-SLOTS", True),
    (rule_launches_waiting_at_picker, "LAUNCHES-WAITING-AT-PICKER", True),
    (rule_release_wrong_class, "RELEASE-ROW-WRONG-CLASS", False),
    (rule_headcache_stale, "HEADCACHE-STALE", False),
    (rule_release_pr_conflict, "RELEASE-PR-CONFLICT ", False),
    (rule_live_signs_stale, "LIVE-SIGNS-STALE", False),
    (rule_host_empty, "HOST-EMPTY ", True),
    (rule_host_unreachable, "HOST-UNREACHABLE ", True),
    (rule_capacity, "CAPACITY", True),
    (rule_drift, "DRIFT", False),
    (rule_recorder_skipped, "RECORDER-SKIPPED", False),
    (rule_guest_waiting, "GUEST-", True),              # GUEST-WAITING and GUEST-NOTHING-RUNNABLE
    (rule_guest_row_unseen, "GUEST-ROW-UNSEEN", True),
    (rule_load_sampler, "LOAD-SAMPLER-SILENT", False),
    (rule_timers, "TIMER-STOPPED ", False),
    (rule_github_quota, "GITHUB-QUOTA", False),
    (rule_frozen_row, "FROZEN-ROW ", True),
    (rule_disk, "DISK ", True),
    (rule_arm_stall, "ARM-STALL", False),
    (rule_row_env, "ROW-ENV ", True),
    (rule_hung_row, "HUNG-ROW ", True),
    (rule_sched, "SCHED-", True),
    (rule_signer_round, "SIGNER-ROUND-", False),
    (rule_nothing_placed, "NOTHING-", True),
    (rule_sched_security, "SECURITY-SCHED-", True),
    (rule_memory_brake, "MEMORY-BRAKE", False),
    (rule_pair_notrun, "PAIR-NOT-RUN ", False),
    (rule_pair_red, "PAIR-RED ", False),                  # optimiser 20 Dec (observer YES): a pair-watch RED needs no session           # optimiser 20 Dec (observer): the slot trial's brake       # optimiser 20 Dec (observer P2): NO DATA on a scheduled security row              # optimiser 18 Dec (observer): ready heads with nothing running or placed
)


def evaluate(f):
    """Run every rule. -> (alerts, blind prefixes). While evlog is not writing, the rules over its tables are skipped and
    their open alerts are held, not cleared: LOOP-DOWN train-evlog is the one page for that cause."""
    alerts, blind = [], []
    for rule, prefix, needs_store in RULES:
        if needs_store and f["store_stale"]:
            blind.append(prefix)
            continue
        try:
            alerts.extend(rule(f))
        except Exception as e:   # noqa: BLE001  a broken rule must show, and must not take the others down
            blind.append(prefix)
            alerts.append(Alert(f"WATCHDOG-RULE-ERROR {rule.__name__}", "warn",
                                f"The watchdog's own rule {rule.__name__} failed ({type(e).__name__}: {e}); that check is not running.",
                                {"where": traceback.format_exc().strip().splitlines()[-2][:160]}))
    stopped = {a.id.split(" ", 1)[1] for a in alerts if a.id.startswith("LOOP-STOPPED-ON-PURPOSE ")}
    # a deliberate stop is the more exact report of the same down loop: one page, not two
    alerts = [a for a in alerts if not (a.id.startswith("LOOP-DOWN ") and a.id.split(" ", 1)[1] in stopped)]
    return alerts, tuple(blind)


# ---------------------------------------------------------------- alert state

def transition(open_prev, alerts, now, blind=()):
    """Pure. -> (open_now, raised [(Alert, previous severity or None)], cleared [(id, record, stood seconds)])"""
    cur = collections.OrderedDict((a.id, a) for a in alerts)
    open_now, raised, cleared = {}, [], []
    for aid, a in cur.items():
        p = open_prev.get(aid)
        open_now[aid] = {"since": p["since"] if p else now, "severity": a.severity, "message": a.message}
        if p is None:
            raised.append((a, None))
        elif p.get("severity") != a.severity:   # e.g. a hold file passing 60 min: say so once, under the same id
            raised.append((a, p.get("severity")))
    for aid, p in open_prev.items():
        if aid in cur:
            continue
        if blind and aid.startswith(blind):
            open_now[aid] = p   # could not look this pass: not the same as cleared
            continue
        cleared.append((aid, p, now - p["since"]))
    return open_now, raised, cleared


def _append_alert_line(rec):
    with open(ALERTS_FILE, "a") as fh:
        fh.write(json.dumps(rec, sort_keys=True) + "\n")


def record(c, f, open_now, raised, cleared):
    """Write this pass: events, ALERTS.jsonl, kv. One short transaction; raises sqlite3.Error when the store is busy
    (nothing is written then, and the next pass works the same transitions out again)."""
    now = f["now"]
    T.kv_set(c, "watchdog.heartbeat", now)   # first write takes the lock: fail here, before any line is appended
    for a, was in raised:
        extra = {"escalated_from": was} if was else {}
        T.emit(c, "watchdog.alert", a.id, t=now, severity=a.severity, message=a.message, evidence=a.evidence, **extra)
        _append_alert_line(dict({"ts": T.iso(now), "t": now, "event": "alert", "id": a.id, "severity": a.severity,
                                 "message": a.message, "evidence": a.evidence}, **extra))
    for aid, p, stood in cleared:
        T.emit(c, "watchdog.clear", aid, t=now, severity=p.get("severity"), stood_s=stood, since=p.get("since"))
        _append_alert_line({"ts": T.iso(now), "t": now, "event": "clear", "id": aid, "severity": p.get("severity"),
                            "stood_s": stood, "message": f"cleared after {dur(stood)}"})
    T.kv_set(c, "watchdog.open", json.dumps(open_now, sort_keys=True))
    T.kv_set(c, "watchdog.since", json.dumps(f["since"], sort_keys=True))
    if f.get("gh_fresh"):
        T.kv_set(c, "watchdog.gh", json.dumps(f["gh"], sort_keys=True))
    c.commit()


def recent_alert_lines(n=10):
    out = []
    for line in tail_lines(ALERTS_FILE, 65536)[-n:]:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        what = short(r.get("message"), 110) if r.get("event") == "clear" else f"{r.get('severity')}: {short(r.get('message'), 110)}"
        out.append(f"- {clock(r.get('t', 0))} {str(r.get('event')).upper()} {r.get('id')} ({what})")
    return out[::-1]


# ---------------------------------------------------------------- the status page

def arms_line(f):
    a, now = f.get("arms"), f["now"]
    head = "- check arms (the checks a change's head needs before it can be signed): "
    if not a:
        return head + "not read"
    if a.get("units") is None:
        said = "units could not be read (systemd did not answer)"
    elif not a["units"]:
        said = "no unit waiting or running"
    else:
        said = (f"{a['units']} unit(s): {a.get('running', 0)} running, {a.get('at_lock', 0)} waiting at the arm lock, "
                f"{a.get('for_rows', 0)} still waiting for their rows") + (
            f", the oldest since {clock(a['oldest_unit_since'])} ({dur(now - a['oldest_unit_since'])})" if a.get("oldest_unit_since") else "")
    last = a.get("last_activity")
    return head + said + ("; no arm start or end found" if last is None else
                          f"; last arm start or end {clock(last)} ({dur(now - last)} ago)")


def rowenv_line(f, host):
    """One line: what rows on this host inherit from the host itself, judged against the signer's deny list."""
    v = rowenv_verdict(f, host)
    if v["state"] == "none":
        return "row environment: not checked yet"
    r, when = v["rep"], clock(v["t"])
    if v["state"] == "error":
        return f"row environment: could not be checked at {when} ({one_line(str(r.get('error') or 'no names in the report'), 80)})"
    if v["state"] == "old":
        return f"row environment: last checked {when} ({dur(f['now'] - v['t'])} ago), no newer report"
    if v["viol"]:
        names = list(collections.OrderedDict((x[0], x[1]) for x in v["viol"]).items())
        return (f"row environment: NOT CLEAN (checked {when}): " + "; ".join(f"{n} in the {w}" for n, w in names[:ROWENV_MAX_NAMES])
                + (f"; and {len(names) - ROWENV_MAX_NAMES} more" if len(names) > ROWENV_MAX_NAMES else ""))
    noted = [x for x in v["info"] if "expected: set by the launcher" not in x[2]]   # found and judged not to be a violation
    return (f"row environment: clean (checked {when}; {len(r.get('by_file') or {})} start-up file(s) and "
            f"{r.get('rows_sampled') or 0} running row(s) read, names only; deny list: "
            f"{(f.get('rowenv_policy') or {}).get('source', 'built-in list')})"
            + "".join(f"; noted, not a violation: {n} in the {where}, {why}" for n, where, why in noted[:2]))


def render_status(f, open_now, recent, note=None):
    """Plain-English page, newest facts first, about 80 lines at most."""
    now, L = f["now"], []
    L.append("# Build train: status")
    L.append(f"Written {stamp(now)} by the watchdog. It reports only; it never acts on the train. It rewrites this page "
             f"every minute: if the time above is over 3 minutes old, the watchdog itself is down.")
    if note:
        L.append(f"**{note}**")
    if f["store_stale"]:
        hb = f["kv"].get("evlog.heartbeat")
        L.append(f"**The event recorder (evlog) {'has never written' if hb is None else 'last wrote ' + dur(now - hb) + ' ago'}: "
                 f"host and row figures below are that old, and the checks that use them are paused.**")
    for e in f["errors"]:
        L.append(f"**Could not read: {e}**")
    sc = f.get("sched") or {}
    if sc.get("mode") == "v3":
        L.append(f"Row starts are decided by the NEW scheduler (v3 engine) since {clock(sc['on_since'])}; last row started "
                 f"{dur(now - sc['last_pick']) + ' ago' if sc.get('last_pick') else 'never seen'}. Switch back: remove {T.RR}/SCHED-V3-ON.")
    elif sc.get("mode") == "shadow":
        L.append(f"Row starts are decided by the old picker; the new scheduler runs in shadow ({sc.get('shadow_n', 0)} calls compared "
                 f"in the last hour, {sc.get('shadow_diff', 0)} different"
                 + (f"; {sc['shadow_explained']} more differed and are explained: the old picker cut its ledger before the shadow read it"
                    if sc.get('shadow_explained') else "") + ").")
    else:
        L.append("Row starts are decided by the old picker (rr/slotpick.sh); the new scheduler is not deciding and not in shadow.")
    if f.get("pacing"):
        L.append("Pacing in force: " + f["pacing"])
    by = collections.Counter(a["severity"] for a in open_now.values())
    L += ["", f"## Open alerts: {by['page']} page (needs a person now), {by['warn']} warn, {by['info']} info"]
    ordered = sorted(open_now.items(), key=lambda kv: (SEV_ORDER.get(kv[1]["severity"], 9), kv[1]["since"]))
    for aid, a in ordered[:14]:
        L.append(f"- {a['severity'].upper()} {aid} (since {clock(a['since'])}, {dur(now - a['since'])}): {one_line(a['message'], 330)}")
    if len(ordered) > 14:
        L.append(f"- and {len(ordered) - 14} more (all open alerts: kv key watchdog.open in state.db)")
    if not ordered:
        L.append("- none")

    L += ["", "## Loops (the train's background programs)"]
    for name, lp in f["loops"].items():
        if lp["kind"] == "heartbeat":
            if lp.get("state") == "not-deployed":
                state = "not deployed yet"
            else:
                state = ("UP" if lp["up"] else "DOWN") + (f", heartbeat {dur(lp['age'])} ago" if lp.get("age") is not None else ", no heartbeat yet")
        elif lp["up"]:
            state = f"UP, {lp['how'] or 'answers'}" + (f", since {clock(lp['since'])} ({dur(now - lp['since'])})" if lp["since"] else "")
        elif name == "merge-int" and not f["queues"]["integration"]:
            state = "idle: the integration queue is empty, and the runner exits on an empty queue (the signer starts it again)"
        elif loop_retired(name):
            state = f"off on purpose: {loop_retired(name)[:160]}"
        else:
            held = f["held"].get("loop-absent:" + name)
            state = "DOWN" + (f" for at least {dur(held)}" if held is not None else "") + (f" ({lp['detail']})" if lp["detail"] else "")
        L.append(f"- {lp['label']} ({lp['what']}): {state}")
    t = f["kv"].get("drift.last_commit_t")
    push = f["kv"].get("drift.push_rc")
    L.append("- drift recorder (copies live script edits into git every 10 min): "
             + ("has never run" if t is None else f"last ran {dur(now - t)} ago")
             + (f"; its last push to GitHub FAILED (rc {push})" if push else ""))
    if "sampler_m" in f:
        sm = f["sampler_m"]
        L.append("- load sampler (reads each build host's load every 30 s; the charge watch and the rule watches read it): "
                 + ("has written NOTHING" if sm is None else f"last reading {dur(now - sm)} ago"))
    for unit, label, what, period, owner in TIMERS:
        t = (f.get("timers") or {}).get(unit)
        if t and t.get("load") != "not-found":
            L.append(f"- {label} ({what}; {owner}'s): {t.get('active')}"
                     + (f", last fired {dur(now - t['last'])} ago" if t.get("last") else ", has never fired"))
    L.append(arms_line(f))

    L += ["", "## Build hosts" + (" (old figures: see the note at the top)" if f["store_stale"] else "")]
    for h in f["hosts"]:
        L.append(f"- {h['host']}: {'reachable' if h.get('reachable') == 1 else 'NOT REACHABLE'}; 5-minute load "
                 f"{h['load5'] if h.get('load5') is not None else '?'}; {h.get('running') or 0} rows running, {h.get('queued') or 0} waiting; "
                 f"{'%.0f' % h['disk_free_gb'] if h.get('disk_free_gb') is not None else '?'} GB disk free; read {dur(now - (h.get('updated_at') or 0))} ago")
        L.append("  - " + rowenv_line(f, h["host"]))
    if not f["hosts"]:
        L.append("- no host has been recorded yet")
    if "one_host" in f:
        L.append(one_host_line(f["one_host"], now))
    q = collections.Counter(r["kind"] for r in f["rows"] if r["state"] == "queued")
    r_ = collections.Counter(r["kind"] for r in f["rows"] if r["state"] == "running")
    oldest = max([now - (r.get("queued_at") or now) for r in f["rows"] if r["state"] == "queued"], default=0)
    L.append(admission_line(f, now))
    if f.get("gaveup") is not None:          # shown once lane 6's log exists
        L.append(gaveup_line(f))
    if f.get("launcher_drops") is not None:
        L.append(drops_line(f))
    if "placements" in f:
        L.append(placements_line(f))
    if any((f.get("wholecrate") or {}).get(k) is not None for k in ("switch", "list")):   # shown once option B phase 1 is in play
        L.append(wholecrate_line(f))
    L.append(f"- rows already placed on a host (one row = one test run in a build slot) and waiting there: {sum(q.values())}"
             + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(q.items())) + f"; longest wait {dur(oldest)})" if q else "")
             + f"; running: {sum(r_.values())}" + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(r_.items())) + ")" if r_ else ""))
    hung = hung_rows(f)
    L.append(f"- rows with flat CPU time (running, but no CPU used for {dur(HUNG_ROW_WARN_S)} or more: hung, or waiting): "
             + ("not measured yet" if not f.get("row_cpu") else "none" if not hung else
                "; ".join(f"{r['tag']} on {r.get('host') or '?'} for {dur(fl['flat_s'])} at {fl['cpu_s']:.0f} s"
                          + (f" ({fl['procs']} processes)" if fl.get("procs") is not None else "") for r, fl in hung[:5])
                + (f"; and {len(hung) - 5} more" if len(hung) > 5 else "")))

    L += ["", "## Merge queues (signed changes, which passed every check, waiting to merge)"]
    for name, _, _ in QUEUES:
        lines = f["queues"][name]
        if lines:
            held = f["held"].get("queue-head:" + name, 0)
            L.append(f"- {name}: {len(lines)} waiting; first in line #{lines[0]['pr']} (commit {lines[0]['head'][:8]}), "
                     f"first for at least {dur(held)}; then {', '.join('#%d' % x['pr'] for x in lines[1:6]) or 'nothing'}")
        else:
            L.append(f"- {name}: empty")

    L += ["", "## Holds"]
    if stale_hold_line(f):
        L.append("- " + stale_hold_line(f))
    if f["holds"]:
        for n, s in sorted(f["holds"].items()):
            L.append(f"- hold file {n} (stops a whole queue) for {dur(now - s['mtime'])}: {s['head']}")
    else:
        L.append("- hold files (HOLD-ALL, HOLD-MAIN, HOLD-INTEGRATION: each stops a whole queue): none")
    for n, what in GATE_HOLDS:
        s = (f.get("gate_holds") or {}).get(n)
        if s:
            L.append(f"- hold file {n} (stops no queue: it keeps {what}) for {dur(now - s['mtime'])}: {s['head']}")
    if f.get("amrun_stopped"):
        L.append(f"- AMRUN-STOPPED (blocks integration merges until a person removes it): {f['amrun_stopped']['head']}")
    if f.get("pr_holds"):
        L.append("- " + pr_hold_line(f))
    hc = f.get("held_changes") or []
    queued = {x["pr"] for lines in f["queues"].values() for x in lines}
    old = sorted((h for h in hc if now - (h["since"] or now) > HOLD_LABEL_S), key=lambda h: (h["pr"] not in queued, h["since"]))
    L.append(f"- hold labels (a label on a change that keeps it from merging): {len(hc)} open changes carry one; "
             f"{len(old)} for over {dur(HOLD_LABEL_S)}" + (f"; {len(hc) - len(old)} newer or first seen less than {dur(HOLD_LABEL_S)} ago" if len(hc) > len(old) else ""))
    for i in range(0, min(len(old), 12), 6):
        L.append("  - " + "; ".join(f"#{h['pr']} {'' if h['exact'] else 'at least '}{dur(now - h['since'])} ({h['author'] or '?'}"
                                    + (", IN A MERGE QUEUE" if h["pr"] in queued else "") + ")" for h in old[i:i + 6]))
    if len(old) > 12:
        L.append(f"  - and {len(old) - 12} more (oldest first; 'at least' = already held when recording began)")

    if "full_runs" in f:
        L += full_run_lines(f, now)
    L += ["", "## Last 5 merges into main (local time first; the merge log carries no date)"]
    L += [f"- {m}" for m in f["merges"][::-1]] or ["- none found in the merge log"]

    g = f.get("gh")
    L += ["", "## GitHub quota (requests left this hour; the loops need it)"]
    if g and g.get("ok"):
        L.append(f"- core {g['core']} of {g['core_limit']}; graphql {g['graphql']} of {g['graphql_limit']} "
                 f"(graphql from {g.get('graphql_src', 'the rate_limit page')}; read {dur(now - g['t'])} ago; alert under {GH_MIN_REMAINING})")
    else:
        L.append(f"- could not be read ({(g or {}).get('err', 'no reading yet')})")

    L += ["", "## Last 10 alert and clear lines (newest first)"]
    L += recent or ["- none yet"]
    return "\n".join(L) + "\n"


def write_status(text):
    os.makedirs(T.STATE, exist_ok=True)
    tmp = STATUS_FILE + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(text)
    os.replace(tmp, STATUS_FILE)   # readers never see half a page


# ---------------------------------------------------------------- one pass, and the loop

def run_pass(c, dry=False, inject=None, now=None):
    """-> (facts, open_now, raised, cleared)"""
    f = gather(c, now, inject, dry=dry)
    alerts, blind = evaluate(f)
    try:
        open_prev = json.loads(T.kv_get(c, "watchdog.open", "{}"))
    except (ValueError, sqlite3.Error):
        open_prev = {}
    open_now, raised, cleared = transition(open_prev, alerts, f["now"], blind)
    if dry:
        for a, was in raised:
            print(f"DRY ALERT {a.severity} {a.id}: {a.message}")
        for aid, _, stood in cleared:
            print(f"DRY CLEAR {aid} after {dur(stood)}")
        print(render_status(f, open_now, recent_alert_lines()))
        return f, open_now, raised, cleared
    note = None
    try:
        record(c, f, open_now, raised, cleared)
    except sqlite3.Error as e:
        c.rollback()
        note = f"The state store was busy ({e}); this pass's alert changes are not recorded yet and will be on the next pass."
        print(f"WATCHDOG-STORE-BUSY {e}", flush=True)
    write_status(render_status(f, open_now, recent_alert_lines(), note))
    for a, was in raised:
        print(f"ALERT {a.severity} {a.id}: {a.message}", flush=True)
    for aid, _, stood in cleared:
        print(f"CLEAR {aid} after {dur(stood)}", flush=True)
    return f, open_now, raised, cleared


def main():
    ap = argparse.ArgumentParser(description="Build train watchdog: alerts only, never acts.")
    ap.add_argument("--once", action="store_true", help="one pass, then exit")
    ap.add_argument("--dry", action="store_true", help="print the alerts and the status page; write nothing")
    a = ap.parse_args()
    print(f"watchdog: state={T.STATE} poll={POLL_S}s dry={a.dry}", flush=True)
    c = None
    while True:
        t0 = time.time()
        try:
            if c is None:
                c = T.db(readonly=a.dry)
            run_pass(c, dry=a.dry)
        except Exception as e:   # noqa: BLE001  the watchdog outlives any one bad pass
            print(f"WATCHDOG-PASS-ERROR {type(e).__name__}: {e}\n{traceback.format_exc()}", file=sys.stderr, flush=True)
            try:
                c and c.close()
            except sqlite3.Error:
                pass
            c = None
            if a.once:
                return 1
        if a.once:
            return 0
        time.sleep(max(5, POLL_S - (time.time() - t0)))


if __name__ == "__main__":
    sys.exit(main())
