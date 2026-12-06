#!/usr/bin/env python3
"""test-guest-intake-xohold.py (L6 5 Dec, XO GO (b)): self-test of guest-intake's hand-lift-first check, both ways.

  A  an XO-held fleet PR at the queue head is skipped, and the guest behind it is lifted (DRY);
  B  an un-held-by-XO fleet PR at its turn still blocks with "its hand lift comes first", and no guest lift;
  C  xo_held reads live GitHub: #85423 (comment "held by XO: ...") -> True; #85578 (no comments) -> False;
  D  gh missing (PATH without it) -> False, so the old stop stays (fails closed).

Usage: test-guest-intake-xohold.py [path-to-guest-intake.py]   (default: guest-intake.py.new beside this file)
Prints PASS/FAIL per check and a final "test-guest-intake-xohold: PASS" or FAIL line; exit 0 only on all PASS.
"""
import importlib.machinery as im, importlib.util as iu, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "guest-intake.py.new")
fails = 0


def chk(name, ok, got=""):
    global fails
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f" (got: {str(got)[:300]})"))
    fails += 0 if ok else 1


def load():
    ld = im.SourceFileLoader("gi_under_test", TARGET)   # explicit loader: a ".py.new" suffix gets no spec otherwise
    sp = iu.spec_from_loader("gi_under_test", ld); m = iu.module_from_spec(sp); ld.exec_module(m)
    return m


def run_case(m, order, xo):
    """Run auto_lift on a fake snapshot. order: [(number, author, held)]. xo: set of numbers whose xo_held is True."""
    with tempfile.TemporaryDirectory() as t:
        q = os.path.join(t, "queue.txt")
        open(q, "w").write("".join(f"{n}\n" for n, _, _ in order))
        os.environ["GUEST_LIFT_Q"] = q
        m.ST = t; m.DRY = True
        m.gg._logins = lambda name: {"guest1"} if name == "GUESTS" else {"fleet1"}
        m.gg.verdict = lambda pr: (("GUEST", "ok") if pr["author"]["login"] == "guest1" else ("FLEET", "fleet author"))
        m.xo_held = lambda p: p in xo
        snap = [{"number": n, "author": {"login": a}, "labels": [{"name": "train-hold"}] if h else []} for n, a, h in order]
        m.auto_lift(snap, {"inflight": 1})
        p = os.path.join(t, "intake.log")
        return open(p).read() if os.path.exists(p) else ""


m = load()
# A: XO-held fleet PR first, held guest second -> skip + guest lift
out = run_case(m, [(15423, "fleet1", True), (99001, "guest1", True)], {"15423"})
chk("A: XO-held fleet PR is skipped (says so)", "#85423 carries an XO hold comment" in out, out)
chk("A: ... and the guest behind it is lifted", "DRY would lift guest #99001 after 15423" in out, out)
chk("A: ... with no hand-lift-first stop", "its hand lift comes first" not in out, out)
# B: held fleet PR WITHOUT an XO hold at its turn -> stop, no lift
out = run_case(m, [(15500, "fleet1", True), (99001, "guest1", True)], {"15423"})
chk("B: un-XO-held fleet PR still blocks", "held fleet PR #85500 is next in queue; its hand lift comes first" in out, out)
chk("B: ... and no guest is lifted", "would lift guest" not in out, out)
# B2: XO-held first, then an ordinary held fleet PR -> the ordinary one still blocks
out = run_case(m, [(15423, "fleet1", True), (15500, "fleet1", True), (99001, "guest1", True)], {"15423"})
chk("B2: past an XO hold, the next held fleet PR still blocks", "#85500 is next in queue; its hand lift comes first" in out and "would lift" not in out, out)
# C: live GitHub read (independent oracle: the real comment)
m2 = load()
if not hasattr(m2, "xo_held"): m2.xo_held = lambda p: None   # the old script has none: C fails, never crashes
chk("C: live #85423 (comment 'held by XO: ...') reads XO-held", m2.xo_held("15423") is True)
chk("C: live #85578 (no XO comment) reads not XO-held", m2.xo_held("15578") is False)
# D: gh missing -> False (fails closed)
path = os.environ.get("PATH", ""); os.environ["PATH"] = "/nonexistent"
try:
    chk("D: no gh on PATH reads not XO-held (fails closed)", m2.xo_held("15423") is False)
finally:
    os.environ["PATH"] = path
print(f"RESULT {9 - fails} passed, {fails} failed")
print("test-guest-intake-xohold: PASS" if fails == 0 else f"test-guest-intake-xohold: FAIL ({fails})")
sys.exit(1 if fails else 0)
