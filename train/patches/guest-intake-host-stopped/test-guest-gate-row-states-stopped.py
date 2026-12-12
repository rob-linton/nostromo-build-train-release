#!/usr/bin/env python3
"""test-guest-gate-row-states-stopped.py (build-train, 12 Dec 2026): the patched guest_gate._row_states() never asks a host
flagged HOST-STOPPED-<host> over ssh; its rows read UNKNOWN (what the timed-out ssh gave); other hosts are asked as before;
the flag gone, the host is asked again. No ssh, no host, no live state: slot-mover.py is a stub in a temp folder that
records which tags it was asked for, and the flag folder is a temp folder.
Usage: test-guest-gate-row-states-stopped.py [path/to/guest_gate.py]    Exit 0 = every case PASS.
Red on the unpatched copy: python3 test-guest-gate-row-states-stopped.py guest_gate.py.orig"""
import importlib.machinery as im, importlib.util as iu, json, os, sys, tempfile

GG = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "guest_gate.py")
sp = iu.spec_from_file_location("guest_gate_t", GG, loader=im.SourceFileLoader("guest_gate_t", GG)); gg = iu.module_from_spec(sp); sp.loader.exec_module(gg)

STUB = '''import json, os
HOST_OF = {}
for _x in "h i j 1b".split(): HOST_OF[_x] = "worker_a"
for _x in "l m 2b".split(): HOST_OF[_x] = "worker_b"
def poll_states(tags):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "asked.jsonl"), "a") as f:
        f.write(json.dumps(list(tags)) + "\\n")
    return {t: "STARTED" for t in tags}
'''
fails = 0


def check(name, ok):
    global fails
    fails += not ok
    print(("PASS " if ok else "FAIL ") + name)


with tempfile.TemporaryDirectory() as d:
    rr, hs = os.path.join(d, "rr"), os.path.join(d, "hs")
    os.makedirs(rr); os.makedirs(hs)
    open(os.path.join(rr, "slot-mover.py"), "w").write(STUB)
    gg.RR, gg.HOST_STOPPED_DIR = rr, hs
    asked = lambda: [json.loads(l) for l in open(os.path.join(rr, "asked.jsonl"))] if os.path.exists(os.path.join(rr, "asked.jsonl")) else []
    tags = ["a1-x-h", "a2-x-1b", "a3-x-l", "a4-x-2b", "a5-x-zz"]
    open(os.path.join(hs, "HOST-STOPPED-worker_a"), "w").write("stopped for good\n")
    got = gg._row_states(tags)
    check("worker_a flagged: its rows are never asked over ssh; worker_b's rows and an unmapped slot are asked as before",
          asked() == [["a3-x-l", "a4-x-2b", "a5-x-zz"]])
    check("worker_a's rows read UNKNOWN (what the timed-out ssh gave); the others the stub's answer",
          got == {"a1-x-h": "UNKNOWN", "a2-x-1b": "UNKNOWN", "a3-x-l": "STARTED", "a4-x-2b": "STARTED", "a5-x-zz": "STARTED"})
    os.remove(os.path.join(rr, "asked.jsonl")) if os.path.exists(os.path.join(rr, "asked.jsonl")) else None
    got = gg._row_states(["a1-x-h", "a2-x-1b"])
    check("every row on the stopped host: no ssh at all", asked() == [] and got == {"a1-x-h": "UNKNOWN", "a2-x-1b": "UNKNOWN"})
    os.remove(os.path.join(hs, "HOST-STOPPED-worker_a"))
    got = gg._row_states(tags)
    check("the flag gone: worker_a is asked again", asked() == [tags] and got == {t: "STARTED" for t in tags})
    open(os.path.join(hs, "HOST-STOPPED-worker_a"), "w").write("stopped for good\n")
    gg.ST, gg.LAUNCH = os.path.join(d, "st"), os.path.join(d, "launch")
    os.makedirs(gg.ST); os.makedirs(gg.LAUNCH)
    with open(os.path.join(gg.ST, "rows.tsv"), "w") as f:
        for t in tags:
            f.write(t + "\tx\n")
            open(os.path.join(gg.LAUNCH, t + ".json"), "w").write("{}")
    gg.guest_arms_running = lambda: 0
    check("guest_rows_running through the real _row_states: the stopped host's rows are not counted, the three others are", gg.guest_rows_running() == 3)
print("TEST-GUEST-GATE-ROW-STATES-STOPPED", "PASS" if not fails else "FAIL (%d)" % fails)
sys.exit(1 if fails else 0)
