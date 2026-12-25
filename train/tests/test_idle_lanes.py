"""idle_lanes.py: a lane at rest is found on every machine; a machine that does not answer is never read as busy. No network."""
import importlib.util, json, os, subprocess, sys, tempfile, time, unittest
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "measure", "idle_lanes.py")
s = importlib.util.spec_from_file_location("idle_lanes", P); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)


class Lanes(unittest.TestCase):
    def test_a_silent_machine_and_a_dead_session_are_named(self):
        ok = lambda f: {"state": "BUSY", "min": 0, "said": ""}
        def asker(host, _h):
            if host == "192.0.2.43": return None
            names = list(m.LANES[host].values()); return {"lanes": {f: ok(f) for f in names if f != "remote-l14"}, "running": [f for f in names if f != "remote-l14"] + ["remote-l22"] * (host == "192.0.2.138")}
        got = {r[0]: r[3] for r in m.read(asker=asker)}
        self.assertEqual({k for k, v in got.items() if v == "NOT READ"}, {"L10", "L13", "L16", "L19"})
        self.assertEqual((got["L14"], got["remote-l22"], got["L1"]), ("GONE", "extra", "BUSY"))
        self.assertEqual(sum(len(v) for v in m.LANES.values()), 21)

    def test_told_once_then_again_after_a_while_and_forgotten_when_busy(self):
        r = lambda st, n: [("L20", "remote-l20", "h", st, n, "", [])]
        told = {}
        self.assertEqual(len(m.due(r("IDLE", 4), told, 0)), 0)
        self.assertEqual(len(m.due(r("IDLE", 5), told, 60)), 1)
        self.assertEqual(len(m.due(r("IDLE", 7), told, 180)), 0)
        self.assertEqual(len(m.due(r("IDLE", 21), told, 60 + 15 * 60)), 1)
        m.due(r("BUSY", 0), told, 1000); self.assertEqual(told, {})
        self.assertEqual((len(m.due(r("WAITING", 14), told, 0)), len(m.due(r("WAITING", 15), told, 0)), len(m.due(r("NOT READ", 0), told, 0))), (0, 1, 1))

    def test_a_lane_at_its_limit_is_told_once_in_six_hours(self):
        r = [("L20", "remote-l20", "h", "LIMIT", 1, "", [])]; told = {}
        self.assertEqual([len(m.due(r, told, t)) for t in (0, 3600, 6 * 3600 - 1, 6 * 3600)], [1, 0, 0, 1])

    def test_the_probe_reads_a_real_session_folder(self):
        with tempfile.TemporaryDirectory() as t:
            home, w = t + "/home", t + "/src/remote-l99"; os.makedirs(w); d = home + "/.claude/projects/-x-src-remote-l99"; os.makedirs(d)
            exe = t + "/claude"; os.symlink(sys.executable, exe); p = subprocess.Popen([exe, "-c", "import time; time.sleep(60)"], cwd=w)
            ago = lambda n: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - n * 60))
            rec = lambda k, n, stop, text: json.dumps({"type": k, "timestamp": ago(n), "message": {"stop_reason": stop, "content": [{"type": "text", "text": text}]}})
            probe = lambda h=0: json.loads(subprocess.run([sys.executable, "-I", "-c", m.PROBE, str(h)], env=dict(os.environ, HOME=home), capture_output=True, text=True, check=True).stdout[6:])["lanes"]["remote-l99"]
            try:
                time.sleep(0.3)
                open(d + "/a.jsonl", "w").write("\n".join([rec("user", 40, None, "job"), rec("assistant", 30, "end_turn", "done"), rec("user", 18, None, "next"), rec("assistant", 9, "end_turn", "All done.")]) + "\n")
                x = probe(6); self.assertEqual((x["state"], x["min"], x["said"], x["waits"]), ("IDLE", 9, "All done.", [12]))
                open(d + "/a.jsonl", "a").write(rec("user", 1, None, "go") + "\n"); self.assertEqual(probe()["state"], "BUSY")
                open(d + "/a.jsonl", "a").write(rec("assistant", 0, "end_turn", "ok") + "\n"); os.makedirs(d + "/a/subagents"); open(d + "/a/subagents/x.jsonl", "w").close(); self.assertEqual(probe()["state"], "BUSY")
                open(d + "/b.jsonl", "w").write(rec("user", 9, None, "job") + "\n" + rec("assistant", 5, "stop_sequence", "You've hit your weekly limit \u00b7 resets Dec 31, 4pm") + "\n"); self.assertEqual(probe()["state"], "LIMIT")
                open(d + "/b.jsonl", "a").write(rec("user", 1, None, "(next job)") + "\n"); self.assertEqual(probe()["state"], "LIMIT")
                open(d + "/b.jsonl", "a").write(rec("assistant", 0, "tool_use", "") + "\n"); self.assertEqual(probe()["state"], "BUSY")
            finally:
                p.kill(); p.wait()


if __name__ == "__main__":
    unittest.main()
