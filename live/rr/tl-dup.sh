# tl-dup.sh (L6 6 Dec, XO + observer 22:00 AEDT; STAGED, not live until the XO GOes its minute). Sourced by queue-X-gaterow.sh and
# /tmp/lane_six/queue-X-l1-rows-run.sh. In 24 h, 35 heads ran check-tests-lane TWICE (a cover row and a hand row, 50 slot-hours of hand
# rows): one copy is enough. A tests-lane step is DROPPED (never run) when the OTHER kind already has a check-tests-lane row at the
# same head that is RUNNING or GREEN:
#   hand row  (tag not cover*) -> looks for cover* rows;   cover row (tag cover*) -> looks for non-cover rows.
# Evidence: rr/launch/*.json records with this exact sha whose args name scripts/check-tests-lane.sh; each found tag's host log
# (~/review_lane/detached/<tag>.{sh,log}, read-only, one bh.sh call per host), judged on the tests-lane STEP itself (XO 22:09
# MAJOR), never on the whole row: GREEN = the log has "== rc=0 T:check-tests-lane"; RUNNING = the row's host script carries the
# step ("case T:check-tests-lane in"), the log has no "== rc=... T:check-tests-lane" and no DETACHED-END. A row whose tests-lane
# step was dropped at launch (TL-NOFIX, TL-DUP) has no such step in its script (NOSTEP) and never counts, whatever its other
# gates did. Red, killed or unreadable copies do not count (fail open: the step runs, as today).
# MINOR (XO 22:09): the worker_a slot-letter list in l6_tl_dup is a copy of the fleet's host map; keep it in step with slotpick.
# R37 is NOT exempt (XO): this removes only a second copy. To reverse: remove the two call sites (or this file).
#   l6_tl_dup <head40> <mytag>  -> prints "TL-DUP ..." lines; returns 0 when a running/green copy exists (drop), 1 otherwise.
l6_tl_dup() {
  local H=$1 ME=$2 want t h s1 s2 out found=1 I1=" 1c 1d d b e z g p x r 1e j a i c k f s q h 1b y "
  case "$ME" in cover*) want=lane;; *) want=cover;; esac
  local cands; cands=$(cd /var/tmp/example-lane/rr/launch && grep -lF "$H" -- *.json 2>/dev/null | xargs -r grep -lF 'check-tests-lane.sh' 2>/dev/null \
    | python3 -I -c '
import json, sys
H, want = sys.argv[1], sys.argv[2]
for f in sys.stdin.read().split():
    try: d = json.load(open(f))
    except Exception: continue
    t = d.get("tag", "")
    if d.get("sha") != H or "check-tests-lane.sh" not in d.get("args", ""): continue
    # a cover gives way only to a lane GATE row (T:check-tests-lane + GATEEV, which the signer credits), never to a hand rows-run step
    if want == "lane" and not d.get("script", "").endswith("/queue-X-gaterow.sh"): continue
    if (want == "cover") == t.startswith("cover"): print(t)' "$H" "$want")
  [ -n "$cands" ] || { echo "TL-DUP none ${H:0:8}: no $want tests-lane row at this head"; return 1; }
  s1=; s2=; for t in $cands; do case "$I1" in *" ${t##*-} "*) s1="$s1 $t";; *) s2="$s2 $t";; esac; done
  for h in worker_a worker_b; do
    [ $h = worker_a ] && t=$s1 || t=$s2; [ -n "$t" ] || continue
    out=$(timeout 60 bash /var/tmp/lane-fleet/bh.sh $h run "for t in $t; do l=\$HOME/review_lane/detached/\$t.log; [ -f \$l ] || { echo \"\$t NOLOG\"; continue; }; s=\${l%.log}.sh; if grep -q '^== rc=0 T:check-tests-lane\$' \$l; then echo \"\$t GREEN\"; elif ! grep -q 'case T:check-tests-lane in' \$s 2>/dev/null; then echo \"\$t NOSTEP\"; elif grep -qE '^== rc=.* T:check-tests-lane\$' \$l || grep -q DETACHED-END \$l; then echo \"\$t ENDED-NOT-GREEN\"; else echo \"\$t RUNNING\"; fi; done" 2>/dev/null | grep -E ' (GREEN|RUNNING|ENDED-NOT-GREEN|NOLOG|NOSTEP)$')
    while read -r t s; do [ -n "$t" ] || continue; echo "TL-DUP ${H:0:8} $want row $t: $s"; case "$s" in GREEN|RUNNING) found=0;; esac; done <<< "$out"
  done
  return $found; }
