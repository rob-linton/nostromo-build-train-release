#!/bin/bash
# t2-grade-watch.sh <run-id>: every 60 s (~115 min). Fires on the run's "graded" journal line or result state graded/done
# (then prints the run's notices), or EARLY-RED on the first step rc!=0 in the result json.
R=$1; D=/var/tmp/poc-l6-daemon-aws; export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent
S="ssh -o UserKnownHostsFile=$D/known-hosts.pin -o BatchMode=yes -o ConnectTimeout=20 contact-29366a@example.invalid"
for i in $(seq 1 115); do
  o=$(timeout 60 $S "journalctl --user -u train2-daemon --since '-6h' --no-pager -o cat | grep -F '$R' | tail -n 12; python3 - <<'PY'
import json
try: d=json.load(open('/var/tmp/build-train/results/$R.json'))
except Exception as e: print('RESULT none'); raise SystemExit
print('RESULT state=%s' % d.get('state'))
for s in (d.get('steps') or []):
    rc=s.get('rc') if isinstance(s,dict) else None
    if rc not in (0,None): print('STEP-RED %s rc=%s' % (s.get('name') or s.get('step'), rc))
PY" </dev/null 2>/dev/null)
  echo "$o" | grep -qE "graded run=$R|RESULT state=(graded|done)" && { echo "GRADED"; echo "$o" | grep -vE '^RESULT' | cut -c1-300; echo "$o" | grep -E '^(RESULT|STEP-RED)'; exit 0; }
  echo "$o" | grep -q '^STEP-RED' && { echo "EARLY-RED"; echo "$o" | grep -E '^(RESULT|STEP-RED)'; exit 0; }
  timeout 60 tail -f /dev/null
done; echo "TIMEOUT"; echo "$o" | tail -n 4
