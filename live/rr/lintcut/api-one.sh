#!/bin/bash
# api-one.sh (NEW; installs as rr/lintcut/api-one.sh). Optimiser spec 13 Dec 2026 (observer YES), staged by L6: SCHEDULED API SUITES
# ONE AT A TIME. Usage: bash api-one.sh <tag> <sha40>          blocks until <tag> may start its api-full row, then exit 0 (go)
#                       bash api-one.sh --release <tag> <sha40> drops <tag>'s admission early (the launcher picked no slot)
# Only the four scheduled suites wait: crapi4h, crapisched, crapischedi, cra5int. Any other tag (PR, W1, sync, hand cut33pp rows)
# prints one API-ONE PASS line and goes at once: they are never held here (their floor is queue-X-cut33pp.sh's 10-min gap line).
# A scheduled suite starts only while (1) no api-full row runs on worker_b (the probe below), (2) no other scheduled suite was
# admitted and has not yet shown up as started or ended in state.db (the gap between this exit and its nextest-lanes process), and
# (3) it heads the queue: crapi4h > crapisched > crapischedi > cra5int, ties by who asked first. After API_ONE_CEILING_S (2700 =
# 45 min) of waiting it starts anyway and logs exactly "API-ONE CEILING <tag> waited 45 min". Every line goes to stdout and the log.
# The probe (default): one read-only ps on worker_b through bh.sh. It counts ROWS (a process whose parent is not itself a match)
# running the cut33pp api-full step form, "nextest-lanes.sh ... --fresh test -- ... -p sample_project-api --features ", whatever the
# row's tag; sampleci-nx (-p sampleci-*) and the gated variant rows (nextest-lanes --slots 12 --, no --fresh test) do not match. It must
# print "APIFULL n=<N>"; anything else is a failed probe, read as busy (the ceiling still bounds the wait).
# L6 13 Dec 22:3xZ (XO urgent, observer 09:29 finding): a filtered run (-E or --filter-expr anywhere in its arguments: the
# NEXTEST-V1 named steps, hand red/green rows) is NOT a whole-suite run and is not counted.
# In plain English: the big scheduled API runs take turns, and never pile onto a host already running one.
# Env (every path and timing, so a fixture can drive it in seconds): API_ONE_STATE_DIR (state/api-one), API_ONE_LOG
# (state/api-one.log), API_ONE_POLL_S (60), API_ONE_CEILING_S (2700), API_ONE_PROBE_CMD (a shell command printing APIFULL n=<N>),
# API_ONE_NOW_CMD (date +%s), API_ONE_DB (~/train-v3/state.db, read-only), API_ONE_ADMIT_TTL_S (7200), API_ONE_SETTLE_S (300),
# API_ONE_BH (/var/tmp/lane-fleet/bh.sh). Exit: 0 go (or released), 2 usage.
set -u
RR=/var/tmp/example-lane/rr
ST=${API_ONE_STATE_DIR:-$RR/lintcut/state/api-one}; LOG=${API_ONE_LOG:-$RR/lintcut/state/api-one.log}
POLL=${API_ONE_POLL_S:-60}; CEIL=${API_ONE_CEILING_S:-2700}; TTL=${API_ONE_ADMIT_TTL_S:-7200}; SETTLE=${API_ONE_SETTLE_S:-300}
DB=${API_ONE_DB:-$HOME/train-v3/state.db}
REL=0; [ "${1:-}" = --release ] && { REL=1; shift; }
TAG=${1:-}; SHA=${2:-}; [ -n "$TAG" ] && [[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "API-ONE-USAGE api-one.sh [--release] <tag> <sha40>"; exit 2; }
S8=${SHA:0:8}
now() { ${API_ONE_NOW_CMD:-date +%s}; }
say() { echo "$*"; echo "$*" >> "$LOG" 2>/dev/null; }
case "$TAG" in crapi4h) PR=1;; crapisched) PR=2;; crapischedi) PR=3;; cra5int) PR=4;;
  *) [ $REL = 1 ] && exit 0; echo "API-ONE PASS $TAG ${S8}: not a scheduled suite, never held"; exit 0;; esac
mkdir -p "$ST/wait" "$ST/admit" 2>/dev/null
if [ $REL = 1 ]; then rm -f "$ST/admit/$TAG.$S8"; say "$(date -u +%FT%TZ) API-ONE RELEASE $TAG $S8"; exit 0; fi
probe() { if [ -n "${API_ONE_PROBE_CMD:-}" ]; then bash -c "$API_ONE_PROBE_CMD" </dev/null 2>/dev/null | tail -n 1; return; fi
  timeout 60 bash "${API_ONE_BH:-/var/tmp/lane-fleet/bh.sh}" worker_b run 'ps -eo pid=,ppid=,args= | awk '"'"'($3 ~ /nextest-lanes\.sh$/ || ($3 == "bash" && $4 ~ /nextest-lanes\.sh$/)) && / --fresh test -- .*-p sample_project-api --features / && !/ -E / && !/--filter-expr/ {m[$1] = $2} END {for (p in m) if (!(m[p] in m)) n++; print "APIFULL n=" n+0}'"'" </dev/null 2>/dev/null | tail -n 1; }
# admit_live <file>: 0 while that admission still counts as a running api-full: younger than TTL and its row (<tag>-<sha8>-*) has
# neither ended nor been running for SETTLE s (from then on the probe sees it). An unreadable store keeps it live until the TTL.
admit_live() { local f=$1 t tg s8 n st; read -r t tg s8 < "$f" 2>/dev/null || return 1; n=$(now)
  [[ "$t" =~ ^[0-9]+$ ]] && [ $(( n - t )) -lt "$TTL" ] || { rm -f "$f"; return 1; }
  st=$(python3 -I - "$DB" "$tg-$s8-%" "$t" "$n" "$SETTLE" <<'PY' 2>/dev/null
import sqlite3, sys
db, pat, t, n, settle = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
try:
    c = sqlite3.connect('file:' + db + '?mode=ro', uri=True, timeout=20)
    for state, s0, e in c.execute("select state, started_at, coalesce(ended_at, updated_at) from rows where tag like ?", (pat,)):
        if state in ('ended', 'notrun') and (e or 0) >= t - 120: print('DONE'); sys.exit(0)
        if state == 'running' and (s0 or 0) >= t - 120 and n - s0 >= settle: print('SEEN'); sys.exit(0)
    print('LIVE')
except Exception:
    print('UNREAD')
PY
)
  case "$st" in DONE|SEEN) rm -f "$f"; return 1;; esac; return 0; }
admit() { echo "$(now) $TAG $S8" > "$ST/admit/.$TAG.$S8.$$" && mv "$ST/admit/.$TAG.$S8.$$" "$ST/admit/$TAG.$S8"; rm -f "$TK"; }
T0=$(now); TK="$ST/wait/$PR.$(date +%s%N).$TAG.$S8.$$"; : > "$TK"; trap 'rm -f "$TK"' EXIT
say "$(date -u +%FT%TZ) API-ONE ASK $TAG $S8 (priority $PR)"
last=
while :; do
  w=$(( $(now) - T0 ))
  if [ "$w" -ge "$CEIL" ]; then say "API-ONE CEILING $TAG waited $(( CEIL / 60 )) min"; admit
    say "$(date -u +%FT%TZ) API-ONE START $TAG $S8 after ${w}s (ceiling; last wait: ${last:-none})"; exit 0; fi
  why=
  exec 9>>"$ST/lock"; flock 9
  for f in "$ST"/wait/*; do [ -e "$f" ] || continue; p=${f##*.}; [ -d "/proc/$p" ] || rm -f "$f"; done   # a waiter that died
  first=$(cd "$ST/wait" && ls | sort | head -n 1)
  [ "$first" = "${TK##*/}" ] || why="behind ${first#*.*.}"
  if [ -z "$why" ]; then for f in "$ST"/admit/*; do [ -e "$f" ] || continue; [ "${f##*/}" = "$TAG.$S8" ] && continue
    admit_live "$f" && { why="admitted ${f##*/} not yet seen started"; break; }; done; fi
  if [ -z "$why" ]; then pr=$(probe)
    if [[ "$pr" =~ ^APIFULL\ n=([0-9]+)$ ]]; then [ "${BASH_REMATCH[1]}" = 0 ] || why="api-full running n=${BASH_REMATCH[1]}"
    else why="probe failed (${pr:-no output}): read as busy"; fi; fi
  if [ -z "$why" ]; then admit; flock -u 9; exec 9>&-
    say "$(date -u +%FT%TZ) API-ONE START $TAG $S8 after ${w}s"; exit 0; fi
  flock -u 9; exec 9>&-
  [ "$why" = "$last" ] || say "$(date -u +%FT%TZ) API-ONE WAIT $TAG $S8 $why"; last=$why
  sleep "$POLL"
done
