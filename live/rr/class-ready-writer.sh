#!/bin/bash
# class-ready-writer.sh: every 300 s write rr/class-ready-prs.txt (one open NON-draft PR number per line) for slotpick's
# ready-before-no-PR order (observer ruling via XO, 23 Dec 21:1x AEDT; installed by L6 under the Captain's 12 Dec order).
# Atomic write; on a gh failure the old file is left and ages out (slotpick ignores it past SLOTPICK_READY_MAX_AGE_S).
RR=/var/tmp/example-lane/rr; cd /home/reviewer/src/sample_project6 || exit 2
while :; do
  t=$(mktemp $RR/.class-ready.XXXX)
  if timeout 60 gh pr list --state open --limit 500 --json number,isDraft -q '.[] | select(.isDraft == false) | .number' > "$t" 2>/dev/null && [ -s "$t" ]; then
    chmod 664 "$t"; mv "$t" $RR/class-ready-prs.txt
  else rm -f "$t"; fi
  sleep 300
done
