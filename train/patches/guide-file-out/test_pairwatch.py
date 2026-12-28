"""Tests for train/bin/pairwatch.py (the post-merge pair-break watcher). No network, no git: git and gh are replaced."""
import importlib.util, json, os, sqlite3, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("pairwatch", os.path.join(HERE, "..", "bin", "pairwatch.py"))
pw = importlib.util.module_from_spec(spec); spec.loader.exec_module(pw)

CARGO = {"backend/crates/sample_storage-api": '[package]\nname = "sample_storage-api"\n[features]\ns3 = []\nnfs-x = []\n',
         "backend/crates/sample_project-api": '[package]\nname = "sample_project-api"\n[features]\ncluster-mode = []\ns3 = []\n',
         "backend/crates/sampleci-nas": '[package]\nname = "sampleci-nas"\n[features]\nslow = []\n[[test]]\nname = "big"\npath = "tests/big.rs"\nrequired-features = ["slow"]\n'}
SRC = {"backend/crates/sample_storage-api/tests/save_tests.rs": '#![cfg(feature = "nfs-x")]\nfn t() {}\n',
       "backend/crates/sample_project-api/tests/api_a_tests.rs": 'fn t() {}\n',
       "backend/crates/sample_project-api/tests/cm_tests.rs": '#![cfg(feature = "cluster-mode")]\n',
       "backend/crates/sampleci-nas/tests/big.rs": 'fn t() {}\n'}


def fake_git(*a, check=False):
    if a[0] == "show":
        path = a[1].split(":", 1)[1]
        if path.endswith("Cargo.toml"):
            return CARGO[path.rsplit("/", 1)[0]]
        if path in SRC:
            return SRC[path]
        if check:
            raise RuntimeError("gone")
        return ""
    raise AssertionError(a)


class Pure(unittest.TestCase):
    def test_stem_has_no_digits(self):
        # a digit run in a stem reads as a PR number in L6's launcher checks (overbudget, headgate)
        for n in (0, 1, 25, 26, 675, 5000):
            self.assertRegex(pw.next_stem(n), r"^pw[a-z]{2}$")
        self.assertNotEqual(pw.next_stem(0), pw.next_stem(1))

    def test_verdict(self):
        self.assertEqual(pw.verdict("ended", [[0, "T:a"], [0, "T:b"]], None), "GREEN")
        self.assertEqual(pw.verdict("ended", [[0, "T:a"], [101, "T:pw-x"]], None), "RED: T:pw-x rc=101")
        one = pw.verdict("ended", [[102, "T:pw-sample_project-api"]], None)
        self.assertTrue(one.startswith("RED: T:pw-sample_project-api rc=102 (red as the server runs it (one process, one database)"))      # never GREEN (XO 24 Dec)
        self.assertNotIn("as the server runs it", pw.verdict("ended", [[101, "T:pw-sample_project-api"]], None))
        self.assertTrue(pw.verdict("notrun", [], "slot gone").startswith("NOT-RUN"))
        self.assertTrue(pw.verdict("ended", [[None, "T:a"]], None).startswith("NO-RESULT"))
        self.assertTrue(pw.verdict("ended", [], None).startswith("NO-RESULT"))


class Steps(unittest.TestCase):
    def test_api_red_is_labelled_by_a_nextest_run_and_stays_red(self):
        # 24 Dec 2026: five plan tests red twice in the fold's one process, green in every nextest row
        with mock.patch.object(pw, "git", fake_git), mock.patch.object(pw, "fold_programs", lambda tip, stems: {s: "api_tli_0" for s in stems}):
            steps, _ = pw.steps_for("t" * 40, ["backend/crates/sample_project-api/tests/api_a_tests.rs"])
        self.assertEqual(len(steps), 1)
        s = steps[0]
        self.assertEqual(s.count("|"), 1)                                      # the launcher cuts label and command at "|"
        self.assertLess(s.index("api-fold-ci-run.sh"), s.index("nextest-lanes.sh"))
        self.assertIn("&& exit 0;", s)                                         # a green fold run is the result: no second run
        self.assertIn("--fresh test", s)
        self.assertIn("--test api_tli_0 -E '(binary(=api_tli_0) & test(/^api_a_tests::/))'", s)
        import subprocess
        for fold_rc, second_rc, want, runs in ((0, 1, 0, 1), (101, 0, 102, 2), (101, 100, 101, 2)):
            with tempfile.TemporaryDirectory() as d:
                os.makedirs(d + "/scripts"); os.makedirs(d + "/backend")
                for n, rc in (("api-fold-ci-run.sh", fold_rc), ("nextest-lanes.sh", second_rc)):
                    with open(f"{d}/scripts/{n}", "w") as f:
                        f.write(f"#!/bin/bash\necho x >> {d}/ran\nexit {rc}\n")
                    os.chmod(f"{d}/scripts/{n}", 0o755)
                r = subprocess.run(["bash", "-c", s.split("|", 1)[1].replace("@TL@", "env")], cwd=d + "/backend", capture_output=True)
                self.assertEqual((r.returncode, len(open(d + "/ran").readlines())), (want, runs))

    STEMS = ("api_a_tests", "api_b_tests")

    def api_step(self):
        src = {**SRC, "backend/crates/sample_project-api/tests/api_b_tests.rs": "fn t() {}\n"}
        with mock.patch.dict(SRC, src), mock.patch.object(pw, "git", fake_git), \
                mock.patch.object(pw, "fold_programs", lambda tip, stems: {s: "api_tli_0" for s in stems}):
            return pw.steps_for("t" * 40, [f"backend/crates/sample_project-api/tests/{s}.rs" for s in self.STEMS])[0][0]

    @staticmethod
    def first_run(failed, counted=None, ends=2, noise=""):
        """What the fold runner prints for two files, api_a_tests holding `failed`."""
        n = len(failed) if counted is None else counted
        lists = "failures:\n\n---- x stdout ----\n" + noise + "\n\nfailures:\n" + "".join(f"    {x}\n" for x in failed) + "\n"
        return ("=== fold stem api_a_tests api_tli_0 ===\n" + (lists if failed or n else "")
                + (f"test result: FAILED. 3 passed; {n} failed; 0 ignored; 0 measured; 9 filtered out; finished in 1s\n" if ends > 1 else "")
                + "=== fold stem api_b_tests api_tli_0 ===\ntest result: ok. 5 passed; 0 failed; 0 ignored; 0 measured; 9 filtered out; finished in 1s\n")

    def run_step(self, first, second="", second_rc=0, first_rc=101, env=None):
        """Runs the step as the launcher would, with both runners replaced. Gives (rc, output, the second runner's arguments or None)."""
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(d + "/scripts"); os.makedirs(d + "/backend")
            for n, text, rc in (("api-fold-ci-run.sh", first, first_rc), ("nextest-lanes.sh", second, second_rc)):
                open(f"{d}/{n}.out", "w").write(text)
                open(f"{d}/scripts/{n}", "w").write(f"#!/bin/bash\nprintf '%s\\n' \"$@\" > {d}/{n}.args\ncat {d}/{n}.out\nexit {rc}\n")
                os.chmod(f"{d}/scripts/{n}", 0o755)
            open(d + "/kept", "w").write(first)
            r = subprocess.run(["bash", "-c", self.api_step().split("|", 1)[1].replace("@TL@", "env")], cwd=d + "/backend", capture_output=True, text=True,
                               env={**os.environ, **{k: v.replace("@d@", d) for k, v in (env or {}).items()}})
            args = {n: open(f"{d}/{n}.args").read().split("\n")[:-1] if os.path.exists(f"{d}/{n}.args") else None for n in ("api-fold-ci-run.sh", "nextest-lanes.sh")}
        return r.returncode, r.stdout, args["nextest-lanes.sh"], args["api-fold-ci-run.sh"]

    ONE = "sample::tests::case_006"
    SUM = "     Summary [   1.2s] {} run: {}, 90 skipped\n"

    def test_the_second_run_takes_only_the_failed_tests(self):
        rc, out, args, _ = self.run_step(self.first_run([self.ONE, "api_a_tests::b"]), self.SUM.format("2 tests", "2 passed (1 slow)"))
        self.assertEqual(rc, pw.ONE_PROCESS_RC)
        self.assertEqual(sorted(args[args.index("--exact") + 1:]), sorted([self.ONE, "api_a_tests::b"]))
        self.assertIn("(binary(=api_tli_0) & test(/^api_a_tests::/)) + (binary(=api_tli_0) & test(/^api_b_tests::/))", args)      # the fixed filter stays
        self.assertEqual(args[args.index("--exact") - 1], "--")
        self.assertIn("Summary", out)                                          # its output still reaches the row's log
        self.assertEqual(self.api_step().count("|"), 1)
        self.assertEqual(self.api_step().count("-E '"), 1)                     # fold-translate.sh, 2b: one filter, or the launcher refuses the step

    def test_red_in_the_second_run_too_stays_the_first_runs_code(self):
        self.assertEqual(self.run_step(self.first_run([self.ONE]), self.SUM.format("1 test", "0 passed, 1 failed"), 100)[0], 101)

    def test_condition_1_fewer_ran_than_named_is_never_passed_alone(self):
        two = self.first_run([self.ONE, "api_a_tests::b"])
        for summary in (self.SUM.format("1 test", "1 passed"), self.SUM.format("0 tests", "0 passed"), "", self.SUM.format("2 tests", "1 passed, 1 failed"),
                        self.SUM.format("3 tests", "3 passed")):
            rc, out, args, _ = self.run_step(two, summary, 0)
            self.assertEqual(rc, 101, summary)
            self.assertIn("PW-SECOND-SHORT", out)

    def test_condition_2_names_that_do_not_add_up_run_every_file(self):
        many = [f"api_a_tests::t{i}" for i in range(pw.SECOND_MAX + 1)]
        whole = {"a compile break": "error[E0425]: cannot find value\n", "nothing printed": "", "too many": self.first_run(many),
                 "a name of another shape": self.first_run([self.ONE, "api_a_tests::b - should panic"]), "fewer names than failures": self.first_run([self.ONE], counted=2),
                 "an empty list": self.first_run([], counted=1), "a file that died without its result line": self.first_run([self.ONE], ends=1),
                 "a file that never began": self.first_run([self.ONE]).split("=== fold stem api_b_tests")[0]}
        for why, first in whole.items():
            rc, out, args, _ = self.run_step(first, "")
            self.assertNotIn("--exact", args, why)
            self.assertEqual(rc, pw.ONE_PROCESS_RC, why)                       # as before: every file ran again and was green
            self.assertEqual(self.run_step(first, "", 100)[0], 101, why)
        self.assertIn("--exact", self.run_step(self.first_run(many[:-1]), "")[2])          # the number itself is still taken

    def test_a_tests_own_output_is_no_name(self):
        rc, out, args, _ = self.run_step(self.first_run([self.ONE], noise="    left\n    api_a_tests::not_me\n"), self.SUM.format("1 test", "1 passed"))
        self.assertEqual((rc, args[args.index("--exact") + 1:]), (pw.ONE_PROCESS_RC, [self.ONE]))

    def test_condition_3_a_dry_step_starts_neither_run(self):
        rc, out, second, first = self.run_step(self.first_run([self.ONE]), "", env={"PW_DRY": "@d@/kept"})
        self.assertEqual((rc, second, first), (101, None, None))
        self.assertIn(f"PW-DRY second run: -- --exact {self.ONE}", out)
        self.assertIn("PW-DRY second run: \n", self.run_step("error: x\n", env={"PW_DRY": "@d@/kept"})[1])

    def test_a_file_that_measures_time_is_left_out_and_said(self):
        name = next(iter(pw.NEVER_FILES))
        guide = f"backend/crates/sample_project-api/tests/{name}.rs"
        other = "backend/crates/sample_project-api/tests/api_a_tests.rs"
        with mock.patch.object(pw, "git", fake_git), mock.patch.object(pw, "fold_programs", lambda tip, stems: {}):
            steps, notes = pw.steps_for("t" * 40, [guide, other])
            self.assertEqual(steps, pw.steps_for("t" * 40, [other])[0])            # the rest of the row stays as it was
            self.assertTrue(any(name in n and "not run" in n for n in notes))      # and the plan says so
            self.assertEqual(pw.steps_for("t" * 40, [guide])[0], [])

    def test_steps(self):
        with mock.patch.object(pw, "git", fake_git), mock.patch.object(pw, "fold_programs", lambda tip, stems: {}):
            steps, notes = pw.steps_for("t" * 40, list(SRC) + ["backend/crates/sample_storage-api/tests/gone_tests.rs", "docs/x.md"])
        s = {x.split("|", 1)[0]: x for x in steps}
        self.assertEqual(set(s), {"T:pw-sample_storage-api", "T:pw-sample_project-api", "T:pw-sampleci-nas"})
        self.assertIn("--test save_tests", s["T:pw-sample_storage-api"])
        self.assertIn("nfs-x", s["T:pw-sample_storage-api"])                       # the file's own cfg feature
        self.assertIn("parquet-select", s["T:pw-sample_storage-api"])              # the CI feature set
        self.assertIn("api-fold-ci-run.sh", s["T:pw-sample_project-api"])          # folded crate: the product's runner
        self.assertIn('--stems "api_a_tests"', s["T:pw-sample_project-api"])
        self.assertNotIn("cm_tests", s["T:pw-sample_project-api"])                 # cluster-mode is off by order
        self.assertIn("--features slow --test big", s["T:pw-sampleci-nas"])        # [[test]] required-features
        self.assertTrue(all("@TL@" in x for x in steps))
        # 20 Dec 2026 (observer YES 18:59 AEDT): sample_storage's WAL tests need test-lane --aof-redis, as auto-one; no other crate gets it
        self.assertIn("@TL@ --aof-redis cargo test", s["T:pw-sample_storage-api"])
        self.assertNotIn("--aof-redis", s["T:pw-sampleci-nas"] + s["T:pw-sample_project-api"])
        self.assertTrue(any("cm_tests" in n and "cluster-mode" in n for n in notes))
        self.assertTrue(any("gone_tests" in n for n in notes))


class Tick(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.db = os.path.join(self.d, "state.db")
        c = sqlite3.connect(self.db)
        c.execute("CREATE TABLE rows (tag TEXT, state TEXT, steps TEXT, notrun TEXT, launched_at INTEGER, updated_at INTEGER)")
        c.commit()
        self.env = mock.patch.multiple(pw, STATE=self.d, DB=self.db, OFF=os.path.join(self.d, "OFF"),
                                       dup_free=mock.DEFAULT, unit_active=mock.DEFAULT,
                                       failed_names=mock.DEFAULT, said=mock.DEFAULT)          # never the build machine from a test
        m = self.env.start()
        m["failed_names"].return_value = None
        m["said"].return_value = ([], 0)
        m["dup_free"].return_value = (True, "DUP-NONE")
        m["unit_active"].return_value = True
        self.m = m

    def tearDown(self):
        self.env.stop()

    def git(self, tip, merges):
        def g(*a, check=False):
            if a[0] in ("fetch",):
                return ""
            if a[0] == "rev-parse":
                return tip + "\n"
            if a[0] == "rev-list":
                return "\n".join(merges)
            return fake_git(*a, check=check)
        return g

    def test_off_reads_nothing(self):
        open(pw.OFF, "w").close()
        with mock.patch.object(pw, "git", side_effect=AssertionError("read")):
            self.assertEqual(pw.tick(False), 0)

    def test_seed_then_launch_once_then_result(self):
        tip = "a" * 40
        with mock.patch.object(pw, "git", self.git(tip, [])):
            pw.tick(False)
        self.assertEqual(pw.load("state.json", {})["last"], tip)
        e = {"sha": "b" * 40, "pr": 2, "pairs": [["c" * 40, 1, ["x.rs"]]], "tests": ["backend/crates/sample_storage-api/tests/save_tests.rs"], "note": None}
        calls = []
        pop = mock.MagicMock(); pop.return_value.wait.return_value = 0
        with mock.patch.object(pw, "git", self.git("b" * 40, ["b" * 40])), mock.patch.object(pw, "read_merge", return_value=e), \
                mock.patch.object(pw.subprocess, "Popen", pop):
            pw.tick(False)
        e2 = dict(e, sha="d" * 40, pr=3)
        with mock.patch.object(pw, "git", self.git("d" * 40, ["d" * 40])), mock.patch.object(pw, "read_merge", return_value=e2), \
                mock.patch.object(pw.subprocess, "Popen", pop):
            pw.tick(False)      # the row is still out: no second launch; the new merge waits
        self.assertEqual(len(pw.load("state.json", {})["pending"]), 1)
        self.assertEqual(pop.call_count, 1)
        argv = pop.call_args[0][0]
        self.assertIn(pw.ROWS, argv)
        self.assertNotIn("--setenv=SLOTPICK_CRIT=1", argv)                    # normal priority
        self.assertIn("--setenv=SLOTPICK_TAGHINT=pwaa pairwatch", argv)       # no '#<PR>' in the hint
        st = pw.load("state.json", {})
        self.assertEqual(st["running"]["prefix"], "pwaa")
        c = sqlite3.connect(self.db)
        c.execute("INSERT INTO rows VALUES ('pwaa-bbbbbbbb-m','ended',?,NULL,1,1)", (json.dumps([[101, "T:pw-sample_storage-api"]]),))
        c.commit()
        with mock.patch.object(pw, "git", self.git("d" * 40, [])), mock.patch.object(pw.subprocess, "Popen", pop):
            pw.tick(False)      # reports pwaa, then launches pwab for the waiting #3
        self.assertEqual(pop.call_count, 2)
        self.assertEqual(pw.load("state.json", {})["running"]["prefix"], "pwab")
        res = open(os.path.join(self.d, "results.log")).read()
        self.assertIn("RED: T:pw-sample_storage-api rc=101", res)
        self.assertIn("merges #2", res)

    def test_dry_writes_nothing_and_launches_nothing(self):
        pw.save("state.json", {"last": "a" * 40})
        e = {"sha": "b" * 40, "pr": 2, "pairs": [["c" * 40, 1, ["x.rs"]]], "tests": ["backend/crates/sample_storage-api/tests/save_tests.rs"], "note": None}
        before = open(os.path.join(self.d, "state.json")).read()
        with mock.patch.object(pw, "git", self.git("b" * 40, ["b" * 40])), mock.patch.object(pw, "read_merge", return_value=e), \
                mock.patch.object(pw.subprocess, "Popen", side_effect=AssertionError("launched")):
            pw.tick(True)
        self.assertEqual(open(os.path.join(self.d, "state.json")).read(), before)
        self.assertEqual(sorted(os.listdir(self.d)), ["state.db", "state.json"])

    def test_day_cap(self):
        import time
        day = time.strftime("%Y-%m-%d", time.gmtime())
        pw.save("state.json", {"last": "a" * 40, "days": {day: pw.DAY_CAP}})
        e = {"sha": "b" * 40, "pr": 2, "pairs": [["c" * 40, 1, ["x.rs"]]], "tests": ["backend/crates/sample_storage-api/tests/save_tests.rs"], "note": None}
        with mock.patch.object(pw, "git", self.git("b" * 40, ["b" * 40])), mock.patch.object(pw, "read_merge", return_value=e), \
                mock.patch.object(pw.subprocess, "Popen", side_effect=AssertionError("launched")):
            pw.tick(False)
        self.assertEqual(len(pw.load("state.json", {})["pending"]), 1)      # kept for the next day, not dropped

    def test_no_pair_launches_nothing(self):
        pw.save("state.json", {"last": "a" * 40})
        e = {"sha": "b" * 40, "pr": 2, "pairs": [], "tests": [], "note": None}
        with mock.patch.object(pw, "git", self.git("b" * 40, ["b" * 40])), mock.patch.object(pw, "read_merge", return_value=e), \
                mock.patch.object(pw.subprocess, "Popen", side_effect=AssertionError("launched")):
            pw.tick(False)
        self.assertEqual(pw.load("state.json", {})["pending"], [])


class Guards(Tick):
    E = {"sha": "b" * 40, "pr": 2, "pairs": [["c" * 40, 1, ["x.rs"]]], "tests": ["backend/crates/sample_storage-api/tests/save_tests.rs"], "note": None}

    def test_dup_blocks_launch_and_keeps_the_merges(self):
        pw.save("state.json", {"last": "a" * 40})
        self.m["dup_free"].return_value = (False, "LAUNCHED pwaa-bbbbbbbb-m.json")
        with mock.patch.object(pw, "git", self.git("b" * 40, ["b" * 40])), mock.patch.object(pw, "read_merge", return_value=self.E), \
                mock.patch.object(pw.subprocess, "Popen", side_effect=AssertionError("launched")):
            pw.tick(False)
        st = pw.load("state.json", {})
        self.assertIsNone(st.get("running"))
        self.assertEqual(len(st["pending"]), 1)

    def test_launch_call_raising_is_recorded_once(self):
        # observer MINOR 18 Dec: the launch is saved before the call, so a hung call never launches twice
        pw.save("state.json", {"last": "a" * 40})
        pop = mock.MagicMock(); pop.return_value.wait.side_effect = pw.subprocess.TimeoutExpired("systemd-run", 60)
        with mock.patch.object(pw, "git", self.git("b" * 40, ["b" * 40])), mock.patch.object(pw, "read_merge", return_value=self.E), \
                mock.patch.object(pw.subprocess, "Popen", pop):
            pw.tick(False)
        with mock.patch.object(pw, "git", self.git("b" * 40, [])), mock.patch.object(pw.subprocess, "Popen", pop):
            pw.tick(False)
        self.assertEqual(pop.call_count, 1)
        st = pw.load("state.json", {})
        self.assertEqual(st["running"]["prefix"], "pwaa")
        self.assertEqual(sum(st["days"].values()), 1)

    def test_not_launched_is_reported_from_the_last_line(self):
        pw.save("state.json", {"last": "b" * 40, "running": {"prefix": "pwaa", "tip": "b" * 40, "at": 1, "prs": [2], "pairs": "#2+#1", "unit": "u"}})
        open(os.path.join(self.d, "pwaa.out"), "w").write("SLOTPICK: none\nNOT-LAUNCHED: no slot\n")
        self.m["unit_active"].return_value = False
        with mock.patch.object(pw, "git", self.git("b" * 40, [])):
            pw.tick(False)
        res = open(os.path.join(self.d, "results.log")).read()
        self.assertIn("NOT-LAUNCHED: NOT-LAUNCHED: no slot", res)
        self.assertIsNone(pw.load("state.json", {})["running"])

    def test_a_launch_with_no_slot_keeps_its_merges_and_its_day_count(self):
        # 24 Dec 2026 (pwdp): the picker gave no slot during a drain, and the two merges of that launch were lost
        import time
        now = int(time.time()); day = time.strftime("%Y-%m-%d", time.gmtime(now)); avoid = os.path.join(self.d, "AVOID")
        open(avoid, "w").write("worker_a\nworker_b\n")
        pw.save("state.json", {"last": "b" * 40, "days": {day: 5}, "pending": [dict(self.E, pr=3)],
                               "running": {"prefix": "pwaa", "tip": "b" * 40, "at": now, "prs": [2], "pairs": "#2+#1", "unit": "u", "entries": [self.E]}})
        open(os.path.join(self.d, "pwaa.out"), "w").write("ERROR: slotpick gave no slot (none)\n")
        self.m["unit_active"].return_value = False
        with mock.patch.object(pw, "AVOID", avoid), mock.patch.object(pw, "git", self.git("b" * 40, [])), \
                mock.patch.object(pw.subprocess, "Popen", side_effect=AssertionError("launched while the picker is closed")):
            pw.tick(False)
        st = pw.load("state.json", {})
        self.assertEqual([e["pr"] for e in st["pending"]], [2, 3])
        self.assertEqual(st["days"][day], 4)
        # the picker opens: both go in one row
        open(avoid, "w").write("worker_a\n"); pop = mock.MagicMock()
        with mock.patch.object(pw, "AVOID", avoid), mock.patch.object(pw, "git", self.git("b" * 40, [])), mock.patch.object(pw.subprocess, "Popen", pop):
            pw.tick(False)
        self.assertEqual(pop.call_count, 1)
        self.assertEqual(pw.load("state.json", {})["running"]["prs"], [2, 3])

    def test_detached_launch_waits_for_its_row(self):
        pw.save("state.json", {"last": "b" * 40, "running": {"prefix": "pwaa", "tip": "b" * 40, "at": 10 ** 10, "prs": [2], "pairs": "#2+#1", "unit": "u"}})
        open(os.path.join(self.d, "pwaa.out"), "w").write("DETACHED-LAUNCH pwaa-bbbbbbbb-m\n")
        self.m["unit_active"].return_value = False
        with mock.patch.object(pw, "git", self.git("b" * 40, [])):
            pw.tick(False)
        self.assertFalse(os.path.exists(os.path.join(self.d, "results.log")))
        self.assertEqual(pw.load("state.json", {})["running"]["prefix"], "pwaa")


if __name__ == "__main__":
    unittest.main()
