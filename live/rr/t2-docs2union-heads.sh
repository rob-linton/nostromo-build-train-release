#!/bin/bash
# t2-docs2union-heads.sh [--go] <pr>:<head40> ...   (L6 29 Nov, for L2's C0 route; XO GO needed before --go)
# Adds docs_to_union[<head40>] for each named PR in ONE edit, so a docs-only PR rides the next union while the docs
# pause is on. Refuses unless: every arg is <digits>:<40 hex>; every PR is OPEN, carries `train2` (registered, so in the
# daemon's queue view; held is fine, the view keeps held PRs) and its head IS that sha; the daemon is idle (no inflight
# run, no gate/merge child). The daemon is STOPPED for the edit (so no cycle can load-before and save-after it),
# state.json is backed up, only the named keys are added, gated_since_launch=False (a fresh gate pre-check before the
# next launch), then the daemon is started and the state is read back AFTER the next cycle has saved: every key must
# still be there (union_members pops a key whose head is not in the view). Without --go: checks + dry diff only.
set -uo pipefail
GO=0; SHAPE=0; [ "${1:-}" = --go ] && { GO=1; shift; }; [ "${1:-}" = --shape ] && { SHAPE=1; shift; }  # --shape: read-only dry diff on the live state, no idle check, never writes
[ $# -ge 1 ] || { echo "usage: $0 [--go] <pr>:<head40> ..."; exit 2; }
D=/var/tmp/poc-l6-daemon-aws; export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent
S="ssh -o UserKnownHostsFile=$D/known-hosts.pin -o BatchMode=yes -o ConnectTimeout=20 contact-29366a@example.invalid"
ST=/var/tmp/build-train/train2-daemon/state.json
HEADS=""; for a in "$@"; do
  [[ "$a" =~ ^[0-9]+:[0-9a-f]{40}$ ]] || { echo "STOP: bad arg $a (want <pr>:<40 hex>)"; exit 2; }
  p=${a%%:*}; h=${a#*:}
  v=$(gh pr view "$p" -R ExampleOrg/sample_project --json state,headRefOid,labels --jq '"\(.state) \(.headRefOid) \([.labels[].name]|join(","))"') || { echo "STOP: cannot read #$p"; exit 3; }
  set -- $v; [ "$1" = OPEN ] && [ "$2" = "$h" ] && [[ ",$3," == *,train2,* ]] || { echo "STOP: #$p state=$1 head=${2:0:12} labels=$3 (want OPEN, head ${h:0:12}, train2)"; exit 3; }
  # In the daemon's queue view (github_registrations, daemon :759): a valid TRAIN2-TESTS JSON list, and no recent
  # "is NOT in the train2 queue" notice for this head. The read-back after a saved cycle is the daemon's own verdict.
  tl=$(gh pr view "$p" -R ExampleOrg/sample_project --json body --jq .body | python3 -c 'import json,re,sys
f=re.findall(r"(?m)^TRAIN2-TESTS:\s*(\[.*\])\s*$", sys.stdin.read())
try: t=json.loads(f[-1]) if f else None
except ValueError: t=None
print("ok" if isinstance(t,list) and all(isinstance(x,str) for x in t) else "bad")')
  [ "$tl" = ok ] || { echo "STOP: #$p has no valid TRAIN2-TESTS line (not in the daemon queue view)"; exit 3; }
  uq=$(timeout 60 $S "journalctl --user -u train2-daemon --since '-60min' --no-pager -o cat | grep -F '#$p carries the' | grep -F 'NOT in the train2 queue (head ${h:0:8})' | tail -n 1" </dev/null)
  [ -z "$uq" ] || { echo "STOP: daemon says #$p is not queued: ${uq:0:160}"; exit 3; }
  echo "OK #$p OPEN head ${h:0:12} labels $3 TRAIN2-TESTS ok, no unqueued notice"; HEADS="$HEADS $h"
done
EDIT='import json,sys,os
p=sys.argv[1]; go=sys.argv[2]=="1"; heads=sys.argv[3].split(); s=json.load(open(p)); d=s.setdefault("docs_to_union",{})
print("BEFORE docs_to_union", sorted(k[:8] for k in d), "gated", s.get("gated_since_launch"))
for h in heads: d[h]="L6 29 Nov: docs-only PR rides a union (XO GO; docs pause on)"
s["gated_since_launch"]=False
print("AFTER  docs_to_union", sorted(k[:8] for k in d), "gated", s["gated_since_launch"])
if go: open(p+".tmp","w").write(json.dumps(s, indent=1, sort_keys=True)); os.replace(p+".tmp", p); print("WRITTEN")'
IDLE='python3 -c "import json; s=json.load(open(\"'$ST'\")); print(\"inflight\", (s.get(\"inflight\") or {}).get(\"run_id\"))"; pgrep -u train2 -af "cargo|merge-gate|check-|gatecheck|train2_host" | grep -v pgrep | head -n 3; systemctl --user is-active train2-daemon'
if [ $SHAPE = 1 ]; then timeout 60 $S "python3 -c '$EDIT' $ST 0 '$HEADS'" </dev/null; echo "SHAPE DRY (read-only, nothing written; the real run still needs an idle daemon)"; exit 0; fi
echo "== idle check"; o=$(timeout 60 $S "$IDLE" </dev/null); echo "$o"
echo "$o" | grep -q "^inflight None" || { echo "STOP: not idle (a run is inflight)"; exit 4; }
[ "$(echo "$o" | grep -vcE '^inflight|^active$')" = 0 ] || { echo "STOP: a child process is running (pre-check or merge step)"; exit 4; }
if [ $GO = 0 ]; then timeout 60 $S "python3 -c '$EDIT' $ST 0 '$HEADS'" </dev/null; echo "DRY (nothing written)"; exit 0; fi
TS=$(date -u +%Y%m%dT%H%M%SZ)
timeout 120 $S "systemctl --user stop train2-daemon; echo daemon=\$(systemctl --user is-active train2-daemon); cp -p $ST $ST.bak-$TS-l6-d2u && echo BACKUP $ST.bak-$TS-l6-d2u && python3 -c '$EDIT' $ST 1 '$HEADS'" </dev/null
rc=$?; [ $rc = 0 ] || { echo "STOP: edit step rc=$rc (daemon left STOPPED; check it)"; exit 5; }
T0=$(timeout 60 $S "stat -c %Y $ST; systemctl --user start train2-daemon; sleep 2; systemctl --user is-active train2-daemon" </dev/null); echo "STARTED $(date -u +%TZ): $T0"
m0=$(echo "$T0" | head -n 1)
for i in $(seq 1 12); do
  r=$(timeout 60 $S "python3 -c 'import json,os,sys; p=\"$ST\"; s=json.load(open(p)); d=s.get(\"docs_to_union\") or {}; hs=sys.argv[1].split(); print(int(os.stat(p).st_mtime), \" \".join(\"%s=%s\" % (h[:8], \"in\" if h in d else \"GONE\") for h in hs))' '$HEADS'" </dev/null)
  set -- $r; if [ "${1:-0}" -gt "$m0" ]; then shift; echo "READBACK after a saved cycle: $*"; case "$*" in *GONE*) echo "READBACK FAIL: a key was dropped (head not in the view?)"; exit 6;; *) echo "READBACK OK"; exit 0;; esac; fi
  timeout 15 tail -f /dev/null 2>/dev/null
done
echo "READBACK UNKNOWN: no saved cycle seen in ~3 min; read the journal"; exit 7
