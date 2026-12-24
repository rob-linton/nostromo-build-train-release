#!/usr/bin/env python3
"""Fixture for the pair-not-run change. Run: python3 test-not-run.py [folder with pairwatch.py; default: here]. No network, no git, no row:
git is replaced, and the steps run in a real shell with stubs for cargo and the fold runner."""
import importlib.util, os, pathlib, subprocess, sys, tempfile, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__))
WHERE = os.path.abspath(sys.argv.pop(1)) if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else HERE
os.environ["PAIRWATCH_RCMD"] = "/nonexistent"        # never the build machine from a test
def module(n):
    sp = importlib.util.spec_from_file_location(n, os.path.join(WHERE, n + ".py")); m = importlib.util.module_from_spec(sp); sys.path.insert(0, LIB); sp.loader.exec_module(m); return m
LIB = os.path.join(HERE, "..", "..", "lib")
pw = module("pairwatch")
C = "backend/crates/"
API, INF = C + "sample_project-api/tests/", C + "sampleci-inference/tests/"
HEAD = "//! words\n" * 600                       # more than 4,000 characters before the switch, as in s1329_guide_setting_permit_tests
TREE = {C + "sample_project-api/Cargo.toml": '[package]\nname = "sample_project-api"\n[features]\ncluster-mode = []\n',
        C + "sampleci-inference/Cargo.toml": '[package]\nname = "sampleci-inference"\n[features]\ninference-engine = []\nother = []\n',
        API + "a_tests.rs": "", API + "b_tests.rs": "", API + "scan_one.rs": "", API + "scan_two.rs": "",
        INF + "late_tests.rs": HEAD + '#![cfg(feature = "inference-engine")]\n', INF + "plain_tests.rs": "mod x {\n    #![cfg(feature = \"other\")]\n}\n",
        INF + "lines_tests.rs": '#![cfg(all(\n    feature = "inference-engine",\n    unix\n))]\n',
        "scripts/check-tests-lane-scanners.tsv": "# c\nsample_project-api\tscan_one\tif-built\nsample_project-api\tscan_two\tif-built\nsample_project-acl\tcap\talways\n"
                                                 "sample_project-api\tx; touch pwned\tif-built\nsample_project-kms\tother\tif-built\n"}


def git(*a, check=False):
    p = a[1].split(":", 1)[1] if a[0] == "show" else ""
    if p not in TREE and check:
        raise RuntimeError("gone")
    return TREE.get(p, "")


def ok(n, ign=0): return f"test result: ok. {n} passed; 0 failed; {ign} ignored; 0 measured; 4 filtered out; finished in 0.1s\n"


BAD = "test result: FAILED. 1 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.1s\n"


def run(step, out, rc, second=0):
    """The step in a real shell: the first program prints `out` and ends rc, the nextest run ends `second`; cargo's --list knows no test in late_tests."""
    with tempfile.TemporaryDirectory() as d:
        for x in ("scripts", "backend", "bin", "tmp"):
            os.makedirs(f"{d}/{x}")
        pathlib.Path(d + "/out").write_text(out)
        for f, t in (("scripts/api-fold-ci-run.sh", f"cat {d}/out; exit {rc}"), ("bin/cargo", f'case "$*" in *"--test late_tests -- --list") echo "0 tests, 0 benchmarks";; *--list) echo "x: test"; echo "1 test, 0 benchmarks";; *) cat {d}/out; exit {rc};; esac'), ("scripts/nextest-lanes.sh", f"exit {second}")):
            pathlib.Path(f"{d}/{f}").write_text("#!/bin/bash\n" + t + "\n"); os.chmod(f"{d}/{f}", 0o755)
        r = subprocess.run(["bash", "-c", step.split("|", 1)[1].replace("@TL@ --aof-redis", "env").replace("@TL@", "env")], cwd=d + "/backend", capture_output=True, text=True,
                           env={**os.environ, "TMPDIR": d + "/tmp", "PATH": d + "/bin:" + os.environ["PATH"]})
        return r.returncode, r.stdout, os.listdir(d + "/tmp")


@mock.patch.object(pw, "git", git)
@mock.patch.object(pw, "fold_programs", lambda tip, stems: {s: "api_01" for s in stems})
class T(unittest.TestCase):
    def steps(self, files, reds=()):
        ran = {}
        s, notes = pw.steps_for("t" * 40, files, ran, reds)
        return {x.split("|", 1)[0]: x for x in s}, ran, notes

    def test_a_switch_far_down_the_file_is_read(self):
        s, _, _ = self.steps([INF + "late_tests.rs"]); self.assertIn("--features inference-engine ", s["T:pw-sampleci-inference"])
        s, _, _ = self.steps([INF + "lines_tests.rs"]); self.assertIn("--features inference-engine ", s["T:pw-sampleci-inference"])
        s, _, _ = self.steps([INF + "plain_tests.rs"]); self.assertNotIn("--features", s["T:pw-sampleci-inference"])      # a switch inside a module is not the file's

    def test_a_file_with_no_test_ends_not_run_and_is_named(self):
        s, _, _ = self.steps([API + "a_tests.rs", API + "b_tests.rs", INF + "late_tests.rs", INF + "plain_tests.rs"])
        for out, rc, want, named in ((ok(3) + ok(1), 0, 0, []), (ok(3) + ok(0), 0, 103, ["late_tests"]), (ok(10), 0, 0, []), (BAD + ok(0), 101, 101, []), ("", 101, 101, [])):
            got = run(s["T:pw-sampleci-inference"], out, rc)
            self.assertEqual((got[0], got[2]), (want, []), (out, rc)); self.assertIn(out, got[1])
            self.assertEqual([l.split()[1].rstrip(":") for l in got[1].splitlines() if l.startswith("PW-EMPTY") and "passed" in l], named)
        zero = "FOLD-ZERO b_tests api_01: the named file ran 0 tests\n"
        for lab in ("T:pw-sample_project-api", "T:pw-scan-sample_project-api"):                                    # the fold runner: rc 4 and its own line
            for out, rc, want, named in ((ok(3), 0, 0, []), (ok(3) + ok(0) + zero, 4, 103, ["b_tests"]), (BAD + ok(0) + zero, 101, 101, []), ("", 3, 3, [])):
                got = run(s[lab], out, rc, second=1)
                self.assertEqual((got[0], got[2]), (want, []), (lab, out, rc)); self.assertIn(out, got[1])
                self.assertEqual([l.split()[1].rstrip(":") for l in got[1].splitlines() if l.startswith("PW-EMPTY")], named)
            self.assertEqual(run(s[lab], ok(0) + zero, 4, second=0)[0], 103)                                # never the one-process label
        self.assertEqual(run(s["T:pw-sample_project-api"], BAD, 101, second=0)[0], 102)                         # which still works

    def test_a_file_switched_off_by_design_is_said_and_changes_nothing(self):
        s, _, _ = self.steps([API + "a_tests.rs", INF + "late_tests.rs"])
        for lab in ("T:pw-sampleci-inference", "T:pw-sample_project-api"):
            for out, rc, want in ((ok(3) + ok(0, 5) + ok(0, 12), 0, 0), (BAD + ok(0, 5), 101, 101)):
                got = run(s[lab], out, rc, second=1); self.assertEqual(got[0], want)
                self.assertIn(f"PW-OFF {lab} {out.count('ok. 0 passed')}: 0 passed", got[1]); self.assertNotIn("PW-EMPTY", got[1])
        self.assertEqual(pw.verdict("ended", [[0, "T:pw-a"]], None, ", 4 of 5 files", [], 2), "GREEN, 4 of 5 files; 2 programs hold only switched-off tests")
        self.assertEqual(pw.verdict("ended", [[0, "T:pw-a"]], None, "", [], 1), "GREEN; 1 program holds only switched-off tests")

    def test_what_the_log_said(self):
        log = "PW-EMPTY a_tests\nPW-OFF T:pw-sample_project-api 2\nPW-EMPTY a_tests\nPW-OFF T:pw-sample_project-api 2\nPW-OFF T:pw-x 1\nPW-OFF T:pw-again-pwaa-x 1\nother\n"
        with mock.patch.object(pw.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, log, "")):
            self.assertEqual(pw.said("pwaa-1-2"), (["a_tests"], 3)); self.assertEqual(pw.said("x; rm"), ([], 0))      # a line twice in the log counts once
        self.assertEqual(pw.said("pwaa-1-2"), ([], 0))                                                               # the machine did not answer

    def test_a_repeat_of_a_red_that_runs_nothing_proves_nothing(self):
        for pkg, d, f, out, rc in (("sample_project-api", API, "a_tests", ok(0) + "FOLD-ZERO a_tests api_01: the named file ran 0 tests\n", 4), ("sampleci-inference", INF, "late_tests", ok(0), 0)):
            for names in (None, [f + "::x"]):
                red = {"tag": "pwaa-1-2", "tip": "s" * 40, "left": {pkg: {"files": [d + f + ".rs"], "names": names}}}
                st, _, _ = pw.again_steps("t" * 40, [red])
                self.assertEqual(run(st[0], out, rc)[0], 103); self.assertEqual(run(st[0], ok(1) + (f"test {f}::x ... ok\n"), 0)[0], 0); self.assertEqual(run(st[0], BAD, 101)[0], 101)

    def test_the_status_page(self):
        import time
        wd = module("watchdog"); now = time.time(); z = lambda ago: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - ago))
        with tempfile.TemporaryDirectory() as d:
            open_ = pathlib.Path(d + "/r"); why = pw.verdict("ended", [[103, "T:pw-sampleci-inference"]], None, "", ["late_tests"])
            open_.write_text(f"{z(600)} RESULT pwaa-1-2 aa {why} | merges #1 | pairs #1+#2\n{z(500)} RESULT pwab-1-2 aa GREEN, 4 of 5 files | merges #1 | pairs #1+#2\n"
                             f"{z(13 * 3600)} RESULT pwac-1-2 aa {why} | merges #1 | pairs x\n{z(400)} NOT-PROVED pwaa-0-0 by pwab-1-2 at aa: x\n")
            a = wd.rule_pair_notrun({"pair_notrun": wd.pairwatch_notrun(now, d + "/r")})
            self.assertEqual([x[:2] for x in a], [("PAIR-NOT-RUN pwaa-1-2", "warn")]); self.assertIn("late_tests", a[0][2]); self.assertIn("T:pw-sampleci-inference", a[0][2])
            self.assertEqual(wd.pairwatch_reds(now, d + "/r"), [])                                                   # no red of it
        self.assertEqual(wd.rule_pair_notrun({"pair_notrun": None}), [])
        self.assertIn((wd.rule_pair_notrun, "PAIR-NOT-RUN "), [x[:2] for x in wd.RULES])

    def test_the_verdict(self):
        g, z, r = [0, "T:pw-a"], [103, "T:pw-b"], [101, "T:pw-c"]
        self.assertEqual(pw.verdict("ended", [g], None), "GREEN")
        v = pw.verdict("ended", [g, z], None); self.assertTrue(v.startswith("NOT-RUN ") and "T:pw-b" in v and "GREEN" not in v, v)
        v = pw.verdict("ended", [r, z], None); self.assertTrue(v.startswith("RED: T:pw-c rc=101") and "T:pw-b" in v, v)

    def test_n_of_m_files(self):
        run_ = {"ran": {"T:pw-a": ["x"] * 40, "T:pw-scan-a": ["s"] * 4}, "of": 51}
        self.assertEqual(pw.verdict("ended", [[0, "T:pw-a"]], None, pw.share_of(run_)), "GREEN, 40 of 51 files")
        self.assertEqual(pw.share_of({**run_, "of": 40}), ""); self.assertEqual(pw.share_of({"prefix": "pwaa"}), "")      # all of them; a row from before

    def test_scanners_ride_only_with_their_own_crate(self):
        s, ran, _ = self.steps([API + "a_tests.rs"])
        self.assertIn('--stems "scan_one scan_two"', s["T:pw-scan-sample_project-api"]); self.assertEqual(len(ran["T:pw-scan-sample_project-api"]), 2)
        fe = lambda x: x.split("--features ", 1)[1].split(" ", 1)[0]
        self.assertEqual(fe(s["T:pw-scan-sample_project-api"]), fe(s["T:pw-sample_project-api"]))                # no second build
        self.assertEqual([x for x in s.values() if "pwned" in x or "--test cap" in x], [])
        self.assertEqual(list(self.steps([INF + "late_tests.rs"])[0]), ["T:pw-sampleci-inference"])          # no API build in the row: no scanner step

    def test_a_scanner_that_is_an_open_red_is_not_run_twice(self):
        red = {"tag": "pwaa-1-2", "left": {"sample_project-api": {"files": [API + "scan_one.rs"], "names": ["scan_one::x"]}}}
        self.assertIn('--stems "scan_two"', self.steps([API + "a_tests.rs"], [red])[0]["T:pw-scan-sample_project-api"])
        s, _, _ = self.steps([API + "a_tests.rs", API + "scan_one.rs", API + "scan_two.rs"]); self.assertNotIn("T:pw-scan-sample_project-api", s)      # already among the row's files

    def test_a_red_scanner_is_an_open_red_of_its_crate(self):
        r = {"tip": "t" * 40, "ran": {"T:pw-sample_project-api": [API + "a_tests.rs"], "T:pw-scan-sample_project-api": [API + "scan_one.rs", API + "scan_two.rs"]}}
        names = {"T:pw-sample_project-api": ["a_tests::one"], "T:pw-scan-sample_project-api": ["scan_two::every_write"]}
        with mock.patch.object(pw, "failed_names", lambda tag, lab: names[lab]):
            x = pw.open_red(r, "pwab-t-1", [[0, "T:pw-sample_project-api"], [101, "T:pw-scan-sample_project-api"]], 1)["left"]
            self.assertEqual(x, {"sample_project-api": {"files": [API + "scan_two.rs"], "names": ["scan_two::every_write"]}})
            x = pw.open_red(r, "pwab-t-1", [[101, "T:pw-sample_project-api"], [101, "T:pw-scan-sample_project-api"]], 1)["left"]
            self.assertEqual(x, {"sample_project-api": {"files": [API + "a_tests.rs", API + "scan_two.rs"], "names": ["a_tests::one", "scan_two::every_write"]}})
            self.assertEqual(pw.open_red(r, "pwab-t-1", [[103, "T:pw-sample_project-api"]], 1)["left"], {})      # not run is no red


if __name__ == "__main__":
    unittest.main()
