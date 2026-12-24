#!/usr/bin/env bash
# test-clippy-split.sh <folder with run.sh, groups.tsv, rest.yml, steps.main.txt>: the clippy job in two halves, one compiler at a time,
# and a step no job takes is a red. No network, no cargo. Fails on the files before the change.
set -u; F=$(cd "$1" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
t() { if [ "$2" = "$3" ]; then ok=$((ok+1)); else bad=$((bad+1)); echo "FAIL $1: got [$2] want [$3]"; fi; }
labels() { awk -F'\t' -v g="$1" 'FNR==NR {if ($1==g) r=$2; next} /^T:/ {l=substr($0,3); sub(/[|].*/,"",l); if (r!="" && l ~ r) print l}' "$F/groups.tsv" "$F/steps.main.txt"; }
t "api half" "$(labels clippy-api | sort | tr '\n' ' ')" "clippy-gated-sample_project-api-cluster-mode clippy-gated-sample_project-api-embedded-frontend "
all=$(grep -cE '^T:clippy-(workspace|gated-)' "$F/steps.main.txt"); t "same steps in the two halves" "$(( $(labels clippy | wc -l) + $(labels clippy-api | wc -l) ))" "$all"
t "no step twice" "$( (labels clippy; labels clippy-api) | sort | uniq -d | wc -l)" 0
t "clippy-api in the matrix" "$(grep -cE '^ *group: \[.*\bclippy, clippy-api,' "$F/rest.yml")" 1
line=$(grep -E '^case "\$G" in api-' "$F/run.sh"); for g in clippy:1 clippy-api:1 api-other:1 tools:2; do t "J ${g%:*}" "$(bash -c "G=${g%:*}; J=2; $line; echo \$J")" "${g#*:}"; done
# run the real run.sh in a small copy of the tree: the steps are echo commands
mk() { rm -rf "$T/r"; mkdir -p "$T/r/.github/full-run" "$T/r/.github/workflows" "$T/r/backend" "$T/h"; cp "$F/run.sh" "$F/groups.tsv" "$T/r/.github/full-run/"; cp "$F/rest.yml" "$T/r/.github/workflows/full-run-rest.yml"
  printf '#!/bin/bash\nexit 0\n' > "$T/r/.github/full-run/symbols.sh"; sed -E 's/^(T:[^|]*)\|.*/\1|echo ran/' "$F/steps.main.txt" > "$T/r/.github/full-run/steps.txt"
  git -C "$T/r" init -q; git -C "$T/r" -c user.name=t -c user.email=t@t commit -q --allow-empty -m x; }
run() { HOME="$T/h" GITHUB_STEP_SUMMARY=/dev/null timeout 120 bash "$T/r/.github/full-run/run.sh" "$1" > "$T/out" 2>&1; echo $?; }
mk; t "clippy-api runs green" "$(run clippy-api)" 0; t "clippy-api ran two steps" "$(grep -c . "$T/h/fr-out/res-clippy-api.tsv" 2>/dev/null)" 2
t "clippy runs green" "$(run clippy)" 0; t "clippy ran the rest" "$(grep -c . "$T/h/fr-out/res-clippy.tsv" 2>/dev/null)" "$((all-2))"
t "light green when every step has a job" "$(run light)" 0
echo 'T:clippy-gated-sample_project-apx|echo ran' >> "$T/r/.github/full-run/steps.txt"; t "light red on a step in no job" "$(run light)" 1; t "and names it" "$(grep -c 'clippy-gated-sample_project-apx::this step is in 0 jobs' "$T/out")" 1
mk; sed -i 's/, clippy-api,/,/' "$T/r/.github/workflows/full-run-rest.yml"; t "light red when a group has no job" "$(run light)" 1; t "names both" "$(grep -c 'this step is in 0 jobs' "$T/out")" 2
mk; printf 'tools\t^clippy-workspace$\n' >> "$T/r/.github/full-run/groups.tsv"; t "light red on a step in two jobs" "$(run light)" 1
mk; sed -i -E 's/(group: \[).*/\1light]/' "$T/r/.github/workflows/full-run-rest.yml"; t "a hand run of light alone stays green" "$(run light)" 0
mk; sed -i '/clippy-gated-sample_project-api-/d' "$T/r/.github/full-run/steps.txt"; t "a job with no step is red" "$(run clippy-api)" 1
# lane 9, 25 Dec 2026: a step that reads its input must not eat the list; a step lost any other way is a red; an unread matrix is a red
mk; sed -i -E 's/^(T:clippy-workspace)\|.*/\1|cat >\/dev\/null; echo ran/' "$T/r/.github/full-run/steps.txt"; t "a step that reads its input: green" "$(run clippy)" 0; t "and every step after it ran" "$(grep -c . "$T/h/fr-out/res-clippy.tsv")" "$((all-2))"
mk; sed -i 's/ < \/dev\/null; rc=\$?/; rc=$?/' "$T/r/.github/full-run/run.sh"; sed -i -E 's/^(T:clippy-workspace)\|.*/\1|cat >\/dev\/null; echo ran/' "$T/r/.github/full-run/steps.txt"; t "steps lost another way: red" "$(run clippy)" 1; t "and names the 20 others" "$(grep -c 'this step of clippy did not run' "$T/out")" 20
mk; python3 -I - "$T/r/.github/workflows/full-run-rest.yml" <<'PY'
import re, sys
s = open(sys.argv[1]).read(); m = re.search(r"        group: \[(.*)\]", s)
open(sys.argv[1], "w").write(s.replace(m.group(0), "        group:\n" + "\n".join("          - " + x for x in m.group(1).split(", ") if x != "clippy-api")))
PY
t "light red when the list of jobs cannot be read" "$(run light)" 1; t "and says so" "$(grep -c 'list of jobs could not be read' "$T/out")" 1
mk; sed -E 's/^(T:[^|]*)\|.*/\1|echo ran/' "$F/steps.main.txt" > "$T/r/.github/full-run/steps.txt"; for g in $(sed -n 's/^ *group: \[\(.*\)\]$/\1/p' "$F/rest.yml" | tr -d ,); do case $g in crates-*|gated) ;; *) t "job $g green, all its steps" "$(run "$g")" 0 ;; esac; done
echo "$ok ok, $bad failed"; [ $bad = 0 ]
