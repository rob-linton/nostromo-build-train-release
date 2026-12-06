#!/bin/bash
# fl-lockfree.sh (runs ON ec2-buildnode_a, XO ruling (b) 21 Nov 15:1xZ): Flutter-only receipts OUTSIDE the slot lock.
# Limits (XO): no cargo, no DB lane; each job in its own worktree under ~/review_lane/fl, removed afterwards; at most
# MAXJ at once; a job does not START while load1 > LOADMAX (and the driver stops launching, printing FALLBACK).
# Receipt names and logs match slot jobs: ~/review_lane/detached/<tag>.log, ending "DETACHED-END rc=<n> utc=...".
# Usage: fl-lockfree.sh <jobs-file>   (one job per line: <tag> <40hex sha> [@<package dir>] <flutter test args...>)
# The package dir defaults to frontend; "@chat" runs the chat/ package instead (L6 21 Nov: #84222 chat receipt).
set -u
JOBS=$1; MAXJ=${MAXJ:-4}; LOADMAX=${LOADMAX:-24}
BASE=$HOME/review_lane/fl; CL=$BASE/clone; DET=$HOME/review_lane/detached
mkdir -p "$BASE" "$DET"
export PATH=$HOME/flutter/bin:$PATH
if [ ! -d "$CL/.git" ]; then
  git init -q "$CL" && echo /home/builduser/sample_project/.git/objects > "$CL/.git/objects/info/alternates" &&
    git -C "$CL" remote add origin "$(git -C /home/builduser/sample_project remote get-url origin)" || { echo "CLONE-INIT-FAIL"; exit 3; }
fi
one() { # tag sha testargs...
  local tag=$1 sha=$2; shift 2; local log=$DET/$tag.log wt=$BASE/wt-$tag r=0 rp=0 rt=0 pk=frontend pg=
  case "${1:-}" in @*) pk=${1#@}; shift;; esac
  [ -e "$log" ] && { echo "SKIP $tag: log exists"; return; }
  {
    echo "REMOTE-RUN START host=$(hostname) sha=$sha head=$sha worktree=$wt mode=lockfree-flutter pkg=$pk utc=$(date -u +%FT%TZ)"
    echo "LOAD-AT-START $(cut -d' ' -f1-3 /proc/loadavg)"
    if ! git -C "$CL" cat-file -e "$sha^{commit}" 2>/dev/null; then
      for i in 1 2 3; do git -C "$CL" fetch -q origin "$sha" 2>&1 | tail -n 3 && git -C "$CL" cat-file -e "$sha^{commit}" 2>/dev/null && break; sleep 5; done
    fi
    git -C "$CL" cat-file -e "$sha^{commit}" 2>/dev/null || { echo "FETCH-FAIL $sha"; echo "DETACHED-END rc=4 utc=$(date -u +%FT%TZ)"; exit 0; }
    git -C "$CL" worktree add -q --detach "$wt" "$sha" || { echo "WORKTREE-FAIL"; echo "DETACHED-END rc=5 utc=$(date -u +%FT%TZ)"; exit 0; }
    echo "HEAD $(git -C "$wt" rev-parse HEAD)"
    flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; r=7; }
    if [ $r = 0 ]; then
      # A package with no committed pubspec.lock (packages/sampleci_core: a path dependency, lock gitignored) cannot
      # --enforce-lockfile; resolve it plainly and say so (L6 21 Nov 19:5xZ, #84298/#84301 sampleci_core NO DATA).
      if [ -e "$wt/$pk/pubspec.lock" ]; then pg="--enforce-lockfile"; else pg=""; echo "NO-LOCKFILE in $pk: plain pub get"; fi
      ( cd "$wt/$pk" && flutter pub get $pg 2>&1 | tail -n 40; exit "${PIPESTATUS[0]}" ); rp=$?
      echo "== rc=$rp T:fe-pubget"
      if [ $rp = 0 ]; then
        local ta=() an=() seen=0 a
        for a in "$@"; do if [ "$a" = "::analyze::" ]; then seen=1; elif [ $seen = 1 ]; then an+=("$a"); else ta+=("$a"); fi; done
        ( cd "$wt/$pk" && flutter test "${ta[@]}" 2>&1 | tail -n 200; exit "${PIPESTATUS[0]}" ); rt=$?
        echo "== rc=$rt T:fe-test"
        if [ ${#an[@]} -gt 0 ]; then
          # Same bar as ci.yml's required "Flutter analyze": infos are not fatal, warnings and errors are
          # (L6 21 Nov 21:4xZ: 5899956 went rc=1 on one info lint while GitHub's analyze was SUCCESS).
          ( cd "$wt/$pk" && flutter analyze --no-pub --no-fatal-infos "${an[@]}" 2>&1 | tail -n 80; exit "${PIPESTATUS[0]}" ); ra=$?
          echo "== rc=$ra T:fe-analyze"; [ $rt = 0 ] && rt=$ra
        fi
      else echo "== SKIPPED T:fe-test (pub get failed)"; rt=$rp; fi
      r=$rt
    fi
    git -C "$CL" worktree remove --force "$wt" 2>&1 | tail -n 2; git -C "$CL" worktree prune
    echo "LOAD-AT-END $(cut -d' ' -f1-3 /proc/loadavg)"
    echo "DETACHED-END rc=$r utc=$(date -u +%FT%TZ)"
  } > "$log" 2>&1
}
while read -r tag sha args; do
  [ -n "${tag:-}" ] || continue
  case $tag in \#*) continue;; esac
  while [ "$(jobs -rp | wc -l)" -ge "$MAXJ" ]; do sleep 5; done
  l=$(cut -d' ' -f1 /proc/loadavg)
  if awk -v l="$l" -v m="$LOADMAX" 'BEGIN{exit !(l>m)}'; then echo "FALLBACK load1=$l > $LOADMAX before $tag: stopping launches"; break; fi
  echo "START $tag $sha load1=$l $(date -u +%TZ)"
  # shellcheck disable=SC2086
  one "$tag" "$sha" $args &
  sleep 3
done < "$JOBS"
wait
echo "ALL-DONE $(date -u +%TZ)"
