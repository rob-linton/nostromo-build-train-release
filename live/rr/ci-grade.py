#!/usr/bin/env python3
# L6 1 Dec: grade a PR's checks keeping only the LATEST entry per check name (a cancelled duplicate run must not read as red).
# stdin: gh pr view N --json statusCheckRollup. prints PENDING | GREEN | RED:<names>; NONE if no checks (fail closed upstream).
import json, sys
# L9 LANDING-38-SIGNER (DAYLIST-38-SIGNER 2; #86006 19:34:59Z "C: CI " with no value): gh printed nothing during the GitHub
# outage and json.load raised, so callers saw an empty verdict. Unreadable input now says so; callers still refuse (not GREEN).
try:
    _j = json.load(sys.stdin)
except ValueError:
    _j = None
if not isinstance(_j, dict): print("COULD-NOT-READ"); sys.exit()
r = _j.get("statusCheckRollup") or []
# L6 5 Dec (XO GO, L9 finding): the context named EXACTLY "sampleci-train" is the train's own C-A2 status (an output, never an input);
# grading it made every guest PR wait on itself ("C: CI PENDING"). Any other name (sampleci-train-x, ci/sampleci-train, a workflow job) still counts.
r = [c for c in r if not ((c.get("name") or c.get("context")) == "sampleci-train" and not c.get("workflowName"))]
def canc(c): return (c.get("conclusion") or "").upper() == "CANCELLED"
names = {}
for c in r:
    n = c.get("name") or c.get("context") or "?"
    if c.get("workflowName"): n = c["workflowName"] + "/" + n
    names.setdefault(n, []).append(c)
# a cancelled entry is ignored when the same check has any non-cancelled entry (concurrency-cancelled duplicate runs)
r = [c for n, cs in names.items() for c in (cs if all(canc(x) for x in cs) else [x for x in cs if not canc(x)])]
latest = {}
for c in r:
    n = c.get("name") or c.get("context") or "?"
    if c.get("workflowName"): n = c["workflowName"] + "/" + n
    t = c.get("startedAt") or c.get("createdAt") or ""
    if n not in latest or t >= latest[n][0]: latest[n] = (t, c)
import re
HEAVY = re.compile(r"^(CI/)?(sample_project-api tests \(shard \d+\)|sample_storage-api tests|Iceberg tests)$")
def _pending(c): return (c.get("status") or "").upper() not in ("", "COMPLETED") or not (c.get("conclusion") or c.get("state"))
# Captain order 1 Dec 23:50 AEDT (XO): no WAIT for the heavy lanes; an unfinished heavy check is dropped, a finished red still counts.
latest = {n: v for n, v in latest.items() if not (HEAVY.match(n) and _pending(v[1]))}
if not latest: print("NONE"); sys.exit()
st = []
for n, (_, c) in latest.items():
    s = (c.get("conclusion") or c.get("state") or c.get("status") or "").upper()
    if c.get("status") and c.get("status").upper() != "COMPLETED": s = "PENDING"
    st.append((n, s))
if any(s in ("PENDING", "QUEUED", "IN_PROGRESS", "EXPECTED", "") for _, s in st): print("PENDING")
else:
    bad = [n for n, s in st if s not in ("SUCCESS", "SKIPPED", "NEUTRAL")]
    print("RED:" + ";".join(bad) if bad else "GREEN")
