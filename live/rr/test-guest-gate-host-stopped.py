#!/usr/bin/env python3
"""test-guest-gate-host-stopped.py (L6 12 Dec, optimiser YES 03:43Z): guest_gate.guest_rows_running() leaves out a row
that reads UNKNOWN on a host flagged HOST-STOPPED-<host>, and counts every other not-ENDED row as before.
No ssh, no host, no live state: rows.tsv, launch records and the HOST-STOPPED dir are temp files; poll_states and the
slot->host map are stubs. Usage: test-guest-gate-host-stopped.py [path/to/guest_gate.py]   Exit 0 = all arms PASS.
In plain English: rows on a machine that is switched off stop using up the guests' places, and nothing else changes."""
import importlib.util as iu, os, sys, tempfile

GG = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "guest_gate.py")
sp = iu.spec_from_file_location("guest_gate_t", GG); gg = iu.module_from_spec(sp); sp.loader.exec_module(gg)

fails = 0
def arm(name, tags_states_hosts, flags, want):
    global fails
    with tempfile.TemporaryDirectory() as d:
        st_dir, launch, hs = (os.path.join(d, x) for x in ("st", "launch", "hs"))
        for x in (st_dir, launch, hs):
            os.makedirs(x)
        with open(os.path.join(st_dir, "rows.tsv"), "w") as f:
            for t, _, _ in tags_states_hosts:
                f.write(f"{t}\tx\n")
                open(os.path.join(launch, f"{t}.json"), "w").write("{}")
        for h in flags:
            open(os.path.join(hs, f"HOST-STOPPED-{h}"), "w").write("test\n")
        gg.ST, gg.LAUNCH, gg.HOST_STOPPED_DIR = st_dir, launch, hs
        gg._host_of = lambda tags: {t: h for t, _, h in tags_states_hosts}
        gg.guest_arms_running = lambda: 0
        got = gg.guest_rows_running(states=lambda tags: {t: s for t, s, _ in tags_states_hosts})
    ok = got == want
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'} {name}: counted {got}, want {want}")

arm("worker_a UNKNOWN + worker_a flag = not counted", [("a1-x-z", "UNKNOWN", "worker_a")], ["worker_a"], 0)
arm("worker_a UNKNOWN, no flag = counted", [("a1-x-z", "UNKNOWN", "worker_a")], [], 1)
arm("worker_a STARTED + flag = counted", [("a1-x-z", "STARTED", "worker_a")], ["worker_a"], 1)
arm("worker_a QUEUED + flag = counted", [("a1-x-z", "QUEUED", "worker_a")], ["worker_a"], 1)
arm("worker_b UNKNOWN with only worker_a flagged = counted", [("a2-x-2b", "UNKNOWN", "worker_b")], ["worker_a"], 1)
arm("ENDED is never counted", [("a1-x-z", "ENDED", "worker_a"), ("a2-x-2b", "ENDED", "worker_b")], [], 0)
arm("unmapped slot (host '') UNKNOWN = counted", [("a9-x-zz", "UNKNOWN", "")], ["worker_a"], 1)
arm("mixed: 56-shaped set", [(f"r{i}-x-z", "UNKNOWN", "worker_a") for i in range(5)] +
    [("q-x-2b", "QUEUED", "worker_b"), ("e-x-2c", "ENDED", "worker_b")], ["worker_a"], 1)
print("TEST-GUEST-GATE-HOST-STOPPED", "PASS" if not fails else f"FAIL ({fails})")
sys.exit(1 if fails else 0)
