#!/bin/bash
# L9 (XO yes 14 Dec 08:3x AEDT, optimiser ask): one stale.log write, started by l9-tcstale.timer every 10 min.
# Appends either the TC-STALE lines of tcstale.sh or "TC-FRESH", each stamped with date -u. Read-only otherwise.
# L9 14 Dec (XO 10:1x AEDT, observer KEEP): every line also carries each branch's LAST VERDICT, read from the newest
# checker's last-run vs last-green files exactly as tc.sh does ("fresh" alone said nothing about red or green).
D=${TCSTALE_D:-/var/tmp/lane-nine/tipcheck}   # TCSTALE_D: the fixture only
# one checker's verdict word + tip: GREEN / LINT-ONLY / RED (the same reading tc.sh makes)
vof() {
  local c=$1 run green lint
  run=$(cut -c1-40 "$D/last-run-$c"); green=$(cut -c1-40 "$D/last-green-$c" 2>/dev/null)
  lint=$(cut -c1-40 "$D/last-exampleuserly-$c" 2>/dev/null)   # L9 14 Dec (observer 14:09 AEDT): a clippy-only red is LINT-ONLY, never RED
  if [ -n "$green" ] && [ "$run" = "$green" ]; then echo "GREEN ${run:0:8}"; elif [ -n "$lint" ] && [ "$run" = "$lint" ]; then echo "LINT-ONLY ${run:0:8} (clippy-workspace; last green ${green:0:8})"; else echo "RED ${run:0:8} (last green ${green:0:8})"; fi
}
# L9 14 Dec (XO + observer 14:43 AEDT): node_a's main mode once compiled int sources (a shared target), so
#  (1) while $D/node_a-not-evidence exists, an node_a checker never gives the verdict: buildnode_a's does, and node_a's is
#      shown after it as "[node_a-...: <verdict>, not evidence]";
#  (2) always: at the same tip, buildnode_a and node_a disagreeing either way gives buildnode_a's word, shown as SPLIT.
#  (3) step-scoped (observer 17:14 AEDT (b) step 2): at the same tip, an node_a RED on a step buildnode_a's run at that tip
#      does NOT have (the slow tier) is a RED like any other: "<branch> RED <tip> (slow tier, node_a): <steps>". The step
#      lists come from each run's own "== rc=N T:<step>" lines in its newest complete log at that tip, never from a fixed
#      list. A disagreement on steps BOTH ran stays (2). Unreadable steps fail closed (RED, "(steps unread)").
# node_a_only_reds <node_a-checker> <tip40>: the node_a red steps at that tip that buildnode_a's run at that tip lacks.
newest_log() { # <glob prefix> <tip8>: the newest log at that tip holding a TC-VERDICT line (a complete run)
  local x; for x in $(ls -t $1*"-$2.log" 2>/dev/null); do grep -aq '^TC-VERDICT' "$x" && { printf '%s' "$x"; return; }; done; }
node_a_only_reds() {
  local t8=${2:0:8} fl bl reds have s out=
  fl=$(newest_log "$D/logs/$1-" "$t8"); bl=$(newest_log "$D/logs/[0-9]" "$t8")
  [ -n "$fl" ] || { printf '(steps unread)'; return; }
  reds=$(grep -aoE '^== rc=[1-9][0-9]* T:[^ ]+' "$fl" | sed 's/.* T://')
  [ -n "$reds" ] || { printf '(steps unread)'; return; }
  [ -n "$bl" ] && have=$(grep -aoE '^== rc=[0-9]+ T:[^ ]+' "$bl" | sed 's/.* T://')
  for s in $reds; do grep -qxF -- "$s" <<< "${have:-}" || out="${out:+$out }$s"; done
  printf '%s' "$out"
}
verdicts() {
  local out= key checkers c best bt f t v b1 f2 fv bv only
  for row in "main|node_a-main main" "int|node_a-slow int"; do
    key=${row%%|*}; checkers=${row#*|}; best=; bt=0; b1=; f2=
    for c in $checkers; do f="$D/last-run-$c"; [ -f "$f" ] || continue
      case $c in node_a-*) f2=$c ;; *) b1=$c ;; esac
      [ -f "$D/node_a-not-evidence" ] && [ "$c" = "$f2" ] && continue
      t=$(stat -c %Y "$f"); [ "$t" -gt "$bt" ] && { best=$c; bt=$t; }; done
    if [ -z "$best" ]; then v="$key NO-VERDICT"; else
      v="$key $(vof "$best")"
      # (2) symmetric (observer 14:47 AEDT): when buildnode_a and node_a last ran the SAME tip and disagree, either way round,
      # buildnode_a's word is the verdict and the line says SPLIT with node_a's word beside it.
      if [ -n "$b1" ] && [ -n "$f2" ] && [ "$(cut -c1-40 "$D/last-run-$f2")" = "$(cut -c1-40 "$D/last-run-$b1")" ]; then
        fv=$(vof "$f2"); bv=$(vof "$b1")
        if [ "${fv%% *}" != "${bv%% *}" ]; then
          only=; [ "${fv%% *}" = RED ] && only=$(node_a_only_reds "$f2" "$(cut -c1-40 "$D/last-run-$f2")")
          if [ -n "$only" ]; then
            best=$f2; v="$key RED $(cut -c1-8 "$D/last-run-$f2") (slow tier, node_a): $only; buildnode_a ${bv%% *} on its own steps"
          else
            best=$b1; v="$key $bv SPLIT (node_a ${fv%% *} same tip: read both by hand)"
          fi
        fi
      fi
      v="$v [$best]"
    fi
    if [ -f "$D/node_a-not-evidence" ] && [ -n "$f2" ]; then v="$v [$f2: $(vof "$f2"), not evidence]"; fi
    out="${out:+$out / }$v"
  done
  printf '%s' "$out"
}
# L9 14 Dec (XO 20:0x AEDT): node_a free GB on every line; "NODE_A-LOW-ENTER" the first time it is under 150 GB (the
# previous line was not low), so the optimiser can clear idle targets before the 120 GB floor makes main's node_a check blind.
# One df over ssh, pinned host key, capped at 25 s; unreadable = "?" (never low, never an alarm).
node_a_free() { [ -n "${TCSTALE_FREE:-}" ] && { printf '%s' "$TCSTALE_FREE" | tr -dc 0-9; return; }   # TCSTALE_FREE: the fixture only
  timeout 25 ssh -n -i /home/reviewer/.review-disabled/identity-unavailable -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes \
    -o ConnectTimeout=10 contact-5ec9ae@example.invalid 'df --output=avail -B1G "$HOME" | tail -n 1' 2>/dev/null | tr -dc 0-9; }
fg=$(node_a_free); fl="node_a-free=${fg:-?}G"
if [ -n "$fg" ] && [ "$fg" -lt 150 ]; then
  if tail -n 1 "$D/stale.log" 2>/dev/null | grep -q 'NODE_A-LOW'; then fl="$fl NODE_A-LOW"; else fl="$fl NODE_A-LOW-ENTER (under 150 GB)"; fi
fi
o=$(bash "$D/tcstale.sh")
t=$(date -u +%H:%M:%SZ); vv=$(verdicts)
if [ -n "$o" ]; then printf '%s %s | %s | %s\n' "$t" "$(printf '%s' "$o" | tr '\n' ';')" "$vv" "$fl" >> "$D/stale.log"; else echo "$t TC-FRESH $vv | $fl" >> "$D/stale.log"; fi
exit 0
