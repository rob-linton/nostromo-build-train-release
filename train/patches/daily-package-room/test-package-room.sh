#!/usr/bin/env bash
# test-package-room.sh <folder with run.sh, setup.sh, groups.tsv, rest.yml, steps.main.txt>: package starts with 16 GB of swap and gives the file back
# when the disk runs low and the swap is not in use. df, free and sudo are stand-ins; nothing of this machine is touched. Red on the files before it.
set -u; F=$(cd "$1" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
t() { if [ "$2" = "$3" ]; then ok=$((ok+1)); else bad=$((bad+1)); echo "FAIL $1: got [$2] want [$3]"; fi; }
sw() { bash -c 'set -u; '"$(grep -E '^S=8; ' "$F/setup.sh")"'
echo "${S:-none}"' x "$@" 2>/dev/null; }
t "swap package" "$(sw package)" 16; for g in security compile clippy crates-b; do t "swap $g" "$(sw $g)" 8; done; t "swap, no name given (the tests workflow)" "$(sw)" 8
t "the size is used" "$(grep -c 'fallocate -l ${S}G /swap-fr ' "$F/setup.sh")" 1; t "setup is given the job" "$(grep -c 'full-run/setup.sh ${{ matrix.group }}$' "$F/rest.yml")" 1
R=$T/r; B=$T/h/opt/bin; mkdir -p "$R/.github/full-run" "$R/.github/workflows" "$R/backend" "$B"; cp "$F/run.sh" "$F/groups.tsv" "$R/.github/full-run/"; cp "$F/rest.yml" "$R/.github/workflows/full-run-rest.yml"
printf '#!/bin/bash\nexit 0\n' > "$R/.github/full-run/symbols.sh"; sed -E 's/^(T:[^|]*)\|.*/\1|sleep 2; echo ran/' "$F/steps.main.txt" > "$R/.github/full-run/steps.txt"
printf '#!/bin/bash\necho "sudo $*" >> "%s/sudo.log"; [ "$1" = rm ] && [ "${3#%s/}" != "$3" ] && rm -f "$3"; exit 0\n' "$T" "$T" > "$B/sudo"
printf '#!/bin/bash\necho Avail; echo "${DISK}G"\n' > "$B/df"; printf '#!/bin/bash\necho "Mem: 1 1 1 1 1 5000"; echo "Swap: 11263 $SWAP 1"\n' > "$B/free"; chmod +x "$B"/*
git -C "$R" init -q; git -C "$R" -c user.name=t -c user.email=t@t commit -q --allow-empty -m x
try() { rm -f "$T/sudo.log"; touch "$T/sw"; HOME="$T/h" SWAPF="$T/sw" DISK=$2 SWAP=$3 GITHUB_STEP_SUMMARY=/dev/null timeout 60 bash "$R/.github/full-run/run.sh" "$1" > "$T/out" 2>&1; echo "$? $([ -e "$T/sw" ] && echo kept || echo gone) $(grep -c swapoff "$T/sudo.log" 2>/dev/null)"; }
t "low disk, swap idle: given back" "$(try package 9 330)" "0 gone 1"; t "and the log says so" "$(grep -c '^SWAP-GIVEN-BACK' "$T/out")" 1
t "enough disk: kept" "$(try package 12 330)" "0 kept "; t "low disk, swap in use: kept" "$(try package 9 5000)" "0 kept "; t "another job: kept" "$(try lakekeeper 9 330)" "0 kept "
echo "$ok ok, $bad failed"; [ $bad = 0 ]
