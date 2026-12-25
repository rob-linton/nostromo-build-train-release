#!/bin/bash
# dart-overlap.sh <pr> <branch-name> <tip-sha40> <head-sha40>
# L6 13 Dec (XO order, observer ruling; STAGED, not installed): the Dart-overlap analyze check for BOTH merge steps (main
# and integration). Why: on 12 Dec main broke when #86292 (squash d29aee59) and #86307 (squash 20c7064c) each added
# `excludeSemantics: true` to the same Semantics widgets; each compiled alone, together "Duplicated named argument". The
# train has no Flutter step, so nothing saw the merged tree.
#
# What it does (nothing else; there is no Rust guard here):
#  1. OFF switch (DART_OVERLAP_OFF_FILE, default rr/DART-OVERLAP-OFF) present: print OFF, log it, exit 0.
#  2. Overlap = the .dart files the PR changed since MB AND the branch changed since MB, MB = merge-base(TIP, HEAD),
#     --no-renames (a rename shows both of its paths). Empty: NOT-RUN, exit 0, the build host is not contacted.
#  3. Merged tree = `git merge-tree --write-tree TIP HEAD` (a conflict = STOP-CANNOT-RUN, fail closed), committed with
#     parents TIP and HEAD into refs/l2sim/dartov-<h8> (fixed identity and dates, so a re-run gives the same sha).
#  4. Ship: the train's remote-run transfer (scripts/build_train.py ship_sha_and_base: `git push --force <host>:<clone>
#     <sha>:<ref>`), carried over bh.sh's pinned ssh, into our own clone ~/review_lane/dartov/clone on worker_b (made once
#     from the host seed ~/sample_project with `git clone --no-checkout --local`, as remote_clone_provision_script does). No
#     slot lock, no slot target, no cargo.
#  5. On the host: two sparse worktrees (frontend chat packages) in ~/review_lane/dartov/<h8>-<pid>/{merged,tip}; per
#     package the overlap touches (frontend/ -> frontend; chat/ -> chat; packages/sampleci_core/ -> sampleci_core + frontend +
#     chat): pub get (--enforce-lockfile in frontend and chat; plain in sampleci_core, which has no pubspec.lock), then
#     `flutter analyze --no-fatal-infos` on both trees. Flutter 3.44.2 required. The worktrees and refs are removed on exit.
#  6. Compare ERROR lines only, :line:col removed, as multisets per package. Any error on the merged tree that the tip does
#     not have = STOP-NEW-ERRORS (exit 11), the new lines printed. Warnings and infos are ignored.
#  Could not run (ship, ssh, flutter missing or wrong, pub get, no analyze summary line, timeout) = STOP-CANNOT-RUN (exit 12).
# Every verdict appends ONE line to DART_OVERLAP_LOG (default rr/dart-overlap.log); the host output of a run that reached
# the host goes to DART_OVERLAP_DETAIL_DIR/<pr>-<h8>-<stamp>.out (default /var/tmp/example-lane/dartov-runs).
# Last stdout line: DART-OVERLAP <NOT-RUN|PASS|OFF|STOP-NEW-ERRORS|STOP-CANNOT-RUN> #<pr> tip=<8> head=<8> ...
# Exit 0 (NOT-RUN, PASS, OFF), 11 (STOP-NEW-ERRORS), 12 (STOP-CANNOT-RUN). Bounded by DART_OVERLAP_TIMEOUT (900 s).
# Env (tests): DART_OVERLAP_GIT (clone, default /home/reviewer/src/sample_project6), DART_OVERLAP_BH (bh.sh), DART_OVERLAP_HOST
# (worker_b), DART_OVERLAP_OFF_FILE, DART_OVERLAP_LOG, DART_OVERLAP_DETAIL_DIR, DART_OVERLAP_TIMEOUT,
# DART_OVERLAP_FLUTTER_VERSION (3.44.2; the suite sets a wrong one to prove the version check fails closed).
# Suite: test-dart-overlap.sh (both halves, run against worker_b for real).
set -uo pipefail
PR=${1:-} BR=${2:-} TIP=${3:-} HEAD=${4:-}
T8=${TIP:0:8} H8=${HEAD:0:8}
LOGF=${DART_OVERLAP_LOG:-/var/tmp/example-lane/rr/dart-overlap.log}
OFFF=${DART_OVERLAP_OFF_FILE:-/var/tmp/example-lane/rr/DART-OVERLAP-OFF}
TO=${DART_OVERLAP_TIMEOUT:-900}

# One log line + the final stdout line, then exit with the verdict's code.
finish() {   # finish <verdict> <files> <detail...>
  local v=$1 f=$2; shift 2; local d="$*" rc=0
  case "$v" in STOP-NEW-ERRORS) rc=11;; STOP-CANNOT-RUN) rc=12;; TRANSPORT-RETRY) rc=13;; esac
  printf '%s pr=%s branch=%s tip=%s head=%s %s files=%s%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$PR" "$BR" "$T8" "$H8" "$v" \
    "${f:--}" "${d:+ :: $d}" >> "$LOGF" 2>/dev/null || echo "DART-OVERLAP-WARN could not append to $LOGF"
  echo "DART-OVERLAP $v #$PR tip=$T8 head=$H8${d:+ $d}"
  exit $rc
}

# The whole run is bounded: the inner run is this script again under timeout; a kill still gives a verdict and a log line.
if [ -z "${DART_OVERLAP_INNER:-}" ]; then
  [[ "$TO" =~ ^[0-9]+$ ]] && [ "$TO" -ge 60 ] || finish STOP-CANNOT-RUN - "reason=bad DART_OVERLAP_TIMEOUT '$TO'"
  # OFF is read here too, so it needs no inner run (and no git); the inner run reads it again (one log line either way).
  [ -e "$OFFF" ] && finish OFF - "switch=$OFFF ($(head -c 100 "$OFFF" 2>/dev/null | tr '\n' ' '))"
  # XO 13 Dec: an ssh or transport failure (no host verdict at all) retries the whole run ONCE (attempt 2 gets a fresh run
  # dir); attempt 2's transport failure is STOP-CANNOT-RUN. A real analyze error (11) or a host-side failure (12) never retries.
  for DOA in 1 2; do
    DART_OVERLAP_ATTEMPT=$DOA DART_OVERLAP_INNER=1 DART_OVERLAP_T0=$(date +%s) timeout -k 20 "$TO" bash "${BASH_SOURCE[0]}" "$@"; irc=$?
    [ "$irc" = 13 ] && [ "$DOA" = 1 ] && { echo "DART-OVERLAP-RETRY transport failure on attempt 1: retrying once"; sleep "${DART_OVERLAP_RETRY_SLEEP:-15}"; continue; }
    break
  done
  case $irc in 0|11|12) exit $irc;; 13) finish STOP-CANNOT-RUN - "reason=transport failure on the retry too";; 124|137) finish STOP-CANNOT-RUN - "reason=timeout after ${TO}s (the host side bounds itself and cleans up)";;
    *) finish STOP-CANNOT-RUN - "reason=helper exited rc=$irc";; esac
fi

T0=${DART_OVERLAP_T0:-$(date +%s)}
# transport <files> <detail>: attempt 1 -> TRANSPORT-RETRY (exit 13, the outer run retries once); attempt 2 -> STOP-CANNOT-RUN.
transport() { local f=$1; shift; [ "${DART_OVERLAP_ATTEMPT:-2}" = 1 ] && finish TRANSPORT-RETRY "$f" "$*"; finish STOP-CANNOT-RUN "$f" "$* (after one retry)"; }
left() { echo $(( TO - 30 - ($(date +%s) - T0) )); }   # seconds this inner run may still spend (30 s kept for the verdict)
[ -e "$OFFF" ] && finish OFF - "switch=$OFFF"
[ $# = 4 ] && [[ "$PR" =~ ^[0-9]+$ ]] && [ -n "$BR" ] && [[ "$TIP" =~ ^[0-9a-f]{40}$ ]] && [[ "$HEAD" =~ ^[0-9a-f]{40}$ ]] \
  || finish STOP-CANNOT-RUN - "reason=usage: dart-overlap.sh <pr> <branch-name> <tip-sha40> <head-sha40>"
G=${DART_OVERLAP_GIT:-/home/reviewer/src/sample_project6}
cd "$G" 2>/dev/null || finish STOP-CANNOT-RUN - "reason=no git clone at $G"
have() { git cat-file -e "$1^{commit}" 2>/dev/null; }
have "$TIP" || timeout 120 git fetch -q origin "$BR" >/dev/null 2>&1
have "$HEAD" || timeout 120 git fetch -q origin "+refs/pull/$PR/head:refs/l2sim/dartov-pr$PR" >/dev/null 2>&1
have "$TIP" || finish STOP-CANNOT-RUN - "reason=tip $T8 not in $G (even after fetching $BR)"
have "$HEAD" || finish STOP-CANNOT-RUN - "reason=head $H8 not in $G (even after fetching pull/$PR/head)"

# ---- 2. overlap ----
MB=$(git merge-base "$TIP" "$HEAD" 2>/dev/null) || finish STOP-CANNOT-RUN - "reason=no merge-base of tip and head"
PF=$(git diff --no-renames --name-only "$MB" "$HEAD" -- '*.dart' 2>/dev/null) || finish STOP-CANNOT-RUN - "reason=git diff MB..HEAD failed"
TF=$(git diff --no-renames --name-only "$MB" "$TIP" -- '*.dart' 2>/dev/null) || finish STOP-CANNOT-RUN - "reason=git diff MB..TIP failed"
OV=$(comm -12 <(printf '%s\n' "$PF" | grep . | sort -u) <(printf '%s\n' "$TF" | grep . | sort -u))
NOV=$(printf '%s\n' "$OV" | grep -c .)
FL=$(printf '%s\n' "$OV" | grep . | paste -sd, -)
[ "$NOV" = 0 ] && finish NOT-RUN - "no .dart file changed on both sides (pr=$(printf '%s\n' "$PF" | grep -c .) branch=$(printf '%s\n' "$TF" | grep -c .) mb=${MB:0:8})"
PK=()
printf '%s\n' "$OV" | grep -q '^frontend/' && PK+=(frontend)
printf '%s\n' "$OV" | grep -q '^chat/' && PK+=(chat)
printf '%s\n' "$OV" | grep -q '^packages/sampleci_core/' && PK=(sampleci_core frontend chat)
UNM=$(printf '%s\n' "$OV" | grep -vE '^(frontend|chat|packages/sampleci_core)/' | paste -sd, -)
PKS=$(printf '%s\n' "${PK[@]}" | grep . | sort -u | paste -sd, -)
[ -n "$PKS" ] || finish NOT-RUN "$FL" "overlap only outside frontend/, chat/ and packages/sampleci_core/ (no Flutter package to analyze): $UNM"
echo "overlap ($NOV): $FL"; echo "packages: $PKS${UNM:+ (not analyzed, outside the three packages: $UNM)}"

# ---- 2b. receipt (A275, 25 Dec 2026: the check may have run AHEAD, while the PR waited in the merge queue) ----
# KEY = this head, this branch, the packages, the Flutter pin, and the tip's version of EVERY file the analyzer reads for those packages (.dart, .yaml,
# .lock, .arb under the package and packages/). The same key = main has changed none of them since the earlier run: same inputs, same answer, so its PASS
# is used. One such file changed = another key = the check runs as before. Nothing is given up (the observer, 25 Dec 21:58 AEDT, form (a)).
# Only a PASS leaves a receipt; its age limit is DART_OVERLAP_RECEIPT_MAX_S (21600). The lock is per key: a run that finds the same key running waits for
# its answer (150 s) instead of starting a second one. Off: rr/DARTOV-RECEIPTS-OFF. A folder that cannot be written = no receipts, the check runs as before.
RCP= RD=${DART_OVERLAP_RECEIPTS:-/var/tmp/example-lane/dartov-receipts}
if [ ! -e "${DART_OVERLAP_RECEIPTS_OFF:-/var/tmp/example-lane/rr/DARTOV-RECEIPTS-OFF}" ] && mkdir -p "$RD" 2>/dev/null; then
  RP=(packages); [[ ",$PKS," == *,frontend,* ]] && RP+=(frontend); [[ ",$PKS," == *,chat,* ]] && RP+=(chat)
  if LT=$(git ls-tree -r "$TIP" -- "${RP[@]}" 2>/dev/null | grep -E '\.(dart|yaml|lock|arb)$') && [ -n "$LT" ]; then
    KEY=$(printf '%s\n' "$HEAD" "$BR" "$PKS" "${DART_OVERLAP_FLUTTER_VERSION:-3.44.2}" "$LT" | sha256sum | cut -c1-40); RCP=$RD/$KEY.pass
    if { exec 7>"$RD/$KEY.lock"; } 2>/dev/null; then flock -w "${DART_OVERLAP_RECEIPT_WAIT:-150}" 7 || echo "DART-OVERLAP-NOTE the same check still runs elsewhere after ${DART_OVERLAP_RECEIPT_WAIT:-150} s: running it here too"; fi
    if [ -s "$RCP" ] && ra=$(( $(date +%s) - $(stat -c %Y "$RCP") )) && [ "$ra" -ge 0 ] && [ "$ra" -le "${DART_OVERLAP_RECEIPT_MAX_S:-21600}" ]; then
      finish PASS "$FL" "packages=$PKS receipt of ${ra}s ago: $(head -n 1 "$RCP" | cut -c1-200)"; fi
  fi
fi

# ---- 3. merged tree ----
MT=$(git merge-tree --write-tree "$TIP" "$HEAD" 2>/dev/null); mrc=$?
[ $mrc = 0 ] || finish STOP-CANNOT-RUN "$FL" "reason=merge-tree conflict (rc=$mrc): the merged tree cannot be built"
MT=$(printf '%s\n' "$MT" | head -n 1)
CD=$(git log -1 --format=%cI "$TIP")
MS=$(GIT_AUTHOR_NAME=dart-overlap GIT_AUTHOR_EMAIL=dartov@localhost GIT_COMMITTER_NAME=dart-overlap GIT_COMMITTER_EMAIL=dartov@localhost \
  GIT_AUTHOR_DATE="$CD" GIT_COMMITTER_DATE="$CD" git commit-tree "$MT" -p "$TIP" -p "$HEAD" -m "dartov: #$PR ${HEAD:0:12} merged onto $BR ${TIP:0:12}") \
  || finish STOP-CANNOT-RUN "$FL" "reason=commit-tree failed"
git update-ref "refs/l2sim/dartov-$H8" "$MS" || finish STOP-CANNOT-RUN "$FL" "reason=update-ref refs/l2sim/dartov-$H8 failed"
echo "merged ${MS:0:12} (tree ${MT:0:12}) parents tip ${TIP:0:12} head ${HEAD:0:12} -> refs/l2sim/dartov-$H8"

# ---- 4. ship ----
BH=${DART_OVERLAP_BH:-/var/tmp/lane-fleet/bh.sh}; HOSTN=${DART_OVERLAP_HOST:-worker_b}
FV=${DART_OVERLAP_FLUTTER_VERSION:-3.44.2}   # the pin (CI, build VM); an override is for the suite's wrong-version fixture
[[ "$FV" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || finish STOP-CANNOT-RUN "$FL" "reason=bad DART_OVERLAP_FLUTTER_VERSION '$FV'"
RID="$H8-$$"; HB=review_lane/dartov
hostrun() { local t; t=$(left); [ "$t" -gt 20 ] || return 124; timeout -k 10 "$t" bash "$BH" "$HOSTN" run "$@"; }
prep=$(hostrun "set -u; B=\$HOME/$HB; mkdir -p \$B && exec 9>>\$B/.clone.lock && flock -w 120 9 || { echo DARTOV-PREP-FAIL lock; exit 1; }
  if [ ! -d \$B/clone/.git ]; then git clone -q --no-checkout --local \$HOME/sample_project \$B/clone || { echo DARTOV-PREP-FAIL clone; exit 1; }; fi
  find \$B -mindepth 1 -maxdepth 1 -type d -name '[0-9a-f]*-[0-9]*' -mmin +180 -exec rm -rf {} + 2>/dev/null; git -C \$B/clone worktree prune
  [ -e \$HOME/review_lane/DARTOV-NO-LOCAL-SEED ] || timeout 120 git -C \$B/clone fetch -q --no-tags \$HOME/sample_project '+refs/remotes/origin/main:refs/remotes/origin/main' '+refs/remotes/origin/integration/ExampleOrg-agents:refs/remotes/origin/integration/ExampleOrg-agents' 2>/dev/null || true   # L6 23 Dec (transport only): seed the clone from the host's own clone, so the push below sends only the merge and the head, not six days of main
  mkdir \$B/$RID || { echo DARTOV-PREP-FAIL run dir $RID exists; exit 1; }; echo DARTOV-PREP-OK $RID" </dev/null 2>&1); prc=$?
if ! printf '%s\n' "$prep" | grep -q "^DARTOV-PREP-OK $RID"; then
  pw="reason=host prep on $HOSTN failed (rc=$prc): $(printf '%s' "$prep" | tail -n 2 | tr '\n' ' ' | cut -c1-200)"
  if printf '%s\n' "$prep" | grep -q '^DARTOV-PREP-FAIL' || [ "$prc" = 124 ]; then finish STOP-CANNOT-RUN "$FL" "$pw"; else transport "$FL" "$pw"; fi
fi
GSW=$(mktemp /tmp/dartov-gitssh-XXXXXX) || finish STOP-CANNOT-RUN "$FL" "reason=mktemp"
trap 'rm -f "$GSW"' EXIT
# git calls <GIT_SSH> <host> <command> (GIT_SSH_VARIANT=simple: no options); the command goes through bh.sh's pinned ssh.
printf '#!/bin/bash\nexec bash %q %q run "${@: -1}"\n' "$BH" "$HOSTN" > "$GSW"; chmod 700 "$GSW"
t=$(left); [ "$t" -gt 60 ] || finish STOP-CANNOT-RUN "$FL" "reason=timeout before the ship"
pout=$(GIT_SSH="$GSW" GIT_SSH_VARIANT=simple timeout -k 10 "$t" git push --quiet --force "dartov-host:$HB/clone" \
  "$MS:refs/dartov/$RID/merged" "$TIP:refs/dartov/$RID/tip" 2>&1 </dev/null); src=$?
[ $src = 0 ] || { hostrun "rm -rf \$HOME/$HB/$RID" </dev/null >/dev/null 2>&1
  transport "$FL" "reason=ship to $HOSTN failed (git push rc=$src): $(printf '%s' "$pout" | tail -n 2 | tr '\n' ' ' | cut -c1-200)"; }
echo "shipped merged ${MS:0:12} and tip ${TIP:0:12} to $HOSTN:~/$HB/clone refs/dartov/$RID/"

# ---- 5. analyze on the host (the host bounds itself with BUDGET and always removes its worktrees and refs) ----
REMOTE=$(cat <<'RSH'
set -uo pipefail
RID=$1 MS=$2 TS=$3 PKS=$4 BUDGET=$5 RV=$6; B=$HOME/review_lane/dartov; C=$B/clone; D=$B/$RID; T0=$(date +%s)
left() { echo $(( BUDGET - ($(date +%s) - T0) )); }
cleanup() { for t in merged tip; do git -C "$C" worktree remove --force "$D/$t" >/dev/null 2>&1; done
  rm -rf "$D"; git -C "$C" worktree prune; git -C "$C" update-ref -d "refs/dartov/$RID/merged"; git -C "$C" update-ref -d "refs/dartov/$RID/tip"
  echo "DARTOV-HOST cleanup $RID: $([ -e "$D" ] && echo LEFT || echo removed)"; }
trap cleanup EXIT
fail() { echo "DARTOV-HOST-FAIL $*"; exit 3; }
step() { local t; t=$(left); [ "$t" -gt 15 ] || fail "host budget spent before: $*"; timeout -k 10 "$t" "$@"; }
export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH
v=$(step flutter --version 2>/dev/null | head -n 1)
case "$v" in "Flutter $RV "*) echo "DARTOV-HOST flutter: $v";; *) fail "flutter missing or not $RV: '${v:-no output}'";; esac
for t in merged tip; do sha=$MS; [ $t = tip ] && sha=$TS
  git -C "$C" worktree add -q --no-checkout --detach "$D/$t" "refs/dartov/$RID/$t" || fail "worktree add $t"
  git -C "$D/$t" sparse-checkout set frontend chat packages >/dev/null 2>&1 || fail "sparse-checkout $t"
  git -C "$D/$t" reset -q --hard "$sha" >/dev/null 2>&1 || fail "populate $t (reset --hard)"
  [ "$(git -C "$D/$t" rev-parse HEAD)" = "$sha" ] && [ -s "$D/$t/frontend/pubspec.yaml" ] || fail "worktree $t is not $sha with frontend/"
done
echo "DARTOV-HOST worktrees $D/{merged,tip} ($(du -sh "$D" 2>/dev/null | cut -f1))"
for pkg in ${PKS//,/ }; do case $pkg in frontend) dir=frontend; pg=(pub get --enforce-lockfile);; chat) dir=chat; pg=(pub get --enforce-lockfile);;
    sampleci_core) dir=packages/sampleci_core; pg=(pub get);; *) fail "unknown package $pkg";; esac
  for t in tip merged; do (cd "$D/$t/$dir" && step flutter "${pg[@]}" > "$D/$t-$pkg.pub" 2>&1) || fail "flutter ${pg[*]} in $t/$dir rc=$?: $(tail -n 3 "$D/$t-$pkg.pub" | tr '\n' ' ' | cut -c1-240)"; done
  for t in tip merged; do ( cd "$D/$t/$dir" && step flutter analyze --no-fatal-infos > "$D/$t-$pkg.an" 2>&1; echo $? > "$D/$t-$pkg.rc" ) & done; wait
  for t in tip merged; do rc=$(cat "$D/$t-$pkg.rc" 2>/dev/null)
    sm=$(grep -E '^ *([0-9]+ issues? found|No issues found)' "$D/$t-$pkg.an" | tail -n 1)
    [ -n "$sm" ] || fail "flutter analyze $t/$dir gave no summary line (rc=${rc:-none}): $(tail -n 3 "$D/$t-$pkg.an" | tr '\n' ' ' | cut -c1-240)"
    echo "DARTOV-AN $t $pkg rc=$rc errors=$(grep -cE '^ *error (•|-) ' "$D/$t-$pkg.an") :: $sm"
    grep -E '^ *error (•|-) ' "$D/$t-$pkg.an" | sed "s/^/DARTOV-ERR $t $pkg /"
  done
done
echo "DARTOV-HOST-DONE $RID $(( $(date +%s) - T0 ))s"
RSH
)
t=$(left); BUDGET=$(( t - 45 )); [ "$BUDGET" -gt 60 ] || { hostrun "rm -rf \$HOME/$HB/$RID" </dev/null >/dev/null 2>&1; finish STOP-CANNOT-RUN "$FL" "reason=timeout before analyze"; }
DD=${DART_OVERLAP_DETAIL_DIR:-/var/tmp/example-lane/dartov-runs}; mkdir -p "$DD" 2>/dev/null
DF="$DD/$PR-$H8-$(date -u +%Y%m%dT%H%M%SZ).out"
ho=$(printf '%s\n' "$REMOTE" | hostrun "bash -s -- $RID $MS $TIP $PKS $BUDGET $FV" 2>&1); hrc=$?
{ echo "# dart-overlap #$PR branch=$BR tip=$TIP head=$HEAD merged=$MS packages=$PKS files=$FL host-rc=$hrc"; printf '%s\n' "$ho"; } > "$DF" 2>/dev/null || DF="(detail not written)"
printf '%s\n' "$ho" | grep -E '^DARTOV-(HOST|AN)' | grep -v '^DARTOV-HOST-FAIL'
if ! printf '%s\n' "$ho" | grep -q "^DARTOV-HOST-DONE $RID"; then
  why=$(printf '%s\n' "$ho" | grep -m1 '^DARTOV-HOST-FAIL' | cut -c18-260)
  if [ -z "$why" ] && { [ "$hrc" = 255 ] || ! printf '%s\n' "$ho" | grep -q '^DARTOV-HOST'; }; then
    transport "$FL" "reason=analyze on $HOSTN lost its transport (ssh rc=$hrc, no host verdict): $(printf '%s' "$ho" | tail -n 2 | tr '\n' ' ' | cut -c1-200) detail=$DF"
  fi
  finish STOP-CANNOT-RUN "$FL" "reason=analyze on $HOSTN could not run (ssh rc=$hrc): ${why:-$(printf '%s' "$ho" | tail -n 2 | tr '\n' ' ' | cut -c1-200)} detail=$DF"
fi

# ---- 6. compare ERROR lines (multisets per package, :line:col removed) ----
NEW=$(printf '%s\n' "$ho" | { grep '^DARTOV-ERR ' || true; } | python3 -I -c '
import re, sys
from collections import Counter
c = {"tip": Counter(), "merged": Counter()}
for ln in sys.stdin:
    _, tree, pkg, rest = ln.rstrip("\n").split(" ", 3)
    rest = re.sub(r":\d+:\d+(?=\s+(?:•|-)\s+\S+\s*$)", "", rest.strip())
    c[tree][(pkg, rest)] += 1
for (pkg, e), n in sorted((c["merged"] - c["tip"]).items()):
    for _ in range(n):
        print(f"{pkg}: {e}")
'); prc=$?
[ $prc = 0 ] || finish STOP-CANNOT-RUN "$FL" "reason=error-line compare failed (python rc=$prc) detail=$DF"
NN=$(printf '%s\n' "$NEW" | grep -c .)
if [ "$NN" -gt 0 ]; then
  printf '%s\n' "$NEW" | sed 's/^/NEW-ERROR /'
  finish STOP-NEW-ERRORS "$FL" "new_errors=$NN packages=$PKS first=\"$(printf '%s\n' "$NEW" | head -n 1 | cut -c1-160)\" detail=$DF"
fi
[ -n "$RCP" ] && { printf '#%s head=%s tip=%s merged=%s %s\n' "$PR" "$H8" "$T8" "${MS:0:8}" "$(date -u +%FT%TZ)" > "$RCP.$$" && mv -f "$RCP.$$" "$RCP"; } 2>/dev/null
finish PASS "$FL" "packages=$PKS no new error lines on the merged tree ${MS:0:8} detail=$DF"
