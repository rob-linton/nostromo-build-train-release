#!/bin/bash
# grade-loop.sh <stem...>: wait for row ends; grade each from its full host log into /tmp/lane_six/grades.log.
# Exits (prints the line) on the first row with a non-zero step rc or a step with 0 tests, or when all stems have ended.
G=/tmp/lane_six/grades.log
local_left=("$@")
while [ ${#local_left[@]} -gt 0 ]; do
  out=$(bash /tmp/lane_six/wait-any.sh "${local_left[@]}" 2>&1)
  stop=0
  while read -r _ st hostkv logkv rest; do
    [ -n "$st" ] || continue
    h=${hostkv#host=}; lg=${logkv#log=}
    g=$(/var/tmp/lane-fleet/bh.sh "$h" run "f=~/review_lane/detached/$lg.log; grep -E '^== rc=' \$f | tr '\n' ';'; grep -E 'tests run:' \$f | sort -u | sed -E 's/^ *Summary \[[^]]*\] //' | tr '\n' ';'; grep -E '^test result:' \$f | awk '{p+=\$4; f+=\$6} END{printf \"results=%d passed=%d failed=%d\", NR, p, f}'" 2>&1 | tail -n 1)
    echo "$(date -u +%TZ) $st $lg :: $g" >> $G
    echo "GRADED $st :: $g"
    if echo "$g" | grep -qE '== rc=[1-9]'; then stop=1; fi
    if echo "$g" | grep -qE 'results=[1-9][0-9]* passed=0 failed=0' && ! echo "$g" | grep -q 'tests run'; then stop=1; fi
    nl=(); for s in "${local_left[@]}"; do [ "$s" = "$st" ] || nl+=("$s"); done; local_left=("${nl[@]}")
  done < <(echo "$out" | grep '^ENDED')
  [ $stop = 1 ] && { echo "STOP-ON-RED left=${#local_left[@]}"; exit 0; }
done
echo "ALL-ENDED"
