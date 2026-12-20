#!/bin/bash
# L6 1 Dec PARALLEL variant (XO lever 6; exec /var/tmp/l6-docsgate-exec-par.py shipped each run; res -> l6-<n>-res-<host>-par.json). run the select arm on a build host. vecrow/<PR> (one slot-l vec tag, must carry the head sha8) skips check-vector-security-suites.sh in that arm (XO GO 1 Dec). args: <worker_a|worker_b> name:sha ... . check-required-contexts-are-produced runs on node_c (needs gh) when selected.
# L6 2 Dec XO LAUNCH PAUSE: hold a new arm while rr/LAUNCH-PAUSE.txt exists (checked every 30 s); running arms are unaffected.
# L6 1 Dec 16:0xZ (XO: throttling never blocks testing): arm-level ssh cap 3600 -> 7200 s; gates and per-gate timeouts unchanged. Backup .bak-3600.
while [ -e /var/tmp/example-lane/rr/LAUNCH-PAUSE.txt ]; do sleep 30; done
set -u; HOSTN=$1; shift
case $HOSTN in worker_a) IP=198.51.100.66;; worker_b) IP=198.51.100.243;; *) echo "bad host"; exit 2;; esac
# L8 5 Dec (observer 11:30 GUEST ROUTE (c)): arm keys are data. Each "<PR>:<head>" reaches git and the remote ssh command text
# ("bash -s -- $n ..."), so before any key is fetched or anything shipped: PR 1-7 digits, head 7-40 lowercase hex, else
# "ARM-KEY-REFUSED" and nothing runs (exit 2). A newline or ; or $(...) can never pass.
for a in "$@"; do [[ "$a" =~ ^[0-9]{1,7}:[0-9a-f]{7,40}$ ]] || { echo "ARM-KEY-REFUSED: an argument is not <PR digits>:<head hex>; nothing run"; exit 2; }; done
K=/var/tmp/build-train/ec2/known_hosts-interim; D=$(mktemp -d /dev/shm/l6k.XXXX); chmod 700 $D; trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null; chmod 600 $D/k
S="ssh -i $D/k -o UserKnownHostsFile=$K -o StrictHostKeyChecking=yes -o BatchMode=yes builder@$IP"
$S "cat > /var/tmp/l6-docsgate-exec-par.py" < /var/tmp/l6-docsgate-exec-par.py || { echo "PAR-EXEC-SHIP-FAIL"; exit 3; }
# L6 1 Dec 19:5xZ (XO): the signer binds an arm only through run-<PR>-par.log. In a batch, stdout is the batch .out, so each
# member's lines are ALSO appended to its own run-<PR>-par.log; when stdout already is that file (single-PR launch) nothing is doubled.
emit(){ local PL=/var/tmp/example-lane/arm_worker/run-$1-par.log; if [ "$(readlink -f /proc/$$/fd/1)" = "$PL" ]; then cat; else tee -a "$PL"; fi; }
# L6 3 Dec (XO GO, L9 #158): a push failure is ARM-NOT-RUN (relaunch) with any stale result removed; see arm-pushfail.sh.
. /var/tmp/example-lane/arm_worker/arm-pushfail.sh
for a in "$@"; do n=${a%%:*}; h=${a#*:}
  GR=/home/reviewer/src/sample_project6; git -C $GR cat-file -e $h^{commit} 2>/dev/null || git -C $GR fetch -q origin +pull/$n/head:refs/l6/pr$n 2>/dev/null; git -C $GR cat-file -e $h^{commit} 2>/dev/null || git -C $GR fetch -q origin $h 2>/dev/null; git -C $GR cat-file -e $h^{commit} 2>/dev/null || { arm_push_fail $n $h $HOSTN "head $h not fetchable"; continue; }
  # L6 4 Dec (Program C, C-A1/C-A3): who may arm. A head of a DENY PR (unlisted author, fork, draft, hold, not on main, old
  # head) is never armed; a GUEST head only through arm-guest.sh (its own per-host guest lock, L6_GUEST_ARM=1). Fleet heads,
  # merge commits and anything the gate cannot place (NONE) arm exactly as before.
  hf=$(git -C $GR rev-parse -q --verify "$h^{commit}" 2>/dev/null || echo "$h")
  gv=$(python3 ${L6_GUEST_GATE:-/var/tmp/example-lane/rr/guest_gate.py} sha "$hf" 2>/dev/null | head -n 1)
  [ -e "${L6_GUEST_GATE:-/var/tmp/example-lane/rr/guest_gate.py}" ] && [ -z "$gv" ] && gv="UNKNOWN 0 the gate printed nothing"   # review H1
  case "$gv" in DENY*|UNKNOWN*) echo "$n ARM-REFUSED $gv (relaunch the arm)"; echo "ARM-REFUSED $n head=${hf:0:8} $gv" >&2; continue;;
    GUEST*) [ "${L6_GUEST_ARM:-}" = 1 ] || { echo "$n ARM-REFUSED guest head ${hf:0:8}: a guest arm runs only through arm-guest.sh (guest host lock)"; continue; };; esac
  out=$(bash /var/tmp/lane-fleet/push-refs.sh $( [ "$HOSTN" = worker_b ] && echo build-2604 || echo $HOSTN ) $h $n 2>&1); mb=$(echo "$out" | grep -oE '^MERGE-BASE [0-9a-f]{40}' | cut -d' ' -f2)
  # Build-train optimiser 12 Dec (observer-approved plan): the ref push-refs.sh took that merge-base against ("base=<ref>") goes to the
  # arm as L6_ARM_BASEREF (env, safe chars only; empty when absent): the host selector then reads local-gates.tsv from that base tip.
  bref=$(echo "$out" | grep -oE '^MERGE-BASE [0-9a-f]{40} base=origin/[A-Za-z0-9._/-]+$' | head -n 1 | sed 's/^.* base=//'); case "$bref" in *..*) bref=;; esac
  [ -n "$mb" ] || { arm_push_fail $n $h $HOSTN "$(echo "$out" | tail -n 2 | tr '\n' ' ')"; continue; }
  vr=; [ -s /var/tmp/example-lane/arm_worker/vecrow/$n ] && vr=$(head -n 1 /var/tmp/example-lane/arm_worker/vecrow/$n | tr -dc 'a-z0-9-')  # XO 1 Dec: vec suite graded by the slot-l row
  case "$vr" in "") ;; *-${h:0:8}-l) ;; *) echo "$n VECROW-IGNORED $vr (not slot l at ${h:0:8}): vec suite stays in the arm" | emit $n; vr=;; esac
  # L6 12 Dec (Captain #3/#4 via optimiser: GATES34) v2, Part D: while the dev box has rr/GATES34-SCHEDULED (GATES34_SCHEDULED_FILE overrides) the arm gets
  # L6_ARM_G34=1 (remote-arm-par.sh: the always-run gates and check-anchors leave the per-PR arm). Absent: the command is as before.
  g34=; [ -e "${GATES34_SCHEDULED_FILE:-/var/tmp/example-lane/rr/GATES34-SCHEDULED}" ] && g34=1
  timeout 7200 $S "${bref:+L6_ARM_BASEREF=$bref }${g34:+L6_ARM_G34=1 }bash -s -- $n $mb $vr" < /var/tmp/example-lane/arm_worker/remote-arm-par.sh | sed "s/^/$n /" | emit $n
  $S "cat /tmp/l6-$n-res-par.json" > /var/tmp/example-lane/arm_worker/l6-$n-res-$HOSTN-par.json 2>/dev/null
  # L6 9 Dec (XO + observer 23:40Z): migration ORDER beside the migration uniqueness/safety/immutable gates. L9's read-only
  # check-migration-order.sh runs here on the dev box against the PR's base tip (main -> origin/main, anything else ->
  # origin/integration/ExampleOrg-agents, the script's own default) and is appended to the res json as one more gate:
  # rc 0 = OK or NONE, 1 = BAD (a new version not above the tip's max), 2 = could not look (never a pass).
  # L9 10 Dec (XO): gh needs -R here (the arm's cwd is not a clone); an unreadable base was read as integration, so every
  # main PR was measured against integration's tip. Now: main or integration/ExampleOrg-agents only; anything else is rc 2.
  mo_b=$(gh pr view "$n" -R ExampleOrg/sample_project --json baseRefName -q .baseRefName 2>/dev/null); mo_t=
  case "$mo_b" in main) mo_t=origin/main;; integration/ExampleOrg-agents) mo_t=origin/integration/ExampleOrg-agents;; esac
  if [ -n "$mo_t" ]; then
    git -C $GR fetch -q origin "+refs/heads/${mo_t#origin/}:refs/remotes/$mo_t" 2>/dev/null
    mo_o=$(bash /var/tmp/lane-nine/check-migration-order.sh "$hf" "$mo_t" 2>&1); mo_rc=$?; mo_o=$(tail -n 1 <<< "$mo_o")
  else mo_rc=2; mo_o="MIGRATION-ORDER COULD-NOT-LOOK base '${mo_b:-unreadable}' of #$n (gh)"; fi
  echo "$n GATE rc=$mo_rc L9:check-migration-order.sh $mo_o" | emit $n
  python3 - /var/tmp/example-lane/arm_worker/l6-$n-res-$HOSTN-par.json "$mo_rc" "$mo_o" <<'PY' 2>/dev/null || echo "$n MIGRATION-ORDER-NOT-RECORDED (res json unreadable)" | emit $n
import json,sys
p,rc,t=sys.argv[1],int(sys.argv[2]),sys.argv[3]
d=json.load(open(p)); d=[g for g in d if g.get('key')!='L9:check-migration-order.sh']
d.append({'key':'L9:check-migration-order.sh','rc':rc,'tail':t,'cargo_blocked':0}); json.dump(d,open(p,'w'))
PY
done
echo "HOST-CHAIN-DONE $(date -u +%H:%MZ)"
