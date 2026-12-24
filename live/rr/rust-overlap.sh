#!/bin/bash
# rust-overlap.sh <pr> <branch-name> <tip-sha40> <head-sha40>
# The Rust twin of dart-overlap.sh (observer ruling 17 Dec 2026 ~00:3xZ, from the optimiser's replay of 484 main merges):
# main stopped compiling at 23:58Z 16 Dec when #87169 merged; its last arm (base 4ed1b2b9) was 36 merges old and three of
# those merges changed the same Rust files. This runs one narrow compile check on the MERGED tree, only when needed.
#  1. OFF switch (RUST_OVERLAP_OFF_FILE, default rr/RUST-OVERLAP-OFF): OFF, exit 0. The brake writes it.
#  2. Base = the PR's last arm base for THIS head (arm_worker/run-<pr>-par.log "ARM <pr> head=<h8> base=<b>") when it is an
#     ancestor of the tip; else merge-base(tip, head). Overlap = .rs files changed base..tip AND base..head. None: NOT-RUN.
#  3. Crates = the package names of the overlap files' nearest Cargo.toml (read at the tip).
#  4. On the build host (the train's worker_b = build-2604, via rr/bh-train.sh): ONE kept clone and worktree with its own
#     target (~/review_lane/rustov), so it stays warm; checkout only rewrites changed files. flock serialises runs.
#     `cargo check --locked --all-targets --message-format short -p <crates>` on the merged tree, under rustc-sem, debug off.
#     If it fails, the tip is checked the same way, and only errors the tip does not have count (main already red is not
#     the PR's fault).
#  5. Verdicts: PASS / NOT-RUN / OFF (exit 0); STOP-NEW-ERRORS (exit 11: refuse the merge, first errors printed);
#     CANNOT-RUN (exit 0: FAIL OPEN, the merge goes ahead; the Captain's order, the queue is never stopped; the watchdog
#     reports it once). Bounded by RUST_OVERLAP_TIMEOUT (1500 s; a timeout is CANNOT-RUN).
# Every verdict appends ONE line to RUST_OVERLAP_LOG (rr/rust-overlap.log) with secs= and crates= (the brake's numbers).
set -uo pipefail
PR=${1:-} BR=${2:-} TIP=${3:-} HEAD=${4:-}; T8=${TIP:0:8} H8=${HEAD:0:8}
RR=${RUST_OVERLAP_RR:-/var/tmp/example-lane/rr}
LOGF=${RUST_OVERLAP_LOG:-$RR/rust-overlap.log}; OFFF=${RUST_OVERLAP_OFF_FILE:-$RR/RUST-OVERLAP-OFF}
TO=${RUST_OVERLAP_TIMEOUT:-1500}; T0=${RUST_OVERLAP_T0:-$(date +%s)}
CACHE=${RUST_OVERLAP_CACHE:-$RR/rustov-cache}
finish() {   # finish <verdict> <crates> <detail...>
  local v=$1 c=$2; shift 2; local d="$*" rc=0; case "$v" in STOP-NEW-ERRORS|CACHED-STOP) rc=11;; esac
  printf '%s pr=%s branch=%s tip=%s head=%s %s secs=%s crates=%s%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$PR" "$BR" "$T8" "$H8" "$v" \
    "$(( $(date +%s) - T0 ))" "${c:--}" "${d:+ :: $d}" >> "$LOGF" 2>/dev/null || echo "RUST-OVERLAP-WARN could not append to $LOGF"
  echo "RUST-OVERLAP $v #$PR tip=$T8 head=$H8${d:+ $d}"
  # L6 review 17 Dec: cache a real verdict per (head, tip), so a refused PR at the queue front is not re-checked each pass
  case "$v" in PASS|STOP-NEW-ERRORS) [[ "$TIP$HEAD" =~ ^[0-9a-f]{80}$ ]] && mkdir -p "$CACHE" 2>/dev/null \
    && printf '%s\t%s\t%s\n' "$v" "$c" "$d" > "$CACHE/$HEAD-$TIP" 2>/dev/null;; esac
  exit $rc; }
if [ -z "${RUST_OVERLAP_INNER:-}" ]; then
  [ -e "$OFFF" ] && finish OFF - "switch=$OFFF"
  # A verdict already reached for this exact head on this exact tip is reused (CACHED-PASS rc 0, CACHED-STOP rc 11);
  # CACHED-* lines do not count in the brake's median. Entries older than 2 days are dropped.
  find "$CACHE" -type f -mtime +2 -delete 2>/dev/null
  if [[ "$TIP$HEAD" =~ ^[0-9a-f]{80}$ ]] && [ -s "$CACHE/$HEAD-$TIP" ]; then
    IFS=$'\t' read -r cv cc cd < "$CACHE/$HEAD-$TIP"
    case "$cv" in PASS) finish CACHED-PASS "$cc" "$cd";; STOP-NEW-ERRORS) finish CACHED-STOP "$cc" "$cd";; esac
  fi
  # The brake (observer 17 Dec): once 10 checks have run, a median over RUST_OVERLAP_BRAKE_S (600 s) writes the OFF file.
  med=$(grep -E ' (PASS|STOP-NEW-ERRORS) secs=' "$LOGF" 2>/dev/null | tail -n 10 | grep -oE 'secs=[0-9]+' | cut -d= -f2 | sort -n \
    | awk '{a[NR]=$1} END{if (NR>=10) print a[int((NR+1)/2)]}')
  if [ -n "$med" ] && [ "$med" -gt "${RUST_OVERLAP_BRAKE_S:-600}" ]; then
    echo "BRAKE $(date -u +%Y-%m-%dT%H:%M:%SZ): median of the last 10 checks ${med}s > ${RUST_OVERLAP_BRAKE_S:-600}s; remove this file to switch back on" > "$OFFF"
    finish OFF - "switch=$OFFF (brake: median ${med}s)"
  fi
  RUST_OVERLAP_INNER=1 RUST_OVERLAP_T0=$T0 timeout -k 20 "$TO" bash "${BASH_SOURCE[0]}" "$@"; irc=$?
  case $irc in 0|11) exit $irc;; 124|137) finish CANNOT-RUN - "reason=timeout after ${TO}s";; *) finish CANNOT-RUN - "reason=helper rc=$irc";; esac
fi
[ $# = 4 ] && [[ "$PR" =~ ^[0-9]+$ ]] && [ -n "$BR" ] && [[ "$TIP" =~ ^[0-9a-f]{40}$ ]] && [[ "$HEAD" =~ ^[0-9a-f]{40}$ ]] \
  || finish CANNOT-RUN - "reason=usage: rust-overlap.sh <pr> <branch> <tip-sha40> <head-sha40>"
G=${RUST_OVERLAP_GIT:-/home/reviewer/src/sample_project6}; cd "$G" 2>/dev/null || finish CANNOT-RUN - "reason=no clone at $G"
have() { git cat-file -e "$1^{commit}" 2>/dev/null; }
have "$TIP" || timeout 120 git fetch -q origin "$BR" >/dev/null 2>&1
have "$HEAD" || timeout 120 git fetch -q origin "+refs/pull/$PR/head:refs/l2sim/rustov-pr$PR" >/dev/null 2>&1
have "$TIP" && have "$HEAD" || finish CANNOT-RUN - "reason=tip or head not in $G"
# ---- 2. base and overlap ----
ARMLOG=${RUST_OVERLAP_ARMLOG:-/var/tmp/example-lane/arm_worker/run-$PR-par.log}; BASE= BSRC=merge-base
if [ -r "$ARMLOG" ]; then
  for b in $(grep -oE "ARM $PR head=$H8[0-9a-f]* base=[0-9a-f]+" "$ARMLOG" | sed 's/.*base=//' | tac); do
    git merge-base --is-ancestor "$b" "$TIP" 2>/dev/null && { BASE=$(git rev-parse "$b^{commit}"); BSRC=arm; break; }; done
fi
[ -n "$BASE" ] || BASE=$(git merge-base "$TIP" "$HEAD" 2>/dev/null) || finish CANNOT-RUN - "reason=no merge-base"
PF=$(git diff --no-renames --name-only "$BASE" "$HEAD" -- '*.rs') && TF=$(git diff --no-renames --name-only "$BASE" "$TIP" -- '*.rs') \
  || finish CANNOT-RUN - "reason=git diff failed"
OV=$(comm -12 <(printf '%s\n' "$PF" | grep . | sort -u) <(printf '%s\n' "$TF" | grep . | sort -u)); NOV=$(printf '%s\n' "$OV" | grep -c .)
[ "$NOV" = 0 ] && finish NOT-RUN - "no .rs file changed on both sides since the ${BSRC} base ${BASE:0:8} (pr=$(printf '%s\n' "$PF" | grep -c .) branch=$(printf '%s\n' "$TF" | grep -c .))"
# ---- 3. crates ----
# >>> rustov-ws-fns (L6 20 Dec, observer YES 19:53 AEDT: the workspace dir is cargo's, not the path's first component)
rov_wsof() {   # rov_wsof <crate-dir>: the NEAREST dir at or above it whose Cargo.toml (read at $TIP) has [workspace],
  # cargo's own rule (backend/fuzz is its own workspace under backend); none: the crate dir itself (tools/sampleci-ctl)
  local d=$1
  while [ "$d" != . ] && [ "$d" != / ]; do
    git show "$TIP:$d/Cargo.toml" 2>/dev/null | grep -q '^\[workspace\]' && { echo "$d"; return 0; }
    d=$(dirname "$d"); done
  echo "$1"; }
rov_crates() {   # rov_crates < overlap files: "<workspace-dir><TAB><package>" per file's nearest [package] (read at $TIP)
  local f d n
  while read -r f; do [ -n "$f" ] || continue; d=$(dirname "$f")
    while [ "$d" != . ] && [ "$d" != / ]; do
      if git cat-file -e "$TIP:$d/Cargo.toml" 2>/dev/null && git show "$TIP:$d/Cargo.toml" | grep -q '^\[package\]'; then
        n=$(git show "$TIP:$d/Cargo.toml" | awk '/^\[package\]/{p=1;next} /^\[/{p=0} p && /^name *=/{gsub(/[" ]/,"",$0); sub(/^name=/,""); print; exit}')
        [ -n "$n" ] && printf '%s\t%s\n' "$(rov_wsof "$d")" "$n"; break; fi
      d=$(dirname "$d"); done; done | sort -u; }
# <<< rustov-ws-fns
CRW=$(printf '%s\n' "$OV" | rov_crates)
CR=$(printf '%s\n' "$CRW" | cut -f2 | grep . | sort -u)
CRS=$(printf '%s\n' "$CR" | paste -sd, -); FL=$(printf '%s\n' "$OV" | head -n 5 | paste -sd, -)
[ -n "$CRS" ] || finish NOT-RUN - "overlap outside any cargo package: $FL"
WSL=$(printf '%s\n' "$CRW" | cut -f1 | grep . | sort -u)
WS=$(printf '%s\n' "$WSL" | head -n 1)   # the first workspace (cargo's root for its crates) is checked in this run
# An overlap spanning two workspaces: every other one is reported CANNOT-RUN by name (one line each, in the log and on
# stdout, so the watchdog sees it); never silently the first only. Its crates stay unchecked (fail open, as before).
for w in $(printf '%s\n' "$WSL" | tail -n +2); do
  wc=$(printf '%s\n' "$CRW" | awk -F'\t' -v w="$w" '$1==w{print $2}' | paste -sd, -)
  printf '%s pr=%s branch=%s tip=%s head=%s %s secs=%s crates=%s :: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$PR" "$BR" "$T8" "$H8" CANNOT-RUN \
    "$(( $(date +%s) - T0 ))" "$wc" "reason=second workspace $w is not checked in this run (one workspace per run; checked: $WS)" >> "$LOGF" 2>/dev/null \
    || echo "RUST-OVERLAP-WARN could not append to $LOGF"
  echo "RUST-OVERLAP CANNOT-RUN #$PR tip=$T8 head=$H8 workspace=$w crates=$wc reason=second workspace not checked in this run (checked: $WS)"
done
CR=$(printf '%s\n' "$CRW" | awk -F'\t' -v w="$WS" '$1==w{print $2}' | sort -u)
CRS=$(printf '%s\n' "$CR" | paste -sd, -)
git cat-file -e "$TIP:$WS/Cargo.toml" 2>/dev/null || finish CANNOT-RUN "$CRS" "reason=no Cargo.toml at the workspace dir $WS"
echo "overlap ($NOV, ${BSRC} base ${BASE:0:8}): $FL"; echo "workspace: $WS"; echo "crates: $CRS"
# ---- merged tree ----
MT=$(git merge-tree --write-tree "$TIP" "$HEAD" 2>/dev/null) || finish CANNOT-RUN "$CRS" "reason=merge-tree conflict"
MT=$(printf '%s\n' "$MT" | head -n 1); CD=$(git log -1 --format=%cI "$TIP")
MS=$(GIT_AUTHOR_NAME=rust-overlap GIT_AUTHOR_EMAIL=rustov@localhost GIT_COMMITTER_NAME=rust-overlap GIT_COMMITTER_EMAIL=rustov@localhost \
  GIT_AUTHOR_DATE="$CD" GIT_COMMITTER_DATE="$CD" git commit-tree "$MT" -p "$TIP" -p "$HEAD" -m "rustov: #$PR $H8 onto $BR $T8") \
  || finish CANNOT-RUN "$CRS" "reason=commit-tree failed"
# ---- features (optimiser 24 Dec 2026) ----
# #89285 merged on #88653 at 04:59:58Z and main's sampleci-agent tests stopped compiling, though this check had run on that crate and said
# PASS: it built with no crate feature, and the broken test is behind #![cfg(feature = "runner")], so it compiled to nothing. Each checked
# crate now gets the features its own files name in a file-level #![cfg(...)] line, read on the merged tree. Left out: a line with not(...),
# a feature the crate does not declare on BOTH the tip and the merged tree (the tip is checked with the same list), cluster-mode and
# embedded-frontend (never in a per-change build), and crates outside backend/ (their own workspaces, some need fetched libraries).
# Any trouble reading them = none, as before. Off: RUST_OVERLAP_FEATURES=0. In plain English: code behind a switch is compiled too.
rov_feats() {   # rov_feats <merged-commit> <tip> <workspace-dir> <package>...: "pkg/feature,pkg/feature" or nothing
  python3 -I - "$@" <<'FEATS'
import re, subprocess, sys, tomllib
ms, tip, ws, pkgs = sys.argv[1], sys.argv[2], sys.argv[3], set(sys.argv[4:])
g = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, timeout=60).stdout
if ws != "backend": sys.exit()
out = []
for t in g("ls-tree", "-r", "--name-only", ms, "backend/crates").split("\n"):
    m = re.fullmatch(r"(backend/crates/[^/]+)/Cargo\.toml", t)
    if not m: continue
    try: mt = tomllib.loads(g("show", f"{ms}:{t}")); name = mt["package"]["name"]
    except Exception: continue
    if name not in pkgs: continue
    try: have = set(mt.get("features", {})) & set(tomllib.loads(g("show", f"{tip}:{t}")).get("features", {}))
    except Exception: continue
    gates = [l for l in g("grep", "-hE", r"^#!\[cfg\(", ms, "--", m[1] + "/tests", m[1] + "/src").split("\n") if "not(" not in l]
    fs = set(re.findall(r'feature\s*=\s*"([^"]+)"', "\n".join(gates))) & have - {"cluster-mode", "embedded-frontend"}
    out += [f"{name}/{f}" for f in sorted(fs)]
print(",".join(out))
FEATS
}
FE=; [ "${RUST_OVERLAP_FEATURES:-1}" = 1 ] && FE=$(rov_feats "$MS" "$TIP" "$WS" $CR 2>/dev/null)
[[ "$FE" =~ ^[A-Za-z0-9_/,-]*$ ]] || FE=
echo "features: ${FE:-none}"
# ---- 4. ship and check on the host ----
BH=${RUST_OVERLAP_BH:-$RR/bh-train.sh}; HOSTN=${RUST_OVERLAP_HOST:-worker_b}
GSW=$(mktemp /tmp/rustov-gitssh-XXXXXX) || finish CANNOT-RUN "$CRS" "reason=mktemp"; trap 'rm -f "$GSW"' EXIT
printf '#!/bin/bash\nexec bash %q %q run "${@: -1}"\n' "$BH" "$HOSTN" > "$GSW"; chmod 700 "$GSW"
left() { echo $(( TO - 40 - ($(date +%s) - T0) )); }
timeout -k 10 120 bash "$BH" "$HOSTN" run 'set -u; B=$HOME/review_lane/rustov; mkdir -p $B; [ -d $B/clone/.git ] || git clone -q --no-checkout --local $HOME/sample_project $B/clone; echo RUSTOV-PREP-OK' </dev/null 2>&1 \
  | grep -q RUSTOV-PREP-OK || finish CANNOT-RUN "$CRS" "reason=host prep failed"
GIT_SSH="$GSW" GIT_SSH_VARIANT=simple timeout -k 10 300 git push -q --force "rustov-host:review_lane/rustov/clone" \
  "$MS:refs/rustov/merged" "$TIP:refs/rustov/tip" </dev/null >/dev/null 2>&1 || finish CANNOT-RUN "$CRS" "reason=ship to $HOSTN failed"
PKA=$(printf '%s\n' "$CR" | sed 's/^/-p /' | paste -sd' ' -)${FE:+ --features $FE}
REMOTE=$(cat <<'RSH'
set -uo pipefail
WS=$1 BUDGET=$2; shift 2; B=$HOME/review_lane/rustov; C=$B/clone; W=$B/wt; T0=$(date +%s)
exec 9>>$B/.lock; flock -w 600 9 || { echo RUSTOV-HOST-FAIL lock busy 600s; exit 3; }
check() {   # check <ref>: prints RUSTOV-ERR lines and RUSTOV-RC
  local ref=$1 t; shift
  if [ -d "$W/.git" ] || [ -f "$W/.git" ]; then git -C "$W" checkout -q --detach --force "refs/rustov/$ref" || { echo RUSTOV-HOST-FAIL checkout; exit 3; }
  else git -C "$C" worktree add -q --detach "$W" "refs/rustov/$ref" || { echo RUSTOV-HOST-FAIL worktree; exit 3; }; fi
  t=$(( BUDGET - ($(date +%s) - T0) )); [ $t -gt 30 ] || { echo RUSTOV-HOST-FAIL budget; exit 3; }
  ( cd "$W/$WS" && CARGO_TARGET_DIR=$B/target CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0 \
    RUSTC_WRAPPER=$HOME/locks/rustc-sem.sh CARGO_BUILD_JOBS=16 timeout -k 10 $t \
    $HOME/.cargo/bin/cargo check --locked --all-targets --message-format short "$@" ) > $B/$ref.out 2>&1; local rc=$?
  grep -E ': error(\[E[0-9]+\])?: ' $B/$ref.out | sed -E "s/:[0-9]+:[0-9]+: error/: error/; s/^/RUSTOV-ERR $ref /"
  echo "RUSTOV-RC $ref $rc errors=$(grep -cE ': error(\[E[0-9]+\])?: ' $B/$ref.out) $(grep -m1 -E 'Finished|could not compile' $B/$ref.out)"; }
check merged "$@"
if ! grep -qE ': error(\[E[0-9]+\])?: ' $B/merged.out && grep -qE 'Finished' $B/merged.out; then echo RUSTOV-HOST-DONE; exit 0; fi
check tip "$@"; echo RUSTOV-HOST-DONE
RSH
)
ho=$(printf '%s\n' "$REMOTE" | timeout -k 10 "$(left)" bash "$BH" "$HOSTN" run "bash -s -- $WS $(( $(left) - 30 )) $PKA" 2>&1); hrc=$?
DD=${RUST_OVERLAP_DETAIL_DIR:-/var/tmp/example-lane/rustov-runs}; mkdir -p "$DD" 2>/dev/null; DF="$DD/$PR-$H8-$(date -u +%Y%m%dT%H%M%SZ).out"
{ echo "# rust-overlap #$PR tip=$TIP head=$HEAD merged=$MS crates=$CRS base=$BASE ($BSRC) host-rc=$hrc"; printf '%s\n' "$ho"; } > "$DF" 2>/dev/null
printf '%s\n' "$ho" | grep -q '^RUSTOV-HOST-DONE' || finish CANNOT-RUN "$CRS" "reason=host check did not finish (rc=$hrc): $(printf '%s\n' "$ho" | grep -m1 RUSTOV-HOST-FAIL | cut -c1-160) detail=$DF"
printf '%s\n' "$ho" | grep '^RUSTOV-RC'
MRC=$(printf '%s\n' "$ho" | awk '/^RUSTOV-RC merged/{print $3}')
NM=$(printf '%s\n' "$ho" | grep -c '^RUSTOV-ERR merged ')
if [ "$MRC" = 0 ]; then finish PASS "$CRS" "files=$FL${FE:+ features=$FE}"; fi
[ "$NM" -gt 0 ] || finish CANNOT-RUN "$CRS" "reason=cargo check rc=$MRC with no compile error line (tooling) detail=$DF"
NEW=$(printf '%s\n' "$ho" | python3 -I -c '
import sys
from collections import Counter
c={"merged":Counter(),"tip":Counter()}
for l in sys.stdin:
    if l.startswith("RUSTOV-ERR "):
        _,t,rest=l.rstrip("\n").split(" ",2); c[t][rest]+=1
for e,n in sorted((c["merged"]-c["tip"]).items()):
    for _ in range(n): print(e)')
NN=$(printf '%s\n' "$NEW" | grep -c .)
[ "$NN" = 0 ] && finish PASS "$CRS" "merged errors are all on the tip already (inherited; main is red without this PR) files=$FL"
printf '%s\n' "$NEW" | head -n 10 | sed 's/^/NEW-ERROR /'
finish STOP-NEW-ERRORS "$CRS" "new_errors=$NN first=\"$(printf '%s\n' "$NEW" | head -n 1 | cut -c1-200)\" detail=$DF"
