#!/bin/bash
# auto-one.sh (NEW; installs as rr/auto-one.sh). L6 12 Dec (optimiser and Captain throughput order via L6: AUTO l6one for every
# ready PR head, no hand step; Captain ONE BUILD PER PR HEAD). Usage:
#   auto-one.sh --sweep                 every open, ready (non-draft) FLEET PR on main or integration/ExampleOrg-agents, at its current
#                                       head (one gh pr list); at most AUTOONE_MAX_PER_SWEEP (4) new placements per sweep
#   auto-one.sh <PR> <head40> <base>    one head
# Called by autocover.sh at the end of each pass (detached, one at a time, every AUTOONE_EVERY_S, 300 s). Kill switch rr/AUTO-ONE-OFF.
# AUTO_ONE_DRY=1: decide and print the row, place nothing, write no marker.
#
# The row: l6one<PR> through /tmp/lane_six/queue-X-l1-rows-run.sh (its own rule-4 budget, rule-2 and HEADGATE guards apply), steps in order:
#   (a) T:rustfmt|cargo fmt --all -- --check                            when any .rs file changed (the signer's bare literal)
#   (b) T:flutter-analyze, the exact literal in autosign-l9.py CI_SUB_STEPS   when a frontend/ .dart or pubspec file changed
#   (c) T:frontend-unit (the s-feu form: cd ../frontend, flutter test)   when anything under frontend/ changed
#   (d) the named tests per changed crate: L9's rowsets <PR>-<h4>.named for THIS head when it exists, else rr/named-cover.py
#       (its Rust lines); T:clippy-* lines are left out while rr/CLIPPY-AT-CUT exists (the cut lints the workspace)
#   (e) chat/ changed: T:analyze (the s-ch15450 chat form) + named-cover.py's T:chat-named-tests line
# The gate row is NOT placed here: autocover's own one-row cover (cover<PR>one, COVER-ONE-ROW) already runs the head's per-PR gates
# after the GATES34 filters, so a separate l6ong would be a third row. Two rows per head at most: l6one + cover<PR>one.
# Guards, each a logged SKIP with its reason (rr/auto-one.log; a reason is logged once per head until it changes):
#   guest_gate.py not FLEET or GUEST (DENY / UNKNOWN); draft; base not main or integration/ExampleOrg-agents; a marker for this head
#   (placed once, never twice); /tmp/lane_six/live-dup-check.sh <h8> shows a LIVE hand launcher with this head, or an l6one<PR> record;
#   over budget (rr/overbudget.sh, rule 4); no step missing (COVERAGE below: only what the head's launched rows lack is placed).
# In plain English: every ready pull request gets its own test row automatically, once per pushed commit, without a person placing it.
set -u; RR=${AUTOONE_RR:-/var/tmp/example-lane/rr}; G=${AUTOONE_GIT:-/home/reviewer/src/sample_project6}; LOG=${AUTOONE_LOG:-$RR/auto-one.log}
ROWS=${AUTOONE_ROWS:-/tmp/lane_six/queue-X-l1-rows-run.sh}; DUPCHK=${AUTOONE_DUPCHK:-/tmp/lane_six/live-dup-check.sh}; RS=${AUTOONE_ROWSETS:-/var/tmp/lane-nine/rowsets-1937}
SIGNER=${AUTOONE_SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; DRY=${AUTO_ONE_DRY:-0}; now=$(date -u +%FT%TZ)
lg() { echo "$now $*" >> "$LOG"; [ "$DRY" = 1 ] && echo "$*"; return 0; }
skip() { local p=$1 h8=$2 m; shift 2; m="$RR/launch/.autoone-skip-$p-$h8"
  if [ "$DRY" = 1 ] || [ "$(cat "$m" 2>/dev/null)" != "$*" ]; then lg "SKIP #$p $h8 $*"; [ "$DRY" = 1 ] || echo "$*" > "$m"; fi; return 1; }
[ -e "${AUTOONE_OFF:-$RR/AUTO-ONE-OFF}" ] && { lg "AUTO-ONE-OFF: nothing placed (rr/AUTO-ONE-OFF exists)"; exit 0; }
# L6 12 Dec (coordinator 08:5xZ, AUTO-ONE v6): T:frontend-unit is read at run time from /tmp/lane_six/s-feu.txt (AUTOONE_FEU_FILE), the one
# source of truth: L6's form prints the failing test names ([E] lines + 25 lines after each) and exits with flutter's rc, where a bare
# "| tail -n 60" hid them. A missing file, or one with no T:frontend-unit| line, falls back to the old literal below. Label kept (coverage).
FEU=$(grep -a -m1 '^T:frontend-unit|' "${AUTOONE_FEU_FILE:-/tmp/lane_six/s-feu.txt}" 2>/dev/null) || \
FEU="T:frontend-unit|bash -o pipefail -c 'export PATH=\$HOME/opt/node-v24.22.3/bin:\$HOME/flutter/bin:\$PATH; cd ../frontend && flutter pub get > /dev/null || exit 9; flutter test 2>&1 | tail -n 60'"
CHA="T:analyze|bash -o pipefail -c 'export PATH=\$HOME/opt/node-v24.22.3/bin:\$HOME/flutter/bin:\$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null && flutter analyze --no-fatal-infos lib test 2>&1 | tail -n 15'"
# (b) the signer's own literal, read from its source (no copy to drift)
fa_literal() { python3 -I - "$SIGNER" <<'PY' 2>/dev/null
import ast, sys
for n in ast.walk(ast.parse(open(sys.argv[1]).read())):
    if isinstance(n, ast.Assign) and any(getattr(t, 'id', None) == 'CI_SUB_STEPS' for t in n.targets):
        d = ast.literal_eval(n.value); print('T:flutter-analyze|' + d['T:flutter-analyze']); break
PY
}
steps() {  # steps <PR> <head40> <base-ref>: the l6one steps, one per line (empty = none)
  local p=$1 H=$2 b=$3 mb fl nf nc
  mb=$(git -C "$G" merge-base "$b" "$H" 2>/dev/null) || return 2
  fl=$(git -C "$G" diff --name-only "$mb" "$H" 2>/dev/null) || return 2
  hv() { [[ " ${AUTOONE_HAVE:-} " == *" $1 "* ]]; }
  grep -qE '\.rs$' <<< "$fl" && ! hv rustfmt && echo "T:rustfmt|cargo fmt --all -- --check"
  if grep -qE '^frontend/.*(\.dart|pubspec\.(yaml|lock))$' <<< "$fl" && ! hv flutter-analyze; then x=$(fa_literal); [ -n "$x" ] && echo "$x" || echo "AUTOONE-ERROR no T:flutter-analyze literal in $SIGNER"; fi
  grep -q '^frontend/' <<< "$fl" && ! hv frontend-unit && echo "$FEU"
  nc=; hv named || nc=$(NAMED_COVER_LOG=${NAMED_COVER_LOG:-/dev/null} timeout 300 python3 -I "$RR/named-cover.py" "$p" "$H" "$b" 2>/dev/null)
  nf="$RS/$p-${H:0:4}.named"
  if hv named; then :
  elif [ -s "$nf" ]; then grep -E '^T:' "$nf" | { if [ -e "${CLIPPY_AT_CUT_FILE:-$RR/CLIPPY-AT-CUT}" ]; then grep -v '^T:clippy-'; else cat; fi; } | grep -vE '^T:(frontend|chat)-named-tests\|'
  else grep -E '^T:' <<< "$nc" | grep -vE '^T:(frontend|chat)-named-tests\|'; fi
  if grep -q '^chat/' <<< "$fl"; then hv analyze || echo "$CHA"; grep -E '^T:chat-named-tests\|' <<< "$nc"; fi
  return 0; }
one() {  # one <PR> <head40> <base-branch>
  local p=$1 H=$2 bb=$3 h8=${2:0:8} gv o r S lab
  [[ "$p" =~ ^[0-9]{3,6}$ ]] && [[ "$H" =~ ^[0-9a-f]{40}$ ]] || { lg "SKIP #$p bad args"; return 1; }
  [ "$DRY" = 1 ] || [ ! -e "$RR/launch/.autoone-$p-$h8" ] || return 0   # placed (or decided) once per head
  case "$bb" in main|integration/ExampleOrg-agents) ;; *) skip "$p" "$h8" "base '$bb' is not main or integration/ExampleOrg-agents (stacked: hand rows)"; return 1;; esac
  gv=$(timeout 90 python3 "$RR/guest_gate.py" sha "$H" 2>/dev/null | head -n 1); case "$gv" in FLEET*|GUEST*) ;; *) skip "$p" "$h8" "guest_gate says ${gv:-nothing}: no row"; return 1;; esac
  # a hand launcher still waiting with this head (live-dup-check LIVE line) = a placement is under way: the hand placement wins
  # (a launcher that holds this head may also hold other PRs' rows: only LIVE lines naming THIS PR count)
  o=$(timeout 60 bash "$DUPCHK" "$h8" . 2>/dev/null); lv=$(grep '^LIVE' <<< "$o" | grep -E "(^|[^0-9])$p([^0-9]|$)")
  [ -z "$lv" ] || { skip "$p" "$h8" "live-dup-check: $(head -n 2 <<< "$lv" | tr '\n' ' ' | cut -c1-200)"; return 1; }
  grep -qE "(^| )l6one${p}[a-z]*-${h8}-" <<< "$o" && { skip "$p" "$h8" "live-dup-check: an l6one$p row is launched at this head"; return 1; }
  # COVERAGE (one build per head): what the head's launched rows already carry. A launch record at <h8> whose "sha" is this head
  # and whose args hold a step label counts for that step: T:rustfmt|, T:flutter-analyze|, T:frontend-unit|, T:analyze| (chat);
  # the named tests count when a named row ran (cover<PR>g1281, l6one/l6nr<PR>, or any "-named|" / "-lib|" step). l6one<PR> then
  # carries ONLY what is missing; nothing missing = no row (a SKIP "covered" line).
  CV=; for f in "$RR"/launch/*-"$h8"-*.json; do [ -e "$f" ] || continue; grep -qF "\"sha\": \"$H\"" "$f" || continue
    b=${f##*/}; case "$b" in cover${p}g1281-*|l6one${p}*|l6nr${p}*) CV="$CV named";; esac
    for k in rustfmt flutter-analyze frontend-unit analyze; do grep -qF "T:$k|" "$f" && CV="$CV $k"; done
    grep -qE 'T:[A-Za-z0-9_.-]+-(named|lib)\|' "$f" && CV="$CV named"; done
  export AUTOONE_HAVE="$CV "
  git -C "$G" cat-file -e "$H^{commit}" 2>/dev/null || { [ "$DRY" = 1 ] || timeout 120 git -C "$G" fetch -q origin "$H" 2>/dev/null; }
  git -C "$G" cat-file -e "$H^{commit}" 2>/dev/null || { skip "$p" "$h8" "head not in the clone (fetch failed)"; return 1; }
  [ "$DRY" = 1 ] || timeout 120 git -C "$G" fetch -q origin "+refs/heads/$bb:refs/remotes/origin/$bb" 2>/dev/null
  mapfile -t S < <(steps "$p" "$H" "origin/$bb"); [ ${#S[@]} -gt 0 ] || { skip "$p" "$h8" "no step missing (changes need none, or the launched rows carry:${CV:- nothing})"; [ "$DRY" = 1 ] || : > "$RR/launch/.autoone-$p-$h8"; return 1; }
  if printf '%s\n' "${S[@]}" | grep -q '^AUTOONE-ERROR'; then skip "$p" "$h8" "$(printf '%s\n' "${S[@]}" | grep -m1 '^AUTOONE-ERROR')"; return 1; fi
  . "$RR/overbudget.sh"; if ob=$(l6_overbudget "$p" "l6one$p" 2>&1); then skip "$p" "$h8" "budget: $(tr '\n' ' ' <<< "$ob" | cut -c1-200)"; return 1; fi
  lab=$(printf '%s ' "${S[@]%%|*}")
  if [ "$DRY" = 1 ]; then lg "DRY #$p $h8 would place l6one$p ($bb): ${lab% }"; printf '  %s\n' "${S[@]}" | cut -c1-2000; return 0; fi
  echo "PLACED $(date +%s) ${lab% }" > "$RR/launch/.autoone-$p-$h8"; rm -f "$RR/launch/.autoone-skip-$p-$h8"   # autocover reads the labels (named-cover skip)
  SLOTPICK_TAGHINT="l6one$p #$p" SLOTPICK_DB=1 L6_ENV_U=1 setsid bash "$ROWS" "l6one$p" "$H" "${S[@]}" >> "$RR/launch/.autoone-$p-$h8.out" 2>&1 < /dev/null 7>&- 8>&- &
  # v6: 7>&- 8>&-: the row waits hours for a slot; it must not hold the sweep lock (fd 7) or a PR lock (fd 8). v5 left fd 7 open in
  # l6one16313's rows-run (08:48:58Z), so every later sweep's flock -n failed silently.
  lg "PLACED #$p $h8 l6one$p ($bb, pid $!): ${lab% }"; return 0; }
if [ "${1:-}" = --sweep ]; then
  l=$(timeout 90 gh pr list -R ExampleOrg/sample_project --state open --limit 1000 --json number,isDraft,baseRefName,headRefOid -q '.[] | "\(.number) \(.isDraft) \(.baseRefName) \(.headRefOid)"' 2>/dev/null) || { lg "SWEEP could not read the open PR list"; exit 0; }
  n=0; while read -r p d bb H; do [ -n "$p" ] || continue; [ "$d" = false ] || continue   # drafts get nothing (rule 1)
    [ "$n" -lt "${AUTOONE_MAX_PER_SWEEP:-4}" ] || { lg "SWEEP cap ${AUTOONE_MAX_PER_SWEEP:-4} reached: the rest next sweep"; break; }
    if [ "$DRY" != 1 ] && [ -e "$RR/launch/.autoone-$p-${H:0:8}" ]; then continue; fi
    one "$p" "$H" "$bb" < /dev/null && { [ "$DRY" = 1 ] || n=$((n + 1)); }
  done <<< "$l"; exit 0; fi
[ $# = 3 ] || { echo "usage: auto-one.sh --sweep | <PR> <head40> <base-branch>"; exit 2; }
one "$1" "$2" "$3"
