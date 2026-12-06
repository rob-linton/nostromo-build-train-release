#!/bin/bash
# t2ro.sh '<remote cmd>': run one read-only command on the train2 daemon box (key via /nonexistent/review/credential-helper-disabled into a private ssh-agent, pinned host key).
eval "$(ssh-agent -s)" >/dev/null; trap 'ssh-agent -k >/dev/null 2>&1' EXIT
AWS_PROFILE=review-disabled python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out - 2>/dev/null | ssh-add - 2>/dev/null
timeout 90 ssh -o UserKnownHostsFile=/var/tmp/poc-l6-daemon-aws/known-hosts.pin -o StrictHostKeyChecking=yes -o ConnectTimeout=15 contact-29366a@example.invalid "$1"
