#!/bin/bash
# diskwatch-host.sh: a disk watch for ONE row, run ON the build host beside it (lane 6, route (b), XO 10 Dec 05:1xZ).
# In plain English: while the row's own process group is alive, read the host's free disk every INTERVAL seconds. If free
# space falls below the line (the host's row-guard line plus a margin; about 950 GB on worker_b), stop that row's group only
# (TERM, then KILL after GRACE seconds, as ec2-stop-started.sh does), and write two lines to the row's own log:
#   DISK-STOPPED <tag> avail <G> line <G> utc=<time>
#   NOT-RUN disk-stopped utc=<time> avail=<G>G line=<G>G stop=EXITED|KILLED
# It signals nothing else. If the disk cannot be read it stops nothing (it logs DISKWATCH-UNREAD once) and keeps reading.
#
# Usage: diskwatch-host.sh --tag <tag> --pgid <pgid> --log <row log> [--line-gb N | --guard-pct 90 --margin-gb 150]
#                          [--interval 30] [--grace 180] [--path /]
# --pgid must be its own group leader (the row's `timeout`), checked at start; anything else is refused.
# Test hooks: DISKWATCH_DF (a command printing "<avail_gb> <size_gb>"), used instead of df.
set -u
TAG= PGID= LOG= LINE= GPCT=90 MARGIN=150 IV=30 GRACE=180 DPATH=/
while [ $# -gt 0 ]; do case "$1" in
  --tag) TAG=$2; shift 2;; --pgid) PGID=$2; shift 2;; --log) LOG=$2; shift 2;; --line-gb) LINE=$2; shift 2;;
  --guard-pct) GPCT=$2; shift 2;; --margin-gb) MARGIN=$2; shift 2;; --interval) IV=$2; shift 2;; --grace) GRACE=$2; shift 2;;
  --path) DPATH=$2; shift 2;; *) echo "DISKWATCH-REFUSE unknown argument $1"; exit 2;; esac; done
[ -n "$TAG" ] && [ -n "$LOG" ] && [[ "$PGID" =~ ^[0-9]+$ ]] || { echo "DISKWATCH-REFUSE need --tag, --log and a numeric --pgid"; exit 2; }
for v in "$GPCT" "$MARGIN" "$IV" "$GRACE"; do [[ "$v" =~ ^[0-9]+$ ]] || { echo "DISKWATCH-REFUSE not a number: $v"; exit 2; }; done
[ -z "$LINE" ] || [[ "$LINE" =~ ^[0-9]+$ ]] || { echo "DISKWATCH-REFUSE --line-gb not a number: $LINE"; exit 2; }
g=$(ps -o pgid= -p "$PGID" 2>/dev/null | tr -d ' ')
[ "$g" = "$PGID" ] || { echo "DISKWATCH-REFUSE $PGID is not its own group leader (pgid ${g:-none})"; exit 2; }

dfread() {   # -> "<avail_gb> <size_gb>" or nothing
  if [ -n "${DISKWATCH_DF:-}" ]; then bash -c "$DISKWATCH_DF" 2>/dev/null; return; fi
  df -BG --output=avail,size "$DPATH" 2>/dev/null | awk 'NR==2 {gsub("G",""); print $1, $2}'
}
now() { date -u +%FT%TZ; }
said_unread=
while kill -0 -- "-$PGID" 2>/dev/null; do
  read -r av sz <<< "$(dfread)"
  if [[ "${av:-}" =~ ^[0-9]+$ ]] && [[ "${sz:-}" =~ ^[0-9]+$ ]]; then
    line=${LINE:-$(( sz * (100 - GPCT) / 100 + MARGIN ))}
    if [ "$av" -lt "$line" ]; then
      echo "DISK-STOPPED $TAG avail ${av}G line ${line}G utc=$(now)" >> "$LOG"
      kill -TERM -- "-$PGID" 2>/dev/null; w=0
      while kill -0 -- "-$PGID" 2>/dev/null && [ $w -lt "$GRACE" ]; do sleep 1; w=$((w + 1)); done
      if kill -0 -- "-$PGID" 2>/dev/null; then kill -KILL -- "-$PGID" 2>/dev/null; how=KILLED; else how=EXITED; fi
      echo "NOT-RUN disk-stopped utc=$(now) avail=${av}G line=${line}G stop=$how" >> "$LOG"
      echo "DISK-STOPPED $TAG avail ${av}G line ${line}G stop=$how"; exit 0
    fi
  elif [ -z "$said_unread" ]; then
    echo "DISKWATCH-UNREAD $TAG utc=$(now): free disk could not be read; nothing stopped" >> "$LOG"; said_unread=1
  fi
  sleep "$IV"
done
exit 0
