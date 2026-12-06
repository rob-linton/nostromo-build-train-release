#!/bin/bash
# push-refs.sh (L9, for L6's gate arm): push the PR head plus the CURRENT origin/main and origin/integration/ExampleOrg-agents
# from node_c's sample_project6 into a fleet host's ~/sample_project, every run (L6: a stale origin/main has bitten before).
#   push-refs.sh <worker_a|worker_b|...> <pr-head-sha> [<name>]   -> host refs: refs/l9/pr-<name>, refs/remotes/origin/{main,integration/ExampleOrg-agents}
# Prints the merge-base with the PR's own base branch (main or integration), to pass explicitly. Key from SSM into a private agent; host pinned (bh.sh pin).
set -uo pipefail; umask 077; H="$1"; SHA="$2"; N="${3:-$2}"; D=/var/tmp/lane-fleet/$H; R=${PUSHREFS_R:-/home/reviewer/src/sample_project6}
# XO 08:50 audit (class B/C): the merge-base was ALWAYS taken against integration, so every MAIN PR's arm diffed from an old
# main commit (bc907a1c): 680-800 files, 148-162 gates instead of 5-45. The base is now the PR's OWN base branch:
# PUSHREFS_BASE=main|integration, else the PR's baseRefName from gh (the name's leading digits), else integration (old default).
base=${PUSHREFS_BASE:-}; pn=$(printf %s "$N" | grep -oE '^[0-9]+')
if [ -z "$base" ] && [ -n "$pn" ]; then base=$(timeout 30 ${PUSHREFS_GH:-gh} pr view "$pn" -R ExampleOrg/sample_project --json baseRefName -q .baseRefName 2>/dev/null); fi
# L6 6 Dec (XO, #85836): a STACKED PR (base = another PR branch) took integration as its base, so its arm diffed from an old
# integration merge-base (#85836: 1647 files, 229 of 229 gates, test-build-train among them) instead of its 18 files. A base that is
# neither main nor integration is now fetched as origin/<base> and used; only an unfetchable base falls back to integration (WARN).
case "$base" in main) BREF=origin/main;; ""|integration|integration/ExampleOrg-agents) BREF=origin/integration/ExampleOrg-agents;;
  *) if timeout 60 git -C $R fetch -q origin "+refs/heads/$base:refs/remotes/origin/$base" 2>/dev/null && git -C $R rev-parse -q --verify "origin/$base^{commit}" >/dev/null; then
       BREF="origin/$base"; echo "STACKED base '$base': merge-base taken against $BREF"
     else BREF=origin/integration/ExampleOrg-agents; echo "WARN base '$base' not fetchable: integration used"; fi;;
esac
if [ -n "${PUSHREFS_DRY:-}" ]; then echo "MERGE-BASE $(git -C $R merge-base $BREF $SHA) base=$BREF"; exit 0; fi
[ -s $D/known_hosts ] && [ -s $D/ip ] || { echo "STOP: pin $H first"; exit 1; }
# review MEDs (XO GO 3 Dec): (a) the fetch into the shared clone runs under ONE lock per clone (every host's arms fetch into
# the same sample_project6) with the same ref-lock retry; (b) the NOT-RUN marker is <name>-<host>; (c) the push runs under timeout.
PL=$D/push-log; NR=${PUSHREFS_NOTRUN_DIR:-/var/tmp/lane-fleet/push-notrun}; mkdir -p "$PL" "$NR"; MK=$NR/$N-$H
log=$PL/$(date -u +%Y%m%dT%H%M%SZ)-$N-$$.err; rc=1; cause=refused; LOCKRE="cannot lock ref|failed to update ref|incorrect old value|Unable to create .*\.lock"
stop() { first=$(grep -m 1 -E "error|fatal|rejected|denied|declined|timed out|not free" "$log" | tr -s ' ' | cut -c1-200)
  echo "NOT-RUN $SHA $H $(date -u +%FT%TZ) $cause $log" > "$MK"
  echo "${first:-$1 failed, no error text}"; echo "STOP: $1 failed ($cause; full stderr $log)"; exit 1; }
exec 7>"/var/tmp/lane-fleet/.fetch-$(printf %s "$R" | md5sum | cut -c1-12).lock"
flock -w "${PUSHREFS_LOCK_WAIT_S:-900}" 7 || { cause=lock-timeout; echo "fetch lock not free in ${PUSHREFS_LOCK_WAIT_S:-900} s" >> "$log"; stop fetch; }
for try in 1 2 3 4; do
  echo "== fetch try $try $(date -u +%TZ)" >> "$log"
  timeout "${PUSHREFS_FETCH_TIMEOUT_S:-600}" git -C $R fetch -q origin main integration/ExampleOrg-agents 2> "$log.t"; r=$?
  cat "$log.t" >> "$log"; [ $r = 0 ] && break
  [ $r = 124 ] && { cause=fetch-timeout; echo "fetch timed out after ${PUSHREFS_FETCH_TIMEOUT_S:-600} s" >> "$log"; rm -f "$log.t"; stop fetch; }
  grep -qE "$LOCKRE" "$log.t" || { cause=fetch-failed; rm -f "$log.t"; stop fetch; }
  cause=fetch-failed; [ $try -lt 4 ] && sleep $(( ${PUSHREFS_BACKOFF_S:-2} << (try - 1) )) || { rm -f "$log.t"; stop fetch; }
done; rm -f "$log.t"; exec 7>&-; cause=refused
if SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -l >/dev/null 2>&1; then export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; unset SSH_AGENT_PID  # XO 2 Dec: shared agent
else
eval "$(ssh-agent -s)" >/dev/null; trap 'ssh-agent -k >/dev/null 2>&1' EXIT
python3 -I $/nonexistent/review/credential-helper-disabled get /example/disabled --out - 2>/dev/null | ssh-add -q - 2>/dev/null || { echo "STOP: key"; exit 1; }
fi
export GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$D/known_hosts -o BatchMode=yes"
# XO 3 Dec 01:xxZ (L3's 4 arms died PUSH-FAIL at 00:25Z): proven cause = concurrent pushes to one host repo race on the two
# SHARED refs. receive-pack updates each one as a compare-and-swap on the old value the client was shown, so when main or
# integration has moved, every push but the first fails "cannot lock ref 'refs/remotes/origin/main': is at X but expected Y"
# (4 parallel pushes into a scratch repo on worker_a: 1 PUSHED, 3 STOP). Fix: one push per host at a time (flock on
# $D/.push.lock, shared by every caller on this box), plus up to 3 retries with backoff (2, 4, 8 s) when the stderr is a
# ref-lock race (a pusher from another box); any other refusal STOPs at once. Every attempt's full stderr is kept in
# $D/push-log/; the STOP line names the first error line and that file (callers keep only the last 2 lines).
# A STOP also writes $NR/<name>-<host> ("NOT-RUN <head40> <host> <utc> <cause> <log>") so watchers see the arm as NOT-RUN
# (relaunch), not silence; a later PUSHED for that name on that host removes it. PUSHREFS_TEST_NOLOCK=1 (fixture only) skips the lock to
# prove the retry alone.
# XO 2 Dec ~19:4xZ (CHANGES #285): the host clone's HEAD is DETACHED (nothing checked out), so the push may update refs/heads/main
# too (slot clones fetch it as their origin/main); a symref there made HEAD resolve to origin/main and every push was refused.
# XO 6 Dec 02:1xZ: refs/heads/integration/ExampleOrg-agents is pushed too, for the same reason as refs/heads/main: a slot clone fetches
# the host repo's BRANCHES, so without it "git fetch origin integration/ExampleOrg-agents" in a row failed ("couldn't find remote ref",
# #85810's smo row at 01:31Z) and L6 had to set a static ref by hand, stale at the next integration merge.
exec 8>"$D/.push.lock"; [ -n "${PUSHREFS_TEST_NOLOCK:-}" ] || flock -w "${PUSHREFS_LOCK_WAIT_S:-900}" 8 || { cause=lock-timeout; echo "push lock $D/.push.lock not free in ${PUSHREFS_LOCK_WAIT_S:-900} s" >> "$log"; }
if [ "$cause" != lock-timeout ]; then
  for try in 1 2 3 4; do
    echo "== try $try $(date -u +%TZ)" >> "$log"
    timeout "${PUSHREFS_PUSH_TIMEOUT_S:-600}" git -C $R push -q -f builder@$(cat $D/ip):${PUSHREFS_REPO:-sample_project} "$SHA:refs/l9/pr-$N" "refs/remotes/origin/main:refs/remotes/origin/main" "refs/remotes/origin/main:refs/heads/main" \
      "refs/remotes/origin/integration/ExampleOrg-agents:refs/remotes/origin/integration/ExampleOrg-agents" \
      "refs/remotes/origin/integration/ExampleOrg-agents:refs/heads/integration/ExampleOrg-agents" 2> "$log.t"; r=$?
    cat "$log.t" >> "$log"; [ $r = 0 ] && { rc=0; rm -f "$log.t"; break; }
    [ $r = 124 ] && { cause=push-timeout; echo "push timed out after ${PUSHREFS_PUSH_TIMEOUT_S:-600} s" >> "$log"; break; }
    grep -qE "$LOCKRE" "$log.t" || { cause=refused; break; }
    cause=ref-lock-race; [ $try -lt 4 ] && sleep $(( ${PUSHREFS_BACKOFF_S:-2} << (try - 1) ))
  done
fi
exec 8>&-; rm -f "$log.t"
[ $rc != 0 ] && stop push
rm -f "$MK"
echo "PUSHED $H head=${SHA:0:10} main=$(git -C $R rev-parse --short=10 origin/main) integration=$(git -C $R rev-parse --short=10 origin/integration/ExampleOrg-agents)"
echo "MERGE-BASE $(git -C $R merge-base $BREF $SHA) base=$BREF"
