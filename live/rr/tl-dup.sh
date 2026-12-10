# tl-dup.sh (L6 6 Dec, XO + observer 22:00 AEDT; v2-only duplicates L6 10 Dec, see the python filter; STAGED, not live until the XO GOes its minute). Sourced by queue-X-gaterow.sh and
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
    # L6 10 Dec (XO; #84143): only a v2 tests-lane record counts as a duplicate: a rows-run step labelled T:check-tests-lane
    # (tlg-v2/ltl, GATEEV-wrapped since 07:30Z 10 Dec), which the signer credits. A v1 record (a queue-X-gaterow.sh row naming
    # plain scripts/check-tests-lane.sh) is never credited, so it must not block the v2 step that would be (the #84143 deadlock).
    if not (d.get("script", "").endswith("/queue-X-l1-rows-run.sh") and "T:check-tests-lane" in d.get("args", "")): continue
    if (want == "cover") == t.startswith("cover"):
        # observer 10 Dec: a v2 row launched before the rows-run GATEEV install (07:30:54Z) counts while RUNNING only if
        # launched after it; a GREEN one counts only with a GATEEV-VERDICT rc=0 line in its log (checked on the host below).
        try: pre = int(str(d.get("t", "0"))[:10]) < 1796887854
        except Exception: pre = True
        print(t + (":pre" if pre else ""))' "$H" "$want")
  [ -n "$cands" ] || { echo "TL-DUP none ${H:0:8}: no $want tests-lane row at this head"; return 1; }
  local pre=" "; s1=; s2=; for t in $cands; do case "$t" in *:pre) t=${t%:pre}; pre="$pre$t ";; esac
    case "$I1" in *" ${t##*-} "*) s1="$s1 $t";; *) s2="$s2 $t";; esac; done
  for h in worker_a worker_b; do
    [ $h = worker_a ] && t=$s1 || t=$s2; [ -n "$t" ] || continue
    out=$(timeout 60 bash /var/tmp/lane-fleet/bh.sh $h run "for t in $t; do l=\$HOME/review_lane/detached/\$t.log; [ -f \$l ] || { echo \"\$t NOLOG\"; continue; }; s=\${l%.log}.sh; if grep -q '^== rc=0 T:check-tests-lane\$' \$l && grep -q '^GATEEV-VERDICT script=scripts/check-tests-lane.sh rc=0 ' \$l; then echo \"\$t GREEN\"; elif grep -q '^== rc=0 T:check-tests-lane\$' \$l; then echo \"\$t GREEN-NOGATEEV\"; elif ! grep -q 'case T:check-tests-lane in' \$s 2>/dev/null; then echo \"\$t NOSTEP\"; elif grep -qE '^== rc=.* T:check-tests-lane\$' \$l || grep -q DETACHED-END \$l; then echo \"\$t ENDED-NOT-GREEN\"; else echo \"\$t RUNNING\"; fi; done" 2>/dev/null | grep -E ' (GREEN|GREEN-NOGATEEV|RUNNING|ENDED-NOT-GREEN|NOLOG|NOSTEP)$')
    while read -r t s; do [ -n "$t" ] || continue; echo "TL-DUP ${H:0:8} $want row $t: $s"; case "$s" in GREEN) found=0;; RUNNING) case "$pre" in *" $t "*) echo "TL-DUP ${H:0:8} $t RUNNING but launched before the GATEEV install: not counted";; *) found=0;; esac;; esac; done <<< "$out"
  done
  return $found; }
