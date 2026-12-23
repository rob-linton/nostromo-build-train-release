#!/bin/bash
# Report-only: on the next main TC-VERDICT after the given utc, list which cure rows are still named.
set -u; R=/var/tmp/lane-nine/tipcheck/runs.jsonl; C=/var/tmp/lane-nine/main-red-cures.tsv; AFTER=$1
for i in $(seq 1 240); do
  V=$(python3 -c '
import json,sys
a=sys.argv[1]; last=""
for l in open(sys.argv[2]):
    try: v=json.loads(l).get("verdict","")
    except Exception: continue
    if "mode=main" in v:
        u=v.split("utc=")[1].split()[0] if "utc=" in v else ""
        if u>a: last=v
print(last)' "$AFTER" $R)
  if [ -n "$V" ]; then echo "NEW $V"
    grep -v '^#' $C | while IFS=$'\t' read f p; do k=${f%.rs}; k=${k%.dart}; if echo "$V" | grep -qF -- "$k" || echo "$V" | grep -qF -- "${k//_/-}"; then echo "KEEP $f $p"; else echo "DROP? $f $p"; fi; done; exit 0; fi
  sleep 30
done; echo TIMEOUT
