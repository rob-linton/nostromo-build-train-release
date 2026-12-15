#!/bin/bash
# L9 reviewer watch (observer 08:11 + 08:15 AEDT 16 Dec, delegated; not the Captain's words).
# Two jobs, one stdout stream (each line is a Monitor event):
#  1. ALERT: every REVIEW-VERDICT-WAIT line the train writes to ~/train-v3/ALERTS.jsonl, at once
#     (the train's page stays the one source of truth and its thresholds; this only makes sure it reaches L9).
#  2. HEADMOVE: an OPEN PR whose newest L9 verdict is at a head other than its live GitHub head
#     (a re-push after a CLEAN needs a delta read; nothing else tells L9). One gh call per cycle.
ALERTS=${ALERTS:-$HOME/train-v3/ALERTS.jsonl}
VERDICTS=${VERDICTS:-/var/tmp/lane-nine/review-verdicts.tsv}
SEEN=${SEEN:-/var/tmp/l9-review/headmove-seen.txt}
touch "$SEEN"

tail -n0 -F "$ALERTS" 2>/dev/null | grep --line-buffered 'REVIEW-VERDICT-WAIT' \
  | python3 -u -c '
import sys, json
for line in sys.stdin:
    try:
        d = json.loads(line)
        print("ALERT", d.get("event"), d.get("id"), (d.get("message") or "")[:220], flush=True)
    except Exception:
        print("ALERT(raw)", line.strip()[:240], flush=True)
' &

while true; do
  gh pr list -R ExampleOrg/sample_project --state open --limit 300 --json number,headRefOid \
      -q '.[] | "\(.number) \(.headRefOid)"' 2>/dev/null > /tmp/l9-open-heads.$$ || { sleep 120; continue; }
  python3 -u - "$VERDICTS" /tmp/l9-open-heads.$$ "$SEEN" <<'EOF'
import sys
verd, heads, seen_p = sys.argv[1], sys.argv[2], sys.argv[3]
last = {}
for l in open(verd):
    f = l.rstrip("\n").split("\t")
    if len(f) >= 3 and f[0].isdigit() and len(f[1]) == 40:
        last[f[0]] = f[1]
seen = set(open(seen_p).read().split())
new = []
for l in open(heads):
    p, h = l.split()
    if p in last and last[p] != h:
        key = f"{p}:{h}"
        if key not in seen:
            print(f"HEADMOVE #{p} verdict at {last[p][:8]} -> live {h[:8]}", flush=True)
            new.append(key)
if new:
    with open(seen_p, "a") as fh:
        fh.write("\n".join(new) + "\n")
EOF
  rm -f /tmp/l9-open-heads.$$
  sleep 120
done
