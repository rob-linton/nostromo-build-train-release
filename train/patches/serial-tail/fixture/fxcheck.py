#!/usr/bin/env python3
"""fxcheck.py <root> <sha_fold> <sha_tripwire> <sha_prefold> <N1> <N2> <N3>: grade the fixture.sh scenarios (one PASS/FAIL line
per check, then the counts). L6 13 Dec (XO YES, serial tail; install-first, observer reviews after)."""
import json, os, re, sys

root, shaF, shaT, shaP = sys.argv[1:5]; names = sys.argv[5:8]
R = {"pass": 0, "fail": 0}
def chk(name, ok, why=""):
    R["pass" if ok else "fail"] += 1
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or not why else "  (" + why + ")"))

def rd(p):
    try: return open(p, encoding="utf-8", errors="replace").read()
    except OSError: return None
def recs(X):
    t = rd(X + "/rec.jsonl") or ""; return [json.loads(l) for l in t.splitlines() if l.strip()]
def runs(X): return [r for r in recs(X) if not r.get("list")]
def steps(X):
    """label -> (rc, output) from run.out"""
    out, cur, buf = {}, None, []
    for ln in (rd(X + "/run.out") or "").splitlines():
        m = re.match(r"^---- STEP (.*)$", ln)
        if m: cur, buf = m.group(1), []; continue
        m = re.match(r"^== rc=(\d+) (.*)$", ln)
        if m and cur == m.group(2): out[cur] = (int(m.group(1)), "\n".join(buf)); cur = None; continue
        if cur: buf.append(ln)
    return out
def dump(X):
    try: return open(X + "/q.dump", "rb").read()
    except OSError: return None
def qsteps(X):
    d = dump(X)
    if d is None: return []
    a = d.split(b"\0"); return [a[i + 1].decode() for i in range(6, len(a) - 1) if a[i] == b"STEP"]
def key(n, kind):  # list name -> "binary test" as the stub records it
    g, st, t = n.split("::", 2)
    return f"{g} {st}::{t}" if kind == "fold" else f"{st} {t}"
def universe(X):
    u = []
    for l in (rd(X + "/universe.tsv") or "").splitlines():
        b, t, ig = l.split("\t"); u.append((b, t, ig == "1"))
    return u

TAIL = "T:api-full-serial-tail"
for tag, sha, kind in (("F", shaF, "fold"), ("T", shaT, "fold"), ("P", shaP, "prefold")):
    s8 = sha[:8]; X = f"{root}/{tag}-green"; ks = [key(n, kind) for n in names]
    rs = runs(X); st = steps(X)
    par = [r for r in rs if r["slots"] != "1"]; ser = [r for r in rs if r["slots"] == "1"]
    allran = [x for r in rs for x in r["ran"]]
    chk(f"{tag}.1a listed tests excluded from the parallel pass", bool(par) and not any(k in r["ran"] for r in par for k in ks),
        f"parallel calls={len(par)} listed-in-parallel={[k.split()[1][:40] for r in par for k in ks if k in r['ran']]}")
    chk(f"{tag}.1b each listed test runs exactly once, in the tail", all(allran.count(k) == 1 and any(k in r["ran"] for r in ser) for k in ks),
        "counts=" + ",".join(str(allran.count(k)) for k in ks))
    chk(f"{tag}.1c tail = nextest-lanes --slots 1 --fresh test with every listed name in its -E",
        any(r["fresh"] == "test" and all(k.split()[1].split("::")[-1] in " ".join(r["exprs"]) for k in ks) for r in ser),
        f"serial calls={len(ser)}")
    exp = sorted(b + " " + t for b, t, ig in universe(X) if not ig and not (tag == "T" and t.startswith("pr_2026_12_08_w1_off_is_main_tripwire_tests::")))
    chk(f"{tag}.5a nothing lost: parallel + tail ran every test of the step's full filter exactly once (independent oracle: the fixture universe)",
        sorted(allran) == exp, f"ran={len(allran)} expected={len(exp)}")
    chk(f"{tag}.2a green: T:api-full rc 0 and {TAIL} rc 0", st.get("T:api-full", (1,))[0] == 0 and st.get(TAIL, (1,))[0] == 0,
        f"steps={ {k: v[0] for k, v in st.items()} }")
    o = st.get(TAIL, (None, ""))[1]
    chk(f"{tag}.4 SERIAL-TAIL n=<tests> secs=<wall> rc=<rc> line (n={len(ks)})", re.search(rf"^SERIAL-TAIL n={len(ks)} secs=\d+ rc=0$", o, re.M) is not None)
    chk(f"{tag}.5b SERIAL-TAIL COUNT OK line", "SERIAL-TAIL COUNT OK" in o)
    raw = rd(f"{X}/home/demo/raw/fxtag/{s8}-api-serial-tail.out") or ""
    chk(f"{tag}.2b tail raw log raw/<tag>/<sha8>-api-serial-tail.out (graders' *.out glob: baseline + zero-leak floor) has a PASS line per listed test",
        all(re.search(r"PASS \[.*\] .*sample_project-api::" + re.escape(k.replace(" ", " ")), raw) for k in ks))
    d = dump(X); pv = d.split(b"\0")[5].decode() if d else ""
    rl = o.splitlines(); keep = set(range(max(0, len(rl) - 12), len(rl)))   # q keeps the last 12 lines of a T: step + every P match
    keep |= {i for i, l in enumerate(rl) if pv and re.search(pv, l)}
    want = [i for i, l in enumerate(rl) if l.startswith("SERIAL-TAIL") or "Summary [" in l]
    chk(f"{tag}.2e row log: every SERIAL-TAIL line (results, verdicts) and the Summary pass q's filter (P has ^SERIAL-TAIL)",
        bool(want) and len(want) >= len(ks) + 3 and all(i in keep for i in want) and pv.endswith("|^SERIAL-TAIL"))
    qs = qsteps(X); lb = [s.split("|", 1)[0] for s in qs]
    chk(f"{tag}.2c {TAIL} is the step right after T:api-full", "T:api-full" in lb and lb[lb.index("T:api-full") + 1:lb.index("T:api-full") + 2] == [TAIL], f"labels={lb[:4]}")
    if tag == "T":
        chk("T.1d tripwire filter kept: tripwire tests run in neither pass, combined in ONE -E per call",
            not any("tripwire" in x for x in allran) and all(len(r["exprs"]) == 1 for r in rs) and len(rs) >= 2)
    # 6: tail runs after a parallel failure; both rcs kept
    X = f"{root}/{tag}-parred"; st = steps(X); o = st.get(TAIL, (None, ""))[1]
    chk(f"{tag}.6a parallel red: the tail still runs (a --slots 1 call after the parallel one)", any(r["slots"] == "1" for r in runs(X)))
    chk(f"{tag}.6b parallel red (L6 Q3, no coupling): T:api-full rc!=0, {TAIL} rc 0 (its own tests passed), PARALLEL-RED line informational",
        st.get("T:api-full", (0,))[0] != 0 and st.get(TAIL, (1,))[0] == 0 and "SERIAL-TAIL PARALLEL-RED" in o
        and re.search(r"^SERIAL-TAIL n=3 secs=\d+ rc=0$", o, re.M) is not None)
    X = f"{root}/{tag}-tailred"; st = steps(X); o = st.get(TAIL, (None, ""))[1]
    chk(f"{tag}.2d red tail: {TAIL} rc!=0 and the FAIL line reaches the step output",
        (st.get(TAIL, (0,))[0] or 0) != 0 and re.search(r"FAIL .*" + re.escape(names[0].split("::")[-1]), o) is not None)
    X = f"{root}/{tag}-tailzero"; st = steps(X); o = st.get(TAIL, (None, ""))[1]
    chk(f"{tag}.6c tail of 0 tests: {TAIL} rc!=0 with a SERIAL-TAIL NOT-RUN line", (st.get(TAIL, (0,))[0] or 0) != 0 and "SERIAL-TAIL NOT-RUN" in o)
    X = f"{root}/{tag}-nomatch"; st = steps(X); o = st.get(TAIL, (None, ""))[1]
    chk(f"{tag}.5c listed name matching nothing: {TAIL} rc!=0 with SERIAL-TAIL NAME-MISSING sample::tests::case_012",
        (st.get(TAIL, (0,))[0] or 0) != 0 and "SERIAL-TAIL NAME-MISSING sample::tests::case_012" in o)
    X = f"{root}/{tag}-skew"; st = steps(X); o = st.get(TAIL, (None, ""))[1]
    chk(f"{tag}.5d count mismatch (parallel lost a test): {TAIL} rc!=0 with SERIAL-TAIL COUNT MISMATCH",
        (st.get(TAIL, (0,))[0] or 0) != 0 and "SERIAL-TAIL COUNT MISMATCH" in o)
    base = dump(f"{root}/{tag}-base")
    for sc in ("empty", "missing"):
        d = dump(f"{root}/{tag}-{sc}")
        chk(f"{tag}.3a {sc} list: q() arguments (tag, sha, P, every step) byte-identical to the base file", base is not None and d == base,
            f"base={None if base is None else len(base)} got={None if d is None else len(d)}")
    d = dump(f"{root}/{tag}-skipapi"); bs = dump(f"{root}/{tag}-baseskip")
    chk(f"{tag}.3b L6_PP_SKIP_API with a list: no tail, byte-identical to the base file", bs is not None and d == bs)
    for sc in ("bad", "badsha"):
        b = rd(f"{root}/{tag}-{sc}/build.out") or ""
        chk(f"{tag}.3c malformed list line ({sc}): one SERIAL-TAIL LIST-MALFORMED <file>:3 <text> line (with ERROR, so the launchers show it), nothing launched",
            re.search(r"^SERIAL-TAIL LIST-MALFORMED \S+/" + sc + r"\.txt:3 api_02::\S+.*ERROR", b, re.M) is not None and dump(f"{root}/{tag}-{sc}") is None)
    if kind == "fold":
        X = f"{root}/{tag}-real"; st = steps(X); o = st.get(TAIL, (None, ""))[1]; ser = [r for r in runs(X) if r["slots"] == "1"]
        chk(f"{tag}.3d the staged serial-tail-tests.txt: 8 tests in the tail, green, COUNT OK, n=8",
            st.get(TAIL, (1,))[0] == 0 and "SERIAL-TAIL COUNT OK" in o and re.search(r"^SERIAL-TAIL n=8 secs=\d+ rc=0$", o, re.M) is not None
            and len(ser) == 1 and len(ser[0]["ran"]) == 8)
print(f"FIXTURE-COUNTS pass={R['pass']} fail={R['fail']} total={R['pass'] + R['fail']}")
sys.exit(0 if R["fail"] == 0 else 1)
