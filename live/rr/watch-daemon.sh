#!/bin/bash
# watch-daemon.sh <since "YYYY-MM-DD HH:MM:SS"> <pattern>: poll the train2 daemon journal on the AWS box every 120 s (read-only); exit on the first line matching <pattern>.
S="$1"; PAT="$2"
for i in $(seq 1 90); do
  out=$( eval "$(ssh-agent -s)" >/dev/null; AWS_PROFILE=review-disabled python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out - 2>/dev/null | ssh-add - 2>/dev/null; timeout 90 ssh -o UserKnownHostsFile=/var/tmp/poc-l6-daemon-aws/known-hosts.pin -o StrictHostKeyChecking=yes -o ConnectTimeout=15 contact-29366a@example.invalid "journalctl --user -u train2-daemon --since '$S' --no-pager -o short-iso 2>/dev/null | cut -c1-260"; ssh-agent -k >/dev/null )
  hit=$(echo "$out" | grep -v "systemd\[" | grep -E "$PAT")
  if [ -n "$hit" ]; then echo "$(date -u +%TZ) HIT"; echo "$hit" | tail -n 12; echo "-- last lines"; echo "$out" | tail -n 6; exit 0; fi
  [ $((i % 5)) -eq 1 ] && echo "$(date -u +%TZ) no hit; last: $(echo "$out" | tail -n 1 | cut -c1-200)"
  sleep 120
done; echo DEADLINE; exit 5
