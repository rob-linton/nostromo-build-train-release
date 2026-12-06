#!/bin/bash
# L6 29 Nov (XO GO (A) + gated_since_launch=False). Usage t2-docs2union.sh [--go] [lift-pr ...]
# Idle check, stop daemon, back up state.json, set docs_to_union for #84818/#84832 heads + gated_since_launch=False,
# lift train-hold from the named PRs (one GraphQL request) WHILE stopped, start, read back. Without --go: idle check + dry diff only.
set -uo pipefail
GO=0; [ "${1:-}" = --go ] && { GO=1; shift; }
D=/var/tmp/poc-l6-daemon-aws; export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent
S="ssh -o UserKnownHostsFile=$D/known-hosts.pin -o BatchMode=yes -o ConnectTimeout=20 contact-29366a@example.invalid"
R="XO 29 Nov: pilot-merge-gate change_kind=code (doc-link tests read docs/admin-manual/src)"
EDIT='import json,sys
p="/var/tmp/build-train/train2-daemon/state.json"; s=json.load(open(p)); r=sys.argv[1]; go=sys.argv[2]=="1"
before=(dict(s.get("docs_to_union") or {}), s.get("gated_since_launch"))
d=s.setdefault("docs_to_union",{})
for k in ("d7463616747b845af0a9c5632fce0ca874bdedfd","f0b30f25ae5e4d50341c31dcf71519fe92c5b8a4"): d[k]=r
s["gated_since_launch"]=False
print("BEFORE docs_to_union", list(before[0]), "gated", before[1]); print("AFTER docs_to_union", list(d), "gated", s["gated_since_launch"])
if go:
  open(p+".tmp","w").write(json.dumps(s, indent=1, sort_keys=True)); import os; os.replace(p+".tmp", p); print("WRITTEN")'
IDLE='python3 -c "import json; s=json.load(open(\"/var/tmp/build-train/train2-daemon/state.json\")); print(\"inflight\", (s.get(\"inflight\") or {}).get(\"run_id\"))"; pgrep -u train2 -af "cargo|merge-gate|check-|gatecheck" | grep -v pgrep | head -n 3; systemctl --user is-active train2-daemon'
echo "== idle check"; o=$(timeout 60 $S "$IDLE" </dev/null); echo "$o"
echo "$o" | grep -q "^inflight None" || { echo "STOP: not idle (inflight)"; exit 3; }
[ "$(echo "$o" | grep -vcE '^inflight|^active$')" = 0 ] || { echo "STOP: a child process is running"; exit 3; }
if [ $GO = 0 ]; then timeout 60 $S "python3 -c '$EDIT' '$R' 0" </dev/null; echo DRY; exit 0; fi
TS=$(date -u +%Y%m%dT%H%M%SZ)
timeout 90 $S "systemctl --user stop train2-daemon; systemctl --user is-active train2-daemon; cp -p /var/tmp/build-train/train2-daemon/state.json /var/tmp/build-train/train2-daemon/state.json.bak-$TS-l6-docs2union && echo BACKUP state.json.bak-$TS-l6-docs2union && python3 -c '$EDIT' '$R' 1" </dev/null
rc=$?; [ $rc = 0 ] || { echo "STOP: edit step rc=$rc (daemon left STOPPED; check)"; exit 4; }
if [ $# -gt 0 ]; then bash /var/tmp/example-lane/rr/lift-train-hold.sh --go "$@" || { echo "LIFT FAILED (daemon still stopped)"; exit 5; }; fi
timeout 60 $S "systemctl --user start train2-daemon; sleep 3; systemctl --user is-active train2-daemon; systemctl --user show -p MainPID --value train2-daemon" </dev/null
echo "STARTED $(date -u +%TZ)"
