#!/usr/bin/env python3
"""json-perfile.py <raw.out>...: per-file counts from `flutter test --reporter json` output.
Counts testDone events with hidden=false, grouped by the suite path of the test (testStart.test.suiteID -> suite.path).
Prints one line per file: PERFILE <pass> <fail> <skip> <path>, then TOTAL and the done line's success flag.
A test is fail when result is failure or error; skip when skipped is true; else pass."""
import json
import sys

for raw in sys.argv[1:]:
    suites, tests, per, done = {}, {}, {}, None
    with open(raw, errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            t = ev.get("type")
            if t == "suite":
                suites[ev["suite"]["id"]] = ev["suite"].get("path") or "?"
            elif t == "testStart":
                tests[ev["test"]["id"]] = ev["test"].get("suiteID")
            elif t == "testDone" and not ev.get("hidden"):
                p = suites.get(tests.get(ev.get("testID")), "?")
                c = per.setdefault(p, [0, 0, 0])
                if ev.get("skipped"):
                    c[2] += 1
                elif ev.get("result") in ("failure", "error"):
                    c[1] += 1
                else:
                    c[0] += 1
            elif t == "done":
                done = ev.get("success")
    print(f"== {raw}")
    tot = [0, 0, 0]
    for p in sorted(per):
        c = per[p]
        tot = [a + b for a, b in zip(tot, c)]
        print(f"PERFILE {c[0]} {c[1]} {c[2]} {p.split('/chat/')[-1]}")
    print(f"TOTAL pass={tot[0]} fail={tot[1]} skip={tot[2]} files={len(per)} suites={len(suites)} done_success={done}")
