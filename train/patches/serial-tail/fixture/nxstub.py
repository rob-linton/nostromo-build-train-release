#!/usr/bin/env python3
"""nxstub.py: a stand-in for cargo-nextest used ONLY by fixture.sh (L6 13 Dec, serial tail staging).

  nxstub.py run  <nextest-lanes args...>   emulate `nextest-lanes.sh --slots N --fresh M -- <cargo nextest run args>`
  nxstub.py list <cargo args...>           emulate `cargo nextest list ... --message-format json`
  nxstub.py eval <expr> <binary> <test>     print 1/0: does the filterset match (self-check)

The test universe is FX_UNIVERSE (lines "<binary-name>\t<test name>\t<0|1 ignored>"). Filtersets: test(), binary(),
binary_id(), package(), all(), none() with =exact, /regex/ or contains; not/!, and/&, or/|, parentheses; several -E are OR-ed
(as nextest does). Every run call appends one JSON line to FX_REC. Knobs: FX_PAR_RC=1 (a slots>1 run fails one test),
FX_FAIL_NAMES=a,b (those tests fail), FX_TAIL_ZERO=1 (a slots=1 run finds no test: exit 4), FX_COUNT_SKEW=1 (a slots>1 run
loses one test: it neither runs nor counts).
"""
import json, os, re, sys

def universe():
    out = []
    for ln in open(os.environ["FX_UNIVERSE"]):
        ln = ln.rstrip("\n")
        if ln and not ln.startswith("#"):
            b, t, ig = ln.split("\t")
            out.append((b, t, ig == "1"))
    return out

def tokens(s):
    i, out = 0, []
    while i < len(s):
        c = s[i]
        if c.isspace():
            i += 1
        elif c in "()&|!":
            out.append(c); i += 1
        else:
            m = re.match(r"(test|binary_id|binary|package|all|none)\(", s[i:])
            if m:
                j = s.index(")", i + len(m.group(0)))
                out.append(("P", m.group(1), s[i + len(m.group(0)):j])); i = j + 1
                continue
            m = re.match(r"(not|and|or)\b", s[i:])
            if not m:
                raise SystemExit(f"nxstub: cannot parse filterset at: {s[i:]!r}")
            out.append({"not": "!", "and": "&", "or": "|"}[m.group(1)]); i += len(m.group(0))
    return out

def matcher(arg, val):
    if arg.startswith("="):
        return val == arg[1:]
    if arg.startswith("/") and arg.endswith("/") and len(arg) >= 2:
        return re.search(arg[1:-1], val) is not None
    if arg.startswith("~"):
        arg = arg[1:]
    return arg in val

def parse(expr):
    toks = tokens(expr); pos = [0]
    def peek(): return toks[pos[0]] if pos[0] < len(toks) else None
    def take():
        pos[0] += 1
        return toks[pos[0] - 1] if pos[0] <= len(toks) else None
    def orx():
        l = andx()
        while peek() == "|":
            take(); r = andx(); l = (lambda a, b: lambda x: a(x) or b(x))(l, r)
        return l
    def andx():
        l = notx()
        while peek() == "&":
            take(); r = notx(); l = (lambda a, b: lambda x: a(x) and b(x))(l, r)
        return l
    def notx():
        if peek() == "!":
            take(); f = notx(); return lambda x: not f(x)
        if peek() == "(":
            take(); f = orx()
            if take() != ")": raise SystemExit(f"nxstub: unbalanced parentheses in {expr!r}")
            return f
        t = take()
        if not isinstance(t, tuple): raise SystemExit(f"nxstub: unexpected token {t!r} in {expr!r}")
        _, kind, arg = t
        if kind == "all": return lambda x: True
        if kind == "none": return lambda x: False
        if kind == "test": return lambda x: matcher(arg, x[1])
        if kind == "binary": return lambda x: matcher(arg, x[0])
        if kind == "binary_id": return lambda x: matcher(arg, "sample_project-api::" + x[0])
        if kind == "package": return lambda x: matcher(arg, "sample_project-api")
    f = orx()
    if pos[0] != len(toks): raise SystemExit(f"nxstub: trailing tokens in {expr!r}")
    return f

def exprs_of(args):
    return [args[i + 1] for i, a in enumerate(args) if a == "-E" and i + 1 < len(args)]

def select(args):
    ex = exprs_of(args); fs = [parse(e) for e in ex]
    u = universe()
    return ex, u, [x for x in u if not x[2] and (not fs or any(f(x) for f in fs))]

def run(argv):
    slots, fresh = None, None
    while argv and argv[0] != "--":
        if argv[0] == "--slots": slots = argv[1]; argv = argv[2:]
        elif argv[0] == "--fresh": fresh = argv[1]; argv = argv[2:]
        else: print(f"nextest-lanes: unknown option '{argv[0]}'", file=sys.stderr); return 2
    argv = argv[1:]
    ex, u, sel = select(argv)
    serial = slots == "1"
    fails = set(filter(None, os.environ.get("FX_FAIL_NAMES", "").split(",")))
    if not serial and os.environ.get("FX_COUNT_SKEW") == "1" and sel:
        sel = sel[1:]
    if serial and os.environ.get("FX_TAIL_ZERO") == "1":
        sel = []
    rec = {"slots": slots, "fresh": fresh, "exprs": ex, "args": argv, "ran": [b + " " + t for b, t, _ in sel]}
    with open(os.environ["FX_REC"], "a") as fh: fh.write(json.dumps(rec) + "\n")
    print(f"nextest-lanes: {slots} lanes ready (fixture stub)", file=sys.stderr)
    if not sel:
        print("error: no tests to run", file=sys.stderr)
        print("nextest-lanes: cargo nextest exit=4 wall=0s", file=sys.stderr); return 4
    nf = 0
    for i, (b, t, _) in enumerate(sel):
        bad = t in fails or (not serial and os.environ.get("FX_PAR_RC") == "1" and i == len(sel) - 1)
        nf += bad
        print(f"        {'FAIL' if bad else 'PASS'} [   0.010s] ({i + 1}/{len(sel)}) sample_project-api::{b} {t}")
    skipped = len(u) - len(sel)
    print(f"     Summary [   0.100s] {len(sel)} test{'s' if len(sel) != 1 else ''} run: {len(sel) - nf} passed"
          + (f", {nf} failed" if nf else "") + f", {skipped} skipped")
    rc = 100 if nf else 0
    print(f"nextest-lanes: cargo nextest exit={rc} wall=0s", file=sys.stderr)
    return rc

def lst(argv):
    ex = exprs_of(argv); fs = [parse(e) for e in ex]
    suites = {}
    for b, t, ig in universe():
        s = suites.setdefault("sample_project-api::" + b, {"binary-id": "sample_project-api::" + b, "binary-name": b, "kind": "test",
                                                       "testcases": {}})
        if ig: fm = {"status": "mismatch", "reason": "ignored"}
        elif fs and not any(f((b, t, ig)) for f in fs): fm = {"status": "mismatch", "reason": "expression"}
        else: fm = {"status": "matches"}
        s["testcases"][t] = {"ignored": ig, "filter-match": fm}
    with open(os.environ["FX_REC"], "a") as fh: fh.write(json.dumps({"list": True, "exprs": ex, "args": argv}) + "\n")
    json.dump({"rust-build-meta": {}, "test-count": sum(len(s["testcases"]) for s in suites.values()),
               "rust-suites": suites}, sys.stdout)
    return 0

if __name__ == "__main__":
    m = sys.argv[1]
    if m == "run": sys.exit(run(sys.argv[2:]))
    if m == "list": sys.exit(lst(sys.argv[2:]))
    if m == "eval":
        print(1 if parse(sys.argv[2])((sys.argv[3], sys.argv[4], False)) else 0); sys.exit(0)
    sys.exit(2)
