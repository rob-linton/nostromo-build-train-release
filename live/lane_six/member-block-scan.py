#!/usr/bin/env python3
"""member-block-scan.py: READ-ONLY (XO 3 Dec standing yield rule, extended 04:1xZ). For every cut-33 MEMBER row that is QUEUED
(waiter: any kind, matched by the member's head sha8 or chain sim in its tag), report BLOCK when it has waited >= 10 min behind a
holder that is NOT a member row, NOT a union, and is a long kind (cover/tl/gate tag). Stops nothing.
Usage: member-block-scan.py [--fixture <file of 'tag<TAB>queue-line'>] ; member heads come from MEMBER_HEADS env 'pr:sha8 ...'."""
import os, re, sys, json, glob, subprocess, datetime
RR = "/var/tmp/example-lane/rr"
M2 = ["15526"]   # XO 3 Dec 09:4xZ: rank 1, behind every member, ahead of other prio rows (probes); never yields
M = "15387 15413 15425 15412 15391 15437 15465 15392 15382 15395 15056 15419 15397 15480 15493 15479 15521 15279 15525".split()
def ts(s): return int(datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp())
def heads():
    env = os.environ.get("MEMBER_HEADS")
    if env: return dict(x.split(":") for x in env.split())
    h = {}
    for p in M + M2:
        r = subprocess.run(["gh", "-R", "ExampleOrg/sample_project", "pr", "view", p, "--json", "headRefOid", "-q", ".headRefOid"], capture_output=True, text=True, timeout=30)
        if r.returncode == 0 and r.stdout.strip(): h[p] = r.stdout.strip()[:8]
    return h
def member_keys(h):
    keys = set(h.values())
    for f in glob.glob(f"{RR}/launch/l9unionc*.json"):
        t = os.path.basename(f)[:-5]
        if re.match(r"l9unionc(%s)-" % "|".join(M), t): keys.add(t.split("-")[1])
    return keys
def keys1_of(h): return {h[p] for p in M2 if p in h}
def is_member_tag(t, keys):
    return any(f"-{k}-" in t for k in keys) or any(re.search(r"(^|[a-z])%s(\D|$)" % p, t) for p in M)
def classify(t, q, now, keys, keys1=frozenset()):
    hold = mine = None; others = []; mysha = t.split("-")[1] if t.count("-") >= 2 else ""
    for part in q.strip().split("\t"):
        mm = re.search(r"(QUEUE HOLDER|WAITING) (\{.*\})", part)
        if not mm: continue
        d = json.loads(mm.group(2))
        if mm.group(1) == "QUEUE HOLDER": hold = d
        elif mysha and mysha in d.get("purpose", ""): mine = d
        else: others.append(d)
    if not hold or not mine: return None
    # XO 3 Dec ~09:1xZ (Captain "Hold for both"): #85279 and #85521 stay at the FRONT of prio. Flag a NON-member prio waiter
    # queued earlier than this member waiter on the same slot (the queue is first-come within a tier).
    rank = lambda s8: 0 if s8 in keys else (1 if s8 in keys1 else 2)
    myrank = rank(mysha)
    ahead = [d.get("purpose", "").split()[-1][:8] for d in others if d.get("lane") == "prio" and d.get("since_utc", "9") < mine.get("since_utc", "")
             and rank(d.get("purpose", "").split()[-1][:8]) > myrank]
    age = (now - ts(mine["since_utc"])) // 60
    hs = hold.get("purpose", "").split()[-1][:8]; slot = t.rsplit("-", 1)[1]
    htags = [os.path.basename(f)[:-5] for f in glob.glob(f"{RR}/launch/*-{hs}-{slot}.json")] or [os.path.basename(f)[:-5] for f in glob.glob(f"{RR}/launch/*-{hs}-*.json")]
    if hold.get("lane") == "union" or any(x.startswith("l9union") for x in htags): kind = "UNION"
    elif hs in keys or any(is_member_tag(x, keys) for x in htags): kind = "MEMBER"
    elif any(re.match(r"^(cover|tl|gate)", x) for x in htags): kind = "LONG-NONMEMBER"
    else: kind = "OTHER"
    v = "BLOCK" if age >= 10 and kind == "LONG-NONMEMBER" and myrank == 0 else "WAIT"   # rank 1 (#85526) never yields
    ln = mine.get("lane", "?"); lost = "LANE-LOST " if ln not in ("prio", "union") else ""   # XO 3 Dec 07:1xZ: a member waiter must sit at prio
    if ahead: lost += "PRIO-AHEAD(" + ",".join(ahead) + ") "
    return f"{lost}{v} waiter={t} queued={age}min lane={ln} holder={','.join(htags) or hs} kind={kind} holder_since={hold.get('since_utc')}"
def main():
    now = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
    if len(sys.argv) > 2 and sys.argv[1] == "--fixture":
        keys = set(os.environ.get("FIX_KEYS", "").split()); keys1 = set(os.environ.get("FIX_KEYS1", "").split()); now = int(os.environ.get("FIX_NOW", now))
        for line in open(sys.argv[2]):
            t, q = line.rstrip("\n").split("\t", 1); r = classify(t, q, now, keys, keys1); r and print(r)
        return
    h = heads(); keys1 = keys1_of(h); keys = member_keys({p: v for p, v in h.items() if p not in M2})
    # newest launch record per tag-without-slot, for tags tied to a member, launched in the last 8 h
    cut = now - 8 * 3600; best = {}
    for f in glob.glob(f"{RR}/launch/*.json"):
        t = os.path.basename(f)[:-5]
        if os.path.getmtime(f) < cut or not (is_member_tag(t, keys) or any(f"-{k}-" in t for k in keys1)): continue
        k = t.rsplit("-", 1)[0]
        if k not in best or os.path.getmtime(f) > best[k][0]: best[k] = (os.path.getmtime(f), t)
    for _, t in best.values():
        out = subprocess.run(["timeout", "50", "bash", f"{RR}/poll-detached.sh", t, "3"], capture_output=True, text=True, cwd=RR).stdout
        if re.search(r"REMOTE-RUN START|DETACHED-END|NOT-RUN", out): continue
        ql = [l for l in out.splitlines() if "QUEUE HOLDER" in l]
        if ql:
            r = classify(t, ql[-1], now, keys, keys1)
            if r and r.startswith("BLOCK"):
                # L6 3 Dec: re-poll the waiter right before reporting (a prune cancelled 15419's union between poll and stop)
                o2 = subprocess.run(["timeout", "50", "bash", f"{RR}/poll-detached.sh", t, "3"], capture_output=True, text=True, cwd=RR).stdout
                if re.search(r"REMOTE-RUN START|DETACHED-END|NOT-RUN", o2): r = "GONE " + r
            r and print(r)
main()
