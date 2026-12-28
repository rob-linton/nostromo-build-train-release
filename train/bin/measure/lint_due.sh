#!/bin/bash
# ends as soon as main's newest tip needs a lint row: main moved in Rust since the last linted main commit, and no lint row runs at a main commit. Starts nothing.
R=/home/reviewer/src/sample_project6; L=/var/tmp/example-lane/rr/launch
while :; do
  git -C $R fetch -q --no-write-fetch-head origin main:refs/remotes/origin/main 2>/dev/null
  tip=$(git -C $R rev-parse origin/main); last=; tag=
  for f in $(ls -t $L/*.json | head -400); do
    grep -q 'T:clippy-workspace' "$f" || continue
    s=$(grep -oE '"sha": "[0-9a-f]{40}"' "$f" | cut -d'"' -f4)
    git -C $R merge-base --is-ancestor "$s" origin/main 2>/dev/null && { last=$s; tag=$(basename "$f" .json); break; }
  done
  if [ -n "$last" ] && ! bash /tmp/lane_six/live.sh | grep -q -- "$tag "; then
    n=$(git -C $R diff --name-only $last $tip -- backend | grep -cE '\.(rs|toml|lock)$')
    [ "$n" -gt 0 ] && { echo "LINT-ROW-DUE tip=$tip last=${last:0:8} ($tag) rust-files=$n"; git -C $R log --format='%h %cd %s' --date=format:%H:%M $last..$tip | cut -c1-110; date; exit 0; }
  fi
  [ "$1" = once ] && { echo "NOT-DUE tip=${tip:0:8} last=${last:0:8} ($tag) rust-files=${n:-row runs}"; exit 0; }
  sleep 30
done
