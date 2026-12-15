#!/bin/bash
# tmpj-watch.sh: page when a build host's /tmp grows or its janitor stops (observer, 15 Dec 2026 23:46 AEDT:
# "growth has to be visible without anyone looking"). Runs on the fleet box from tmpj-watch.timer every 10 min.
#
# For each host it reads, in one ssh: the last line of ~builder/tmp-janitor/janitor.log (tmp-janitor.sh writes one
# per pass, at :17 and :47), the host's clock and uptime, and the live count of top-level /tmp entries. One page per
# host, id "TMP-JANITOR <host>", in ~/train-v3/ALERTS.jsonl (train-page-forward sends it on), raised when
#   - /tmp holds more than TMPJ_MAX_LEFT top-level entries (default 10,000: 15 Dec read 246 on worker_b after 2 h and
#     510 on buildnode_a after 5 h, about 125 an hour; the janitor keeps a day of unread entries, about 3,000, plus fixed
#     names; the outage was at 131,179), or
#   - the janitor wrote no line for over 70 min (two 30-min periods and slack) on a host up longer than that,
# and cleared when both are well again. An unreachable host raises nothing here: that is the watchdog's
# HOST-UNREACHABLE. Source: build-train train/host/tmpj-watch.sh. TMPJ_BH, TMPJ_ALERTS and TMPJ_STATE are for the fixture.
set -uo pipefail
BH=${TMPJ_BH:-/var/tmp/lane-fleet/bh.sh}; AL=${TMPJ_ALERTS:-$HOME/train-v3/ALERTS.jsonl}; SD=${TMPJ_STATE:-$HOME/train-v3}
MAX=${TMPJ_MAX_LEFT:-10000}; GAP=${TMPJ_MAX_GAP_S:-4200}
page() { # host, why ('' clears)
  python3 - "$AL" "$SD/tmpj-page-$1.state" "TMP-JANITOR $1" "$2" <<'PY'
import json, os, sys, time
al, st, aid, why = sys.argv[1:5]; now = int(time.time()); ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
if why and not os.path.exists(st):
    msg = why + ". Owner: the optimiser (build-train train/host/tmp-janitor.sh, ~builder/tmp-janitor/janitor.log)."
    open(al, "a").write(json.dumps({"event": "alert", "id": aid, "severity": "page", "message": msg, "evidence": {"reason": why}, "t": now, "ts": ts}) + "\n")
    open(st, "w").write(str(now))
elif not why and os.path.exists(st):
    t0 = int(open(st).read().strip() or now); os.remove(st)
    open(al, "a").write(json.dumps({"event": "clear", "id": aid, "severity": "page", "message": "cleared after %d s" % (now - t0), "stood_s": now - t0, "t": now, "ts": ts}) + "\n")
PY
}
for h in ${TMPJ_HOSTS:-worker_b node_d-buildnode_a}; do
  out=$(timeout 60 bash "$BH" "$h" run 'echo "LAST $(tail -n 1 ~/tmp-janitor/janitor.log 2>/dev/null)"; echo "NOW $(date +%s) $(cut -d. -f1 /proc/uptime)"; echo "TOPN $(find /tmp -mindepth 1 -maxdepth 1 2>/dev/null | wc -l)"' 2>/dev/null) || continue
  read -r _ now up < <(grep '^NOW ' <<< "$out"); topn=$(sed -n 's/^TOPN //p' <<< "$out"); last=$(sed -n 's/^LAST //p' <<< "$out")
  [[ "$now" =~ ^[0-9]+$ && "$up" =~ ^[0-9]+$ && "$topn" =~ ^[0-9]+$ ]] || continue
  why=""
  [ "$topn" -gt "$MAX" ] && why="$h's /tmp holds $topn top-level entries, over $MAX (the janitor is not keeping up, or something outside builder fills it)"
  lt=0; [ -n "$last" ] && { lt=$(date -u -d "$(cut -d' ' -f1 <<< "$last")" +%s 2>/dev/null) || lt=0; }   # empty: never ran (date -d '' is midnight, not an error)
  if [ "$up" -gt "$GAP" ] && [ $((now - lt)) -gt "$GAP" ]; then
    w="$h's /tmp janitor has written no pass for $(( (now - lt) / 60 )) min (cron line 17,47 * * * * ~/tmp-janitor.sh --apply)"; [ "$lt" = 0 ] && w="$h's /tmp janitor has never written a pass"
    why="${why:+$why; }$w"
  fi
  page "$h" "$why"
  echo "$(date -u +%FT%TZ) $h topn=$topn last_age_s=$((now - lt)) up_s=$up ${why:+PAGE: $why}"
done
