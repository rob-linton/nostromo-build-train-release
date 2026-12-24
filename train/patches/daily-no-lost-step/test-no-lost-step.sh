#!/usr/bin/env bash
# test-no-lost-step.sh <folder with run.sh, groups.tsv, rest.yml, steps.main.txt>: no step of a daily job can vanish on a green job.
# The real run.sh in a small copy of the tree; the steps are echo commands. No network, no cargo. Red on the files before the change.
set -u; F=$(cd "$1" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
t() { if [ "$2" = "$3" ]; then ok=$((ok+1)); else bad=$((bad+1)); echo "FAIL $1: got [$2] want [$3]"; fi; }
want() { awk -F'\t' -v g="$1" 'FNR==NR {if ($1==g) r=$2; next} /^T:/ {l=substr($0,3); sub(/[|].*/,"",l); if (r!="" && l ~ r) k++} END {print k+0}' "$F/groups.tsv" "$F/steps.main.txt"; }
mk() { rm -rf "$T/r" "$T/h"; mkdir -p "$T/r/.github/full-run" "$T/r/.github/workflows" "$T/r/backend" "$T/r/scripts/kmip-test-server" "$T/h/opt/bin"; cp "$F/rest.yml" "$T/r/.github/workflows/full-run-rest.yml"
  # stand-ins for what the two crates jobs call
  printf 'print("-p x")\nprint("x/f")\nprint("")\n' > "$T/r/.github/full-run/crates.py"; for x in scripts/test-lane.sh scripts/ci-isolated-test-runner.sh scripts/kmip-test-server/start.sh; do printf '#!/bin/bash\nexit 0\n' > "$T/r/$x"; chmod +x "$T/r/$x"; done
  printf '#!/bin/bash\nexit 0\n' > "$T/h/opt/bin/sudo"; chmod +x "$T/h/opt/bin/sudo"; cp "$F/run.sh" "$F/groups.tsv" "$T/r/.github/full-run/"
  printf '#!/bin/bash\nexit 0\n' > "$T/r/.github/full-run/symbols.sh"; sed -E 's/^(T:[^|]*)\|.*/\1|echo ran/' "$F/steps.main.txt" > "$T/r/.github/full-run/steps.txt"
  git -C "$T/r" init -q; git -C "$T/r" -c user.name=t -c user.email=t@t commit -q --allow-empty -m x; }
run() { HOME="$T/h" GITHUB_STEP_SUMMARY=/dev/null timeout 120 bash "$T/r/.github/full-run/run.sh" "$1" > "$T/out" 2>&1; echo $?; }
ran() { grep -c . "$T/h/fr-out/res-$1.tsv"; }
eats() { sed -i -E "s/^(T:$1)\|.*/\1|cat >\/dev\/null; echo ran/" "$T/r/.github/full-run/steps.txt"; }
for g in clippy tools light; do first=$(awk -F'\t' -v g="$g" 'FNR==NR {if ($1==g) r=$2; next} /^T:/ {l=substr($0,3); sub(/[|].*/,"",l); if (r!="" && l ~ r) {print l; exit}}' "$F/groups.tsv" "$F/steps.main.txt")
  mk; eats "$first"; t "$g: its first step reads its input: green" "$(run $g)" 0; t "$g: every step after it ran" "$(ran $g)" "$(want $g)"; done
# the count alone: put the old input back, and the job must be red and say how many ran
mk; sed -i 's/ < \/dev\/null; rc=\$?/; rc=$?/' "$T/r/.github/full-run/run.sh"; eats clippy-workspace; t "a step lost another way: the job is red" "$(run clippy)" 1; t "and names each one that did not run" "$(grep -c 'this step of clippy did not run' "$T/out")" "$(($(want clippy)-1))"; t "a real name among them" "$(grep -c 'title=clippy-workspace-s3-azure::this step of clippy did not run' "$T/out")" 1
mk; sed -i -E 's/^(clippy)\t.*/\1\t^nothing$/' "$T/r/.github/full-run/groups.tsv"; t "a job that selects no step is red" "$(run clippy)" 1
mk; sed -i -E 's/^(T:clippy-workspace)\|.*/\1|exit 3/' "$T/r/.github/full-run/steps.txt"; t "a red step stays red" "$(run clippy)" 1; t "and the rest still run" "$(ran clippy)" "$(want clippy)"
for g in $(cut -f1 "$F/groups.tsv" | sort -u); do case $g in crates-*|gated|only) ;; *) [ "$(want $g)" = 0 ] && continue; mk; t "job $g green" "$(run $g)" 0; t "job $g ran all its steps" "$(ran $g)" "$(want $g)" ;; esac; done
# the two crates jobs name their steps in run.sh: they count too
for g in crates-a crates-b; do n=2; [ $g = crates-b ] && n=3; mk; t "job $g green" "$(run $g)" 0; t "job $g ran its steps" "$(ran $g)" $n
  mk; sed -i '/^    step "whole-integration-/d' "$T/r/.github/full-run/run.sh"; t "$g without its second step: red" "$(run $g)" 1; t "$g: named" "$(grep -c "title=whole-integration-$g::this step of $g did not run" "$T/out")" 1; done
# the list of jobs
mk; echo 'T:nobody-takes-this|echo ran' >> "$T/r/.github/full-run/steps.txt"; t "light red on a step in no job" "$(run light)" 1; t "and names it" "$(grep -c 'title=nobody-takes-this::this step is in 0 jobs' "$T/out")" 1
mk; sed -i 's/, clippy,/,/' "$T/r/.github/workflows/full-run-rest.yml"; t "light red when a group has no job" "$(run light)" 1
mk; python3 -I - "$T/r/.github/workflows/full-run-rest.yml" <<'PY'
import re, sys
s = open(sys.argv[1]).read(); m = re.search(r"        group: \[(.*)\]", s)
open(sys.argv[1], "w").write(s.replace(m.group(0), "        group:\n" + "\n".join("          - " + x for x in m.group(1).split(", "))))
PY
t "light red when the list of jobs cannot be read" "$(run light)" 1; t "and says so" "$(grep -c 'list of jobs could not be read' "$T/out")" 1
mk; sed -i -E 's/(group: \[).*/\1light]/' "$T/r/.github/workflows/full-run-rest.yml"; t "a hand run of light alone stays green" "$(run light)" 0
echo "$ok ok, $bad failed"; [ $bad = 0 ]
