#!/bin/bash
# L9: one tip-check pass for a systemd timer (replaces the 2 h shell loops). $1 = main | int | node_a.
D=${TC_D:-/var/tmp/lane-nine/tipcheck}; L="$D/loop-$1.log"; t(){ date -u +%H:%M:%SZ; }
# One pass at a time per name (the unit is oneshot too); each checker call is capped so a hung ssh never blocks the timer.
exec 9>"$D/.lock-tc-$1"; flock -n 9 || { echo "$(t) $1 SKIP: previous pass still running" >> "$L"; exit 0; }
TO=3000
case "$1" in
  main)  out=$(TC_BR=main timeout $TO bash "$D/tc.sh" 2>&1); rc=$?; echo "$(t) main rc=$rc $(printf '%s' "$out" | tail -n 1 | cut -c1-240)" >> "$L"; [ $rc = 1 ] && echo "$(t) TC-MAIN-RED" >> "$L";;
  int)   [ -e "$D/INT-DEAD" ] && { echo "$(t) int SKIP: integration/ExampleOrg-agents is dead (INT-DEAD, XO 23 Dec)" >> "$L"; exit 0; }; out=$(timeout $TO bash "$D/tc.sh" 2>&1); rc=$?; echo "$(t) int rc=$rc $(printf '%s' "$out" | tail -n 1 | cut -c1-240)" >> "$L"; [ $rc = 1 ] && echo "$(t) TC-INT-RED" >> "$L";;
  # L9 15 Dec (observer, train manager, 12:44 AEDT): int-fast, then main-fast (each runs only when its tip moved: tc2.sh's
  # same-tip check); the slow tier runs only when BOTH fast tips are checked (each fast mode's last-run = its fetched tip),
  # and is the first to drop.
  # L9 15 Dec (observer 13:46 AEDT, defect): the gate re-reads both tips from GitHub (ls-remote) immediately before slow.
  # The refs the fast passes fetched are as old as their start, so a tip that moved during a pass counted as checked and
  # slow ran ~30 min ahead of an unchecked tip. A tip that cannot be read counts as unchecked (fail closed: SKIP).
  # Starvation bound (observer 13:48 AEDT): when every reason is a MOVED tip (none unreadable) and slow's own last run is
  # over 180 min old (its last-run file's age; no file = overdue), slow runs anyway: it carries the W1 tripwire and the
  # route-authz test at int. TC_D, TC_LSREMOTE (a file of ls-remote output), TC_NOW: the fixture only.
  node_a) G=/var/tmp/lane-nine/dryG.git
    lsr(){ if [ -n "${TC_LSREMOTE:-}" ]; then cat "$TC_LSREMOTE"; else GIT_OPTIONAL_LOCKS=0 timeout 60 git -C "$G" ls-remote origin refs/heads/main refs/heads/integration/ExampleOrg-agents 2>/dev/null; fi; }
    for m in int main slow; do
      # L6 23 Dec (XO, install first): integration/ExampleOrg-agents is dead (merged into main 21 Dec; nothing targets it). With
      # $D/INT-DEAD present, the int fast mode and the slow tier (int's tip) are skipped; rm INT-DEAD = undo.
      if [ -e "$D/INT-DEAD" ] && [ "$m" != main ]; then echo "$(t) node_a $m SKIP: integration/ExampleOrg-agents is dead (INT-DEAD, XO 23 Dec)" >> "$L"; continue; fi
      NY=; if [ "$m" = slow ]; then ok=1; why=; rt=$(lsr)
        # observer 14:37 AEDT: overdue (last run over 180 min, or none) is judged once, before the tips: an overdue slow
        # runs without yielding on either path, tips checked or tips moved.
        sf="$D/last-run-node_a-slow"; now=${TC_NOW:-$(date +%s)}
        if [ -f "$sf" ]; then sage=$(( (now - $(stat -c %Y "$sf")) / 60 )); else sage=never; fi
        od=; { [ "$sage" = never ] || [ "$sage" -gt 180 ]; } && od=1
        for fm in int main; do
          case $fm in int) br=integration/ExampleOrg-agents ;; main) br=main ;; esac
          r=$(printf '%s\n' "$rt" | awk -v b="refs/heads/$br" '$2 == b { print $1; exit }'); lr=$(cut -c1-40 "$D/last-run-node_a-$fm" 2>/dev/null)
          if [ -z "$r" ]; then ok=; why="$why; $fm tip unreadable"
          elif [ "$r" != "$lr" ]; then ok=; why="$why; $fm tip ${r:0:8} unchecked (last verdict ${lr:0:8})"; fi
        done
        if [ -z "$ok" ] && [ -n "$od" ] && [ -n "$why" ] && [[ "$why" != *unreadable* ]]; then
          echo "$(t) node_a slow RUN (overdue $sage min; fast tips moved; no yielding)${why/#; / (}${why:+)}" >> "$L"; ok=1; NY=1
        elif [ -n "$ok" ] && [ -n "$od" ]; then
          echo "$(t) node_a slow RUN (overdue $sage min; fast tips checked; no yielding)" >> "$L"; NY=1
        fi
        [ -n "$ok" ] || { echo "$(t) node_a slow SKIP: a fast tier's tip is not yet checked (int-fast and main-fast go first)${why/#; / (}${why:+)}" >> "$L"; continue; }
      fi
      # L9 27 Dec (observer YES 02:30 AEDT via XO): 7500 / 7800, until the optimiser's lasting cure. UNDO, one line: take out
      # "TC2_OWN_CAP=7500" (tc2.sh's own value for main is 5400) and put "timeout 5700" back.
      out=$(TC2_OWN_CAP=7500 TC2_NOYIELD=$NY timeout 7800 bash "$D/tc2.sh" $m 2>&1); rc=$?; line="$(t) node_a $m rc=$rc $(printf '%s' "$out" | tail -n 2 | tr '\n' ' ' | cut -c1-260)"; echo "$line" >> "$L"; [ $rc = 1 ] && { echo "$(t) TC2-$m-RED (recorded, continuing)" >> "$L"; echo "$line" >> "$D/red.log"; }
    done;;
  *) echo "usage: $0 main|int|node_a" >&2; exit 2;;
esac
exit 0
