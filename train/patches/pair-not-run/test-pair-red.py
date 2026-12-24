#!/usr/bin/env python3
"""Fixture for the pair-red cure change. Run: python3 test-pair-red.py [folder with pairwatch.py and watchdog.py; default: here].
No network, no git, no build machine. On the files live before the change every case fails (`test-pair-red.py ../../bin`)."""
import importlib.util, json, os, sqlite3, subprocess, sys, tempfile, time, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__))
WHERE = os.path.abspath(sys.argv.pop(1)) if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else HERE
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib"))      # trainlib, for the watchdog


def mod(name):
    s = importlib.util.spec_from_file_location("staged_" + name, os.path.join(WHERE, name + ".py"))
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m


pw, wd = mod("pairwatch"), mod("watchdog")
API, AGT = "backend/crates/sample_project-api", "backend/crates/sampleci-agent"
F1, F2, G1 = API + "/tests/plan_tests.rs", API + "/tests/area_tests.rs", AGT + "/tests/engine.rs"
CARGO = {API: '[package]\nname = "sample_project-api"\n[features]\ns3 = []\n', AGT: '[package]\nname = "sampleci-agent"\n'}
POPEN = subprocess.Popen
T1, T2, T3 = "a" * 40, "b" * 40, "c" * 40
RED_LOG = ("OLD-BOX pwaa-aaaaaaaa-1 (launch.out names a host)\nfailures:\n    left\nfailures:\n    plan_tests::says_nothing\n    plan_tests::keeps_card\n"
           "test result: FAILED. 3 passed; 2 failed; 0 ignored; 0 measured; 9 filtered out\ntest result: ok. 4 passed; 0 failed; 0 ignored\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = self.d + "/state.db"; self.tip = T1; self.gone = set(); self.log = RED_LOG; self.calls = []
        c = sqlite3.connect(self.db)
        c.execute("CREATE TABLE rows (tag TEXT, state TEXT, steps TEXT, notrun TEXT, launched_at INTEGER, updated_at INTEGER)"); c.commit(); c.close()
        real = subprocess.run
        def run(a, *k, **kw):
            if a[0] == "bash" and "L6CMD" in (kw.get("env") or {}):
                self.calls.append(kw["env"]["L6CMD"])
                return subprocess.CompletedProcess(a, 0 if self.log else 1, self.log, "")
            return real(a, *k, **kw)
        pop = mock.MagicMock(); pop.return_value.wait.return_value = 0; self.pop = pop
        def git(*a, check=False):
            if a[0] == "show":
                f = a[1].split(":", 1)[1]
                if f.endswith("Cargo.toml"):
                    return CARGO[f.rsplit("/", 1)[0]]
                if f in self.gone:
                    raise RuntimeError("gone")
                return "fn t() {}\n"
            return {"rev-parse": self.tip + "\n", "rev-list": ""}.get(a[0], "")
        self.p = [mock.patch.multiple(pw, STATE=self.d, DB=self.db, OFF=self.d + "/OFF", AVOID=self.d + "/AVOID", git=git, fold_programs=lambda t, s: {},
                                      dup_free=lambda *a: (True, "DUP-NONE"), unit_active=lambda u: True),
                  mock.patch.object(pw.subprocess, "run", run), mock.patch.object(pw.subprocess, "Popen", pop)]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def row(self, tip, files, rcs):
        """Queue one merge with these files at this main, launch it, end it with these end codes ({label: rc}, the rest 0); the steps."""
        self.tip = tip
        st = pw.load("state.json", {}); st["last"] = tip
        st["pending"] = [{"sha": "d" * 40, "pr": 7, "pairs": [["e" * 40, 6, ["x.rs"]]], "tests": files, "note": None}]
        pw.save("state.json", st)
        pw.tick(False)
        steps = self.pop.call_args[0][0]; steps = steps[steps.index(tip) + 1:]
        run = pw.load("state.json", {})["running"]
        self.tag = f"{run['prefix']}-{tip[:8]}-1"
        labs = [s.split("|", 1)[0] for s in steps]
        c = sqlite3.connect(self.db)
        c.execute("INSERT INTO rows VALUES (?,?,?,?,?,?)", (self.tag, "ended", json.dumps([[rcs.get(x, 0), x] for x in labs]), None, 1, 1)); c.commit(); c.close()
        pw.tick(False)
        return dict(zip(labs, steps))

    def lines(self):
        return [l.split(" ", 1)[1].strip() for l in open(self.d + "/results.log")]

    def alerts(self, now=None):
        now = now or time.time()
        return [(a.id, a.severity, a.message) for a in wd.rule_pair_red({"pair_reds": wd.pairwatch_reds(now, self.d + "/results.log")})]


class Reds(Base):
    API_RED = {"T:pw-sample_project-api": 101}

    def test_1_the_red_line_names_its_failed_tests(self):
        self.row(T1, [F1, F2], self.API_RED)
        self.assertIn("RED: T:pw-sample_project-api rc=101 | failed plan_tests::keeps_card, plan_tests::says_nothing | merges #7", self.lines()[0])
        self.assertIn("plan_tests::says_nothing", self.alerts()[0][2])
        self.assertTrue(any("pwaa-aaaaaaaa-1-*-T_pw-sample_project-api-*.log" in c for c in self.calls), self.calls)

    def test_2_the_next_row_runs_the_failed_file_and_cures_naming_the_row(self):
        self.row(T1, [F1, F2], self.API_RED); first = self.tag
        s = self.row(T2, [G1], {})
        self.assertEqual(set(s), {"T:pw-sampleci-agent", "T:pw-again-pwaa-sample_project-api"})       # one row, one more step
        self.assertIn('--stems "plan_tests"', s["T:pw-again-pwaa-sample_project-api"])            # the failed file only, not area_tests
        self.assertEqual(s["T:pw-again-pwaa-sample_project-api"].count("|"), 1)
        self.assertTrue(self.lines()[-1].startswith(f"CURED {first} by {self.tag} at {T2[:10]}: "), self.lines()[-1])
        a = self.alerts()
        self.assertEqual([x[:2] for x in a], [(f"PAIR-RED {first}", "info")])
        self.assertTrue(a[0][2].startswith(f"CURED {first} by {self.tag}"), a[0][2])
        self.assertEqual(pw.load("state.json", {})["open"], [])
        self.assertEqual(set(self.row(T3, [G1], {})), {"T:pw-sampleci-agent"})                    # cured: not run a third time

    def test_3_a_green_row_that_did_not_run_the_failed_tests_cures_nothing(self):
        self.row(T1, [F1, F2], self.API_RED); first = self.tag
        self.row(T2, [F1, F2], {"T:pw-again-pwaa-sample_project-api": 103})                       # same merge #7, GREEN: the old rule cured here
        self.assertTrue(any(" GREEN | merges #7" in l for l in self.lines()))                 # the repeat step is not the row's own result
        self.assertTrue(self.lines()[-1].startswith("NOT-PROVED " + first))
        self.assertEqual([x[:2] for x in self.alerts()], [(f"PAIR-RED {first}", "warn")])
        self.assertEqual(self.alerts(time.time() + 40 * 3600)[0][1], "warn")                  # and time alone never clears it
        m = self.alerts()[0][2]                                                               # and the page says a hand may be needed
        self.assertIn("1 row could not prove it", m); self.assertIn(f"(last: {self.tag})", m); self.assertIn("close it by hand with a reason", m)
        self.assertIn("T:pw-again-pwaa-sample_project-api", self.row(T3, [G1], {"T:pw-again-pwaa-sample_project-api": 103}))      # it is asked again
        self.assertIn("2 rows could not prove it", self.alerts()[0][2]); self.assertIn(f"(last: {self.tag})", self.alerts()[0][2])
        self.row("d" * 40, [G1], {"T:pw-again-pwaa-sample_project-api": 101})
        self.assertNotIn("could not prove it", self.alerts()[0][2])                           # it ran and failed: the count starts again

    def test_4_red_again_is_a_warning_with_a_fresh_time(self):
        self.row(T1, [F1, F2], self.API_RED); first = self.tag
        p = self.d + "/results.log"; old = open(p).read()
        open(p, "w").write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 9 * 3600)) + " " + old.split(" ", 1)[1])
        t0 = wd.pairwatch_reds(time.time(), p)[0][0]
        self.row(T2, [G1], {"T:pw-again-pwaa-sample_project-api": 101})
        self.assertIn(f"STILL-RED {first} in {self.tag}", self.lines()[-1])
        r = wd.pairwatch_reds(time.time(), p)
        self.assertEqual(len(r), 1); self.assertGreater(r[0][0], t0 + 8 * 3600)
        self.assertEqual([x[:2] for x in self.alerts()], [(f"PAIR-RED {first} again in {self.tag}", "warn")])     # a new alert: its age is new
        self.row(T3, [G1], {})
        self.assertEqual([x[1] for x in self.alerts()], ["info"])

    def test_5_after_a_compile_break_every_file_runs_again(self):
        self.log = ""
        self.row(T1, [F1, F2, G1], self.API_RED); first = self.tag
        self.assertIn("names not read in sample_project-api: its 2 files run again", self.lines()[0])
        s = self.row(T2, [G1], {})
        self.assertIn('--stems "area_tests plan_tests"', s["T:pw-again-pwaa-sample_project-api"])
        self.assertTrue(self.lines()[-1].startswith("CURED " + first))

    def test_6_a_cut_log_counts_as_not_read(self):
        self.log = RED_LOG.replace("2 failed", "5 failed")
        self.row(T1, [F1, F2], self.API_RED)
        self.assertIn("its 2 files run again", self.lines()[0])

    def test_7_the_second_run_does_not_count_twice(self):
        self.log = RED_LOG + "PW-SECOND-RUN with nextest\n" + RED_LOG
        self.row(T1, [F1, F2], self.API_RED)
        self.assertIn("| failed plan_tests::keeps_card, plan_tests::says_nothing |", self.lines()[0])

    def test_8_a_red_whose_file_left_main_stays_until_a_person_closes_it(self):
        self.row(T1, [F1, F2], self.API_RED); first = self.tag
        self.gone = {F1}
        self.assertEqual(set(self.row(T2, [G1], {})), {"T:pw-sampleci-agent"})
        self.row(T3, [G1], {})
        self.assertEqual(sum(l.startswith("GONE ") for l in self.lines()), 1)
        self.assertEqual(self.alerts()[0][1], "warn"); self.assertIn("a person closes it", self.alerts()[0][2])
        self.assertEqual(pw.main(["close", first, "renamed in #9"]), 0)
        a = self.alerts()[0]
        self.assertEqual(a[1], "info"); self.assertTrue(a[2].startswith("CLOSED by hand: renamed in #9."), a[2])
        self.assertNotIn("CURED", a[2])                                                       # CURED always means a row ran them and they passed

    def test_9_two_reds_are_judged_apart(self):
        self.row(T1, [F1, F2], self.API_RED); a = self.tag
        self.row(T2, [F1, F2], {**self.API_RED, "T:pw-again-pwaa-sample_project-api": 101}); b = self.tag
        s = self.row(T3, [G1], {"T:pw-again-pwab-sample_project-api": 101})
        self.assertEqual(sum(x.startswith("T:pw-again-") for x in s), 2)
        self.assertEqual({x[0]: x[1] for x in self.alerts()}, {f"PAIR-RED {a}": "info", f"PAIR-RED {b} again in {self.tag}": "warn"})

    def test_one_red_does_not_starve_the_others(self):
        """Two reds and room for one: a red that stays red goes behind the one not yet run."""
        self.log = ""                                                                         # compile breaks: two files each
        with mock.patch.object(pw, "MAX_FILES", 2):
            self.row(T1, [F1, F2], self.API_RED); a = self.tag
            self.row(T1, [F1, F2], self.API_RED); b = self.tag
            seen, tips = [], [c * 40 for c in "bcdef"]
            for tip, rc in zip(tips, (101, 103, 101, 101, 0)):
                s = [x for x in self.row(tip, [G1], {"T:pw-again-pwaa-sample_project-api": rc, "T:pw-again-pwab-sample_project-api": rc}) if "again" in x]
                self.assertEqual(len(s), 1); seen.append(s[0][11:15])
        self.assertEqual(seen, ["pwaa", "pwab", "pwaa", "pwab", "pwaa"])
        self.assertEqual({x[0].split(" ")[1]: x[1] for x in self.alerts()}, {a: "info", b: "warn"})

    def test_only_a_later_main_can_cure(self):
        self.row(T1, [F1, F2], self.API_RED)
        self.assertEqual(set(self.row(T1, [G1], {})), {"T:pw-sampleci-agent"})                    # the same main again proves nothing
        self.assertIn("T:pw-again-pwaa-sample_project-api", self.row(T2, [G1], {}))

    def test_the_step_itself(self):
        """The step run in a real shell: green only when each named test is in the output as run."""
        self.row(T1, [F1, F2], self.API_RED)
        s = self.row(T2, [G1], {})["T:pw-again-pwaa-sample_project-api"].split("|", 1)[1]
        ok = "test plan_tests::keeps_card ... ok\ntest plan_tests::says_nothing ... ok\n"
        for out, rc, want in ((ok, 0, 0), (ok, 101, 101), ("test plan_tests::keeps_card ... ok\n", 0, 103), ("", 0, 103),
                              (ok.replace("nothing ... ok", "nothing ... ignored"), 0, 103), (ok.replace("nothing", "nothing_new"), 0, 103)):
            with tempfile.TemporaryDirectory() as d:
                os.makedirs(d + "/scripts"); os.makedirs(d + "/backend")
                for f, x in ((d + "/out", out), (d + "/scripts/api-fold-ci-run.sh", f"#!/bin/bash\ncat {d}/out\nexit {rc}\n")):
                    with open(f, "w") as fh:
                        fh.write(x)
                os.chmod(d + "/scripts/api-fold-ci-run.sh", 0o755)
                with mock.patch.object(subprocess, "Popen", POPEN):
                    r = subprocess.run(["bash", "-c", s.replace("@TL@", "env")], cwd=d + "/backend", capture_output=True, text=True, env={**os.environ, "TMPDIR": d})
                self.assertEqual(r.returncode, want, (out, rc, r.stdout, r.stderr))
                self.assertIn(out, r.stdout)                                                 # the launcher still sees the whole output
                self.assertEqual([x for x in os.listdir(d) if x.startswith("tmp.")], [])

    def test_old_lines_keep_the_old_rule(self):
        z = lambda ago: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - ago))
        open(self.d + "/results.log", "w").write(f"{z(900)} RESULT pwdn-x-1 0a RED: T:pw-sample_project-api rc=101 | merges #1 #2 | pairs #1+#9\n"
                                                 f"{z(300)} RESULT pwdy-y-1 0b GREEN | merges #1 #2 | pairs #1+#9\n"
                                                 f"{z(50000)} RESULT pwaa-z-1 0c RED: T:x rc=1 | merges #3\n")
        self.assertEqual([x[:2] for x in self.alerts()], [("PAIR-RED pwdn-x-1", "info")])


if __name__ == "__main__":
    unittest.main()
