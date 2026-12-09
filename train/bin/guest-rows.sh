#!/bin/bash
# guest-rows.sh on '<who gave the word>' | dry '<why>' | status
# The switch of the guest rows step (train/bin/guest_launch.py, docs/GUEST-ROWS.md): <state>/GUEST-ROWS-MODE.
# `on`: the step STARTS a guest change's own test rows through lane 6's commands. `dry`: it only prints what it would
# start. Absent, unreadable or anything else than "mode on" is dry. The step reads the file at the start of each round
# and again immediately before each launch, so `dry` stops a round that is under way.
# `on` REFUSES unless the last 30 minutes of the step's log hold at least one full DRY round with no error (a
# ROUND-START and its ROUND-END with errors=0 and mode=dry), and unless the sha256 of lane 6's tests-lane step text is
# pinned. This tool writes the switch file and one line to the log; nothing else, and never a unit.
set -u; STATE=${TRAIN_V3_STATE:-$HOME/train-v3}; F=$STATE/GUEST-ROWS-MODE; LOG=${GUEST_ROWS_LOG:-$STATE/guest-rows.log}; PIN=$STATE/GUEST-ROWS-NLTL-SHA
say() { echo "$(date -u +%TZ) $*"; }; note() { echo "SWITCH $(date -u +%FT%TZ) $*" >> "$LOG"; }
cmd=${1:-status}; shift || true
mode() { [ -r "$F" ] && awk 'NF && $1 !~ /^#/ { print (($1 == "mode" && $2 == "on" && NF == 2) ? "on" : "dry"); f = 1; exit } END { if (!f) print "dry" }' "$F" || echo "dry (no switch file)"; }
# a full dry round with no error whose end is under 30 minutes old: prints its end line, or nothing
good_round() { [ -r "$LOG" ] || return 0; python3 -I - "$LOG" <<'PY'
import calendar, re, sys, time
start, best = {}, ''
with open(sys.argv[1], errors='replace') as fh:
    for ln in fh.read()[-2000000:].splitlines():
        m = re.match(r'^ROUND-START (\S+) (\S+) mode=dry', ln)
        if m:
            start[m.group(2)] = m.group(1)
        m = re.match(r'^ROUND-END (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (\S+) errors=0 ', ln)
        if m and m.group(2) in start:
            try:
                t = calendar.timegm(time.strptime(m.group(1), '%Y-%m-%dT%H:%M:%SZ'))
            except ValueError:
                continue
            if 0 <= time.time() - t <= 1800:
                best = ln
print(best[:200])
PY
}
case "$cmd" in
  status) say "switch: $(mode)$([ -e "$F" ] && echo "; file since $(date -u -d @"$(stat -c %Y "$F")" +%FT%TZ)")"
          g=$(good_round); say "last full dry round with no error in the last 30 minutes: ${g:-none}"
          say "pinned sha256 of lane 6's tests-lane step: $([ -r "$PIN" ] && head -c 64 "$PIN" | cut -c1-16 || echo 'none (rows that need the step are refused)')"
          say "ledger: $([ -r "$STATE/guest-rows-ledger.jsonl" ] && wc -l < "$STATE/guest-rows-ledger.jsonl" || echo 0) line(s)";;
  on) WHO=${1:?say who gave the word}
      [ "$(mode)" != on ] || { say "REFUSE: the switch is already on"; exit 1; }
      g=$(good_round); [ -n "$g" ] || { say "REFUSE: the log ($LOG) holds no full dry round with no error in the last 30 minutes"; exit 1; }
      [ -r "$PIN" ] && grep -qE '^[0-9a-f]{64}' "$PIN" || { say "REFUSE: no pinned sha256 of lane 6's tests-lane step ($PIN): read rr/nltl-step.txt, then write its sha256 there"; exit 1; }
      ( umask 113; printf 'mode on\n# %s: on by %s at %s (train/bin/guest-rows.sh; docs/GUEST-ROWS.md). "mode on" on the first line is the only thing that launches.\n' "$(basename "$F")" "$WHO" "$(date -u +%FT%TZ)" > "$F.new" ) && mv "$F.new" "$F" \
        || { say "REFUSE: could not write $F"; exit 1; }
      note "on ($WHO); the dry round it rests on: $g"; say "GUEST-ROWS on";;
  dry) WHY=${1:?why}
      ( umask 113; printf 'mode dry\n# %s: dry at %s: %s (train/bin/guest-rows.sh)\n' "$(basename "$F")" "$(date -u +%FT%TZ)" "$WHY" > "$F.new" ) && mv "$F.new" "$F" \
        || { say "REFUSE: could not write $F"; exit 1; }
      note "dry ($WHY)"; say "GUEST-ROWS dry";;
  *) sed -n 2,10p "$0"; exit 2;;
esac
