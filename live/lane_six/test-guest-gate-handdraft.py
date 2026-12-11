#!/usr/bin/env python3
"""test-guest-gate-handdraft.py (L6 12 Dec, XO + observer YES in principle, #86099): row_gate lets a fleet lane's HAND row
(tag l<lane digit><letters><PR>...) at a guest's DRAFT head launch in the guest tier, capped; every automatic tag stays DENY.

  h1  guest draft, hand tag l7cv16099                       -> GUEST, recorded in guest-state/rows.tsv (so it counts to the cap)
  h2  guest draft, automatic tags (cover/gated/gatednx/a<PR>r/a<PR>tls/gfe/gfa/glk/gcb, lntl no lane digit) -> DENY draft
  h3  guest draft + hold label, hand tag                    -> DENY hold label (hold still wins)
  h4  guest draft on a non-main base, hand tag              -> DENY not-on-main
  h5  fleet draft, hand and automatic tags                  -> FLEET (unchanged)
  h6  guest ready, automatic tag                            -> GUEST (unchanged)
  h7  guest draft, hand tag, rows cap reached               -> CAP (not launched)
  h8  sha_verdict / CLI default (autocover's guest check)   -> DENY draft (unchanged)

Offline fixtures only (GUEST_GATE_OFFLINE=1, temp GUEST_GATE_DIR; no GitHub, nothing launched).
Usage: test-guest-gate-handdraft.py <guest_gate.py>. The live pre-change file FAILS h1 (and h7 reads DENY, not CAP).
In plain English: proves a lane can hand-test a guest's unfinished pull request, and nothing automatic can.
"""
import importlib.machinery as im, importlib.util as iu, json, os, sys, tempfile

TARGET = sys.argv[1]
fails = 0
T = tempfile.mkdtemp()
os.makedirs(f"{T}/guest-state"); os.makedirs(f"{T}/launch")
os.environ.update(GUEST_GATE_DIR=T, GUEST_GATE_OFFLINE="1", GUEST_GATE_LAUNCH=f"{T}/launch",
                  GUEST_GATE_LOCKS=f"{T}/lk1 {T}/lk2")
open(f"{T}/GUESTS", "w").write("guest1\n"); open(f"{T}/FLEET-LOGINS", "w").write("fleet1\n")


def caps(rows):
    open(f"{T}/GUEST-CAPS", "w").write(f"inflight 8\nrows {rows}\n")


def sha(i):
    return f"{i:040x}"


def pr(n, author, draft, labels=(), base="main"):
    return {"number": n, "author": {"login": author}, "headRefOid": sha(n), "headRefName": f"b{n}", "isDraft": draft,
            "baseRefName": base, "isCrossRepository": False, "headRepositoryOwner": {"login": "ExampleOrg"},
            "labels": [{"name": l} for l in labels]}


json.dump([pr(16099, "guest1", True), pr(16100, "guest1", True, ("hold",)), pr(16101, "guest1", True, base="PR/x"),
           pr(16102, "fleet1", True), pr(16103, "guest1", False)], open(f"{T}/guest-state/open.json", "w"))
ld = im.SourceFileLoader("gg_under_test", TARGET)
sp = iu.spec_from_loader("gg_under_test", ld); m = iu.module_from_spec(sp); ld.exec_module(m)
m._pushers = lambda pr, fleet, guests: ("OK", "fleet1")   # no GitHub: every push to a fleet branch is by fleet1


def chk(name, ok, got=""):
    global fails
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f" (got: {str(got)[:200]})"))
    fails += 0 if ok else 1


def rows():
    try:
        return [l.split("\t")[0] for l in open(f"{T}/guest-state/rows.tsv")]
    except OSError:
        return []


caps(12)
g = m.row_gate("l7cv16099", sha(16099), states={})
chk("h1 guest draft, hand tag l7cv16099 -> GUEST, recorded", g[0] == "GUEST" and "l7cv16099" in rows(), g)
auto = ["cover16099g1281", "gated86099", "gatednx16099g1", "a16099r", "a16099tls", "gfe16099", "gfa16099", "glk16099",
        "gcb16099", "lntl16099", "l16099x"]
got = {t: m.row_gate(t, sha(16099), states={}) for t in auto}
chk("h2 guest draft, automatic tags -> DENY draft", all(v[0] == "DENY" and "draft" in v[1] for v in got.values()), got)
g = m.row_gate("l7cv16100", sha(16100), states={})
chk("h3 guest draft + hold, hand tag -> DENY hold", g[0] == "DENY" and "hold" in g[1], g)
g = m.row_gate("l7cv16101", sha(16101), states={})
chk("h4 guest draft not on main, hand tag -> DENY not-on-main", g[0] == "DENY" and "not-on-main" in g[1], g)
got = [m.row_gate(t, sha(16102), states={}) for t in ("l7cv16102", "cover16102g1281")]
chk("h5 fleet draft -> FLEET for hand and automatic tags", all(v[0] == "FLEET" for v in got), got)
g = m.row_gate("cover16103g1281", sha(16103), states={})
chk("h6 guest ready, automatic tag -> GUEST", g[0] == "GUEST", g)
caps(0)
g = m.row_gate("l7cv16099b", sha(16099), states={})
chk("h7 guest draft, hand tag, cap 0 -> CAP", g[0] == "CAP", g)
k = m.sha_verdict(sha(16099))
chk("h8 sha_verdict default -> DENY draft", k[0] == "DENY" and k[2] == "draft", k)
print(f"test-guest-gate-handdraft: {'PASS' if fails == 0 else f'FAIL ({fails})'}")
sys.exit(1 if fails else 0)
