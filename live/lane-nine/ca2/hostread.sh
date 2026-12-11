#!/bin/bash
# hostread.sh <PR:sha8>... : run ON a build host (bh.sh <host> run "bash -s -- <args>" < hostread.sh). L9 4 Dec, Program C C-A2.
# For every row log at that head (any tag that starts with a letter and ends -<sha8>-<slot>; L9 9 Dec, observer order via
# XO: rows are found by the HEAD COMMIT, not by the change number in the name; train-verdict uses the number only as a
# second key), print:
#   ROW <tag> <ended 0|1> <start_utc> <end_utc|->      (a row moved by slot-mover is skipped: its new tag is listed itself)
#   STEP <tag> <rc> <label>                             (one per "== rc=N <label>" line)
#   TAIL <tag> <label> <text>                           (red steps only: up to 40 raw lines; the box redacts and caps them)
# Read-only. Prints nothing for a PR with no rows.
cd ~/review_lane/detached 2>/dev/null || exit 0
seen=
for a in "$@"; do
  p=${a%%:*}; s=${a##*:}
  [[ $p =~ ^[0-9]+$ && $s =~ ^[0-9a-f]{8}$ ]] || continue
  [[ " $seen " == *" $s "* ]] && continue; seen="$seen $s"      # two asked changes at one head: list its rows once
  for f in $(ls -t 2>/dev/null | grep -E "^[a-z][a-z0-9-]*-${s}-[a-z0-9]+\.log$"); do
    t=${f%.log}
    grep -q '^MOVED-TO ' "$f" && continue
    st=$(grep -m1 'REMOTE-RUN START' "$f" | grep -oE 'utc=[0-9T:-]+Z' | cut -d= -f2)
    en=$(grep -m1 -E '^DETACHED-END' "$f" | grep -oE 'utc=[0-9T:-]+Z' | cut -d= -f2)
    echo "ROW $t $([ -n "$en" ] && echo 1 || echo 0) ${st:--} ${en:--}"
    pn=0; grep -nE '^== rc=[0-9]+ ' "$f" | while IFS= read -r l; do
      n=${l%%:*}; l=${l#*:}; rc=$(sed -E 's/^== rc=([0-9]+) .*/\1/' <<< "$l"); lab=$(cut -d' ' -f3 <<< "$l" | cut -c1-120)
      echo "STEP $t $rc $lab"
      p0=$pn; pn=$n; [ "$rc" = 0 ] && continue
      # a gate row's own gate log (<tag minus slot>-<gate>-HHMMSS.log), else this step's own lines (after the previous step's rc line)
      g=$(ls -t ~/review_lane/raw/gate-logs/"${t%-*}"-"${lab#T:}"-[0-9]*.log 2>/dev/null | head -n 1)
      lo=$(( n - 400 > p0 + 1 ? n - 400 : p0 + 1 ))
      if [ -n "$g" ]; then src=$(tail -n 400 "$g"); else src=$(sed -n "${lo},$((n - 1))p" "$f"); fi
      src=$(grep -vE '^(REMOTE-RUN |DETACHED-|== rc=|GATEEV|MOVED-TO )' <<< "$src")    # the row's own bookkeeping is no tail
      e=$(awk '/panicked at/ {print; if ((getline x) > 0) print x; next}
               /test result: ok|failed-tests=0|failed-binaries=0/ {next}
               /^[[:space:]]*error(\[|:)|FAILED|^[[:space:]]*\[FAIL|^[[:space:]]*FAIL[: ]|failed-tests=[1-9]|^[[:space:]]*(left|right):|timed out|assertion/' <<< "$src" | tail -n 40)
      [ -n "$e" ] || e=$(grep -v '^\s*$' <<< "$src" | tail -n 20)
      while IFS= read -r x; do echo "TAIL $t $lab $(cut -c1-300 <<< "$x")"; done <<< "$e"
    done
  done
done
echo HOSTREAD-END
