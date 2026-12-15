#!/bin/bash
# tipcheck tc2.sh: one advisory run on node_a-developer2 (remote-l10's VM): MODE=main (main's newest tip: fast,
# flutter, rust tiers) or MODE=slow (int's newest tip: the three contract binaries). Observer direction via XO 14 Dec.
# The VM fetches from GitHub itself; this side only names the tip it expects and records the result.
# Exit: 0 green or same-tip-last-green, 4 same-tip-last-not-green, 1 red, 3 could not look.
set -u
. "${TC_CLASS:-/var/tmp/lane-nine/tipcheck/tcclass.sh}"   # L9 14 Dec (observer 14:09 AEDT): LINT-ONLY vs RED
MODE=${1:?usage: tc2.sh main|int|slow}
D=${TC_D:-/var/tmp/lane-nine/tipcheck}; G=${TC2_G:-/var/tmp/lane-nine/dryG.git}   # TC_D, TC_CLASS, TC2_G: the fixture only
export GIT_OPTIONAL_LOCKS=0
export GIT_ALTERNATE_OBJECT_DIRECTORIES=/home/reviewer/src/sample_project/.git/objects:/home/reviewer/src/sample_project2/.git/objects:/home/reviewer/src/sample_project3/.git/objects:/home/reviewer/src/sample_project4/.git/objects:/home/reviewer/src/sample_project5/.git/objects
case $MODE in main) REF=main ;; int|slow) REF=integration/ExampleOrg-agents ;; *) exit 2 ;; esac   # L9 15 Dec (observer 12:44 AEDT): int = the main mode's tiers at int's tip
HOST=contact-5ec9ae@example.invalid
SSHO=(-i /home/reviewer/.review-disabled/identity-unavailable -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=15 -o ServerAliveInterval=30)
mkdir -p "$D/logs"
git -C "$G" fetch -q origin "+refs/heads/$REF:refs/l9/tc2/$MODE" || { echo "TC2 could-not-look: fetch"; exit 3; }
tip=$(git -C "$G" rev-parse "refs/l9/tc2/$MODE")
if [ -z "${FORCE:-}" ] && [ "$tip" = "$(cat "$D/last-run-node_a-$MODE" 2>/dev/null)" ]; then if [ "$tip" = "$(cat "$D/last-exampleuserly-node_a-$MODE" 2>/dev/null)" ]; then echo "TC2 $MODE same tip ${tip:0:8} (last verdict LINT-ONLY (clippy-workspace), not re-run; lint is swept at the cut)"; exit 0; elif [ "$tip" = "$(cat "$D/last-green-node_a-$MODE" 2>/dev/null)" ]; then echo "TC2 $MODE same tip ${tip:0:8} (last verdict GREEN, not re-run)"; exit 0; else echo "TC2 $MODE same tip ${tip:0:8} (last verdict NOT GREEN, not re-run: still RED)"; exit 4; fi; fi
if [ "$MODE" = slow ]; then   # XO 14 Dec (corrects the 200 GB hold: that was for A5): the slow tier runs while node_a has at least 120 GB free
  fr=$(ssh -n "${SSHO[@]}" "$HOST" 'df --output=avail -B1 "$HOME" | tail -n 1 | tr -dc 0-9') || { echo "TC2 could-not-look: ssh"; exit 3; }
  if [ "${fr:-0}" -lt $((120 * 1024 * 1024 * 1024)) ]; then echo "TC2 slow held: node_a free $((fr / 1073741824)) GB (needs 120 GB)"; exit 0; fi
fi
# L9 14 Dec: copy then rename, so a run2.sh that is still executing on the VM is never rewritten under it
ssh -n "${SSHO[@]}" "$HOST" 'mkdir -p ~/l9tc' && scp -q "${SSHO[@]}" "$D/run2.sh" "$HOST:l9tc/run2.sh.new" \
  && ssh -n "${SSHO[@]}" "$HOST" 'mv -f ~/l9tc/run2.sh.new ~/l9tc/run2.sh' || { echo "TC2 could-not-look: ssh"; exit 3; }
t0=$(date -u +%Y%m%dT%H%M%SZ); s0=$(date +%s)
log="$D/logs/node_a-$MODE-$t0-${tip:0:8}.log"
# L9 14 Dec (XO): the cap counts the run's OWN time only. Time spent yielding to remote-l10 (run2.sh prints
# "TC-YIELD total=N") extends it, up to TC2_YIELD_MAX. On the cap, stop the remote run2.sh (it would otherwise outlive
# the local ssh and hold /tmp/l9-tipcheck.lock) and record a CAPPED verdict: could-not-look, never green or red.
OWN_CAP=${TC2_OWN_CAP:-1500}; YMAX=${TC2_YIELD_MAX:-3600}; POLL=${TC2_POLL:-15}
# L9 15 Dec (observer 12:44 AEDT): a fast mode (main, int) no longer yields, and its pass time is reported, not hidden by a
# tight cap: only a 5400 s safety stop (a hung run), under tc-once's 5700 s timeout. The slow tier keeps 1500 s + yield.
case $MODE in main|int) OWN_CAP=${TC2_OWN_CAP:-5400} ;; esac
# L9 15 Dec (observer 14:33 AEDT): a slow pass gives up its turn once it has yielded more than TC2_SLOW_YIELD_OUT
# (600 s) in total: it ends "TC-VERDICT YIELDED-OUT ... not a verdict" (last-run unchanged), the firing ends and the
# lock is free, so the next firing runs the fast tiers first. TC2_NOYIELD=1 (tc-once's 180-min overdue run) runs slow
# without yielding at all (run2.sh "noyield"), so the label gates still get their run.
SLOW_YOUT=${TC2_SLOW_YIELD_OUT:-600}; yout=
ssh -n "${SSHO[@]}" "$HOST" "bash ~/l9tc/run2.sh $MODE $tip${TC2_NOYIELD:+ noyield}" > "$log" 2>&1 &
sp=$!; capped=""
while kill -0 "$sp" 2>/dev/null; do
  sleep "$POLL"
  kill -0 "$sp" 2>/dev/null || break
  el=$(( $(date +%s) - s0 ))
  y=$(grep -aoE '^TC-YIELD total=[0-9]+' "$log" | tail -n 1 | grep -oE '[0-9]+$'); y=${y:-0}
  yc=$y; [ "$yc" -gt "$YMAX" ] && yc=$YMAX
  if [ "$MODE" = slow ] && [ -z "${TC2_NOYIELD:-}" ] && [ "$y" -gt "$SLOW_YOUT" ]; then
    capped=1; yout="yielded ${y}s, over the ${SLOW_YOUT}s slow budget: the fast tiers go first"
    ssh -n "${SSHO[@]}" "$HOST" "pkill -TERM -f '^bash /home/reviewer/l9tc/run2.sh $MODE '" >/dev/null 2>&1
    sleep 2; kill "$sp" 2>/dev/null
    break
  fi
  if [ "$el" -gt $((OWN_CAP + yc)) ]; then
    if [ "$y" -ge "$YMAX" ]; then capped="yielded ${y}s reached the ${YMAX}s yield cap; own $((el - yc))s"; else capped="own run time $((el - yc))s over the ${OWN_CAP}s cap; yielded ${y}s not counted"; fi
    ssh -n "${SSHO[@]}" "$HOST" "pkill -TERM -f '^bash /home/reviewer/l9tc/run2.sh $MODE '" >/dev/null 2>&1
    sleep 2; kill "$sp" 2>/dev/null
    break
  fi
done
wait "$sp"; rc=$?
if [ -n "$yout" ]; then echo "TC-VERDICT YIELDED-OUT ($yout; not a verdict) mode=$MODE tip=$tip" >> "$log"
elif [ -n "$capped" ]; then echo "TC-VERDICT CAPPED ($capped) mode=$MODE tip=$tip" >> "$log"; fi
secs=$(( $(date +%s) - s0 ))
v=$(grep -aE '^TC-VERDICT ' "$log" | tail -n 1)
case $v in "TC-VERDICT GREEN"*|"TC-VERDICT RED"*) echo "$tip" > "$D/last-run-node_a-$MODE" ;; esac
case $v in "TC-VERDICT GREEN"*) echo "$tip" > "$D/last-green-node_a-$MODE" ;; esac
cls=$(tc_class "${v:-}")
case $cls in LINT-ONLY) echo "$tip" > "$D/last-exampleuserly-node_a-$MODE" ;; esac
tiers=$(awk '/^== rc=/{for(i=1;i<=NF;i++){if($i~/^tier=/)t=substr($i,6); if($i~/^secs=/)s=substr($i,6)}; sum[t]+=s} END{for(t in sum) printf "%s\"%s\":%d", (n++?",":""), t, sum[t]}' "$log")
disk=$(grep -aoE '^TC-DISK target=[0-9]*' "$log" | tail -n 1 | cut -d= -f2)
yl=$(grep -aoE '^TC-DISK .*yielded=[0-9]+' "$log" | grep -oE '[0-9]+$')
printf '{"utc":"%s","host":"node_a-developer2","mode":"%s","tip":"%s","ssh_rc":%s,"secs":%s,"yielded_secs":"%s","tier_secs":{%s},"target_bytes":"%s","verdict":"%s","class":"%s","log":"%s"}\n' \
  "$t0" "$MODE" "$tip" "$rc" "$secs" "${yl:-}" "$tiers" "${disk:-}" "${v:-NO-VERDICT}" "$cls" "$log" >> "$D/runs.jsonl"
echo "TC2 $MODE ${tip:0:8} ${v:-NO-VERDICT rc=$rc} secs=$secs log=$log"
case $cls in LINT-ONLY) echo "TC2 $MODE LINT-ONLY (clippy-workspace) ${tip:0:8}: not an int/main RED (observer 14:09 AEDT: lint is swept at cut points only)" ;; RED) echo "TC2 $MODE RED ($(tc_reds "$v")) ${tip:0:8}" ;; esac
case $cls in GREEN|LINT-ONLY) exit 0 ;; RED) exit 1 ;; *) exit 3 ;; esac
