#!/usr/bin/env bash
# Fleet box, every 5 min (fsched-sync.timer): put the loop script on buildnode_a, start the loop if it is not running,
# and copy its result files to /var/tmp/example-lane/rr/lintcut/state/node_d/ (where L6's grader reads them, L6 15 Dec).
set -u
S=/home/reviewer/src/build-train/train/node_d
# A planned pause (buildnode_a lent or stopped on an XO/observer ruling): with this file the sync starts nothing, copies
# nothing and raises no page. Remove it to resume; the next sync restarts the loop.
[ -e "$HOME/train-v3/FSCHED-PAUSED" ] && { echo "FSCHED-PAUSED ($(head -c 200 "$HOME/train-v3/FSCHED-PAUSED")): nothing done"; exit 0; }
OUT=/var/tmp/example-lane/rr/lintcut/state/node_d
H=contact-489077@example.invalid
umask 077; K=$(mktemp -d /tmp/fsched-k.XXXXXX); trap 'shred -u "$K"/* 2>/dev/null; rmdir "$K"' EXIT
/nonexistent/review/credential-helper-disabled get /example/disabled --out "$K/b1" >/dev/null 2>&1 || { echo "no buildnode_a key"; exit 1; }
# The page (observer 15 Dec): one PAGE id, FSCHED-LOOP node_d, in ~/train-v3/ALERTS.jsonl (train-page-forward sends it to Slack),
# raised when buildnode_a cannot be reached twice running, the loop is not running after a start, nothing under ~/fsched/logs nor
# its heartbeat was written for 90 min, or loop.log's last two lines are PG-DOWN; cleared when all is well again.
AL=$HOME/train-v3/ALERTS.jsonl; PS=$HOME/train-v3/fsched-page.state; PF=$HOME/train-v3/fsched-unreach.count
page() { python3 - "$AL" "$PS" "$1" <<'PY'
import json, os, sys, time
al, st, why = sys.argv[1:4]; now = int(time.time()); ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)); aid = "FSCHED-LOOP node_d"
if why and not os.path.exists(st):
    msg = "The scheduled full runs on node_d buildnode_a have stopped: " + why + ". Owner: the optimiser (build-train train/node_d/, buildnode_a:~/fsched/loop.log)."
    open(al, "a").write(json.dumps({"event": "alert", "id": aid, "severity": "page", "message": msg, "evidence": {"reason": why}, "t": now, "ts": ts}) + "\n")
    open(st, "w").write(str(now))
elif not why and os.path.exists(st):
    t0 = int(open(st).read().strip() or now); os.remove(st)
    open(al, "a").write(json.dumps({"event": "clear", "id": aid, "severity": "page", "message": "cleared after %d s" % (now - t0), "stood_s": now - t0, "t": now, "ts": ts}) + "\n")
PY
}
unreach() { n=$(( $(cat "$PF" 2>/dev/null || echo 0) + 1 )); echo $n > "$PF"; [ $n -ge 2 ] && page "buildnode_a could not be reached or written to ($n syncs running)"; exit 1; }
O="-i $K/b1 -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/var/tmp/lane-nine/offload/known_hosts -o ConnectTimeout=20"
# copy to a new file then rename, so a running loop keeps reading its own copy
scp -q $O "$S/sched-loop.sh" $H:fsched/sched-loop.sh.new || unreach
# the step list, and lane 6's live lint generator and buildcheck step file (read by each new pass)
# (into fsched/.in/ and then moved: a source file that is read-only arrives read-only, and scp cannot overwrite it in place)
ssh $O $H 'mkdir -p ~/fsched/.in && chmod -R u+w ~/fsched/.in' || unreach
scp -q $O "$S/steps.txt" "$S/api-tick.sh" /var/tmp/example-lane/rr/lintcut/gen-lint-steps.py /var/tmp/example-lane/rr/lintcut/buildcheck-steps.txt $H:fsched/.in/ || unreach
ssh $O $H 'cd ~/fsched && mv sched-loop.sh.new sched-loop.sh && mv -f .in/steps.txt .in/api-tick.sh .in/gen-lint-steps.py .in/buildcheck-steps.txt . && if flock -n loop.lock true; then setsid nohup bash sched-loop.sh >> loop.out 2>&1 < /dev/null & echo "LOOP-STARTED $(date -u +%FT%TZ)"; fi; tail -n 2 loop.log 2>/dev/null; sleep 2; r=0; pgrep -f "^bash sched-loop.sh" >/dev/null && r=1; n=$(find logs heartbeat -type f -printf "%T@\n" 2>/dev/null | sort -n | tail -n 1 | cut -d. -f1); echo "HEALTH running=$r age=$(( $(date +%s) - ${n:-0} )) pgdown2=$(tail -n 2 loop.log | grep -c PG-DOWN) ranzero=$(grep " END " loop.log | tail -n 1 | grep -c " ran=0$")"' > "$K/h" || unreach
cat "$K/h"; rm -f "$PF"
read -r _ run age pg2 rz < <(grep '^HEALTH ' "$K/h" | tr '=' ' ' | awk '{print $1, $3, $5, $7, $9}')
why=""; [ "${run:-0}" = 1 ] || why="no loop process on buildnode_a after a start"
[ -z "$why" ] && [ "${age:-0}" -gt 5400 ] && why="nothing written under buildnode_a:~/fsched/logs for $((age/60)) min"
[ -z "$why" ] && [ "${pg2:-0}" = 2 ] && why="its Postgres is down (PG-DOWN twice running)"
# a pass that ended having run no test at all (15 Dec: int's first start died in 2 s, "cargo: No such file", and nothing paged)
[ -z "$why" ] && [ "${rz:-0}" = 1 ] && why="its last pass ran no test at all (ran=0 on the last END line of buildnode_a:~/fsched/loop.log; read that pass's whole.log)"
page "$why"
mkdir -p "$OUT"; umask 022
rsync -a -e "ssh $O" $H:fsched/res/ "$OUT/"
# after a pass: the CodeQL upload and the coverage inventory, on this box, once per result file (fsched-post.sh, own ledger)
for r in "$OUT"/fsched-*.res; do
  [ -e "$r" ] || continue; grep -qx "$(basename "$r" .res)" "$OUT/post.done" 2>/dev/null && continue
  systemd-run --user --quiet --collect --unit="fsched-post-$(basename "$r" .res)" /usr/bin/bash "$(dirname "$(readlink -f "$0")")/fsched-post.sh" "$r" 2>/dev/null || true
done
# main's 4-hourly API tick (api-tick.sh): a red gets its owner within the tick. One OWNER XO line in owners.log (the file the
# scheduled grade writes) naming main's merges since the last green tick, once per result file (own ledger).
OWN=/var/tmp/example-lane/rr/lintcut/state/owners.log; G=/home/reviewer/src/sample_project6
for r in "$OUT"/apitick-main-*.res; do
  [ -e "$r" ] || continue; n=$(basename "$r" .res); grep -qx "$n" "$OUT/apitick.done" 2>/dev/null && continue
  sha=$(grep -oE 'sha=[0-9a-f]{40}' "$r" | tail -n 1 | cut -d= -f2); line=$(grep -P '^\S+\tT:whole\t' "$r" | tail -n 1)
  rc=$(echo "$line" | cut -f1); tests=$(echo "$line" | cut -f3); failed=$(echo "$line" | cut -f4)
  if [ "$rc" = 0 ] && [ "${tests:-0}" -gt 0 ]; then echo "$sha" > "$OUT/apitick-green"
  else
    last=$(cat "$OUT/apitick-green" 2>/dev/null); git -C "$G" fetch -q origin main 2>/dev/null
    m=$( [ -n "$last" ] && git -C "$G" log --first-parent --format='%h %s' "$last..$sha" 2>/dev/null | head -n 30 | cut -c1-100 | paste -sd';' )
    # no test ran = a harness fault of the tick (mine), not a red of main: the optimiser's, never the XO's
    ow=XO; [ "${tests:-0}" -gt 0 ] || ow="OPTIMISER (harness fault: no test ran)"
    echo "$(date -u +%FT%TZ) OWNER $ow main ${sha:0:8}: apitick T:whole rc=$rc tests=$tests failed=$failed (4-hourly API run on node_d buildnode_a, Captain 13 Dec; log buildnode_a:~/fsched/logs/apitick-${sha:0:8}/whole.log); main merges since the last green ${last:0:8}: ${m:-none recorded}" >> "$OWN"
  fi
  echo "$n" >> "$OUT/apitick.done"
done
