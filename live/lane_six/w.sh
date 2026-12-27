#!/bin/bash
# w.sh <seconds> <stop-regex>: wait up to N s; print new non-zero steps/row ends; leave when one matches the regex
cd /tmp/lane_six; E=$(( $(date +%s) + $1 )); while [ $(date +%s) -lt $E ]; do sed -E 's/-[a-z0-9]+$//' <(bash live.sh | awk 'NR>1{print $1}') | sort -u > pw.set2; o=$(timeout 65 bash pwq.sh 55 2>/dev/null | grep -E '== rc=[1-9]|DETACHED-END' | cut -c1-130); [ -n "$o" ] && echo "$o"; echo "$o" | grep -qE "$2" && break; done; date; tail -n 1 /var/tmp/example-lane/rr/automerge.log | cut -c1-110
