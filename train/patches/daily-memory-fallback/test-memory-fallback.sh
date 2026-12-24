#!/usr/bin/env bash
# test-memory-fallback.sh <folder with setup.sh, run.sh, rest.yml, groups.tsv>: swap per job, one compiler at a time, compile in two jobs.
# Runs no sudo: only the lines that choose are read. Red on the files before the change.
set -u; F=$(cd "$1" && pwd); ok=0; bad=0
t() { if [ "$2" = "$3" ]; then ok=$((ok+1)); else bad=$((bad+1)); echo "FAIL $1: got [$2] want [$3]"; fi; }
sw() { bash -c 'set -u; '"$(grep -E '^S=8; case ' "$F/setup.sh")"'; echo "${S:-none}"' x "$@" 2>/dev/null; }
for g in clippy clippy-api compile compile-targets; do t "swap $g" "$(sw $g)" 16; done; for g in security package crates-b api-other; do t "swap $g" "$(sw $g)" 8; done; t "swap, no name given (the tests workflow)" "$(sw)" 8
t "the size is used" "$(grep -c 'fallocate -l ${S}G /swap-fr ' "$F/setup.sh")" 1; t "setup is given the job" "$(grep -c 'full-run/setup.sh ${{ matrix.group }}$' "$F/rest.yml")" 1
line=$(grep -E '^case "\$G" in api-' "$F/run.sh"); for g in compile:1 compile-targets:1 clippy:1 clippy-api:1 tools:2 package:2; do t "J ${g%:*}" "$(bash -c "G=${g%:*}; J=2; $line; echo \$J")" "${g#*:}"; done
for p in compile:check-bin-target-tests compile-targets:check-integration-targets-compile; do t "step of ${p%:*}" "$(awk -F'\t' -v g="${p%:*}" '$1==g{print $2}' "$F/groups.tsv" | tr -d '^$()')" "${p#*:}"; t "${p%:*} is a job" "$(grep -cE "group: \[.*[ ,]${p%:*}[],]" "$F/rest.yml")" 1; done
echo "$ok ok, $bad failed"; [ $bad = 0 ]
