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
# L9 14 Dec (XO MAJOR, 00:1x AEDT 15 Dec: a false red at 23:21 and a false green at 00:10 came from "newest file wins"):
#  TIER-RED rule, which replaces the newest-file pick and rules (2) SPLIT and (3) step-scoped above:
#  each evidence tier (checker) keeps its OWN word from its own last-run vs last-green; a tier's RED stands until THAT tier
#  runs green (its own last-run = its own last-green), and no other tier's green clears it. The branch word is RED when any
#  evidence tier is RED, else LINT-ONLY when any is LINT-ONLY, else GREEN. The line names the deciding tier [c] (the newest
#  red tier; else the newest tier) and then every other evidence tier's own word in {c: word}. Rule (1) stays: while
#  $D/node_a-not-evidence exists an node_a tier is shown "not evidence" and never decides.
verdicts() {
  local out= key checkers c f t w r br best bt word others fv
  # L9 15 Dec (observer 12:44 AEDT): buildnode_a's tiers are retired; int's fast tier is node_a-int, and until it has given a
  # verdict the line says it is ABSENT, so no older red or green reads as current.
  for row in "main|node_a-main" "int|node_a-int node_a-slow"; do
    key=${row%%|*}; checkers=${row#*|}; best=; bt=0; word=; others=; fv=; pv=
    for c in $checkers; do f="$D/last-run-$c"; [ -f "$f" ] || continue
      # L9 14 Dec (XO 20:3xZ, K-run): while $D/paused-<checker> exists that tier is PAUSED: the line shows its reason and its
      # last word, and its GREEN never decides (a paused tier cannot read as a fresh green). Its RED or LINT-ONLY still
      # stands and still decides (TIER-RED rule: only that tier running green clears it).
      if [ -f "$D/paused-$c" ]; then pv="${pv:+$pv; }$c: PAUSED ($(head -c 100 "$D/paused-$c" | tr -d '\n')), last $(vof "$c")"
        case $(vof "$c") in GREEN*) continue ;; esac; fi
      case $c in node_a-*) [ -f "$D/node_a-not-evidence" ] && { fv="$c: $(vof "$c"), not evidence"; continue; } ;; esac
      w=$(vof "$c"); w=${w%% *}; t=$(stat -c %Y "$f")
      # rank: RED 3 > LINT-ONLY 2 > GREEN 1; ties go to the newer last-run file
      case $w in RED) r=3 ;; LINT-ONLY) r=2 ;; *) r=1 ;; esac
      if [ -z "$best" ] || [ "$r" -gt "$br" ] || { [ "$r" -eq "$br" ] && [ "$t" -gt "$bt" ]; }; then best=$c; br=$r; bt=$t; fi
    done
    if [ -z "$best" ]; then v="$key NO-VERDICT"; else
      v="$key $(vof "$best") [$best]"
      for c in $checkers; do [ "$c" = "$best" ] && continue; [ -f "$D/last-run-$c" ] || continue
        case $c in node_a-*) [ -f "$D/node_a-not-evidence" ] && continue ;; esac
        [ -f "$D/paused-$c" ] && continue
        others="${others:+$others; }$c: $(vof "$c")"; done
      [ -n "$others" ] && v="$v {$others}"
    fi
    # L9 15 Dec (observer 12:46 AEDT): the slow tier runs only when both fast tips are checked; show its last-run age in minutes
    [ "$key" = int ] && [ -f "$D/last-run-node_a-slow" ] && v="$v [slow last-run $(( ($(date +%s) - $(stat -c %Y "$D/last-run-node_a-slow")) / 60 )) min ago]"
    [ "$key" = int ] && [ ! -f "$D/last-run-node_a-int" ] && v="$v [int-fast: ABSENT, no verdict yet (buildnode_a tier retired 00:48Z; node_a-int starts with the next pass)]"
    [ -n "$fv" ] && v="$v [$fv]"
    [ -n "$pv" ] && v="$v [$pv]"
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
# L9 15 Dec (L6 ask on the XO and observer order): " | TRAIN-PAGE: <ts> <id> <text>" for the NEWEST UNRESOLVED page-severity
# alert in the train watchdog's ALERTS.jsonl (its last alert/clear event for that id is an alert with severity page) RAISED IN THE
# LAST 24 H, plus "(+N older unresolved)" when unresolved pages older than 24 h exist (observer 13:23 AEDT, option (b)); only older
# ones: "TRAIN-PAGE: none in 24 h (+N older unresolved)". No unresolved page = no field. Read-only, capped at 10 s; any failure
# prints nothing and never fails the line. The text loses newlines and "|" (this line's field separator) and is cut to 120 chars.
# TCSTALE_ALERTS and TCSTALE_NOW: the fixture only.
train_page() { timeout 10 python3 -I -c 'import json,sys,time
last={}
for l in open(sys.argv[1], errors="replace"):
    try: e=json.loads(l)
    except Exception: continue
    if isinstance(e, dict) and e.get("event") in ("alert","clear"): last[e.get("id")]=e
tt=lambda e: e.get("t") if isinstance(e.get("t"), (int, float)) else 0
now=float(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else time.time()
p=[e for e in last.values() if e.get("event")=="alert" and e.get("severity")=="page"]
fresh=[e for e in p if now - tt(e) <= 86400]
older=len(p) - len(fresh)
tail=" (+%d older unresolved)" % older if older else ""
if fresh:
    e=max(fresh, key=tt)
    m=" ".join(str(e.get("message","")).replace("|"," ").split())[:120]
    i=" ".join(str(e.get("id","")).replace("|"," ").split())
    print("TRAIN-PAGE: %s %s %s%s" % (e.get("ts",""), i, m, tail))
elif older:
    print("TRAIN-PAGE: none in 24 h%s" % tail)' "${TCSTALE_ALERTS:-/home/reviewer/train-v3/ALERTS.jsonl}" "${TCSTALE_NOW:-}" 2>/dev/null | head -n 1; }
tp=$(train_page); [ -n "$tp" ] && fl="$fl | $tp"
o=$(bash "$D/tcstale.sh")
t=$(date -u +%H:%M:%SZ); vv=$(verdicts)
if [ -n "$o" ]; then printf '%s %s | %s | %s\n' "$t" "$(printf '%s' "$o" | tr '\n' ';')" "$vv" "$fl" >> "$D/stale.log"; else echo "$t TC-FRESH $vv | $fl" >> "$D/stale.log"; fi
exit 0
