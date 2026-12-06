#!/bin/bash
# t2-launch-watch.sh <since-iso> <pr>...: polls the train2 journal every 60 s (~110 min). Fires on a "launched run=" line,
# or on a held/paused/wait/not-queued/conflict notice naming one of the PRs.
D=/var/tmp/poc-l6-daemon-aws; export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent
S="ssh -o UserKnownHostsFile=$D/known-hosts.pin -o BatchMode=yes -o ConnectTimeout=20 contact-29366a@example.invalid"
SINCE=$1; shift; PRS=$(printf '#%s|' "$@"); PRS=${PRS%|}
for i in $(seq 1 110); do
  o=$(timeout 60 $S "journalctl --user -u train2-daemon --since '$SINCE' --no-pager -o cat" </dev/null 2>/dev/null)
  l=$(echo "$o" | grep -E 'launched run=' | tail -n 1); [ -n "$l" ] && { echo "LAUNCH $l"; echo "$o" | grep -E "$PRS" | tail -n 6 | cut -c1-220; exit 0; }
  n=$(echo "$o" | grep -E "$PRS" | grep -iE 'held|pause|wait|NOT in the train2 queue|conflict|SPLIT|stale' | tail -n 3); [ -n "$n" ] && { echo "NOTICE"; echo "$n" | cut -c1-260; exit 0; }
  timeout 60 tail -f /dev/null
done; echo "TIMEOUT"; echo "$o" | tail -n 5 | cut -c1-220
