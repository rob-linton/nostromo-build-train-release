#!/bin/bash
# L6 24 Dec: every 60 s for 3 h: for the PRs named, when rr/HOLD-<PR>.txt is gone, take the label "hold" off once.
for a in "$@"; do [[ $a =~ ^[0-9]{5}$ ]] || { echo "REFUSED label-sweep.sh: PR numbers only, got $a"; exit 2; }; done; [ $# -ge 1 ] || exit 2
end=$(( $(date +%s) + 10800 )); todo="$*"
while [ -n "${todo// /}" ] && [ $(date +%s) -lt $end ]; do n=""; for p in $todo; do if [ -e /var/tmp/example-lane/rr/HOLD-$p.txt ]; then n="$n $p"; else gh pr edit $p -R ExampleOrg/sample_project --remove-label hold >/dev/null 2>&1 && echo "$(date -u +%FT%TZ) label off #$p" || n="$n $p"; fi; done; todo=$n; sleep 60; done
