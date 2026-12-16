#!/bin/bash
# offload.sh (L9, S8.9 (d), XO GO 1 Dec): run a lane's local command on a build host instead of the fleet box.
#
#   offload.sh run [--host auto|worker_a|worker_b] [--lane NAME] [--out LOCALDIR] -- CMD [ARGS...]
#
# Run it from inside a ExampleOrg/sample_project git worktree. It:
#  1. pushes the worktree's HEAD to the host's clone (~/sample_project) as refs/offload/<key>, and checks out a per-lane
#     worktree there (~/offload/<key>/wt). Ignored build outputs stay, so caches remain warm; untracked files from
#     the last run are cleaned;
#  2. lays the uncommitted state on top: changed files (git diff HEAD) and untracked-not-ignored files are copied,
#     deleted files removed. Ignored files are never sent. Any changed/untracked file whose path matches a secret
#     pattern (NOTTRACKED, *.env / .env*, *key*, *secret*, *.pem) is REFUSED and listed; committed files are
#     already on GitHub, so they are not screened;
#  3. runs CMD in that worktree under `nice -n 19 ionice -c3` (behind every slot job), holding one of 4 offload slots
#     per host (~/locks/offload-<n>.lock), with CARGO_TARGET_DIR=~/offload/<key>/target (wiped above 120G),
#     TMPDIR=~/offload/<key>/tmp, test lanes SAMPLECI_TEST_LANES=40-49 on l6-pg2 (127.0.0.2) under the SHARED lane lock
#     root /tmp/test-lanes (never a slot lane 10-33), and OFFLOAD_OUT=~/offload/<key>/out for result files;
#  4. streams the output back and exits with CMD's exit code. --out LOCALDIR copies OFFLOAD_OUT back afterwards.
# Any failure of the offload itself (no host, push, sync) exits 75 and says why: there is NO silent local fallback.
# Ctrl-C / TERM / the caller's timeout stops the remote job's whole process group.
# Hosts are pinned: /var/tmp/lane-fleet/<host>/{ip,known_hosts} (console-read host keys); the ssh key comes from SSM into
# a private agent and never touches disk or argv.
set -uo pipefail; [ -n "${OFFLOAD_TRACE:-}" ] && { exec 9>>"$OFFLOAD_TRACE"; BASH_XTRACEFD=9; set -x; }
die() { echo "offload: $*" >&2; exit 75; }
[ "${1:-}" = run ] || { sed -n '3,4p' "$0" >&2; exit 2; }; shift
HOST=auto LANE= OUTDIR=
while [ $# -gt 0 ]; do case $1 in
  --host) HOST=${2:?}; shift 2;; --lane) LANE=${2:?}; shift 2;; --out) OUTDIR=${2:?}; shift 2;;
  --) shift; break;; *) die "unknown option $1 (put the command after --)";; esac; done
[ $# -gt 0 ] || die "no command given after --"
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || die "not inside a git worktree"
case $(git -C "$ROOT" remote get-url origin 2>/dev/null) in *ExampleOrg/sample_project*) ;; *) die "only ExampleOrg/sample_project worktrees (the hosts clone that repo)";; esac
HEAD=$(git -C "$ROOT" rev-parse HEAD) || die "no HEAD"
LANE=$(printf '%s' "${LANE:-$(basename "$ROOT")}" | tr -c 'A-Za-z0-9._-' _ | cut -c1-40)
K="$LANE-$(printf '%s' "$ROOT" | sha1sum | cut -c1-8)"
exec 8>"/tmp/offload-$K.lock"; flock -n 8 || { echo "offload: another offload run of $K is active; waiting for it" >&2; flock 8; }
FL=/var/tmp/lane-fleet; SSM=$/nonexistent/review/credential-helper-disabled
KEY=/nottracked/example-observer/ssh-nostromo-build-node_c-0720c8b.txt

# -- the overlay, screened for secret-looking paths
# --no-renames: a rename is a deletion plus an addition, so the old path is removed on the host too.
CHT=$(mktemp); UNT=$(mktemp); DLT=$(mktemp)
git -C "$ROOT" diff -z --no-renames --name-only --diff-filter=ACMT HEAD > "$CHT" && git -C "$ROOT" ls-files -z -o --exclude-standard > "$UNT" \
  && git -C "$ROOT" diff -z --no-renames --name-only --diff-filter=D HEAD > "$DLT" || { rm -f "$CHT" "$UNT" "$DLT"; die "could not list the worktree's changes"; }
mapfile -d '' CHG < "$CHT"; mapfile -d '' UNTR < "$UNT"; mapfile -d '' DEL < "$DLT"; rm -f "$CHT" "$UNT" "$DLT"
# The XO's screen applies to UNTRACKED-not-ignored files (the ones git has never seen). Edits to tracked files ship:
# their paths are already in the repo, and a pattern like *key* would otherwise drop real sources (session_key.rs).
# ANY refusal stops the run (rc 75): running without the file would test different code than the lane has.
SECRET_RX='(^|/)NOTTRACKED(/|$)|(^|/)\.env|\.env$|[Kk][Ee][Yy]|[Ss][Ee][Cc][Rr][Ee][Tt]|[Tt][Oo][Kk][Ee][Nn]|[Cc][Rr][Ee][Dd][Ee][Nn][Tt][Ii][Aa][Ll]|\.pem$|\.p12$|\.pfx$|\.jwt$|(^|/)id_(rsa|0720c8b|ecdsa|dsa)|(^|/)\.(npmrc|pypirc|netrc|git-credentials)$|(^|/)\.aws/|kubeconfig'
REF=(); for f in "${UNTR[@]}"; do [[ "$f" =~ $SECRET_RX ]] && REF+=("$f"); done
if [ ${#REF[@]} -gt 0 ]; then for f in "${REF[@]}"; do echo "offload: REFUSED (untracked file matches a secret pattern): $f" >&2; done
  die "${#REF[@]} untracked file(s) refused; move them out of the worktree, gitignore them, or commit them, then re-run"; fi
SHIP=("${CHG[@]}" "${UNTR[@]}")
echo "offload: lane $LANE head ${HEAD:0:10}: overlay ${#SHIP[@]} file(s), ${#DEL[@]} deletion(s)" >&2

# -- ssh to a pinned host
# The agent runs in its OWN session: `timeout` signals its whole process group, and an agent killed with it would
# leave the cleanup's ssh unable to log in to stop the remote job.
if SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -l >/dev/null 2>&1; then export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; unset SSH_AGENT_PID; XO_SHARED_AGENT=1; else eval "$(setsid ssh-agent -s)" >/dev/null; fi; HIP=; PGF=$(mktemp /tmp/offload-pg.XXXXXX); NONCE=$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n')
cleanup() { trap '' PIPE; local g r; g=$(cat "$PGF" 2>/dev/null | tr -dc 0-9)
  # stop the remote job FIRST and write nothing before it: our stderr may be a pipe whose reader the same signal
  # already killed (`timeout ... | tee`), and a write there would end us before the kill is sent.
  if [ -n "$g" ] && [ -n "$HIP" ]; then ssh $SO builder@$HIP "kill -TERM -- -$g" </dev/null >/dev/null 2>&1; r=$?
    [ -n "${OFFLOAD_DEBUG:-}" ] && echo "cleanup g=$g kill rc=$r" >> "$OFFLOAD_DEBUG"
    if [ $r = 0 ]; then echo "offload: stopped remote process group $g on $HOST" >&2; else echo "offload: could not stop remote group $g on $HOST (rc $r); stop it by hand" >&2; fi; fi
  rm -f "$PGF"; ssh-agent -k >/dev/null 2>&1; }
# (cleanup runs on every exit; after a normal finish the pgid file is already gone, so nothing is killed)
SSHP=; trap cleanup EXIT; trap 'trap "" PIPE; [ -n "$SSHP" ] && kill $SSHP 2>/dev/null; exit 130' INT TERM
[ -n "${XO_SHARED_AGENT:-}" ] || python3 -I "$SSM" get "$KEY" --out - 2>/dev/null | ssh-add -q - 2>/dev/null || die "could not load the ssh key from SSM"
so_for() { echo "-o StrictHostKeyChecking=yes -o UserKnownHostsFile=$FL/$1/known_hosts -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=30"; }
if [ "$HOST" = auto ]; then best=; bl=; for h in worker_a worker_b; do
    [ -s $FL/$h/ip ] || continue
    grep -qx "$h" /var/tmp/example-lane/rr/SLOTPICK-AVOID 2>/dev/null && continue   # Captain 2 Dec: an avoided host (worker_c stop) is never auto-picked
    l=$(timeout 25 ssh $(so_for $h) builder@$(cat $FL/$h/ip) 'cut -d" " -f1 /proc/loadavg' </dev/null 2>/dev/null) || continue
    if [ -z "$best" ] || awk -v a="$l" -v b="$bl" 'BEGIN{exit !(a<b)}'; then best=$h; bl=$l; fi; done
  [ -n "$best" ] || die "no build host answered"; HOST=$best; fi
[ -s $FL/$HOST/ip ] && [ -s $FL/$HOST/known_hosts ] || die "host $HOST is not pinned ($FL/$HOST)"
HIP=$(cat $FL/$HOST/ip); SO=$(so_for $HOST); export GIT_SSH_COMMAND="ssh $SO"
echo "offload: host $HOST" >&2

# -- 1. HEAD to the host clone, per-lane worktree there
git -C "$ROOT" push -q -f builder@$HIP:sample_project "$HEAD:refs/offload/$K" </dev/null || die "push of HEAD to $HOST failed"
# XO 3 Dec (L3, test-evx-hook): builder's umask is 0002, so mkdir made ~/offload, the lane dir and its tmp 775, and
# deploy/lib/release-source.sh refuses a release dir under a group-writable parent. umask 022 + go-w on the chain.
ssh $SO builder@$HIP "set -e; umask 022; cd ~/sample_project; W=~/offload/$K/wt; mkdir -p ~/offload/$K/out ~/offload/$K/tmp ~/locks
  chmod go-w ~/offload ~/offload/$K ~/offload/$K/out ~/offload/$K/tmp
  if [ -d \$W ]; then git -C \$W checkout -q -f --detach refs/offload/$K; git -C \$W clean -fdq; else git worktree add -q --detach \$W refs/offload/$K; fi
  rm -rf ~/offload/$K/out/* ~/offload/$K/tmp/*" </dev/null || die "could not prepare the worktree on $HOST"
# -- 2. overlay
if [ ${#SHIP[@]} -gt 0 ]; then
  printf '%s\0' "${SHIP[@]}" | rsync -a --from0 --files-from=- -e "ssh $SO" "$ROOT/" builder@$HIP:offload/$K/wt/ || die "overlay copy to $HOST failed"; fi
if [ ${#DEL[@]} -gt 0 ]; then
  printf '%s\0' "${DEL[@]}" | ssh $SO builder@$HIP "cd ~/offload/$K/wt && xargs -0 -r rm -f --" || die "overlay deletions on $HOST failed"; fi

# -- 3. run (own process group, one of 4 offload slots, lowest priority)
CMDQ=$(printf '%q ' "$@")
REMOTE=$(cat <<EOF
set -u; B=~/offload/$K; cd \$B/wt || exit 75
got=; said=; while [ -z "\$got" ]; do for i in 1 2 3 4; do exec 9>~/locks/offload-\$i.lock; flock -n 9 && { got=\$i; break; }; exec 9>&-; done
  [ -n "\$got" ] || { [ -n "\$said" ] || echo "offload: all 4 offload slots on \$(hostname) busy; waiting" >&2; said=1; sleep 5; }; done
t=\$(du -sBG \$B/target 2>/dev/null | cut -f1 | tr -dc 0-9); [ "\${t:-0}" -le 120 ] || { echo "offload: target \${t}G > 120G, wiping" >&2; rm -rf \$B/target; }
export CARGO_TARGET_DIR=\$B/target TMPDIR=\$B/tmp OFFLOAD_OUT=\$B/out SAMPLECI_TEST_LANES=40-49 SAMPLECI_TEST_PG_HOST=127.0.0.2 \
       SAMPLECI_TEST_LANE_LOCK_ROOT=/tmp/test-lanes SAMPLECI_TEST_LANE_WAIT=3600 PATH=\$HOME/flutter/bin:\$HOME/.cargo/bin:\$PATH
# L6 3 Dec (XO: every launcher gets the slot band + host rustc cap, like slot q() ": XO-SLOT-BAND"): this offload slot's own
# cargo/pending/FSL locks, DB prefix and redis (ports 7801-7804, above every slot port <= 7731), and the rustc-sem cap.
bash \$HOME/locks/slot-redis.sh \$((7800 + got)) >/dev/null 2>&1 || echo "offload: slot-redis \$((7800 + got)) did not start" >&2
export CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_STRIP=symbols CARGO_PROFILE_TEST_DEBUG=0 CARGO_PROFILE_TEST_STRIP=symbols
export RUSTC_WRAPPER=\$HOME/locks/rustc-sem.sh NOSTROMO_CARGO_LOCK=\$HOME/locks/cargo-off\$got.lock BUILD_TRAIN_PENDING=\$HOME/locks/pending-off\$got \
       FSL_LANE_LOCK=\$HOME/locks/fsl-off\$got.lock LC_DB_PREFIX=sample_project_ci_off\$got REDIS_URL=redis://localhost:\$((7800 + got)) REDIS_SLOT_BASE=32
echo "offload: running in \$(hostname):\$B/wt (offload slot \$got)" >&2
setsid nice -n 19 ionice -c3 bash -c $(printf '%q' "$CMDQ") </dev/null & p=\$!; echo "OFFLOAD-PGID-$NONCE \$p" >&2
# watcher: if this ssh session goes away (lost connection, caller SIGKILLed), stop the job's whole process group
M=\$\$; PP=\$PPID; ( while kill -0 \$p 2>/dev/null; do sleep 3; [ "\$(ps -o ppid= -p \$M 2>/dev/null | tr -d ' ')" = "\$PP" ] || { kill -TERM -- -\$p 2>/dev/null; sleep 10; kill -KILL -- -\$p 2>/dev/null; break; }; done ) </dev/null >/dev/null 2>&1 &
wait \$p
EOF
)
exec 3>&2
# ssh runs in the background and we `wait` on it: a signal interrupts `wait` at once, so the INT/TERM trap (and the
# EXIT cleanup that kills the remote process group) runs immediately instead of after the remote job ends.
ssh $SO builder@$HIP "bash -s" <<<"$REMOTE" 2> >(while IFS= read -r l; do case $l in "OFFLOAD-PGID-$NONCE "*) [ -s "$PGF" ] || echo "${l#OFFLOAD-PGID-$NONCE }" > "$PGF";; *) echo "$l" >&3;; esac; done) &
SSHP=$!; wait $SSHP; rc=$?; rm -f "$PGF"
[ $rc = 255 ] && die "lost the ssh connection to $HOST (its watcher stops the remote job within ~15 s)"
# -- 4. results back
if [ -n "$OUTDIR" ]; then mkdir -p "$OUTDIR" && rsync -a -e "ssh $SO" builder@$HIP:offload/$K/out/ "$OUTDIR/" </dev/null || die "could not copy results back from $HOST"; fi
exit $rc
