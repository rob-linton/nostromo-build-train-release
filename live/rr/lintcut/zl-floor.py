#!/usr/bin/env python3
"""zl-floor.py (NEW; installs as rr/lintcut/zl-floor.py). L6 12 Dec (zlfloor v3; observer MUST-FIX before the next cut).

The per-binary floor for the whole-suite grades (precut-grade.sh, sched-wholesuite-grade.sh): a zero-leak or security test
binary that RAN 0 TESTS is RED, never green. Real case: crapi5d7e-7a5e22c4 (raw/crapi5d7e/7a5e22c4-hinf.out) ran
sampleci-inference tests/pr_2026_07_05_provenance_envelope_zero_leak_e2e.rs and tests/zero_leak_harness.rs with "running 0 tests"
(both are #![cfg(feature = "inference-engine")] and the step had no such feature), and the old zero-leak check read
"test result: ok. 0 passed; 0 failed" as GREEN.

    zl-floor.py --git <repo> --sha <sha40> --log <tag>=<file> [--log <tag>=<file> ...]

THE LISTS are read from the repo AT <sha> (never a copy):
  manifest    scripts/vector-security-suites.tsv: every row whose disposition (column 4) is "run" (column 3 = target)
  battery     scripts/governance-safety-battery.sh: every cls_cargo/cls_cargo_lane call (--lib = the package's lib target;
              --test <name> or --test "$T" with T=<name> set above it)
  zeroleak    every backend/crates/<crate>/tests/<name>.rs and every crate whose name matches zero.?leak (any case)
  holdlabel   every backend/crates/<crate>/tests/<name>.rs whose name matches legal_hold, object_lock, destructive or label
              (there is no list file for these at the sha; the test file names are the list)
  hooks       (v3.1, XO 10:2xZ item 2) every sample_project-api / sample_storage-api tests/<name>.rs with a file-level
              #![cfg(... feature = "test-hooks" | "provenance-topology" ...)]: no default feature set compiles them, so they run only
              where a row turns the feature on (crapi's APIF for sample_project-api; the crs3 cut-ready row for sample_storage-api). 10 files at
              7a5e22c4 and at 6bbfe188.
  keyservice  (v3.1, XO final scope (c)) every keyservice/crates/keyservice-{sign,store,verify}/tests/<name>.rs (7 at 6bbfe188): no
              leg ran them before; the crks cut-ready row runs them now (its row log is read as a cargo log)
WHAT RAN, per binary (target name = the cargo deps stem without its hash, or the nextest binary id's target), from the logs:
  cargo   a "Running <src> (<path>/deps/<target>-<hash>)" section: the sum of passed + failed over its "test result:" lines
          ("Doc-tests" ends a section; the synthetic "Running nextest ..." lines the graders add are skipped)
  nextest "PASS|FAIL|SIGSEGV|SIGABRT|TIMEOUT [ t ] (i/n) <crate>::<target> <test>" lines; nextest prints NOTHING for a binary
          with no test, so a listed target of a crate that the log's nextest run covered, absent from it, ran 0 tests
OUTPUT (one line each; the graders prefix and act on them):
  ZERO-LEAK <target> GREEN (<n> ran ...) | RED (<k> failed ...) | RAN-0-TESTS (...)   every zero-leak binary seen, or listed
                                                                                     and absent from a covering nextest run
  FLOOR <target> RAN-0-TESTS (...)        a listed security binary (manifest, battery, hold/label) that ran 0 tests
  FLOOR-OK <n> ...  /  FLOOR-NOT-COVERED <n> ...  /  FLOOR-LISTS ...                  counts (not verdicts)
  FLOOR-ERROR ...                         a list could not be read at <sha>: exit 2 (the graders refuse: could not look)
In plain English: a safety test that compiled to nothing and ran nothing proves nothing, so it fails the grade.

L6 12 Dec (zlfloor v3.1; observer ruling 1c): --gatelog <tag>=<file> adds the full gate logs (raw/gate-logs/<tag>-<sha8>-*.log)
of the graded rows at the same sha. A row log keeps only a tail of a gaterow step, so v3 printed FLOOR-NOT-COVERED 89 at 7a5e22c4
although crall's own gate log (crall-7a5e22c4-check-tests-lane-040843.log) shows all 89 ran >= 1 test, rc=0. Gate logs only
resolve what the row logs left NOT COVERED (every v3 verdict from the row logs stands). They are read in three forms:
  runner  "RESULT <target> rc=<n> passed=<n> ignored=<n>" (ci-isolated-test-runner; check-tests-lane, the full-surface lane)
  suites  "  <target>  ok|FAILED  passed=<n> failed=<n> ignored=<n>" (check-vector-security-suites)
  battery "<arrow> <gate> - <name>" then its case lines, each PASS or FAIL (governance-safety-battery; cls_cargo needs >= 1
          passed test, so an all-PASS section ran >= 1 test); <name> matches a listed target equal to it or ending "_<name>"
A listed binary that ran in NO graded log (absent, or 0 tests everywhere) is now a verdict, not a count:
  ZERO-LEAK <target> NOT-COVERED (...) / FLOOR <target> NOT-COVERED (...)   the graders grade it RED
In plain English: the floor now also reads the full logs the gate steps keep, and a listed safety test that no graded run
executed fails the grade instead of only being counted.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
RUNNING = re.compile(r"^\s*Running\s+(\S+).*\(([^()]*)\)\s*$")
DOCTESTS = re.compile(r"^\s*Doc-tests\s")
RESULT = re.compile(r"^\s*test result:")
NUM = lambda w: re.compile(r"(\d+) " + w)  # noqa: E731
PASSED, FAILED = NUM("passed"), NUM("failed")
NX = re.compile(r"^\s*(PASS|FAIL|SIGSEGV|SIGABRT|TIMEOUT)\s+\[\s*[0-9.]+s\]\s+(?:\(\d+/\d+\)\s+)?(\S+)\s+\S+")
ZL = re.compile(r"zero.?leak", re.I)
HOLDLABEL = re.compile(r"legal_hold|object_lock|destructive|label", re.I)
TESTFILE = re.compile(r"^backend/crates/([^/]+)/tests/([^/]+)\.rs$")
GL_RUNNER = re.compile(r"^RESULT (\S+) rc=(\d+) passed=(\d+)\b")
GL_SUITE = re.compile(r"^\s+([A-Za-z0-9_]+)\s+(\S+)\s+passed=(\d+) failed=(\d+) ignored=\d+")
GL_BHEAD = re.compile(r"^\u25b6 .* \u2014 ([A-Za-z0-9_]+)\s*$")
GL_BCASE = re.compile(r"\s(PASS|FAIL)\b")


def target_of(deps: str) -> str:
    stem = deps.strip().rsplit("/", 1)[-1]
    m = re.match(r"^(.*)-[0-9a-f]{16}$", stem)
    return m.group(1) if m else stem


def nx_target(bid: str):
    if "::" in bid:
        crate, t = bid.split("::", 1)
        t = re.sub(r"^(bin|test|bench|example)/", "", t)
        return crate, t
    return bid, bid.replace("-", "_")


def git(repo: str, *args: str) -> str:
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(" ".join(args))
    return r.stdout


def lists_at(repo: str, sha: str):
    """{target: (crate, set(list names))} from the files at sha."""
    out: dict = {}

    def add(t, crate, name):
        c, s = out.get(t, (crate, set()))
        s.add(name)
        out[t] = (c or crate, s)

    for line in git(repo, "show", f"{sha}:scripts/vector-security-suites.tsv").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        c = line.split("\t")
        if len(c) >= 4 and c[3] == "run":
            add(c[2], c[0], "manifest")
    tvar = None
    for line in git(repo, "show", f"{sha}:scripts/governance-safety-battery.sh").splitlines():
        m = re.match(r"^\s*(?:local\s+)?T=([A-Za-z0-9_]+)\s*$", line)
        if m:
            tvar = m.group(1)
        if not re.search(r"\bcls_cargo(_lane)?\s", line) or line.lstrip().startswith("#"):
            continue
        p = re.search(r"--package\s+([A-Za-z0-9_-]+)", line)
        if not p:
            continue
        if re.search(r"\s--lib(\s|$)", line):
            add(p.group(1).replace("-", "_"), p.group(1), "battery")
        tm = re.search(r'--test\s+"?(\$\{?T\}?|[A-Za-z0-9_]+)"?', line)
        if tm:
            t = tvar if tm.group(1).startswith("$") else tm.group(1)
            if t:
                add(t, p.group(1), "battery")
    r = subprocess.run(["git", "-C", repo, "grep", "-lE", r'^#!\[cfg\(.*feature *= *"(test-hooks|provenance-topology)"', sha, "--",
                        "backend/crates/sample_project-api/tests/*.rs", "backend/crates/sample_storage-api/tests/*.rs"], capture_output=True, text=True)
    if r.returncode not in (0, 1):
        raise RuntimeError("grep hooks")
    for line in r.stdout.splitlines():
        m = TESTFILE.match(line.split(":", 1)[-1])
        if m:
            add(m.group(2), m.group(1), "hooks")
    for line in git(repo, "ls-tree", "-r", "--name-only", sha, "keyservice/crates").splitlines():
        m = re.match(r"^keyservice/crates/(keyservice-(?:sign|store|verify))/tests/([^/]+)\.rs$", line)
        if m:
            add(m.group(2), m.group(1), "keyservice")
    tree = git(repo, "ls-tree", "-r", "--name-only", sha, "backend/crates").splitlines()
    for path in tree:
        m = TESTFILE.match(path)
        if m:
            crate, name = m.group(1), m.group(2)
            if ZL.search(name):
                add(name, crate, "zeroleak")
            if HOLDLABEL.search(name):
                add(name, crate, "holdlabel")
        m = re.match(r"^backend/crates/([^/]+)/Cargo\.toml$", path)
        if m and ZL.search(m.group(1)):
            add(m.group(1).replace("-", "_"), m.group(1), "zeroleak")
    return out


def scan(tag: str, text: str, seen: dict, nxcrates: set):
    """seen[target] = {ran, failed, sections, noresult, where[]}"""
    cur = None
    cur_results = 0

    def close():
        if cur is not None and cur_results == 0:
            seen[cur]["noresult"] += 1

    for raw in text.splitlines():
        line = ANSI.sub("", raw).rstrip("\r")
        m = RUNNING.match(line)
        if m:
            close()
            if m.group(1) == "nextest":
                cur = None
                continue
            cur, cur_results = target_of(m.group(2)), 0
            e = seen.setdefault(cur, {"ran": 0, "failed": 0, "sections": 0, "noresult": 0, "where": []})
            e["sections"] += 1
            e["where"].append(f"{tag} cargo")
            continue
        if DOCTESTS.match(line):
            close()
            cur = None
            continue
        if cur is not None and RESULT.match(line):
            p, f = PASSED.search(line), FAILED.search(line)
            n = (int(p.group(1)) if p else 0) + (int(f.group(1)) if f else 0)
            seen[cur]["ran"] += n
            seen[cur]["failed"] += int(f.group(1)) if f else 0
            cur_results += 1
            if n == 0 and "ev" not in seen[cur]:
                seen[cur]["ev"] = f"{tag}: {line.strip()[:90]}"
            continue
        m = NX.match(line)
        if m:
            crate, t = nx_target(m.group(2))
            nxcrates.add(crate)
            e = seen.setdefault(t, {"ran": 0, "failed": 0, "sections": 0, "noresult": 0, "where": []})
            e["ran"] += 1
            if m.group(1) != "PASS":
                e["failed"] += 1
            w = f"{tag} nextest"
            if w not in e["where"]:
                e["where"].append(w)
    close()


def scan_gatelog(tag: str, text: str, gl: dict, bat: dict):
    """gl[target] = {ran, failed, where[]} from the runner and suite lines; bat[name] = {pass, fail, where[]} per battery section"""
    def ent(d, t):
        return d.setdefault(t, {"ran": 0, "failed": 0, "where": []})
    sec = None
    for raw in text.splitlines():
        line = ANSI.sub("", raw).rstrip("\r")
        m = GL_RUNNER.match(line)
        if m:
            e = ent(gl, m.group(1))
            e["ran"] += int(m.group(3))
            e["failed"] += 1 if m.group(2) != "0" else 0
            e["where"].append(f"{tag} RESULT passed={m.group(3)} rc={m.group(2)}")
            continue
        m = GL_SUITE.match(line)
        if m:
            e = ent(gl, m.group(1))
            p, f = int(m.group(3)), int(m.group(4))
            e["ran"] += p + f
            e["failed"] += f if f else (1 if m.group(2) != "ok" else 0)
            e["where"].append(f"{tag} suite {m.group(2)} passed={p}")
            continue
        m = GL_BHEAD.match(line)
        if m:
            sec = m.group(1)
            b = bat.setdefault(sec, {"pass": 0, "fail": 0, "where": []})
            b["where"].append(f"{tag} battery section")
            continue
        if sec is not None:
            if not line.strip():
                sec = None
                continue
            c = GL_BCASE.search(line)
            if c:
                bat[sec]["pass" if c.group(1) == "PASS" else "fail"] += 1


def gl_verdict(t: str, gl: dict, bat: dict):
    """None = no graded gate log names t; else (ran, failed, where)"""
    hits = []
    if t in gl:
        hits.append((gl[t]["ran"], gl[t]["failed"], "; ".join(gl[t]["where"][:2])))
    for name, b in bat.items():
        if (t == name or t.endswith("_" + name)) and (b["pass"] or b["fail"]):
            hits.append((1 if b["pass"] and not b["fail"] else 0, b["fail"], f"{b['where'][0]} {name}: {b['pass']} PASS {b['fail']} FAIL"))
    if not hits:
        return None
    return sum(h[0] for h in hits), sum(h[1] for h in hits), "; ".join(h[2] for h in hits)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--git", required=True)
    ap.add_argument("--sha", required=True)
    ap.add_argument("--log", action="append", default=[])
    ap.add_argument("--gatelog", action="append", default=[])
    a = ap.parse_args()
    s8 = a.sha[:8]
    try:
        listed = lists_at(a.git, a.sha)
    except RuntimeError as e:
        print(f"FLOOR-ERROR could not read the lists at {s8} (git {e})")
        return 2
    seen: dict = {}
    nxcrates: set = set()
    for spec in a.log:
        tag, _, path = spec.partition("=")
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            print(f"FLOOR-ERROR could not read the {tag} log")
            return 2
        scan(tag, text, seen, nxcrates)
    gl: dict = {}
    bat: dict = {}
    for spec in a.gatelog:
        tag, _, path = spec.partition("=")
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            print(f"FLOOR-ERROR could not read the {tag} gate log")
            return 2
        scan_gatelog(tag, text, gl, bat)
    counts = {k: sum(1 for _, (c, s) in listed.items() if k in s) for k in ("manifest", "battery", "zeroleak", "holdlabel", "hooks", "keyservice")}
    print("FLOOR-LISTS " + " ".join(f"{k}={v}" for k, v in counts.items()) + f" targets={len(listed)} (at {s8})")
    zl_names = sorted(t for t in set(seen) | {t for t, (c, s) in listed.items() if "zeroleak" in s} if ZL.search(t)
                      or (t in listed and "zeroleak" in listed[t][1]))
    ok, notcov = 0, []
    for t in zl_names:
        e = seen.get(t)
        if e is None:
            crate = listed[t][0]
            if crate in nxcrates:
                print(f"ZERO-LEAK {t} RAN-0-TESTS (absent from the {crate} nextest run: nextest lists no binary that has no test)")
            else:
                notcov.append((t, "ZERO-LEAK", "zeroleak"))
            continue
        where = ", ".join(e["where"])
        if e["failed"]:
            print(f"ZERO-LEAK {t} RED ({e['failed']} failed; {where})")
        elif e["noresult"] and not e["ran"]:
            print(f"ZERO-LEAK {t} RED (no test result line; {where})")
        elif e["ran"] == 0:
            print(f"ZERO-LEAK {t} RAN-0-TESTS ({e.get('ev', where)})")
        else:
            print(f"ZERO-LEAK {t} GREEN ({e['ran']} ran; {where})")
    for t in sorted(listed):
        crate, ls = listed[t]
        if ZL.search(t) or "zeroleak" in ls:
            continue  # graded above as ZERO-LEAK
        why = "+".join(sorted(ls))
        e = seen.get(t)
        if e is None:
            if crate in nxcrates:
                print(f"FLOOR {t} RAN-0-TESTS ({why}; absent from the {crate} nextest run: nextest lists no binary that has no test)")
            else:
                notcov.append((t, "FLOOR", why))
            continue
        if e["ran"] == 0 and not e["failed"]:
            print(f"FLOOR {t} RAN-0-TESTS ({why}; {e.get('ev', ', '.join(e['where']) + ' no test result line')})")
        else:
            ok += 1
    # v3.1: what the row logs left uncovered, the graded gate logs at the same sha may cover; what is left is a red verdict
    still, viagl = [], 0
    for t, kind, why in notcov:
        v = gl_verdict(t, gl, bat)
        if v is None:
            still.append(t)
            print(f"{kind} {t} NOT-COVERED ({why}; ran in no graded row or gate log at {s8})")
        elif v[1]:
            print(f"{kind} {t} RED ({v[1]} failed in a gate log; {v[2]})")
        elif v[0] == 0:
            still.append(t)
            print(f"{kind} {t} NOT-COVERED ({why}; ran 0 tests in every graded log: {v[2]})")
        else:
            viagl += 1
            if kind == "ZERO-LEAK":
                print(f"ZERO-LEAK {t} GREEN ({v[0]} ran; gate log: {v[2]})")
            else:
                ok += 1
    print(f"FLOOR-OK {ok} listed security binaries ran >= 1 test ({viagl} of them, zero-leak included, only in a gate log)")
    print(f"FLOOR-NOT-COVERED {len(still)} listed binaries ran in no graded row or gate log" + (": " + " ".join(still[:25]) + (" ..." if len(still) > 25 else "") if still else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
