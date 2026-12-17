#!/bin/bash
# install.sh: Program D (MASTER_PLAN §1D) D-2 installer for the build-train user units in this directory.
#
#   install.sh                  install or refresh: one-copy.sh + guest-intake-loop.sh into rr/, the unit files into
#                               ~/.config/systemd/user/, daemon-reload. Idempotent. Never starts, stops or enables a unit.
#   install.sh --check          read-only: per unit, installed == repo, enabled, active, restarts, lock holder; FAILs on a
#                               TOKEN/SECRET/CLAUDE_/OBSERVER_ name in a unit file or in a running unit's environment.
#   install.sh --enable <loop>  D-4, one loop: enable --now train-<loop> ONLY when no copy of it runs outside the unit
#                               (the old copy is stopped first, by its exact pid, between rounds; see OBSERVER-RUNBOOK.md).
#   install.sh --guard <loop>   D-3: add the one-copy guard line to a live bash loop script (backup .bak-guard).
#   install.sh --rollback <loop> disable --now train-<loop>, then print how the loop was run before D-4.
#
# Refuses every change (not --check) while a release claim is open (/var/tmp/build-train/claims.json not []).
# Plain English: put the files in place, check them, and switch one loop at a time to its service, with a way back.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
RR=${TRAIN_RR:-/var/tmp/example-lane/rr}; UD=${TRAIN_UNIT_DIR:-$HOME/.config/systemd/user}
CLAIMS=${TRAIN_CLAIMS:-/var/tmp/build-train/claims.json}; read -r -a SC <<< "${SYSTEMCTL:-systemctl --user}"
LOOPS="build-agent merge-main slot-mover autocover rampg-avoid-sync headcache guest-intake signer merge-int union-prune"
# how each loop ran before D-4 (printed by --rollback; also the --enable duplicate scan: the script each copy runs)
declare -A OLD=(
  [build-agent]="bash /var/tmp/lane-fleet/build-agent-up.sh   (starts a daemon ssh-agent)"
  [merge-main]="cd $RR && bash automerge-loop2.sh   (a lane's background task; re-armed after each exit 5)"
  [slot-mover]="cd $RR && python3 slot-mover.py >> slot-mover.log 2>&1   (re-armed after each exit 5)"
  [autocover]="systemd-run --user --unit=l6-autocover /usr/bin/bash $RR/autocover-loop.sh"
  [rampg-avoid-sync]="systemd-run --user --unit=l6-rampg-avoid-sync /usr/bin/bash -c 'cd $RR && RAMPG_SYNC_HOSTS=worker_b bash rampg-avoid-sync.sh >> $RR/rampg-avoid-sync.log 2>&1'"
  [headcache]="systemd-run --user --unit=l6-headcache /usr/bin/bash -c 'HEADCACHE_OUT=$RR/pr-heads.tsv bash /tmp/lane_six/headcache-writer.sh >> /tmp/lane_six/headcache-writer.log 2>&1'"
  [guest-intake]="bash $RR/stage-c/install-ca.sh 6-intake   (transient l6-guest-intake)"
  [signer]="cd /var/tmp/lane-nine && bash ./autosign-timer.sh   (L9)"
  [merge-int]="started by autosign-timer.sh (setsid nohup bash /var/tmp/lane-nine/amrun.sh)   (L9)"
  [union-prune]="cd /var/tmp/lane-nine && bash ./union-prune-loop.sh   (L9)")
declare -A SCRIPT=([build-agent]="ssh-agent -a /run/user/1000/nostromo-build.agent" [merge-main]=automerge-loop2.sh [slot-mover]=slot-mover.py
  [autocover]=autocover-loop.sh [rampg-avoid-sync]=rampg-avoid-sync.sh [headcache]=headcache-writer.sh [guest-intake]="guest-intake-loop.sh|guest-intake.py >>"
  [signer]=autosign-timer.sh [merge-int]=amrun.sh [union-prune]=union-prune-loop.sh)
BAD_ENV='TOKEN|SECRET|CLAUDE_|OBSERVER_'

say() { echo "$*"; }
fail=0; FAIL() { echo "FAIL $*"; fail=1; }
is_loop() { case " $LOOPS " in *" $1 "*) return 0;; esac; echo "unknown loop '$1' (one of: $LOOPS)"; exit 2; }
no_claim() { local c; c=$(tr -d ' \n' < "$CLAIMS" 2>/dev/null); [ "$c" = "[]" ] || { echo "REFUSE: a release claim is open ($CLAIMS: ${c:-unreadable}); nothing is installed from claim registration to cut-host teardown"; exit 3; }; }
put() {   # put <src> <dst> [mode]: copy when different, backup the old one; print one line
  if cmp -s "$1" "$2"; then say "UNCHANGED $2"; return; fi
  [ -e "$2" ] && cp -p "$2" "$2.bak-$(date -u +%Y%m%dT%H%M%SZ)"
  cp "$1" "$2.new" && chmod "${3:-0644}" "$2.new" && mv "$2.new" "$2" && cmp -s "$1" "$2" && say "INSTALLED $2" || { FAIL "copy $2"; exit 1; }
}
outside() {   # outside <loop>: pids running the loop's script that are NOT in the unit's cgroup (read-only /proc scan)
  local p a cg pat=${SCRIPT[$1]}
  for p in /proc/[0-9]*; do
    a=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null) || continue
    grep -qE -- "$pat" <<< "$a" || continue
    case "$a" in *install.sh*|*grep*) continue;; esac
    cg=$(cat "$p/cgroup" 2>/dev/null); case "$cg" in *"/train-$1.service"*) continue;; esac
    echo "${p#/proc/} ${cg##*/} ${a:0:120}"
  done
}
AMRUN_VIA_UNIT='systemctl --user start train-merge-int'
guarded() {   # guarded <loop>: 0 when a hand start of the LIVE loop script is refused while the unit runs (D-3); else print why
  local S9=${TRAIN_S9:-/var/tmp/lane-nine}
  case "$1" in
    build-agent) return 0;;   # the unit's ExecStartPre refuses while any agent answers; build-agent-up.sh exits "UP" beside it
    headcache) return 0;;     # a hand copy beside the unit is harmless: each write is one atomic mv of the same gh answer
    merge-main|autocover|rampg-avoid-sync) grep -qF "one-copy.sh $1 " "$RR/${SCRIPT[$1]}" && return 0
      echo "$RR/${SCRIPT[$1]} has no one-copy guard (run: install.sh --guard $1)";;
    slot-mover) grep -qF '"one-copy.sh"' "$RR/slot-mover.py" && grep -qF '"slot-mover"' "$RR/slot-mover.py" && return 0
      echo "$RR/slot-mover.py has no one-copy guard (run: install.sh --guard slot-mover)";;
    guest-intake) grep -qF "one-copy.sh guest-intake " "$RR/guest-intake-loop.sh" 2>/dev/null && return 0; echo "$RR/guest-intake-loop.sh missing or unguarded (run: install.sh)";;
    union-prune) grep -qE 'flock -n' "$S9/union-prune-loop.sh" && return 0; echo "$S9/union-prune-loop.sh takes no flock -n";;
    signer|merge-int)
      # review H1: amrun must run in ITS OWN unit. Started by the signer with setsid it sits in the signer's cgroup, and a signer
      # restart (KillMode=mixed) SIGKILLs an integration merge mid-round. L9's edit makes autosign-timer.sh start it by unit.
      grep -qE 'flock -n' "$S9/autosign-timer.sh" && grep -qE 'flock -n' "$S9/amrun.sh" && grep -qF "$AMRUN_VIA_UNIT" "$S9/autosign-timer.sh" && return 0
      echo "$S9/autosign-timer.sh must start amrun with '$AMRUN_VIA_UNIT' (not setsid), and both scripts must take flock -n (L9's staged edit)";;
  esac; return 1; }
unit_env_check() {   # FAIL on a forbidden name in a unit file's Environment/ExecStart assignments
  local f=$1 n
  n=$(grep -E '^(Environment|ExecStart|ExecStartPre|ExecStartPost)=' "$f" | grep -oE '(^|[ =])[A-Za-z_][A-Za-z0-9_]*=' | tr -d ' =' | grep -E "$BAD_ENV" | sort -u | tr '\n' ' ')
  [ -z "$n" ] || FAIL "$(basename "$f") sets forbidden env name(s): $n"
}

case "${1:-}" in
  "")
    no_claim; mkdir -p "$UD" "$RR/loop-locks" "$RR/loop-logs" || exit 1
    put "$HERE/one-copy.sh" "$RR/one-copy.sh" 0755; put "$HERE/guest-intake-loop.sh" "$RR/guest-intake-loop.sh" 0755
    for f in "$HERE"/train-*.service; do unit_env_check "$f"; [ $fail = 0 ] || exit 1; put "$f" "$UD/$(basename "$f")"; done
    "${SC[@]}" daemon-reload && say "daemon-reload ok";;
  --check)
    for l in $LOOPS; do u=train-$l.service
      st=$( { cmp -s "$HERE/$u" "$UD/$u" && echo same; } || { [ -e "$UD/$u" ] && echo DIFFERS; } || echo not-installed)
      en=$("${SC[@]}" is-enabled "$u" 2>/dev/null); ac=$("${SC[@]}" is-active "$u" 2>/dev/null)
      nr=$("${SC[@]}" show "$u" -p NRestarts --value 2>/dev/null); mp=$("${SC[@]}" show "$u" -p MainPID --value 2>/dev/null)
      lk="$RR/loop-locks/$l.lock"; hp=$(cat "$lk.pid" 2>/dev/null); [ -n "$hp" ] && [ -d "/proc/$hp" ] || hp=-
      o=$(outside "$l" | head -n 3 | tr '\n' ';')
      say "$l | file $st | ${en:-?} ${ac:-?} restarts ${nr:-?} | lock holder $hp | outside the unit: ${o:-none}"
      unit_env_check "$HERE/$u"
      if [ -n "$mp" ] && [ "$mp" != 0 ] && [ -r "/proc/$mp/environ" ]; then
        for p in "$mp" $(cat /proc/"$mp"/task/*/children 2>/dev/null); do
          b=$(tr '\0' '\n' < "/proc/$p/environ" 2>/dev/null | cut -d= -f1 | grep -E "$BAD_ENV" | sort -u | tr '\n' ' ')
          [ -z "$b" ] || FAIL "$u pid $p runs with forbidden env name(s): $b"; done
      fi
    done
    [ $fail = 0 ] && say "CHECK OK" || { say "CHECK FAIL"; exit 1; };;
  --enable)
    l=${2:?loop}; is_loop "$l"; no_claim
    why=$(guarded "$l") || { echo "REFUSE: a hand start of $l would not be refused beside its unit: $why"; exit 5; }
    o=$(outside "$l"); [ -z "$o" ] || { echo "REFUSE: a copy of $l still runs outside train-$l (stop it by this exact pid between rounds, confirm it is gone, then retry):"; echo "$o"; exit 4; }
    "${SC[@]}" enable --now "train-$l.service" && sleep 3 && say "train-$l: $("${SC[@]}" is-active "train-$l.service") pid $("${SC[@]}" show "train-$l.service" -p MainPID --value)";;
  --guard)
    l=${2:?loop}; is_loop "$l"; no_claim
    if [ "$l" = slot-mover ]; then   # python: re-exec under the runner unless already held (--once / --self-test run as before)
      f=$RR/slot-mover.py
      if grep -qF '"one-copy.sh"' "$f"; then say "UNCHANGED $f (guard present)"; exit 0; fi
      cp -p "$f" "$f.bak-guard" && python3 - "$f" "$RR" <<'PY' && python3 -m py_compile "$f.new" && mv "$f.new" "$f" && say "GUARDED $f (backup $f.bak-guard)" || { FAIL "guard $f"; exit 1; }
import sys
f, rr = sys.argv[1], sys.argv[2]; L = open(f).read().split("\n")
i = next(k for k, l in enumerate(L) if l.startswith("import "))   # first top-level import, after the docstring
g = ['if os.environ.get("TRAIN_LOOP_HELD") != "slot-mover" and not {"--once", "--self-test"} & set(sys.argv[1:]):   # Program D D-3: one copy',
     f'    os.execvp("bash", ["bash", os.path.join("{rr}", "one-copy.sh"), "slot-mover", sys.executable, *sys.argv])']
open(f + ".new", "w").write("\n".join(L[:i + 1] + g + L[i + 1:]))
PY
      chmod --reference="$f.bak-guard" "$f"; exit 0
    fi
    case "$l" in merge-main|autocover|rampg-avoid-sync) f=$RR/${SCRIPT[$l]};; *) echo "REFUSE: --guard is for merge-main, autocover, rampg-avoid-sync, slot-mover (guest-intake-loop.sh carries it; L9's loops lock themselves)"; exit 2;; esac
    g=". $RR/one-copy.sh $l \"\$@\"   # Program D D-3: one copy (a second start is refused, rc 75)"
    if grep -qF "one-copy.sh $l " "$f"; then say "UNCHANGED $f (guard present)"; exit 0; fi
    cp -p "$f" "$f.bak-guard" && { head -n 1 "$f"; echo "$g"; tail -n +2 "$f"; } > "$f.new" && chmod --reference="$f" "$f.new" && bash -n "$f.new" && mv "$f.new" "$f" \
      && say "GUARDED $f (backup $f.bak-guard): $(sed -n 2p "$f" | cut -c1-80)" || { FAIL "guard $f"; exit 1; };;
  --rollback)
    l=${2:?loop}; is_loop "$l"
    "${SC[@]}" disable --now "train-$l.service"; say "train-$l: $("${SC[@]}" is-active "train-$l.service" 2>/dev/null)"
    say "ROLLBACK $l: run it as before D-4 with: ${OLD[$l]}";;
  *) sed -n 2,15p "$0"; exit 2;;
esac
