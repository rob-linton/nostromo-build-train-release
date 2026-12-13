#!/usr/bin/env python3
"""Build a toy crate whose test binaries mirror the fold: api_cluster_0 (B stems + one unlisted cluster stem),
api_cluster_1 (ARM stems, each with its listed tests plus one unlisted test), api_01 (XARM stems with their listed tests
plus one kept test), api_02 (one plain test). Writes crate/ and expected.txt (binary test lines that MUST run)."""
import os, sys
keep = sys.argv[1]; out = sys.argv[2]
rows = [l.rstrip("\n").split("\t") for l in open(keep) if l.strip() and not l.startswith("#")]
def tree(paths):
    t = {}
    for p in paths:
        node = t
        parts = p.split("::")
        for m in parts[:-1]:
            node = node.setdefault(m, {})
        node.setdefault("__tests__", []).append(parts[-1])
    return t
def emit(t, ind=""):
    s = ""
    for k, v in t.items():
        if k == "__tests__":
            for n in v: s += f"{ind}#[test] fn {n}() {{}}\n"
        else:
            s += f"{ind}mod {k} {{\n" + emit(v, ind + "  ") + f"{ind}}}\n"
    return s
exp = []
c0, c1, a1 = [], [], []
for r in rows:
    if r[0] == "B":
        for n in ("t_one", "t_two"):
            c0.append(f"{r[1]}::{n}"); exp.append(f"api_cluster_0 {r[1]}::{n}")
c0.append("pr_unlisted_cluster_tests::t_dropped")
arm_stems = []
for r in rows:
    if r[0] == "ARM":
        c1.append(r[2]); exp.append(f"api_cluster_1 {r[2]}")
        if r[1] not in arm_stems: arm_stems.append(r[1])
for s in arm_stems: c1.append(f"{s}::zz_unlisted_arm_dropped")
x_stems = []
for r in rows:
    if r[0] == "XARM":
        a1.append(r[2])
        if r[1] not in x_stems: x_stems.append(r[1])
for s in x_stems: a1.append(f"{s}::zz_kept_beside_xarm"); exp.append(f"api_01 {s}::zz_kept_beside_xarm")
os.makedirs(f"{out}/tests", exist_ok=True); os.makedirs(f"{out}/src", exist_ok=True)
open(f"{out}/src/lib.rs", "w").write("")
open(f"{out}/Cargo.toml", "w").write('[package]\nname = "ckoracle"\nversion = "0.0.0"\nedition = "2021"\n[workspace]\n')
for name, paths in (("api_cluster_0", c0), ("api_cluster_1", c1), ("api_01", a1), ("api_02", ["plain_tests::t_plain"])):
    open(f"{out}/tests/{name}.rs", "w").write("#![allow(non_snake_case)]\n" + emit(tree(paths)))
exp.append("api_02 plain_tests::t_plain")
open(f"{out}/../expected.txt", "w").write("\n".join(sorted(exp)) + "\n")
print(f"GEN c0={len(c0)} c1={len(c1)} api_01={len(a1)} expected={len(exp)}")
