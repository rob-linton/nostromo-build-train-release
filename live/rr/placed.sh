# placed.sh (L6 8 Dec, XO 15:18 AEDT / observer, with -54; CANDIDATE, not installed): every placement of a row ends in exactly ONE
# line in rr/placements.log, either
#   <UTC> LAUNCHED <tag> <host> <slot> pr=<n|-> head=<h8>
#   <UTC> NOT-LAUNCHED <tag> pr=<n|-> head=<h8> why=<word> :: <first refusing line verbatim, tabs/newlines -> spaces, <=300 chars>
# why: no-pick | refused | error (owed: the watchdog pages) ; head-moved | not-due | duplicate | nothing-to-run | draft-one | stripped-at-cut (counted only;
#   draft-one: L6 12 Dec (Captain 08:09Z (a) / optimiser (A)), a REFUSE-DRAFT line from rr/headgate.sh l6_draftone).
# One printf >> of < 4,096 bytes per line, so two launchers never interleave. Each line is also echoed as "PLACEMENT <line>".
# Sourced by lp.sh. Layer 1 (detached-rr.py) writes the same format for every call that reaches it.
L6_PLACEMENTS=${L6_PLACEMENTS:-/var/tmp/example-lane/rr/placements.log}
l6_pr() { [[ "${1:-}" =~ ^[1-9][0-9]*$ ]] && echo "$1" || echo -; }
l6_placed() {   # l6_placed LAUNCHED <tag> <pr> <head> <host> <slot> | l6_placed NOT-LAUNCHED <tag> <pr> <head> <why> <text...>
  local k=$1 tag=$2 pr h=${4:-} line t; pr=$(l6_pr "${3:-}"); shift 4
  if [ "$k" = LAUNCHED ]; then line="$(date -u +%FT%TZ) LAUNCHED $tag ${1:-?} ${2:-?} pr=$pr head=${h:0:8}"
  else local why=${1:-error}; shift; t="$*"; t=${t//[$'\t\r\n']/ }; [ -n "${t// }" ] || t="no output"
    line="$(date -u +%FT%TZ) NOT-LAUNCHED $tag pr=$pr head=${h:0:8} why=$why :: ${t:0:300}"; fi
  # A (observer): a failed write never stops or delays a launch: ONE stderr line, return 0. B: one printf of the whole line
  # (< 4,096 bytes) on an O_APPEND descriptor is one write(2), so two writers never interleave.
  { printf '%s\n' "${line:0:4000}" >> "$L6_PLACEMENTS"; } 2> /dev/null || echo "PLACEMENT-WRITE-FAIL $L6_PLACEMENTS: $tag (launch unaffected)" >&2
  echo "PLACEMENT $line"; return 0; }
# l6_placed_recent <tag-stem-h8>: 0 when a line for that tag (or <tag>-<slot>) was written in the last L6_PLACED_WINDOW_S (300) s.
l6_placed_recent() { local c; c=$(date -u -d "-${L6_PLACED_WINDOW_S:-300} sec" +%FT%TZ)
  tail -n 5000 "$L6_PLACEMENTS" 2>/dev/null | awk -v c="$c" -v tg="$1" '$1 >= c && $3 == tg {f = 1} END {exit !f}'; }
# l6_why <output>: the reason word from the first refusing line a placer saw.
l6_why() { local o=$1
  if grep -qaE 'remote-run:|DETACHED-LAUNCH rc=[1-9]|DETACHED-LAUNCH-ERROR' <<< "$o"; then echo refused
  elif grep -qaE "head now '" <<< "$o"; then echo head-moved
  elif grep -qaE '^HEADGATE-REFUSED ' <<< "$o"; then echo head-moved   # L6 12 Dec: rr/headgate.sh refusal (runner, after the pick) = head-moved
  elif grep -qaE '^STRIPPED-AT-CUT EMPTY ' <<< "$o"; then echo stripped-at-cut   # L6 12 Dec (Captain via the optimiser): every step moved to the cut (counted, not owed)
  elif grep -qaE '^REFUSE-DRAFT ' <<< "$o"; then echo draft-one   # L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): rr/headgate.sh l6_draftone refusal (counted, not owed)
  elif grep -qaE '^WCG |TL-NOTDUE|NOT-DUE|NOLAUNCH' <<< "$o"; then echo not-due
  elif grep -qaE '^TL-DUP ' <<< "$o"; then echo duplicate
  elif grep -qaE '(^| )DUP-NOT-LAUNCHED ' <<< "$o"; then echo duplicate   # L6 13 Dec (XO 22:5xZ): dup guard, every test already green/running at the head (#86420 false page)
  elif grep -qaE 'GATED-NONE|only skipped' <<< "$o"; then echo nothing-to-run
  else echo error; fi; }
# l6_first <output>: the first refusing line verbatim, else the first non-empty line, else a fixed text.
l6_first() { local o=$1 l
  l=$(grep -aE -m1 'remote-run:|DETACHED-LAUNCH-ERROR|DETACHED-LAUNCH rc=[1-9]|ERROR|Error|^WCG |TL-NOTDUE|NOT-DUE|NOLAUNCH|^TL-DUP |DUP-NOT-LAUNCHED |GATED-NONE|only skipped|^SKIP |^REFUSE-DRAFT |^STRIPPED-AT-CUT EMPTY ' <<< "$o")
  [ -n "$l" ] || l=$(grep -a -m1 . <<< "$o"); [ -n "$l" ] || l="launcher ended with no placement line"; echo "$l"; }
