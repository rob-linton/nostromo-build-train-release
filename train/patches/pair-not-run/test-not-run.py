#!/usr/bin/env python3
"""Fixture for the pair-not-run change. Run: python3 test-not-run.py [folder with pairwatch.py; default: here]. No network, no git, no row:
git is replaced, and the steps run in a real shell with stubs for cargo and the fold runner."""
import importlib.util, os, pathlib, subprocess, sys, tempfile, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__))
WHERE = os.path.abspath(sys.argv.pop(1)) if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else HERE
sp = importlib.util.spec_from_file_location("pairwatch", os.path.join(WHERE, "pairwatch.py"))
pw = importlib.util.module_from_spec(sp); sp.loader.exec_module(pw)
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


def ok(n): return f"test result: ok. {n} passed; 0 failed; 0 ignored; 0 measured; 4 filtered out; finished in 0.1s\n"


BAD = "test result: FAILED. 1 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.1s\n"


def run(step, out, rc, second=0):
    """The step in a real shell: the first program prints `out` and ends rc, the nextest run ends `second`."""
    with tempfile.TemporaryDirectory() as d:
        for x in ("scripts", "backend", "bin", "tmp"):
            os.makedirs(f"{d}/{x}")
        pathlib.Path(d + "/out").write_text(out)
        for f, t in (("scripts/api-fold-ci-run.sh", f"cat {d}/out; exit {rc}"), ("bin/cargo", f"cat {d}/out; exit {rc}"), ("scripts/nextest-lanes.sh", f"exit {second}")):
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

    def test_a_program_with_no_test_ends_not_run(self):
        s, _, _ = self.steps([API + "a_tests.rs", API + "b_tests.rs", INF + "late_tests.rs"])
        for lab in ("T:pw-sample_project-api", "T:pw-sampleci-inference", "T:pw-scan-sample_project-api"):
            for out, rc, want in ((ok(3) + ok(1), 0, 0), (ok(3) + ok(0), 0, 103), (ok(10), 0, 0), (BAD + ok(0), 101, 101), ("", 101, 101)):
                got = run(s[lab], out, rc, second=1)
                self.assertEqual((got[0], got[2]), (want, []), (lab, out, rc)); self.assertIn(out, got[1])
        self.assertEqual(run(s["T:pw-sample_project-api"], BAD, 101, second=0)[0], 102)                      # the one-process label still works

    def test_the_verdict(self):
        g, z, r = [0, "T:pw-a"], [103, "T:pw-b"], [101, "T:pw-c"]
        self.assertEqual(pw.verdict("ended", [g], None), "GREEN")
        v = pw.verdict("ended", [g, z], None); self.assertTrue(v.startswith("NOT-RUN ") and "T:pw-b" in v and "GREEN" not in v, v)
        v = pw.verdict("ended", [r, z], None); self.assertTrue(v.startswith("RED: T:pw-c rc=101") and "0 tests in T:pw-b" in v, v)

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
