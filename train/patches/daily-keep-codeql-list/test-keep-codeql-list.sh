#!/usr/bin/env bash
# test-keep-codeql-list.sh <folder with run.sh, groups.tsv, rest.yml, steps.main.txt>: the security job keeps CodeQL's lists and results, not its
# databases. The real run.sh in a small copy of the tree; the steps are echo commands. Red on the file before the change.
set -u; F=$(cd "$1" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
t() { if [ "$2" = "$3" ]; then ok=$((ok+1)); else bad=$((bad+1)); echo "FAIL $1: got [$2] want [$3]"; fi; }
R=$T/r; mkdir -p "$R/.github/full-run" "$R/.github/workflows" "$R/backend" "$T/h/opt/bin"; cp "$F/run.sh" "$F/groups.tsv" "$R/.github/full-run/"; cp "$F/rest.yml" "$R/.github/workflows/full-run-rest.yml"
printf '#!/bin/bash\nexit 0\n' | tee "$R/.github/full-run/symbols.sh" > "$T/h/opt/bin/sudo"; chmod +x "$T/h/opt/bin/sudo"; sed -E 's/^(T:[^|]*)\|.*/\1|echo ran/' "$F/steps.main.txt" > "$R/.github/full-run/steps.txt"
git -C "$R" init -q; git -C "$R" -c user.name=t -c user.email=t@t commit -q --allow-empty -m x
run() { HOME="$T/h" GITHUB_STEP_SUMMARY=/dev/null timeout 120 bash "$R/.github/full-run/run.sh" "$1" > "$T/out" 2>&1; echo $?; }
t "no scan folder: still green" "$(run security)" 0; t "and no empty folder kept" "$([ -e "$T/h/fr-out/codeql" ] && echo yes || echo no)" no
D=$T/h/review_lane/raw/buildcheck/273ee8e9-x/codeql; mkdir -p "$D/db-rust-1"; echo a > "$D/rust-1.sarif"; echo b > "$D/high-critical-rust.tsv"; echo c > "$D/db-rust-1/big.sarif"; echo d > "$D/analyze-rust-1.out"
t "green with a scan folder" "$(run security)" 0; t "keeps the list and the results only" "$(ls "$T/h/fr-out/codeql" 2>/dev/null | tr '\n' ' ')" "high-critical-rust.tsv rust-1.sarif "
echo "$ok ok, $bad failed"; [ $bad = 0 ]
