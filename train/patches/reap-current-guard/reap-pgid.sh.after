#!/bin/bash
# reap-pgid.sh <host> <tag> <new8> (L6 12 Dec (Captain 08:09Z (a) / optimiser (A)); installs as rr/reap-pgid.sh): stop ONE detached row
# the fleet's pgroup way, for the reaper (train/bin/reaper.py end_row) when rr/ec2-cancel-queued.sh or rr/ec2-stop-started.sh finds no
# process of the shape it expects (an orphaned queue record, no single timeout group).
# The detached row runs as `setsid -f nohup bash $HOME/review_lane/detached/<tag>.sh > <tag>.log` (rr/detached-rr.py), so that bash is
# its session and process-group leader: pgid = its pid. On the host:
#   1. find exactly ONE process whose command line is "bash $HOME/review_lane/detached/<tag>.sh" (ps, by the tag), and require
#      pid == pgid; more than one = REFUSE. Also every process whose fd 1 is the row log and that is NOT in that group (the job's own
#      `setsid timeout` group, which remote-run starts in a new session): their literal pgids are listed.
#   2. TERM each literal pgid (the .sh group first); wait up to <grace> (REAP_GRACE_S, 180) s for every one of them to be gone, so the
#      job's EXIT traps finish (lane DBs dropped); KILL the literal pgids still alive after that.
#   3. read back: no process left in those groups and none holding the log; then append, only if the log has no DETACHED-END line,
#      "NOT-RUN stopped-superseded utc=<now> reason=superseded-by-<new8> stop=reaper-pgid" and, as the LAST line,
#      "DETACHED-END rc=143 utc=<now> (reaper: head replaced by <new8>)", so slot-mover and the signer never read RUNNING.
#   No .sh process and nothing holding the log (the row died and left no end line): GONE, the same two lines are appended.
# Last line printed: STOPPED-PGID pgid=<g> [others=<g,...>] how=EXITED|KILLED stamped=yes|no
#                  | GONE-STAMPED stamped=yes|no | REFUSE <why>.  Exit 0 for STOPPED-PGID/GONE-STAMPED, 1 for REFUSE, 2 for bad args.
# REAP_SH (tests only) replaces the ssh hop (default: rr/ssh-interim.sh <host>, stdin = the script).
# v2 (L6 12 Dec, observer YES ~09:00Z, condition (b)): BEFORE ANY signal, each process group's leader command line (/proc/<pgid>/cmdline)
# must carry the row's own tag; pid == pgid alone is not enough (a reused pid). A group whose leader lacks the tag is NEVER signalled
# (listed as untagged=); if such a group still holds the row log after the grace, nothing is stamped (PARTIAL-STOP, exit 1). The
# leader's command line goes into the stop record: the TERM lines, the NOT-RUN line (cmd=) and the STOPPED-PGID line (cmd=). The job's
# own `setsid timeout` group carries the tag only for an .in row; otherwise it is left to the job script's own TERM trap, which kills it.
# In plain English: it stops a test run by its own process group, checks it really stopped, and writes the line that says it ended.
set -u
H=${1:-}; tag=${2:-}; n8=${3:-}; G=${REAP_GRACE_S:-180}
case "$H" in worker_a|worker_b) ;; *) echo "REFUSE host '$H' is not worker_a or worker_b"; exit 2;; esac
[[ "$tag" =~ ^[A-Za-z0-9_-]{1,96}$ ]] || { echo "REFUSE tag outside [A-Za-z0-9_-]"; exit 2; }
[[ "$n8" =~ ^[A-Za-z0-9._-]{1,40}$ ]] || { echo "REFUSE new head word outside [A-Za-z0-9._-]"; exit 2; }
[[ "$G" =~ ^[0-9]{1,4}$ ]] || G=180
# v3 (optimiser 24 Dec 2026, the observer's ruling 21:43 AEDT, the XO's ask): a row that has run over REAP_CURRENT_MIN (30) minutes at a head that is
# STILL an open PR's head (rr/pr-heads.tsv) is not stopped by hand: at 10:01:27Z 24 Dec seventeen rows, 10.2 row-hours, went that way. On purpose:
# REAP_CURRENT_OK="<why>". Not asked when <new8> ends in another head's 8 hex digits, or is merged/closed (the reaper's own words): that is a replaced head.
# The heads list missing, or its "# written" stamp over 10 minutes old: the stop goes on, with a NOTE. Age unreadable at a current head: refused.
# In plain English: do not throw away half an hour of work on a commit somebody still wants tested, unless you say why.
guard_current() {
  local s8 hf w pr age now
  [[ "$tag" =~ -([0-9a-f]{8})-[0-9a-z]{1,2}$ ]] || return 0; s8=${BASH_REMATCH[1]}
  case "$n8" in merged|closed) return 0;; esac
  [[ "$n8" =~ (^|[^0-9a-z])([0-9a-f]{8})$ ]] && [ "${BASH_REMATCH[2]}" != "$s8" ] && return 0
  hf=${REAP_PRHEADS:-/var/tmp/example-lane/rr/pr-heads.tsv}; now=$(date +%s)
  w=$(head -n 1 "$hf" 2>/dev/null | awk '$1 == "#" && $2 == "written" && $3 ~ /^[0-9]+$/ {print $3}')
  [ -n "$w" ] && [ $((now - w)) -le 600 ] || { echo "NOTE $hf missing or over 10 minutes old: current head not checked"; return 0; }
  pr=$(awk -v s="$s8" '$1 ~ /^[0-9]+$/ && index($2, s) == 1 {print $1; exit}' "$hf"); [ -n "$pr" ] || return 0
  age=$(python3 - "${REAP_DB:-$HOME/train-v3/state.db}" "$H" "$tag" "$now" 2>/dev/null <<'PY'
import sqlite3, sys
db, host, tag, now = sys.argv[1:]
r = sqlite3.connect("file:%s?mode=ro" % db, uri=True, timeout=10).execute("select started_at, state from rows where host=? and tag=?", (host, tag)).fetchone()
if r: print("queued" if r[0] is None and r[1] == "queued" else "" if r[0] is None else int((int(now) - r[0]) // 60))
PY
)
  [ "$age" = queued ] && return 0
  if [[ "$age" =~ ^[0-9]+$ ]]; then [ "$age" -gt "${REAP_CURRENT_MIN:-30}" ] || return 0; else age="an unknown number of"; fi
  if [ -n "${REAP_CURRENT_OK:-}" ]; then echo "NOTE stopping a row $age min old at #$pr's current head on purpose: ${REAP_CURRENT_OK//[^[:print:]]/ }"; return 0; fi
  echo "REFUSE $tag has run $age min at $s8, still the head of #$pr: let it finish, or set REAP_CURRENT_OK=\"<why>\""; return 1
}
guard_current || exit 1
cat <<EOS | ${REAP_SH:-timeout 330 bash /var/tmp/example-lane/rr/ssh-interim.sh $H}
set -u; D=\$HOME/review_lane/detached; L=\$D/$tag.log; S=\$D/$tag.sh
[ -f "\$L" ] || { echo "REFUSE no log \$L"; exit 1; }
grep -q '^DETACHED-END' "\$L" && { echo "REFUSE already ended (DETACHED-END in the log)"; exit 1; }
cmdof() { tr '\0' ' ' < "/proc/\$1/cmdline" 2>/dev/null | tr -cd '[:print:]' | cut -c1-160; }
tagged() { case " \$(cmdof "\$1") " in *"$tag"*) return 0;; esac; return 1; }   # v2: the group leader's own command line names the row
CMD=
stamp() { grep -q '^DETACHED-END' "\$L" && { echo no; return; }
  u=\$(date -u +%FT%TZ); printf '%s\n' "NOT-RUN stopped-superseded utc=\$u reason=superseded-by-$n8 stop=reaper-pgid cmd=\$CMD" "DETACHED-END rc=143 utc=\$u (reaper: head replaced by $n8)" >> "\$L"; echo yes; }
holders() { for f in /proc/[0-9]*/fd/1; do [ "\$(readlink "\$f" 2>/dev/null)" = "\$L" ] && { q=\${f#/proc/}; echo "\${q%%/*}"; }; done; }
sh=\$(ps -eo pid=,args= | awk -v s="bash \$S" '{p=\$1; \$1=""; sub(/^ +/, ""); if (\$0 == s) print p}')
set -- \$sh; [ \$# -le 1 ] || { echo "REFUSE \$# processes run \$S: \$sh"; exit 1; }
g=; if [ \$# = 1 ]; then g=\$(ps -o pgid= -p "\$1" | tr -d ' '); [ "\$g" = "\$1" ] || { echo "REFUSE \$S pid \$1 is not its own group leader (pgid \$g)"; exit 1; }
  tagged "\$g" || { echo "REFUSE pgid \$g: its command line does not carry $tag (cmd=\$(cmdof "\$g")): not signalled"; exit 1; }; CMD=\$(cmdof "\$g"); fi
o=; un=; for q in \$(holders); do x=\$(ps -o pgid= -p "\$q" 2>/dev/null | tr -d ' '); [ -n "\$x" ] && [ "\$x" != "\${g:-none}" ] && [ "\$x" -gt 1 ] || continue
  case " \$o \$un " in *" \$x "*) continue;; esac; if tagged "\$x"; then o="\$o \$x"; else un="\$un \$x"; fi; done; o=\${o# }; un=\${un# }
[ -n "\$un" ] && for x in \$un; do echo "UNTAGGED pgid \$x holds the log but its command line does not carry $tag (cmd=\$(cmdof "\$x")): NOT signalled"; done
[ -z "\$CMD" ] && [ -n "\$o" ] && CMD=\$(cmdof "\${o%% *}")
if [ -z "\$g" ] && [ -z "\$o" ]; then [ -z "\$un" ] || { echo "REFUSE only untagged groups (\$un) hold the log: nothing signalled, nothing stamped"; exit 1; }; echo "GONE-STAMPED stamped=\$(stamp)"; exit 0; fi
alive() { for x in \$g \$o; do kill -0 -- "-\$x" 2>/dev/null && return 0; done; for q in \$(holders); do x=\$(ps -o pgid= -p "\$q" 2>/dev/null | tr -d ' '); case " \$un " in *" \$x "*) ;; *) return 0;; esac; done; return 1; }   # tagged groups, or a holder outside the untagged ones
anyalive() { alive || [ -n "\$(holders)" ]; }   # the grace also waits for untagged holders to go (the job script's own TERM trap)
for x in \$g \$o; do tagged "\$x" || { echo "SKIP pgid \$x: leader changed, no longer carries $tag"; continue; }; echo "TERM pgid \$x cmd=\$(cmdof "\$x")"; kill -TERM -- "-\$x" 2>/dev/null; done
w=0; while anyalive && [ \$w -lt $G ]; do sleep 1; w=\$((w+1)); done
how=EXITED; if alive; then how=KILLED; for x in \$g \$o; do if [ -e "/proc/\$x" ] && ! tagged "\$x"; then echo "SKIP KILL pgid \$x: leader no longer carries $tag"; continue; fi; kill -KILL -- "-\$x" 2>/dev/null; done; sleep 1; fi
alive && { echo "REFUSE still alive after KILL: groups \$g \$o holders \$(holders | tr '\n' ' ')"; exit 1; }
[ -n "\$(holders)" ] && { echo "PARTIAL-STOP pgid=\${g:--} how=\$how: untagged groups \$un still hold the log (not signalled): nothing stamped; cmd=\$CMD"; exit 1; }
echo "STOPPED-PGID pgid=\${g:--}\${o:+ others=\${o// /,}}\${un:+ untagged=\${un// /,}} how=\$how after=\${w}s stamped=\$(stamp) cmd=\$CMD"
EOS
