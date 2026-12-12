#!/usr/bin/env python3
"""Static dry count of integration test binaries compiled out by their crate-level #![cfg(...)] gate.

Usage: precut-dry-count.py <repo-root> <label>=<feature-spec> [<label>=<feature-spec> ...]

A feature spec is what `cargo test --workspace --features <spec>` gets: comma-separated, each entry either a
bare feature (applied to every workspace member that defines it) or <crate>/<feature>. Every member's default
features are on (no --no-default-features). Features propagate across workspace members through [features]
entries (<crate>/<f>, <crate>?/<f>) and through path dependencies' `features = [...]`, iterated to a fixpoint.

No cargo call: a binary is "compiled out" when its crate-level gate evaluates false. Platform predicates are
taken for the Linux build hosts (unix/linux true, windows/macos false); anything else is reported UNKNOWN.
Gates inside a file below crate level (a #[cfg] mod) are not counted.
"""
import os, re, sys

root = sys.argv[1]
specs = [a.split("=", 1) for a in sys.argv[2:]]
os.chdir(root)

ws = open("backend/Cargo.toml", encoding="utf-8").read()
members = sorted(d for d in os.listdir("backend/crates")
                 if os.path.isfile("backend/crates/%s/Cargo.toml" % d) and ('"crates/%s"' % d) in ws)


def parse(crate):
    text = open("backend/crates/%s/Cargo.toml" % crate, encoding="utf-8").read()
    name = crate
    feats, depfeats, sect, buf, key = {}, {}, "", None, None
    for raw in text.splitlines():
        t = raw.split("#", 1)[0].rstrip()
        if buf is not None:
            buf += " " + t.strip()
            if "]" in t:
                feats[key] = re.findall(r'"([^"]+)"', buf); buf = None
            continue
        s = t.strip()
        if s.startswith("["):
            sect = s; continue
        if sect == "[package]":
            m = re.match(r'name\s*=\s*"([^"]+)"', s)
            if m: name = m.group(1)
        if sect == "[features]":
            m = re.match(r'"?([A-Za-z0-9_-]+)"?\s*=\s*(.*)$', s)
            if m:
                key, rest = m.group(1), m.group(2)
                if "]" in rest: feats[key] = re.findall(r'"([^"]+)"', rest)
                else: buf = rest
        if sect in ("[dependencies]", "[dev-dependencies]", "[build-dependencies]") or sect.startswith("[target."):
            m = re.match(r'([A-Za-z0-9_-]+)\s*=\s*\{(.*)\}', s)
            if m and "features" in m.group(2):
                fm = re.search(r'features\s*=\s*\[([^\]]*)\]', m.group(2))
                if fm:
                    pk = re.search(r'package\s*=\s*"([^"]+)"', m.group(2))
                    depfeats.setdefault(pk.group(1) if pk else m.group(1), []).extend(re.findall(r'"([^"]+)"', fm.group(1)))
    return name, feats, depfeats


info = {}
for c in members:
    info[c] = parse(c)
byname = {info[c][0]: c for c in members}


def enabled_sets(spec):
    on = {c: set() for c in members}
    work = []
    for c in members:
        if "default" in info[c][1]: work.append((c, "default"))
        for dep, fl in info[c][2].items():
            if dep in byname: work += [(byname[dep], f) for f in fl]
    for e in [x for x in spec.split(",") if x]:
        if "/" in e:
            p, f = e.split("/", 1)
            if p in byname: work.append((byname[p], f))
            else: print("WARN spec entry %s: %s is not a workspace member" % (e, p))
        else:
            hit = [c for c in members if e in info[c][1]]
            if not hit: print("WARN spec entry %s: no member defines it" % e)
            work += [(c, e) for c in hit]
    while work:
        c, f = work.pop()
        if f in on[c]: continue
        on[c].add(f)
        for ent in info[c][1].get(f, []):
            if ent.startswith("dep:"): continue
            if "/" in ent:
                p, g = ent.split("/", 1); p = p.rstrip("?")
                if p in byname: work.append((byname[p], g))
            elif ent in info[c][1]:
                work.append((c, ent))
    return on


TRUE_CFG = {"unix", "test", "debug_assertions", 'target_os="linux"', 'target_family="unix"'}
FALSE_CFG = {"windows", 'target_os="macos"', 'target_os="windows"', 'target_family="windows"'}


def evaluate(expr, feats, unknown):
    s = re.sub(r"\s+", "", expr)
    pos = 0

    def node():
        nonlocal pos
        m = re.compile(r"(all|any|not)\(").match(s, pos)
        if m:
            op = m.group(1); pos = m.end(); vals = []
            while s[pos] != ")":
                vals.append(node())
                if s[pos] == ",": pos += 1
            pos += 1
            return all(vals) if op == "all" else any(vals) if op == "any" else not vals[0]
        m = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)(="[^"]*")?').match(s, pos)
        pos = m.end(); atom = m.group(0)
        if m.group(1) == "feature": return m.group(2)[2:-1] in feats
        if atom in TRUE_CFG: return True
        if atom in FALSE_CFG: return False
        unknown.add(atom); return True
    return node()


def gates(path):
    out, cur, depth = [], None, 0
    for line in open(path, encoding="utf-8", errors="replace"):
        st = line.strip()
        if cur is None:
            if st.startswith("#![cfg("):
                cur = st
            else:
                continue
        else:
            cur += st
        depth = cur.count("(") - cur.count(")")
        if depth <= 0:
            out.append(cur[len("#![cfg("):cur.rindex(")")]); cur = None
    return out


targets = []
for c in members:
    d = "backend/crates/%s/tests" % c
    if not os.path.isdir(d): continue
    for n in sorted(os.listdir(d)):
        p = os.path.join(d, n)
        if n.endswith(".rs") and os.path.isfile(p): targets.append((c, n[:-3], p))
        elif os.path.isfile(os.path.join(p, "main.rs")) and not os.path.isfile(p + ".rs"): targets.append((c, n, os.path.join(p, "main.rs")))

results = {}
for label, spec in specs:
    on = enabled_sets(spec)
    out, unknown = set(), set()
    for c, b, p in targets:
        g = gates(p)
        if g and not all(evaluate(e, on[c], unknown) for e in g):
            out.add((c, b))
    results[label] = (out, on)
    print("== %s: %d of %d test binaries compiled out (crate-level gate false)%s" %
          (label, len(out), len(targets), ("; UNKNOWN cfg atoms taken as true: " + " ".join(sorted(unknown))) if unknown else ""))
    per = {}
    for c, b in out: per.setdefault(c, []).append(b)
    for c in sorted(per): print("   %-34s %d" % (c, len(per[c])))

if len(specs) >= 2:
    (la, _), (lb, _) = specs[0], specs[1]
    a, b = results[la][0], results[lb][0]
    print("== now COMPILED IN under %s (were out under %s): %d" % (lb, la, len(a - b)))
    for c, n in sorted(a - b): print("   IN   %s/%s" % (c, n))
    print("== newly COMPILED OUT under %s: %d" % (lb, len(b - a)))
    for c, n in sorted(b - a): print("   OUT  %s/%s" % (c, n))
    print("== still compiled out under %s: %d" % (lb, len(a & b)))
    for c, n in sorted(a & b): print("   STILL %s/%s" % (c, n))
    for c in members:
        da, db = results[la][1][c], results[lb][1][c]
        if da != db: print("== feature delta %s: +%s -%s" % (c, ",".join(sorted(db - da)) or "none", ",".join(sorted(da - db)) or "none"))
