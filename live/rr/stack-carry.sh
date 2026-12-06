#!/bin/bash
# stack-carry.sh <parent-head> <child-head> <new-tip> <sim-result> (run inside the clone): XO ruling 2 Dec 02:53.
# Prints "<c1> <c2>": the code patch-id (backend chat frontend packages scripts deploy) of parent-head..child-head and of
# new-tip..sim-result. Exit 0 when equal (the child's own code change is unchanged on the new tip: its results carry),
# 1 when they differ (moved context or a real change: its owner rebases). Empty = no code change on either side.
set -uo pipefail
CP=(backend chat frontend packages scripts deploy)
c1=$(git diff "$1" "$2" -- "${CP[@]}" | git patch-id --stable | cut -c1-12)
c2=$(git diff "$3" "$4" -- "${CP[@]}" | git patch-id --stable | cut -c1-12)
echo "${c1:-none} ${c2:-none}"; [ "$c1" = "$c2" ]
